"""Session handling: role and scope last one transaction (IS-3, IS-8)."""

import threading
from uuid import uuid4

import pytest
from psycopg.errors import InsufficientPrivilege, LockNotAvailable
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.roles import DbRole
from app.db.session import Database, Scope, advisory_lock, api_database, set_scope, switch_role

CONTEXT = text(
    "SELECT current_user, app.current_user_id(), app.current_tenant_id(),"
    " app.current_stylist_id()"
)


def test_a_pooled_connection_carries_neither_role_nor_scope_over(db):
    database = api_database(db.url("DATABASE_URL"), pool_size=1, max_overflow=0)
    scope = Scope(user_id=uuid4(), tenant_id=uuid4(), stylist_id=uuid4())
    try:
        with database.transaction(DbRole.STYLIST, scope) as session:
            assert tuple(session.execute(CONTEXT).one()) == (
                "salon_stylist",
                scope.user_id,
                scope.tenant_id,
                scope.stylist_id,
            )
            first = session.execute(text("SELECT pg_backend_pid()")).scalar_one()
        with database.engine.connect() as connection:
            assert connection.execute(text("SELECT pg_backend_pid()")).scalar_one() == first
            settings = connection.execute(
                text(
                    "SELECT current_user,"
                    " coalesce(current_setting('app.user_id', true), ''),"
                    " coalesce(current_setting('app.tenant_id', true), '')"
                )
            ).one()
            assert tuple(settings) == ("salon_api", "", "")
        with database.transaction(DbRole.TENANT) as session:
            assert tuple(session.execute(CONTEXT).one()) == ("salon_tenant", None, None, None)
    finally:
        database.dispose()


def test_role_and_scope_can_change_inside_a_transaction(api):
    tenant = uuid4()
    with api.transaction(DbRole.AUTH) as session:
        switch_role(session, DbRole.CUSTOMER)
        set_scope(session, Scope(tenant_id=tenant))
        row = session.execute(CONTEXT).one()
        assert (row[0], row[1], row[2]) == ("salon_customer", None, tenant)


def test_a_role_is_required_and_must_belong_to_the_pool(api, admin):
    with pytest.raises(ValueError), api.transaction():
        pass
    with pytest.raises(ValueError), api.transaction(DbRole.PLATFORM):
        pass
    with pytest.raises(ValueError), admin.transaction(DbRole.TENANT):
        pass
    with pytest.raises(ValueError), api.transaction("salon_owner"):
        pass


@pytest.mark.parametrize(
    "variable, role",
    [
        ("DATABASE_URL", "salon_platform"),
        ("DATABASE_URL", "salon_owner"),
        ("DATABASE_URL", "salon_worker"),
        ("ADMIN_DATABASE_URL", "salon_tenant"),
        ("ADMIN_DATABASE_URL", "salon_owner"),
        ("WORKER_DATABASE_URL", "salon_auth"),
        ("OPERATOR_DATABASE_URL", "salon_platform"),
    ],
)
def test_a_login_cannot_take_a_role_it_was_not_given(db, variable, role):
    database = Database(db.url(variable))
    try:
        with pytest.raises(DBAPIError) as caught, database.engine.connect() as connection:
            connection.execute(text(f"SET ROLE {role}"))
        assert isinstance(caught.value.orig, InsufficientPrivilege)
    finally:
        database.dispose()


@pytest.mark.parametrize("variable", ["DATABASE_URL", "ADMIN_DATABASE_URL"])
@pytest.mark.parametrize(
    "table",
    ["identity.users", "identity.sessions", "identity.rate_limits", "audit.events",
     "messaging.email_outbox"],
)
def test_api_logins_without_set_role_are_denied(db, variable, table):
    database = Database(db.url(variable))
    try:
        with pytest.raises(DBAPIError) as caught, database.engine.connect() as connection:
            connection.execute(text(f"SELECT 1 FROM {table}"))
        assert isinstance(caught.value.orig, InsufficientPrivilege)
    finally:
        database.dispose()


def test_an_exception_rolls_the_transaction_back(api, data):
    user = data.user()
    with pytest.raises(RuntimeError):
        with api.transaction(DbRole.CUSTOMER, Scope(user_id=user)) as session:
            session.execute(text("UPDATE identity.users SET name = 'Changed'"))
            raise RuntimeError
    assert data.scalar("SELECT name FROM identity.users WHERE id = %s", (user,)) == "Test Person"


def test_connections_use_utc_and_bounded_waits(api):
    with api.transaction(DbRole.PUBLIC) as session:
        values = session.execute(
            text(
                "SELECT current_setting('TimeZone'), current_setting('statement_timeout'),"
                " current_setting('lock_timeout'), current_setting('transaction_isolation')"
            )
        ).one()
    assert tuple(values) == ("UTC", "5s", "3s", "read committed")


def test_advisory_locks_are_exclusive_or_shared_until_commit(api):
    key = uuid4()
    with api.transaction(DbRole.TENANT) as first:
        advisory_lock(first, "tenant", key, shared=True)
        with api.transaction(DbRole.TENANT) as second:
            advisory_lock(second, "tenant", key, shared=True)
        with pytest.raises(DBAPIError) as caught, api.transaction(DbRole.TENANT) as third:
            third.execute(text("SET LOCAL lock_timeout = '200ms'"))
            advisory_lock(third, "tenant", key)
        assert isinstance(caught.value.orig, LockNotAvailable)
    with api.transaction(DbRole.TENANT) as after:
        after.execute(text("SET LOCAL lock_timeout = '200ms'"))
        advisory_lock(after, "tenant", key)


def test_a_deadlock_victim_is_run_once_more(api):
    keys = (uuid4(), uuid4())
    barrier = threading.Barrier(2, timeout=10)
    attempts: list[int] = []
    errors: list[BaseException] = []

    def run(order):
        tries = []

        def work(session):
            tries.append(1)
            advisory_lock(session, "stylist", order[0])
            if len(tries) == 1:
                barrier.wait()  # both hold their first lock before asking for the second
            advisory_lock(session, "stylist", order[1])

        try:
            api.run(work, DbRole.CUSTOMER)
        except BaseException as error:  # noqa: BLE001 (reported by the assertion)
            errors.append(error)
        attempts.append(len(tries))

    threads = [threading.Thread(target=run, args=(order,)) for order in (keys, keys[::-1])]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(20)
    assert errors == []
    assert sorted(attempts) == [1, 2]


def test_ping(db, api):
    assert api.ping() is True
    unreachable = Database(
        "postgresql+psycopg://salon_api:unused@127.0.0.1:1/socalled_test?connect_timeout=2"
    )
    try:
        assert unreachable.ping() is False
    finally:
        unreachable.dispose()
