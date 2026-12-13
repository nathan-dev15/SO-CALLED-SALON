"""Integrity of the tables of migrations 0003 and 0004: DI-5, DI-6, DI-11, DI-13 and keys."""

import threading
from uuid import uuid4

import pytest
from psycopg.errors import (
    CheckViolation,
    DeadlockDetected,
    ExclusionViolation,
    ForeignKeyViolation,
    RestrictViolation,
    UniqueViolation,
)

from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon
from .test_integrity import parallel


@pytest.fixture
def salon(data):
    return make_salon(data)


# DI-13


def test_one_active_business_per_person(data, su, salon):
    other = data.tenant()
    for status in ("invited", "disabled"):
        data.membership(data.tenant(), user=salon.stylist_user, status=status)
    with pytest.raises(ExclusionViolation):
        data.membership(other, user=salon.stylist_user)
    invited = data.membership(other, user=salon.stylist_user, status="invited")
    with pytest.raises(ExclusionViolation):  # accepting the invitation
        su.execute("UPDATE salon.memberships SET status = 'active' WHERE id = %s", (invited,))


def test_an_owner_may_also_be_a_stylist_in_the_same_business(data, salon):
    membership = data.membership(salon.tenant, user=salon.owner, role="stylist")
    assert data.stylist(salon.tenant, membership)


def test_one_membership_per_role_and_one_owner(data, su, salon):
    with pytest.raises(UniqueViolation):
        data.membership(salon.tenant, user=salon.stylist_user, status="invited")
    for status in ("invited", "active"):
        with pytest.raises(UniqueViolation):
            data.membership(salon.tenant, role="owner", status=status)
    su.execute(
        "UPDATE salon.memberships SET status = 'disabled' WHERE id = %s", (salon.owner_membership,)
    )
    assert data.membership(salon.tenant, role="owner")


def test_two_businesses_cannot_activate_one_person_at_once(api, data):
    """Parallel activations of the same person: exactly one commits."""
    for _ in range(10):
        person = data.user()
        invitations = [
            data.membership(data.tenant(), user=person, status="invited") for _ in range(2)
        ]

        def activate(index, barrier, invitations=invitations):
            with data.connection.__class__.connect(**connect) as connection:
                barrier.wait()
                try:
                    connection.execute(
                        "UPDATE salon.memberships SET status = 'active' WHERE id = %s",
                        (invitations[index],),
                    )
                    connection.commit()
                except (ExclusionViolation, DeadlockDetected):
                    return False
                return True

        info = data.connection.info
        connect = dict(host=info.host, port=info.port, user=info.user, password=info.password,
                       dbname=info.dbname)
        assert sorted(parallel(2, activate)) == [False, True]


def test_a_super_admin_gets_no_membership(api, data, su, salon):
    admin = data.user()
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (admin,))
    for status in ("invited", "active"):
        with pytest.raises(RestrictViolation):
            data.membership(salon.tenant, user=admin, status=status)
    # The same through the role that may insert memberships.
    with pytest.raises(Exception) as caught, api.transaction(
        DbRole.TENANT, salon.owner_scope
    ) as session:
        session.connection().exec_driver_sql(
            "INSERT INTO salon.memberships (tenant_id, user_id, role, status)"
            " VALUES (%s, %s, 'stylist', 'invited')",
            (salon.tenant, admin),
        )
    assert isinstance(caught.value.orig, RestrictViolation), caught.value.orig
    with pytest.raises(RestrictViolation):
        su.execute(
            "UPDATE salon.memberships SET user_id = %s WHERE id = %s",
            (admin, salon.stylist_membership),
        )


@pytest.mark.parametrize("status", ["invited", "active", "disabled"])
def test_a_member_cannot_become_super_admin(data, operator, salon, status):
    person = data.user()
    data.membership(salon.tenant, user=person, status=status)
    with pytest.raises(Exception) as caught, operator.transaction() as session:
        session.connection().exec_driver_sql(
            "INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (person,)
        )
    assert isinstance(caught.value.orig, RestrictViolation), caught.value.orig


def test_membership_and_promotion_cannot_both_win_a_race(data):
    info = data.connection.info
    connect = dict(host=info.host, port=info.port, user=info.user, password=info.password,
                   dbname=info.dbname)
    connection_class = data.connection.__class__
    for _ in range(10):
        person, tenant = data.user(), data.tenant()
        statements = [
            ("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (person,)),
            ("INSERT INTO salon.memberships (tenant_id, user_id, role, status)"
             " VALUES (%s, %s, 'stylist', 'invited')", (tenant, person)),
        ]
        ready = threading.Barrier(2, timeout=30)

        def write(index, _barrier, statements=statements, ready=ready):
            with connection_class.connect(**connect) as connection:
                ready.wait()
                try:
                    connection.execute(*statements[index])
                    connection.commit()
                except RestrictViolation:
                    return False
                return True

        assert sorted(parallel(2, write)) == [False, True]


# DI-5


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE salon.services SET price = -1",
        "UPDATE salon.services SET duration_minutes = 0",
        "UPDATE salon.services SET duration_minutes = 1441",
        "UPDATE salon.tenants SET subscription_status = 'gone'",
        "UPDATE salon.memberships SET role = 'manager'",
        "UPDATE salon.memberships SET status = 'gone'",
        "UPDATE salon.branches SET timezone = 'UTC'",
        "UPDATE platform.plans SET price = -1",
        "UPDATE platform.plans SET billing_interval = 'weekly'",
    ],
)
def test_bad_values_are_refused(su, salon, statement):
    with pytest.raises(CheckViolation):
        su.execute(statement)


def test_names_and_primary_branches_are_unique(su, salon):
    name = su.execute(
        "SELECT name FROM platform.categories WHERE id = %s", (salon.category,)
    ).fetchone()[0]
    with pytest.raises(UniqueViolation):
        su.execute("INSERT INTO platform.categories (name) VALUES (%s)", (name.upper(),))
    with pytest.raises(UniqueViolation):
        su.execute(
            "INSERT INTO salon.branches (tenant_id, name, is_primary) VALUES (%s, 'B', true)",
            (salon.tenant,),
        )
    with pytest.raises(UniqueViolation):
        su.execute(
            "INSERT INTO salon.closures (tenant_id, on_date, name)"
            " VALUES (%s, '2027-01-26', 'Again')",
            (salon.tenant,),
        )
    with pytest.raises(UniqueViolation):
        su.execute(
            "INSERT INTO salon.stylists (tenant_id, membership_id, display_name)"
            " VALUES (%s, %s, 'Twice')",
            (salon.tenant, salon.stylist_membership),
        )


# DI-6


WORKING = (
    "INSERT INTO salon.working_hours (tenant_id, weekday, start_minute, end_minute)"
    " VALUES (%(tenant)s, %(day)s, %(start)s, %(end)s)"
)
STYLIST = (
    "INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday, start_minute, end_minute)"
    " VALUES (%(tenant)s, %(stylist)s, %(day)s, %(start)s, %(end)s)"
)


@pytest.mark.parametrize("statement", [WORKING, STYLIST], ids=["working", "stylist"])
def test_hours_neither_overlap_nor_invert(su, data, salon, statement):
    values = dict(tenant=salon.tenant, stylist=salon.stylist)

    def add(day, start, end):
        su.execute(statement, dict(values, day=day, start=start, end=end))

    add(4, 540, 720)
    add(4, 720, 900)  # adjacent
    add(5, 540, 720)  # another day
    for start, end in ((600, 660), (500, 541), (899, 1000), (540, 720)):
        with pytest.raises(ExclusionViolation):
            add(4, start, end)
    for day, start, end in ((0, 1, 2), (8, 1, 2), (1, 2, 2), (1, 3, 2), (1, -1, 2), (1, 0, 1441)):
        with pytest.raises(CheckViolation):
            add(day, start, end)
    other = make_salon(data)  # another business is free to use the same times
    values.update(tenant=other.tenant, stylist=other.stylist)
    add(4, 540, 720)


# DI-11


def test_radius_and_distance_order(api, data, su):
    salon = make_salon(data)
    places = {"near": (80.2707, 13.0827), "far": (80.2209, 12.9815), "away": (77.5946, 12.9716)}
    ids = {}
    for name, (longitude, latitude) in places.items():
        ids[name] = data.scalar(
            "INSERT INTO salon.branches (tenant_id, name, location)"
            " VALUES (%s, %s, ST_MakePoint(%s, %s)::geography) RETURNING id",
            (salon.tenant, name, longitude, latitude),
        )
    query = (
        "SELECT name FROM salon.branches WHERE tenant_id = %s"
        " AND ST_DWithin(location, ST_MakePoint(80.27, 13.08)::geography, %s)"
        " ORDER BY ST_Distance(location, ST_MakePoint(80.27, 13.08)::geography)"
    )
    with api.transaction(DbRole.PUBLIC, Scope()) as session:
        found = session.connection().exec_driver_sql(query, (salon.tenant, 20_000)).scalars().all()
    assert found == ["near", "far"]


# Foreign keys that 0002 left open


def test_sessions_tokens_audit_and_outbox_need_real_rows(su, data, salon):
    other = data.tenant()
    session = (
        "INSERT INTO identity.sessions"
        " (token_hash, user_id, role, audience, membership_id, tenant_id, expires_at)"
        " VALUES (sha256(gen_random_uuid()::text::bytea), %s, 'STYLIST', 'app', %s, %s,"
        " now() + interval '1 hour')"
    )
    for membership, tenant in ((uuid4(), salon.tenant), (salon.stylist_membership, other)):
        with pytest.raises(ForeignKeyViolation):
            su.execute(session, (salon.stylist_user, membership, tenant))
    su.execute(session, (salon.stylist_user, salon.stylist_membership, salon.tenant))
    with pytest.raises(ForeignKeyViolation):
        su.execute(
            "INSERT INTO identity.one_time_tokens (user_id, kind, membership_id)"
            " VALUES (%s, 'invitation', gen_random_uuid())",
            (salon.stylist_user,),
        )
    with pytest.raises(ForeignKeyViolation):
        su.execute(
            "INSERT INTO audit.events (tenant_id, action, entity_type)"
            " VALUES (gen_random_uuid(), 'x', 'y')"
        )
    with pytest.raises(ForeignKeyViolation):
        su.execute(
            "INSERT INTO messaging.email_outbox (tenant_id, user_id, kind, event_id)"
            " VALUES (gen_random_uuid(), %s, 'account_exists', gen_random_uuid())",
            (salon.stylist_user,),
        )


def test_updated_at_moves_on_change(su, salon):
    su.execute("UPDATE salon.closures SET name = 'Moved' WHERE id = %s", (salon.closure,))
    row = su.execute(
        "SELECT updated_at > created_at FROM salon.closures WHERE id = %s", (salon.closure,)
    ).fetchone()
    assert row == (True,)
