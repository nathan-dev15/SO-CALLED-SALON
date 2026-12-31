"""Migration 0044: how many weeks ahead a salon takes bookings, and exactly who may touch it."""

import pytest
from psycopg.errors import CheckViolation

from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon
from .test_migrations import ALL_ROLES
from .test_salon_isolation import refused, run, values

STORED = "SELECT advance_booking_weeks FROM salon.tenants WHERE id = %s"
UPDATE = "UPDATE salon.tenants SET advance_booking_weeks = :weeks WHERE id = :t"
READ = "SELECT advance_booking_weeks FROM salon.tenants WHERE id = :t"


@pytest.fixture
def salon(data):
    return make_salon(data)


def customer_scope(data, salon) -> Scope:
    return Scope(user_id=data.user(), tenant_id=salon.tenant)


def test_a_salon_starts_with_no_window_of_its_own(data, salon):
    assert data.scalar(STORED, (salon.tenant,)) is None


@pytest.mark.parametrize("weeks", [1, 2, 3, 4, None])
def test_an_owner_chooses_one_to_four_weeks_or_none(api, data, salon, weeks):
    data.connection.execute(
        "UPDATE salon.tenants SET advance_booking_weeks = 2 WHERE id = %s", (salon.tenant,)
    )
    assert run(api, DbRole.TENANT, UPDATE, salon.owner_scope, weeks=weeks, t=salon.tenant) == 1
    assert data.scalar(STORED, (salon.tenant,)) == weeks
    assert values(api, DbRole.TENANT, READ, salon.owner_scope, t=salon.tenant) == [weeks]


@pytest.mark.parametrize("weeks", [-1, 0, 5, 60])
def test_any_other_number_is_refused(api, salon, weeks):
    refused(api, DbRole.TENANT, UPDATE, salon.owner_scope, error=CheckViolation, weeks=weeks,
            t=salon.tenant)


def test_an_owner_neither_reads_nor_changes_another_salons_window(api, data, salon):
    other = make_salon(data)
    assert run(api, DbRole.TENANT, UPDATE, salon.owner_scope, weeks=1, t=other.tenant) == 0
    assert values(api, DbRole.TENANT, READ, salon.owner_scope, t=other.tenant) == []
    assert data.scalar(STORED, (other.tenant,)) is None


def test_customer_booking_reads_the_window_of_a_listed_salon_only(api, data, salon):
    hidden = make_salon(data, approved=False)
    data.connection.execute(
        "UPDATE salon.tenants SET advance_booking_weeks = 3 WHERE id = ANY(%s)",
        ([salon.tenant, hidden.tenant],),
    )
    scope = customer_scope(data, salon)
    assert values(api, DbRole.CUSTOMER, READ, scope, t=salon.tenant) == [3]
    assert values(api, DbRole.CUSTOMER, READ, scope, t=hidden.tenant) == []


@pytest.mark.parametrize("role", [DbRole.PUBLIC, DbRole.STYLIST, DbRole.CUSTOMER])
def test_the_other_roles_cannot_change_it(api, salon, role):
    refused(api, role, UPDATE, salon.stylist_scope, weeks=1, t=salon.tenant)


def test_the_public_does_not_read_it(api, salon):
    refused(api, DbRole.PUBLIC, "SELECT advance_booking_weeks FROM salon.tenants")


# SELECT of salon_stylist and salon_platform, and INSERT of salon_platform, come from their
# older grants on the whole table.
@pytest.mark.parametrize(
    "privilege, holders",
    [
        ("SELECT", {"tenant", "stylist", "platform", "customer"}),
        ("INSERT", {"platform"}),
        ("UPDATE", {"tenant"}),
    ],
)
def test_who_holds_what_on_the_column(su, privilege, holders):
    held = {
        role
        for role in ALL_ROLES
        if su.execute(
            "SELECT has_column_privilege(%s, 'salon.tenants', 'advance_booking_weeks', %s)",
            (f"salon_{role}", privilege),
        ).fetchone()[0]
    }
    assert held == holders


def _access(connection) -> list:
    return connection.execute(
        "SELECT a.attname, a.attacl::text, c.relacl::text FROM pg_attribute a"
        " JOIN pg_class c ON c.oid = a.attrelid"
        " WHERE a.attrelid = 'salon.tenants'::regclass AND a.attnum > 0 AND NOT a.attisdropped"
        " ORDER BY 1"
    ).fetchall()


def test_the_downgrade_gives_back_exactly_what_was_there(empty_db):
    empty_db.upgrade("0043")
    with empty_db.superuser() as connection:
        before = _access(connection)
    empty_db.upgrade("0044")
    with empty_db.superuser() as connection:
        assert _access(connection) != before
    empty_db.downgrade("0043")
    with empty_db.superuser() as connection:
        assert _access(connection) == before
    empty_db.upgrade("0044")
