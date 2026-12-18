"""Migration 0007, integrity: DI-2 to DI-5, DI-7 and the customer overlap guard (G17)."""

from decimal import Decimal
from uuid import uuid4

import pytest
from psycopg.errors import (
    CheckViolation,
    ExclusionViolation,
    ForeignKeyViolation,
    NotNullViolation,
    UniqueViolation,
)

from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.booking import repository as repo

from . import booking_data as b
from .salon_data import make_salon


@pytest.fixture
def salon(data):
    return make_salon(data)


@pytest.fixture
def customer(data):
    return data.user()


# DI-2


def test_overlapping_appointments_of_one_stylist_are_refused_adjacent_ones_allowed(
    data, salon, customer
):
    b.appointment(data, salon, customer, 0, 30)
    b.appointment(data, salon, data.user(), 30, 30)  # back to back
    with pytest.raises(ExclusionViolation):
        b.appointment(data, salon, data.user(), 15, 30, claim=False)


def test_overlapping_claims_are_refused_adjacent_ones_allowed(data, su, salon, customer):
    b.hold(data, salon, customer, 0, 30)
    b.hold(data, salon, data.user(), 30, 30)
    with pytest.raises(ExclusionViolation):
        b.hold(data, salon, data.user(), 10, 30)


def test_a_cancelled_appointment_frees_the_time(data, su, salon, customer):
    first = b.appointment(data, salon, customer, 0, 30)
    with su.transaction():
        su.execute("DELETE FROM booking.stylist_claims WHERE appointment_id = %s", (first,))
        su.execute(
            "UPDATE booking.appointments SET status = 'cancelled', cancelled_at = now()"
            " WHERE id = %s", (first,),
        )
    assert b.appointment(data, salon, data.user(), 0, 30)


def test_a_reschedule_hold_may_overlap_its_own_appointment_only(data, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 60)
    other = data.user()
    shifted = b.hold(data, salon, other, 30, 60, claim=False)
    run = data.connection.execute
    claim = (
        "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key, hold_id,"
        " expires_at) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s,"
        " clock_timestamp() + interval '1 minute')"
    )
    with pytest.raises(ExclusionViolation):  # a stranger's hold on the same time
        run(claim, (salon.tenant, salon.stylist, b.at(30), b.at(90), shifted, shifted))
    mine = b.hold(data, salon, customer, 30, 60, claim=False)
    run(claim, (salon.tenant, salon.stylist, b.at(30), b.at(90), appointment, mine))


# G17: one customer, no overlap, even across two salons


def test_a_customer_cannot_hold_overlapping_appointments_at_two_salons(data, salon, customer):
    other = make_salon(data)
    b.appointment(data, salon, customer, 0, 60)
    with pytest.raises(ExclusionViolation) as caught:
        b.appointment(
            data, other, customer, 30, 60, tenant=other.tenant, branch=other.branch,
            stylist=other.stylist,
        )
    assert caught.value.diag.constraint_name == "appointments_customer_no_overlap_excl"
    # Back to back is fine, and so is the time after a cancellation.
    assert b.appointment(
        data, other, customer, 60, 30, tenant=other.tenant, branch=other.branch,
        stylist=other.stylist,
    )


def test_a_cancelled_appointment_does_not_block_the_customer(data, salon, customer):
    b.appointment(data, salon, customer, 0, 60, status="cancelled")
    assert b.appointment(data, salon, customer, 0, 60)


# DI-3


@pytest.mark.parametrize(
    "during",
    ["'empty'::tstzrange", "tstzrange(NULL, now(), '[)')", "tstzrange(now(), NULL, '[)')",
     "tstzrange(now(), now() + interval '1 hour', '[]')",
     "tstzrange(now(), now() + interval '1 hour', '(]')"],
)
def test_an_empty_unbounded_or_wrongly_closed_claim_is_refused(data, su, salon, customer, during):
    hold = b.hold(data, salon, customer, claim=False)
    with pytest.raises(CheckViolation):
        su.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            f" hold_id, expires_at) VALUES (%s, %s, {during}, %s, %s, now())",
            (salon.tenant, salon.stylist, hold, hold),
        )


def test_a_claim_has_exactly_one_owner_and_a_matching_expiry(data, su, salon, customer):
    hold = b.hold(data, salon, customer, claim=False)
    appointment = b.appointment(data, salon, data.user(), 120)
    base = (
        "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
        " hold_id, appointment_id, expires_at) VALUES (%s, %s, tstzrange(%s, %s, '[)'),"
        " %s, %s, %s, %s)"
    )
    during = (b.at(0), b.at(30))
    cases = [
        (hold, hold, appointment, None),  # both owners
        (hold, None, None, None),  # none
        (hold, hold, None, None),  # a hold claim without expiry
        (appointment, None, appointment, b.at(5)),  # an appointment claim with expiry
        (hold, None, appointment, None),  # key differs from the appointment
    ]
    for key, hold_id, appointment_id, expires in cases:
        with pytest.raises(CheckViolation):
            su.execute(base, (salon.tenant, salon.stylist, *during, key, hold_id,
                              appointment_id, expires))


def test_a_claim_needs_a_stylist(su, salon):
    with pytest.raises(NotNullViolation):
        su.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, during, booking_key, appointment_id)"
            " VALUES (%s, tstzrange(now(), now() + interval '1 hour'), %s, %s)",
            (salon.tenant, uuid4(), uuid4()),
        )


# DI-4


def test_a_confirmed_appointment_without_a_claim_fails_at_commit(data, su, salon, customer):
    with pytest.raises(CheckViolation) as caught:
        with su.transaction():
            b.appointment(data, salon, customer, 0, 30, claim=False)
    assert caught.value.diag.constraint_name == "appointments_claim_sync"


def test_a_claim_of_another_time_does_not_count(data, su, salon, customer):
    with pytest.raises(CheckViolation):
        with su.transaction():
            appointment = b.appointment(data, salon, customer, 0, 30)
            su.execute(
                "UPDATE booking.appointments SET ends_at = %s WHERE id = %s",
                (b.at(45), appointment),
            )


def test_removing_the_claim_of_a_booked_appointment_fails_at_commit(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    with pytest.raises(CheckViolation):
        with su.transaction():
            su.execute("DELETE FROM booking.stylist_claims WHERE appointment_id = %s",
                       (appointment,))


def test_a_cancelled_appointment_must_release_its_claim(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    with pytest.raises(CheckViolation):
        with su.transaction():
            su.execute(
                "UPDATE booking.appointments SET status = 'cancelled', cancelled_at = now()"
                " WHERE id = %s", (appointment,),
            )
    with su.transaction():  # in one transaction the order does not matter
        su.execute(
            "UPDATE booking.appointments SET status = 'cancelled', cancelled_at = now()"
            " WHERE id = %s", (appointment,),
        )
        su.execute("DELETE FROM booking.stylist_claims WHERE appointment_id = %s", (appointment,))


def test_a_reschedule_swaps_the_claim_in_one_transaction(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    with su.transaction():
        su.execute("DELETE FROM booking.stylist_claims WHERE appointment_id = %s", (appointment,))
        su.execute(
            "UPDATE booking.appointments SET starts_at = %s, ends_at = %s WHERE id = %s",
            (b.at(120), b.at(150), appointment),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims (tenant_id, stylist_id, during, booking_key,"
            " appointment_id) VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, salon.stylist, b.at(120), b.at(150), appointment, appointment),
        )


# DI-5


def test_bad_values_are_refused(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    insert = (
        "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
        " service_name, price, duration_minutes) VALUES (%s, %s, %s, 'X', %s, %s)"
    )
    for price, minutes in ((-1, 30), (1, 0), (1, 1441)):
        with pytest.raises(CheckViolation):
            su.execute(insert, (salon.tenant, appointment, salon.service, price, minutes))
    for statement in (
        "UPDATE booking.appointments SET status = 'bogus' WHERE id = %s",
        "UPDATE booking.appointments SET total = -1 WHERE id = %s",
        "UPDATE booking.appointments SET ends_at = starts_at WHERE id = %s",
        "UPDATE booking.appointments SET cancelled_at = now() WHERE id = %s",
    ):
        with pytest.raises(CheckViolation):
            su.execute(statement, (appointment,))


def test_an_appointment_leaves_confirmed_only_once(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    su.execute("UPDATE booking.appointments SET status = 'completed' WHERE id = %s", (appointment,))
    for target in ("confirmed", "cancelled", "no_show"):
        with pytest.raises(CheckViolation):
            su.execute(
                "UPDATE booking.appointments SET status = %s, cancelled_at = NULL WHERE id = %s",
                (target, appointment),
            )


def test_a_hold_leaves_active_only_once(data, su, salon, customer):
    hold = b.hold(data, salon, customer)
    su.execute("UPDATE booking.holds SET status = 'released' WHERE id = %s", (hold,))
    su.execute("UPDATE booking.holds SET status = 'released' WHERE id = %s", (hold,))  # a repeat
    with pytest.raises(CheckViolation):
        su.execute("UPDATE booking.holds SET status = 'active' WHERE id = %s", (hold,))


def test_a_customer_has_one_active_hold_and_unique_request_keys(data, su, salon, customer):
    first = b.hold(data, salon, customer, 0, 30)
    with pytest.raises(UniqueViolation):
        b.hold(data, salon, customer, 60, 30)
    su.execute("UPDATE booking.holds SET status = 'released' WHERE id = %s", (first,))
    assert b.hold(data, salon, customer, 60, 30)
    request = su.execute("SELECT request_id FROM booking.holds WHERE id = %s", (first,)).fetchone()
    with pytest.raises(UniqueViolation):
        su.execute(
            "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
            " ends_at, expires_at, total, status, request_id, request_hash)"
            " VALUES (%s, %s, %s, %s, now(), now() + interval '1 hour', now(), 0, 'released',"
            " %s, 'h')", (salon.tenant, customer, salon.branch, salon.stylist, request[0]),
        )


def test_a_confirmed_hold_names_its_appointment(data, su, salon, customer):
    hold = b.hold(data, salon, customer, claim=False)
    with pytest.raises(CheckViolation):
        su.execute("UPDATE booking.holds SET status = 'confirmed' WHERE id = %s", (hold,))


# IS-4 and DI-7


def test_a_child_row_cannot_point_at_another_tenants_parent(data, su, salon, customer):
    other = make_salon(data)
    with pytest.raises(ForeignKeyViolation):
        b.appointment(data, salon, customer, 0, 30, stylist=other.stylist, claim=False)
    with pytest.raises(ForeignKeyViolation):
        b.appointment(data, salon, customer, 0, 30, branch=other.branch, claim=False)
    appointment = b.appointment(data, salon, customer, 0, 30)
    with pytest.raises(ForeignKeyViolation):
        su.execute(
            "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
            " service_name, price, duration_minutes) VALUES (%s, %s, %s, 'X', 1, 1)",
            (salon.tenant, appointment, other.service),
        )


def test_a_later_price_change_does_not_alter_the_snapshot(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    su.execute(
        "INSERT INTO booking.appointment_items (tenant_id, appointment_id, service_id,"
        " service_name, price, duration_minutes) VALUES (%s, %s, %s, 'Haircut', 300, 30)",
        (salon.tenant, appointment, salon.service),
    )
    su.execute("UPDATE salon.services SET price = 999, duration_minutes = 90 WHERE id = %s",
               (salon.service,))
    assert su.execute(
        "SELECT price, duration_minutes FROM booking.appointment_items WHERE appointment_id = %s",
        (appointment,),
    ).fetchone() == (300, 30)


def test_the_outbox_row_of_a_booking_email_needs_a_real_appointment(data, su, salon, customer):
    appointment = b.appointment(data, salon, customer, 0, 30)
    insert = (
        "INSERT INTO messaging.email_outbox (tenant_id, user_id, appointment_id, kind, event_id,"
        " snapshot) VALUES (%s, %s, %s, 'booking_confirmed', %s,"
        " '{\"starts_at\": \"x\", \"ends_at\": \"y\", \"services\": [], \"total\": 1}')"
    )
    su.execute(insert, (salon.tenant, customer, appointment, uuid4()))
    with pytest.raises(ForeignKeyViolation):
        su.execute(insert, (salon.tenant, customer, uuid4(), uuid4()))
    other = make_salon(data)
    with pytest.raises(ForeignKeyViolation):  # an appointment of another tenant
        su.execute(insert, (other.tenant, customer, appointment, uuid4()))


# S4-T10 Bug 2: holds_request_hash CHECK was sized for a hash, not raw UUID text


def test_request_hash_of_a_stylist_and_reschedule_choice_fits_the_check(data, salon, customer):
    """`request_hash()` used to return the raw joined UUID text: a stylist_id plus a
    reschedule_id, with even one service, already exceeds `holds_request_hash CHECK
    (length BETWEEN 1 AND 128)` (above). Real UUIDs, not samples, through the actual
    function that feeds the real INSERT (`insert_hold`).
    """
    reschedule_id = b.appointment(data, salon, customer, 0, 30)
    req_hash = repo.request_hash(
        salon.branch,
        [salon.service],
        salon.stylist,
        "2027-03-10T09:00:00+05:30",
        reschedule_id,
    )
    assert 1 <= len(req_hash) <= 128


def test_a_hold_insert_with_that_hash_succeeds_on_the_real_customer_role(
    data, api, su, salon, customer
):
    """The same INSERT the service layer runs for a hold, on the real `salon_customer`
    role: with the unfixed raw-text `request_hash` this raised `CheckViolation` (23514),
    surfaced to callers as a bare 422 `validation_error` with no trace in the logs.
    """
    reschedule_id = b.appointment(data, salon, customer, 0, 30)
    req_hash = repo.request_hash(
        salon.branch,
        [salon.service],
        salon.stylist,
        "2027-03-10T09:00:00+05:30",
        reschedule_id,
    )

    scope = Scope(user_id=customer, tenant_id=salon.tenant)
    with api.transaction(DbRole.CUSTOMER, scope) as session:
        hold_id = repo.insert_hold(
            session,
            tenant_id=salon.tenant,
            customer_id=customer,
            branch_id=salon.branch,
            stylist_id=salon.stylist,
            starts_at=b.at(120),
            ends_at=b.at(150),
            total=Decimal("300"),
            request_id=uuid4(),
            req_hash=req_hash,
            reschedule_id=reschedule_id,
        )

    stored = su.execute(
        "SELECT request_hash FROM booking.holds WHERE id = %s", (hold_id,)
    ).fetchone()
    assert stored == (req_hash,)
