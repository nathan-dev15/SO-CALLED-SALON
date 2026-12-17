"""Migration 0008: own history at a suspended salon, staff reads of customers, admin guard.

S1 to S3, S6 and S7 as far as the database decides them, IS-7 and DI-13.
"""

from uuid import uuid4

import pytest
from psycopg.errors import RestrictViolation
from sqlalchemy import text

from app.db.roles import DbRole
from app.db.session import Scope

from . import booking_data as b
from .salon_data import make_salon
from .test_salon_isolation import refused, run, values

HISTORY_TABLES = ("tenants", "branches", "stylists", "services")


@pytest.fixture
def case(data):
    """A customer with a booking at a salon that is then suspended, and a second, live salon."""
    salon, live = make_salon(data), make_salon(data)
    customer = data.user()
    appointment = b.appointment(data, salon, customer, 0, 30)
    data.connection.execute(
        "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
        " service_name, price, duration_minutes) VALUES (%s, %s, %s, 'Cut', 300, 30)",
        (salon.tenant, appointment, salon.service),
    )
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = %s", (salon.tenant,)
    )
    return salon, live, customer, appointment


def scope(salon, customer) -> Scope:
    return Scope(user_id=customer, tenant_id=salon.tenant)


def ids(api, role, statement, scope_) -> set:
    return set(values(api, role, statement, scope_))


def mine(api, salon, customer, table: str, column: str = "id") -> list:
    """What the customer sees of one salon in a table (other tests leave other salons around)."""
    key = "id" if table == "tenants" else "tenant_id"
    return values(api, DbRole.CUSTOMER,
                  f"SELECT {column} FROM salon.{table} WHERE {key} = :t",
                  scope(salon, customer), t=salon.tenant)


# S7, S6


def test_a_customer_still_reads_the_salon_of_their_own_booking(api, case):
    salon, live, customer, _ = case
    assert mine(api, salon, customer, "tenants") == [salon.tenant]
    assert mine(api, salon, customer, "branches") == [salon.branch]
    assert mine(api, salon, customer, "stylists") == [salon.stylist]  # not the colleague
    assert mine(api, salon, customer, "services") == [salon.service]
    assert values(api, DbRole.CUSTOMER, "SELECT tenant_id FROM booking.appointments",
                  scope(salon, customer)) == [salon.tenant]


def test_a_customer_with_history_sees_the_live_salon_too(api, case):
    salon, live, customer, _ = case
    assert mine(api, live, customer, "tenants") == [live.tenant]
    assert mine(api, salon, customer, "tenants") == [salon.tenant]


def test_history_does_not_widen_the_schedules_or_branch_stylist_links(api, case):
    """The trap: the customer policies once asked only whether the tenant row was visible."""
    salon, live, customer, _ = case
    for table in ("working_hours", "stylist_hours", "closures", "stylist_branches"):
        assert mine(api, salon, customer, table, "tenant_id") == [], table
        assert mine(api, live, customer, table, "tenant_id") != [], table  # still bookable


def test_another_customer_does_not_see_the_suspended_salon(api, data, case):
    salon, _, _, _ = case
    stranger = data.user()
    for table in HISTORY_TABLES:
        assert mine(api, salon, stranger, table) == [], table


def test_history_survives_a_closed_branch_and_a_deactivated_stylist(api, data, case):
    salon, _, customer, _ = case
    run_ = data.connection.execute
    run_("UPDATE salon.branches SET active = false WHERE id = %s", (salon.branch,))
    run_("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.stylist,))
    assert mine(api, salon, customer, "branches") == [salon.branch]
    assert mine(api, salon, customer, "stylists") == [salon.stylist]


def test_the_public_never_sees_a_suspended_salon(api, case):
    salon, *_ = case
    assert values(api, DbRole.PUBLIC, "SELECT id FROM salon.tenants WHERE id = :t", Scope(),
                  t=salon.tenant) == []


def test_cancelling_at_a_suspended_salon_works(api, data, case):
    salon, _, customer, appointment = case
    s = scope(salon, customer)
    with api.transaction(DbRole.CUSTOMER, s) as session:
        session.execute(text("DELETE FROM booking.stylist_claims WHERE appointment_id = :a"),
                        {"a": appointment})
        updated = session.execute(
            text("UPDATE booking.appointments SET status = 'cancelled', cancelled_at = now()"
                 " WHERE id = :a"), {"a": appointment}).rowcount
    assert updated == 1


# S2, S3, S5


def test_a_suspended_salon_cannot_be_booked(api, data, case):
    salon, _, customer, appointment = case
    s = scope(salon, customer)
    hold = (
        "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, request_id, request_hash) VALUES (:t, :c, :b, :s,"
        " now(), now() + interval '1 hour', now() + interval '2 minutes', 0, :r, 'h')"
    )
    refused(api, DbRole.CUSTOMER, hold, s, t=salon.tenant, c=customer, b=salon.branch,
            s=salon.stylist, r=uuid4())
    refused(
        api, DbRole.CUSTOMER,
        "INSERT INTO booking.appointments (tenant_id, customer_id, branch_id, stylist_id,"
        " starts_at, ends_at, total) VALUES (:t, :c, :b, :s, now() + interval '1 day',"
        " now() + interval '1 day 1 hour', 0)", s, t=salon.tenant, c=customer, b=salon.branch,
        s=salon.stylist,
    )
    # S5: moving the booking is refused too
    refused(api, DbRole.CUSTOMER,
            "UPDATE booking.appointments SET starts_at = starts_at + interval '1 day',"
            " ends_at = ends_at + interval '1 day' WHERE id = :a", s, a=appointment)


def test_the_salon_can_be_booked_again_when_the_suspension_is_lifted(api, data, case):
    salon, _, customer, _ = case
    data.connection.execute(
        "UPDATE salon.tenants SET subscription_status = 'active' WHERE id = %s", (salon.tenant,)
    )
    s = scope(salon, customer)
    assert run(
        api, DbRole.CUSTOMER,
        "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, request_id, request_hash) VALUES (:t, :c, :b, :s,"
        " now(), now() + interval '1 hour', now() + interval '2 minutes', 0, :r, 'h')",
        s, t=salon.tenant, c=customer, b=salon.branch, s=salon.stylist, r=uuid4()) == 1


def test_an_unapproved_salon_cannot_be_booked_and_is_not_revealed(api, data):
    salon = make_salon(data, approved=False)
    customer = data.user()
    s = scope(salon, customer)
    assert mine(api, salon, customer, "tenants") == []
    refused(
        api, DbRole.CUSTOMER,
        "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, request_id, request_hash) VALUES (:t, :c, :b, :s,"
        " now(), now() + interval '1 hour', now() + interval '2 minutes', 0, :r, 'h')",
        s, t=salon.tenant, c=customer, b=salon.branch, s=salon.stylist, r=uuid4())


# Staff read their customers


def test_owner_and_stylist_read_customers_of_their_own_appointments(api, data, case):
    salon, live, customer, _ = case
    other = data.user()
    b.appointment(data, salon, other, 120, 30, stylist=salon.colleague)
    owner = salon.owner_scope
    seen = ids(api, DbRole.TENANT, "SELECT id FROM identity.users", owner)
    assert {customer, other} <= seen
    stylist_sees = ids(api, DbRole.STYLIST, "SELECT id FROM identity.users", salon.stylist_scope)
    assert customer in stylist_sees and other not in stylist_sees
    # the other salon's owner sees neither
    assert not ({customer, other} & ids(api, DbRole.TENANT, "SELECT id FROM identity.users",
                                        live.owner_scope))


# DI-13


def test_a_platform_admin_cannot_hold_or_book(data, su, case):
    salon, _, _, _ = case
    admin = data.user()
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (admin,))
    with pytest.raises(RestrictViolation):
        b.appointment(data, salon, admin, 300, 30)
    with pytest.raises(RestrictViolation):
        b.hold(data, salon, admin, 400, 30)


def test_a_customer_with_bookings_cannot_become_a_platform_admin(data, su, case):
    _, _, customer, _ = case
    with pytest.raises(RestrictViolation):
        su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (customer,))


# D-020: name and email only


def test_staff_read_only_name_and_email_of_customers(api, data, case):
    salon, _, customer, _ = case
    one = "SELECT {} FROM identity.users WHERE id = :c"
    for role, scope_ in ((DbRole.TENANT, salon.owner_scope), (DbRole.STYLIST, salon.stylist_scope)):
        assert values(api, role, one.format("name"), scope_, c=customer) == ["Test Person"]
        assert len(values(api, role, one.format("email"), scope_, c=customer)) == 1
        for column in ("phone", "status", "email_verified_at", "*"):
            refused(api, role, one.format(column), scope_, c=customer)
