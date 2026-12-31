"""Integrity cases for the tables of migration 0002: DI-5, DI-9, DI-10, DI-12 and CB-18."""

import threading
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from psycopg.errors import (
    CheckViolation,
    InsufficientPrivilege,
    RestrictViolation,
    UniqueViolation,
)
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.core.permissions import Role
from app.core.security import hash_password, hash_token, new_token
from app.db.audit import record_event
from app.db.models import (
    AuditEvent,
    Credential,
    MfaFactor,
    OneTimeToken,
    PlatformAdmin,
    Session,
    User,
)
from app.db.roles import DbRole
from app.db.session import Scope

RUNS = 20
CONSUME = text(
    "UPDATE identity.one_time_tokens SET used_at = clock_timestamp()"
    " WHERE token_hash = :hash AND used_at IS NULL AND expires_at > clock_timestamp()"
)


def parallel(count: int, work):
    """Run `work(index)` on separate threads released together. Returns the results."""
    barrier = threading.Barrier(count, timeout=30)
    results: list = [None] * count
    errors: list[BaseException] = []

    def run(index):
        try:
            results[index] = work(index, barrier)
        except BaseException as error:  # noqa: BLE001 (reported by the assertion)
            errors.append(error)

    threads = [threading.Thread(target=run, args=(index,)) for index in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert errors == []
    return results


USER = "INSERT INTO identity.users (email, name, status, phone, anonymised_at) VALUES "


@pytest.mark.parametrize(
    "values",
    [
        "('a@example.test', '', 'active', '', NULL)",
        "('a@example.test', repeat('x', 121), 'active', '', NULL)",
        "('a@example.test', 'A', 'active', repeat('1', 31), NULL)",
        "('a@example.test', 'A', 'deleted', '', NULL)",
        "('', 'A', 'active', '', NULL)",
        "(NULL, 'A', 'active', '', NULL)",
        "('a@example.test', 'A', 'anonymised', '', now())",
        "(NULL, 'A', 'anonymised', '1', now())",
        "(NULL, 'A', 'anonymised', '', NULL)",
        "('a@example.test', 'A', 'active', '', now())",
    ],
)
def test_invalid_accounts_are_refused(su, values):
    with pytest.raises(CheckViolation):
        su.execute(USER + values)


def test_email_is_unique_ignoring_case(su):
    email = f"{uuid4().hex}@example.test"
    su.execute(USER + "(%s, 'A', 'active', '', NULL)", (email,))
    with pytest.raises(UniqueViolation):
        su.execute(USER + "(%s, 'B', 'active', '', NULL)", (email.upper(),))


def test_passwords_must_be_argon2id_hashes(su, data):
    insert = "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)"
    with pytest.raises(CheckViolation):
        su.execute(insert, (data.user(), "plain text password"))
    su.execute(insert, (data.user(), hash_password("a long enough password")))


SESSION = (
    "INSERT INTO identity.sessions (token_hash, user_id, role, audience, membership_id,"
    " tenant_id, mfa_verified, expires_at) VALUES "
)
HASH = "sha256(gen_random_uuid()::text::bytea)"
LATER = "now() + interval '1 hour'"


@pytest.mark.parametrize(
    "values",
    [
        f"({HASH}, %s, 'SUPER_ADMIN', 'app', NULL, NULL, true, {LATER})",
        f"({HASH}, %s, 'CUSTOMER', 'admin', NULL, NULL, true, {LATER})",
        f"({HASH}, %s, 'SUPER_ADMIN', 'admin', NULL, NULL, false, {LATER})",
        f"({HASH}, %s, 'ROOT', 'app', NULL, NULL, false, {LATER})",
        f"({HASH}, %s, 'STYLIST', 'app', NULL, NULL, false, {LATER})",
        f"({HASH}, %s, 'CUSTOMER', 'app', gen_random_uuid(), gen_random_uuid(), false, {LATER})",
        f"({HASH}, %s, 'TENANT_ADMIN', 'app', gen_random_uuid(), NULL, false, {LATER})",
        f"('short', %s, 'CUSTOMER', 'app', NULL, NULL, false, {LATER})",
    ],
)
def test_invalid_sessions_are_refused(su, data, values):
    with pytest.raises(CheckViolation):
        su.execute(SESSION + values, (data.user(),))


def test_every_application_role_name_is_storable(su, data):
    for role in Role:
        staff = role in (Role.TENANT_ADMIN, Role.STYLIST, Role.BRANCH)
        admin = role is Role.SUPER_ADMIN
        user, tenant = data.user(), data.tenant() if staff else None
        membership = data.membership(tenant, user=user) if staff else None
        su.execute(
            SESSION + f"({HASH}, %s, %s, %s, %s, %s, %s, {LATER})",
            (user, role, "admin" if admin else "app", membership, tenant, admin),
        )


@pytest.mark.parametrize(
    "columns, values",
    [
        ("kind", "'other'"),
        ("kind", "'invitation'"),  # no membership
        ("kind, membership_id", "'password_reset', gen_random_uuid()"),
        ("kind, token_hash", "'password_reset', sha256('a'::bytea)"),  # no expiry
        ("kind, expires_at", "'password_reset', now()"),  # no hash
    ],
)
def test_invalid_tokens_are_refused(su, data, columns, values):
    with pytest.raises(CheckViolation):
        su.execute(
            f"INSERT INTO identity.one_time_tokens (user_id, {columns}) VALUES (%s, {values})",
            (data.user(),),
        )


def test_one_unused_token_per_account_kind_and_membership(api, data):
    user = data.user()
    with api.transaction(DbRole.AUTH) as session:
        first = OneTimeToken(user_id=user, kind="password_reset")
        session.add(first)
        session.add(OneTimeToken(user_id=user, kind="email_verification"))
    with pytest.raises(DBAPIError) as caught, api.transaction(DbRole.AUTH) as session:
        session.add(OneTimeToken(user_id=user, kind="password_reset"))
    assert isinstance(caught.value.orig, UniqueViolation)
    with api.transaction(DbRole.AUTH) as session:  # a newer link replaces the older
        session.execute(
            text("DELETE FROM identity.one_time_tokens WHERE id = :id"), {"id": first.id}
        )
        session.add(OneTimeToken(user_id=user, kind="password_reset"))


def test_the_api_cannot_store_a_token_hash(api, data):
    user = data.user()
    with pytest.raises(DBAPIError) as caught, api.transaction(DbRole.AUTH) as session:
        session.add(
            OneTimeToken(
                user_id=user, kind="password_reset", token_hash=hash_token("x"),
                expires_at=datetime.now(UTC),
            )
        )
    assert isinstance(caught.value.orig, InsufficientPrivilege)


def test_a_token_is_used_once_and_not_after_expiry(api, data):
    live, expired = hash_token(new_token()), hash_token(new_token())
    data.token(data.user(), token_hash=live, expires="1 hour")
    data.token(data.user(), token_hash=expired, expires="-1 second")
    with api.transaction(DbRole.AUTH) as session:
        assert session.execute(CONSUME, {"hash": expired}).rowcount == 0
        assert session.execute(CONSUME, {"hash": live}).rowcount == 1
    with api.transaction(DbRole.AUTH) as session:
        assert session.execute(CONSUME, {"hash": live}).rowcount == 0


def test_parallel_use_of_a_token_succeeds_exactly_once(api, data):
    for _ in range(RUNS):
        token_hash = hash_token(new_token())
        data.token(data.user(), token_hash=token_hash, expires="1 hour")

        def consume(index, barrier, token_hash=token_hash):
            with api.transaction(DbRole.AUTH) as session:
                barrier.wait()
                return session.execute(CONSUME, {"hash": token_hash}).rowcount

        assert sorted(parallel(2, consume)) == [0, 1]


def test_parallel_requests_cannot_pass_a_rate_limit(db, data):
    from app.db.session import api_database

    count_sql = text(
        "INSERT INTO identity.rate_limits AS r (key_hash, window_start, count, expires_at)"
        " VALUES (:key, date_trunc('hour', now()), 1, now() + interval '1 hour')"
        " ON CONFLICT (key_hash, window_start) DO UPDATE SET count = r.count + 1"
        " RETURNING count"
    )
    database = api_database(db.url("DATABASE_URL"), pool_size=50, max_overflow=0)
    try:
        key = hash_token(new_token())

        def attempt(index, barrier):
            barrier.wait()
            with database.transaction(DbRole.RATELIMIT) as session:
                return session.execute(count_sql, {"key": key}).scalar_one()

        counts = parallel(50, attempt)
    finally:
        database.dispose()
    assert sorted(counts) == list(range(1, 51))
    assert sum(count <= 5 for count in counts) == 5


def test_the_sign_in_path_works_through_the_models(api):
    email = f"{uuid4().hex}@example.test"
    token_hash = hash_token(new_token())
    with api.transaction(DbRole.AUTH) as session:
        user = User(email=email, name="Customer", status="active")
        session.add(user)
        session.flush()
        session.add(Credential(user_id=user.id, password_hash=hash_password("p" * 12)))
        session.add(
            Session(
                token_hash=token_hash, user_id=user.id, role=Role.CUSTOMER, audience="app",
                expires_at=datetime.now(UTC),
            )
        )
        session.flush()
        record_event(
            session, action="auth.login", entity_type="user", entity_id=user.id,
            actor_user_id=user.id, actor_role=Role.CUSTOMER, request_id="abc",
            source_ip="203.0.113.7",
        )
    with api.transaction(DbRole.AUTH) as session:
        stored = session.scalar(select(Session).where(Session.token_hash == token_hash))
        assert (stored.user_id, stored.mfa_verified) == (user.id, False)
        assert session.get(User, stored.user_id).phone == ""
        assert session.get(Credential, user.id).password_hash.startswith("$argon2id$")


def test_the_operator_creates_a_super_admin_and_the_platform_role_reads_it(operator, admin):
    with operator.transaction() as session:
        user = User(email=f"{uuid4().hex}@example.test", name="Admin", status="active")
        session.add(user)
        session.flush()
        session.add(Credential(user_id=user.id, password_hash=hash_password("p" * 12)))
        session.add(PlatformAdmin(user_id=user.id))
        session.add(MfaFactor(user_id=user.id, secret_encrypted=b"ciphertext"))
        session.flush()
        record_event(session, action="admin.created", entity_type="user", entity_id=user.id)
    with pytest.raises(DBAPIError) as caught, operator.transaction() as session:
        session.execute(text("SELECT password_hash FROM identity.credentials"))
    assert isinstance(caught.value.orig, InsufficientPrivilege)
    with admin.transaction(DbRole.PLATFORM) as session:
        assert session.get(PlatformAdmin, user.id) is not None
        factor = session.scalar(select(MfaFactor).where(MfaFactor.user_id == user.id))
        factor.last_used_step = 55
    with admin.transaction(DbRole.PLATFORM) as session:
        events = session.scalars(select(AuditEvent).where(AuditEvent.entity_id == user.id))
        assert [event.action for event in events] == ["admin.created"]
        assert session.get(MfaFactor, factor.id).last_used_step == 55


def test_anonymising_leaves_no_personal_data(operator, data, su):
    user = data.user(name="Personal Name")
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)",
        (user, hash_password("p" * 12)),
    )
    su.execute(
        "INSERT INTO identity.mfa_factors (user_id, secret_encrypted) VALUES (%s, 'x')", (user,)
    )
    data.session(user)
    token = data.token(user)
    su.execute(
        "INSERT INTO messaging.email_outbox (user_id, token_id, kind, event_id)"
        " VALUES (%s, %s, 'password_reset', %s)",
        (user, token, token),
    )
    with operator.transaction() as session:
        session.execute(
            text(
                "UPDATE identity.users SET name = 'Deleted user', email = NULL, phone = '',"
                " status = 'anonymised', anonymised_at = clock_timestamp() WHERE id = :id"
            ),
            {"id": user},
        )
        for table in ("credentials", "sessions", "mfa_factors", "one_time_tokens"):
            session.execute(
                text(f"DELETE FROM identity.{table} WHERE user_id = :id"), {"id": user}
            )
    row = su.execute(
        "SELECT name, email, phone, status FROM identity.users WHERE id = %s", (user,)
    ).fetchone()
    assert row == ("Deleted user", None, "", "anonymised")
    for table in (
        "identity.credentials", "identity.sessions", "identity.mfa_factors",
        "identity.one_time_tokens", "messaging.email_outbox",
    ):
        assert data.scalar(f"SELECT count(*) FROM {table} WHERE user_id = %s", (user,)) == 0


@pytest.mark.parametrize(
    "variable, role",
    [
        ("api", DbRole.AUTH), ("api", DbRole.TENANT), ("api", DbRole.STYLIST),
        ("api", DbRole.CUSTOMER), ("api", DbRole.PUBLIC), ("api", DbRole.RATELIMIT),
        ("admin", DbRole.PLATFORM), ("worker", None), ("operator", None),
    ],
)
@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit.events SET action = 'x'", "DELETE FROM audit.events",
     "TRUNCATE audit.events"],
)
def test_no_application_role_changes_audit_rows(request, variable, role, statement):
    database = request.getfixturevalue(variable)
    with pytest.raises(DBAPIError) as caught, database.transaction(role) as session:
        session.execute(text(statement))
    assert isinstance(caught.value.orig, InsufficientPrivilege)


@pytest.mark.parametrize(
    "statement",
    ["UPDATE audit.events SET action = 'x'", "DELETE FROM audit.events",
     "TRUNCATE audit.events"],
)
def test_a_trigger_refuses_audit_changes_even_with_privileges(su, statement):
    su.execute(
        "INSERT INTO audit.events (action, entity_type) VALUES ('test.event', 'test')"
    )
    with pytest.raises(RestrictViolation):
        su.execute(statement)


def test_updated_at_follows_changes(api, data, su):
    user = data.user()
    query = "SELECT updated_at > created_at FROM identity.users WHERE id = %s"
    assert data.scalar(query, (user,)) is False
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=user)) as session:
        session.get(User, user).name = "Renamed"
    assert data.scalar(query, (user,)) is True
