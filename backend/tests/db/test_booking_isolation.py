"""Migration 0007, access: IS-1 to IS-6 for the booking tables, and the outbox insert (M1, M2)."""

from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.roles import DbRole
from app.db.session import Scope

from . import booking_data as b
from .salon_data import make_salon
from .test_salon_isolation import refused, run, values


@pytest.fixture
def world(data):
    """Two salons; a customer with a hold and an appointment at each, and a bystander."""
    salons = (make_salon(data), make_salon(data))
    people = []
    for salon in salons:
        customer = data.user()
        appointment = b.appointment(data, salon, customer, 0, 30)
        hold = b.hold(data, salon, customer, 120, 30)
        data.connection.execute(
            "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
            " service_name, price, duration_minutes) VALUES (%s, %s, %s, 'Cut', 300, 30)",
            (salon.tenant, appointment, salon.service),
        )
        data.connection.execute(
            "INSERT INTO booking.hold_items (tenant_id, hold_id, service_id, service_name,"
            " price, duration_minutes) VALUES (%s, %s, %s, 'Cut', 300, 30)",
            (salon.tenant, hold, salon.service),
        )
        people.append((customer, appointment, hold))
    return salons, people


def customer_scope(salon, customer) -> Scope:
    return Scope(user_id=customer, tenant_id=salon.tenant)


# IS-1: the catalogue test in test_migrations covers row security; this one covers policies.


def test_every_booking_table_has_a_policy_and_forced_row_security(su):
    rows = su.execute(
        "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,"
        " (SELECT count(*) FROM pg_policies p WHERE p.schemaname = 'booking'"
        "  AND p.tablename = c.relname) FROM pg_class c JOIN pg_namespace n ON n.oid ="
        " c.relnamespace WHERE n.nspname = 'booking' AND c.relkind = 'r'"
    ).fetchall()
    assert len(rows) == 5
    assert all(enabled and forced and policies > 0 for _, enabled, forced, policies in rows)


# IS-2 and IS-6


@pytest.mark.parametrize(
    "table", ["appointments", "holds", "appointment_items", "hold_items", "stylist_claims"]
)
def test_a_customer_sees_only_their_own_rows(api, world, table):
    (a, b_salon), ((ca, *_), (cb, *_)) = world
    count = f"SELECT count(*) FROM booking.{table}"
    # Claims of the salon being booked are visible to a customer of that salon; nothing more.
    own = 2 if table == "stylist_claims" else 1
    assert values(api, DbRole.CUSTOMER, count, customer_scope(a, ca)) == [own]
    # A customer's own bookings are listed across salons; claims follow the salon context.
    assert values(api, DbRole.CUSTOMER, count, customer_scope(b_salon, ca)) == [
        2 if table == "stylist_claims" else 1
    ]
    assert values(api, DbRole.CUSTOMER, count, customer_scope(a, cb)) == [
        2 if table == "stylist_claims" else 1
    ]


def test_a_customer_cannot_change_or_delete_another_customers_booking(api, world):
    (a, _), ((ca, appointment, hold), (cb, *_)) = world
    scope = customer_scope(a, cb)
    assert run(api, DbRole.CUSTOMER, "UPDATE booking.holds SET status = 'released'"
               " WHERE id = :id", scope, id=hold) == 0
    assert run(
        api, DbRole.CUSTOMER, "UPDATE booking.appointments SET status = 'cancelled',"
        " cancelled_at = now() WHERE id = :id", scope, id=appointment) == 0
    # IS-6: a live claim of someone else cannot be deleted or moved
    assert run(api, DbRole.CUSTOMER, "DELETE FROM booking.stylist_claims", scope) == 0
    assert run(
        api, DbRole.CUSTOMER, "UPDATE booking.stylist_claims SET expires_at = now()", scope
    ) == 0
    refused(api, DbRole.CUSTOMER, "DELETE FROM booking.holds", scope)
    refused(api, DbRole.CUSTOMER, "DELETE FROM booking.appointments", scope)


def test_a_customer_can_delete_their_own_and_expired_claims_only(api, data, world):
    (a, _), ((ca, appointment, hold), (cb, *_)) = world
    b.hold(data, a, data.user(), 300, 30, expires="-1 second")  # a stranger's, run out
    b.hold(data, a, data.user(), 400, 30)  # a stranger's, live
    scope = customer_scope(a, ca)
    # the own hold claim and the expired one; not the live stranger's
    assert run(api, DbRole.CUSTOMER,
               "DELETE FROM booking.stylist_claims WHERE hold_id IS NOT NULL", scope) == 2
    assert run(api, DbRole.CUSTOMER,
               "DELETE FROM booking.stylist_claims WHERE hold_id IS NOT NULL", scope) == 0


def test_a_customer_cannot_write_into_another_salon_or_for_another_person(api, data, world):
    (a, b_salon), ((ca, *_), (cb, *_)) = world
    insert = (
        "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, request_id, request_hash)"
        " VALUES (:tenant, :customer, :branch, :stylist, now(), now() + interval '1 hour',"
        " now() + interval '2 minutes', 0, :request, 'h')"
    )
    own = dict(tenant=a.tenant, customer=ca, branch=a.branch, stylist=a.stylist, request=uuid4())
    scope = customer_scope(a, ca)
    refused(api, DbRole.CUSTOMER, insert, scope, **{**own, "customer": cb})
    refused(api, DbRole.CUSTOMER, insert, Scope(user_id=ca, tenant_id=b_salon.tenant), **own)
    refused(api, DbRole.CUSTOMER, insert, Scope(user_id=ca), **own)


def test_a_customer_cannot_book_as_completed_or_forge_a_claim(api, data, world):
    (a, _), ((ca, appointment, hold), _) = world
    scope = customer_scope(a, ca)
    with pytest.raises(DBAPIError):
        run(api, DbRole.CUSTOMER, "UPDATE booking.appointments SET status = 'completed'", scope)
    with pytest.raises(DBAPIError):  # a claim that no hold or appointment of theirs owns
        stranger = b.hold(data, a, data.user(), 600, 30, claim=False)
        run(
            api, DbRole.CUSTOMER,
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            " hold_id, expires_at) VALUES (:t, :s, tstzrange(now(), now() + interval '1 hour'),"
            " :h, :h, now() + interval '1 minute')", scope, t=a.tenant, s=a.stylist, h=stranger,
        )


# IS-5


def test_staff_see_their_own_salon_only(api, world):
    (a, b_salon), ((ca, *_), (cb, *_)) = world
    owner = a.owner_scope
    assert values(api, DbRole.TENANT, "SELECT tenant_id FROM booking.appointments", owner) == [
        a.tenant
    ]
    items = "SELECT count(*) FROM booking.appointment_items"
    assert values(api, DbRole.TENANT, items, owner) == [1]
    # the stylist sees appointments of their own, not a colleague's
    assert values(api, DbRole.STYLIST, "SELECT count(*) FROM booking.appointments",
                  a.stylist_scope) == [1]
    colleague = Scope(user_id=a.colleague_user, tenant_id=a.tenant, stylist_id=a.colleague)
    assert values(api, DbRole.STYLIST, "SELECT count(*) FROM booking.appointments",
                  colleague) == [0]
    refused(api, DbRole.TENANT, "SELECT 1 FROM booking.holds", owner)
    refused(api, DbRole.STYLIST, "SELECT 1 FROM booking.stylist_claims", a.stylist_scope)
    refused(api, DbRole.TENANT, "DELETE FROM booking.appointments", owner)


def test_an_owner_marks_an_outcome_but_not_for_another_salon(api, world):
    (a, b_salon), (_, (cb, appointment_b, _)) = world
    update = "UPDATE booking.appointments SET status = 'no_show'"
    assert run(api, DbRole.TENANT, update + " WHERE id = :id", a.owner_scope, id=appointment_b) == 0
    assert run(api, DbRole.TENANT, update, a.owner_scope) == 1
    refused(api, DbRole.TENANT, "UPDATE booking.appointments SET total = 0", b_salon.owner_scope)


def test_the_platform_reads_everything_and_writes_nothing(admin, world):
    for table in ("appointments", "holds", "stylist_claims", "appointment_items", "hold_items"):
        assert values(admin, DbRole.PLATFORM, f"SELECT count(*) FROM booking.{table}") [0] >= 2
        refused(admin, DbRole.PLATFORM, f"DELETE FROM booking.{table}")
    refused(admin, DbRole.PLATFORM, "UPDATE booking.appointments SET total = 0")


def test_without_context_nothing_is_visible(api, world):
    for role in (DbRole.CUSTOMER, DbRole.TENANT):
        for table in ("appointments",):
            assert values(api, role, f"SELECT count(*) FROM booking.{table}", Scope()) == [0]


def test_the_public_has_no_access(api, world):
    refused(api, DbRole.PUBLIC, "SELECT 1 FROM booking.appointments")


# The worker removes only what has run out.


def test_the_worker_deletes_only_expired_claims_and_old_holds(worker, data, world):
    (a, _), ((ca, *_), _) = world
    expired = b.hold(data, a, data.user(), 300, 30, expires="-1 second")
    old = b.hold(data, a, data.user(), 400, 30, expires="-25 hours", claim=False)
    live = b.hold(data, a, data.user(), 500, 30)
    claims = "SELECT count(*) FROM booking.stylist_claims WHERE hold_id = %s"
    with worker.transaction() as session:
        session.execute(text("DELETE FROM booking.stylist_claims"))
        session.execute(text("DELETE FROM booking.holds"))
    refused(worker, None, "DELETE FROM booking.appointments")
    assert data.scalar(claims, (expired,)) == 0  # the run-out claim is gone
    assert data.scalar(claims, (live,)) == 1  # the live one stays
    assert data.scalar("SELECT count(*) FROM booking.holds WHERE id = %s", (expired,)) == 1
    assert data.scalar("SELECT count(*) FROM booking.holds WHERE id = %s", (old,)) == 0


# M1, M2: the outbox insert works as the customer, with the foreign key


def test_a_customer_queues_a_booking_email_for_their_own_appointment(api, data, world):
    (a, b_salon), ((ca, appointment, _), (cb, appointment_b, _)) = world
    snapshot = '{"starts_at": "x", "ends_at": "y", "services": [], "total": 1}'
    insert = (
        "INSERT INTO messaging.email_outbox (tenant_id, user_id, appointment_id, kind, event_id,"
        f" snapshot) VALUES (:t, :u, :a, 'booking_confirmed', :e, '{snapshot}')"
    )
    scope = customer_scope(a, ca)
    assert run(api, DbRole.CUSTOMER, insert, scope, t=a.tenant, u=ca, a=appointment, e=uuid4()) == 1
    with pytest.raises(DBAPIError):  # M2: an appointment that does not exist
        run(api, DbRole.CUSTOMER, insert, scope, t=a.tenant, u=ca, a=uuid4(), e=uuid4())
    with pytest.raises(DBAPIError):  # for another customer's email
        run(api, DbRole.CUSTOMER, insert, scope, t=a.tenant, u=cb, a=appointment, e=uuid4())
