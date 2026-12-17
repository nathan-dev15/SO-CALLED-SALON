"""The booking DB-layer helpers (S4-DB-02, design 4.2-4.5): hold, confirm, release, cancel.

`salon` (salon_data.make_salon) gives a tenant with branch "Main" (Asia/Kolkata, a fixed
+05:30 offset used directly below instead of zoneinfo), a service "Haircut" (300, 30 min),
working hours Monday 09:00-18:00 local and two stylists each with Monday 10:00-15:00 local
hours, and a closure on 2027-01-26 (a Tuesday, so it never collides with the Monday slots
used here). 2027-01-04 is the fixture's reference Monday, matching test_booking_migration.py.
"""

from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.db import booking
from app.db.roles import DbRole
from app.db.session import Scope

from .salon_data import make_salon

IST = timezone(timedelta(hours=5, minutes=30))
MONDAY, OTHER_MONDAY, TUESDAY = 4, 11, 5


def _ist(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=IST)


@pytest.fixture
def salon(data):
    return make_salon(data)


def _hold(api, salon, *, customer, stylist_id=None, day=MONDAY, hour=11, request_id=None):
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        return booking.create_hold(
            s,
            tenant_id=salon.tenant,
            customer_id=customer,
            branch_id=salon.branch,
            stylist_id=stylist_id,
            service_ids=[salon.service],
            starts_at=_ist(day, hour),
            request_id=request_id or uuid4(),
            request_hash="h",
        )


def _confirm(api, salon, *, customer, hold_id, confirm_request_id=None):
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        return booking.confirm_hold(
            s,
            tenant_id=salon.tenant,
            customer_id=customer,
            hold_id=hold_id,
            confirm_request_id=confirm_request_id or uuid4(),
        )


def _release(api, salon, *, customer, hold_id):
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        booking.release_hold(s, tenant_id=salon.tenant, customer_id=customer, hold_id=hold_id)


def _cancel(api, salon, *, customer, appointment_id):
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        return booking.cancel_appointment(
            s, tenant_id=salon.tenant, customer_id=customer, appointment_id=appointment_id
        )


# --- get_appointment / get_active_hold ----------------------------------------------------


def test_get_appointment_is_none_for_an_unknown_id(api, salon, data):
    with api.transaction(DbRole.CUSTOMER, Scope(tenant_id=salon.tenant)) as s:
        assert booking.get_appointment(s, salon.tenant, uuid4()) is None


def test_get_appointment_finds_a_confirmed_one(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer)
    appointment = _confirm(api, salon, customer=customer, hold_id=hold.id)
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        found = booking.get_appointment(s, salon.tenant, appointment.id)
        assert found is not None
        assert found.id == appointment.id


def test_get_active_hold_is_none_with_no_hold(api, salon, data):
    customer = data.user()
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        assert booking.get_active_hold(s, salon.tenant, customer) is None


def test_get_active_hold_ignores_an_expired_one(api, salon, data, su):
    customer = data.user()
    hold_id = su.execute(
        "INSERT INTO booking.holds (tenant_id, customer_id, branch_id, stylist_id, starts_at,"
        " ends_at, expires_at, total, status, request_id, request_hash)"
        " VALUES (%s, %s, %s, %s, %s, %s, clock_timestamp() - interval '1 second', 100,"
        " 'active', %s, 'h') RETURNING id",
        (salon.tenant, customer, salon.branch, salon.stylist, _ist(MONDAY, 11), _ist(MONDAY, 11, 30), uuid4()),
    ).fetchone()[0]
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        assert booking.get_active_hold(s, salon.tenant, customer) is None
    assert data.scalar("SELECT status FROM booking.holds WHERE id = %s", (hold_id,)) == "active"


# --- create_hold (design 4.3) --------------------------------------------------------------


def test_create_hold_snapshots_the_service_and_computes_the_total(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer, stylist_id=salon.stylist)
    assert hold.stylist_id == salon.stylist
    assert hold.total == 300
    assert hold.ends_at == hold.starts_at + timedelta(minutes=30)
    assert hold.status == "active"
    assert data.scalar(
        "SELECT count(*) FROM booking.hold_items WHERE hold_id = %s", (hold.id,)
    ) == 1
    assert data.scalar(
        "SELECT count(*) FROM booking.stylist_claims WHERE hold_id = %s", (hold.id,)
    ) == 1


def test_any_available_picks_the_lowest_id_eligible_stylist(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer, stylist_id=None)
    assert hold.stylist_id == min(salon.stylist, salon.colleague)


def test_a_specific_stylist_outside_their_hours_is_unavailable(api, salon, data):
    customer = data.user()
    with pytest.raises(booking.SlotUnavailable):
        _hold(api, salon, customer=customer, stylist_id=salon.stylist, day=TUESDAY)


def test_a_closure_day_is_unavailable(api, salon, data, su):
    su.execute(
        "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, 'Extra')",
        (salon.tenant, date(2027, 1, OTHER_MONDAY)),
    )
    customer = data.user()
    with pytest.raises(booking.SlotUnavailable):
        _hold(api, salon, customer=customer, stylist_id=salon.stylist, day=OTHER_MONDAY)


def test_an_inactive_service_is_unavailable(api, salon, data, su):
    su.execute("UPDATE salon.services SET active = false WHERE id = %s", (salon.service,))
    customer = data.user()
    with pytest.raises(booking.SlotUnavailable):
        _hold(api, salon, customer=customer)


def test_an_unapproved_salon_is_unavailable(api, data):
    salon = make_salon(data, approved=False)
    customer = data.user()
    with pytest.raises(booking.SlotUnavailable):
        _hold(api, salon, customer=customer)


def test_a_taken_stylist_is_skipped_for_any_available(api, salon, data):
    """One stylist is already booked; "any available" falls through to the other."""
    taken_customer = data.user()
    taken = _hold(api, salon, customer=taken_customer, stylist_id=salon.stylist)
    _confirm(api, salon, customer=taken_customer, hold_id=taken.id)

    customer = data.user()
    hold = _hold(api, salon, customer=customer, stylist_id=None)
    assert hold.stylist_id == salon.colleague


def test_asking_for_the_taken_stylist_by_name_is_unavailable(api, salon, data):
    taken_customer = data.user()
    taken = _hold(api, salon, customer=taken_customer, stylist_id=salon.stylist)
    _confirm(api, salon, customer=taken_customer, hold_id=taken.id)

    customer = data.user()
    with pytest.raises(booking.SlotUnavailable):
        _hold(api, salon, customer=customer, stylist_id=salon.stylist)


def test_a_repeat_with_the_same_hash_returns_the_live_hold(api, salon, data):
    customer = data.user()
    request_id = uuid4()
    first = _hold(api, salon, customer=customer, request_id=request_id)
    second = _hold(api, salon, customer=customer, request_id=request_id)
    assert second.id == first.id


def test_a_repeat_with_a_different_hash_is_a_mismatch(api, salon, data):
    customer = data.user()
    request_id = uuid4()
    _hold(api, salon, customer=customer, request_id=request_id)
    with (
        api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s,
        pytest.raises(booking.RequestMismatch),
    ):
        booking.create_hold(
            s, tenant_id=salon.tenant, customer_id=customer, branch_id=salon.branch,
            stylist_id=salon.stylist, service_ids=[salon.service], starts_at=_ist(MONDAY, 11),
            request_id=request_id, request_hash="different",
        )


def test_reusing_a_key_once_it_is_no_longer_live_is_refused(api, salon, data):
    customer = data.user()
    request_id = uuid4()
    first = _hold(api, salon, customer=customer, request_id=request_id)
    _release(api, salon, customer=customer, hold_id=first.id)
    with pytest.raises(booking.RequestNoLongerLive):
        _hold(api, salon, customer=customer, request_id=request_id)


def test_a_new_hold_releases_the_customers_earlier_one(api, salon, data):
    customer = data.user()
    first = _hold(api, salon, customer=customer, stylist_id=salon.stylist)
    second = _hold(api, salon, customer=customer, stylist_id=salon.colleague, hour=12)
    assert second.id != first.id
    assert data.scalar("SELECT status FROM booking.holds WHERE id = %s", (first.id,)) == "released"
    assert data.scalar(
        "SELECT count(*) FROM booking.stylist_claims WHERE hold_id = %s", (first.id,)
    ) == 0
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        active = booking.get_active_hold(s, salon.tenant, customer)
        assert active.id == second.id


# --- confirm_hold (design 4.4) --------------------------------------------------------------


def test_confirm_creates_the_appointment_and_converts_the_claim(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer, stylist_id=salon.stylist)
    appointment = _confirm(api, salon, customer=customer, hold_id=hold.id)

    assert appointment.stylist_id == salon.stylist
    assert appointment.total == 300
    assert appointment.status == "confirmed"
    assert data.scalar("SELECT status FROM booking.holds WHERE id = %s", (hold.id,)) == "confirmed"
    claim = data.scalar(
        "SELECT appointment_id FROM booking.stylist_claims WHERE booking_key = %s",
        (appointment.id,),
    )
    assert claim == appointment.id
    assert data.scalar(
        "SELECT hold_id FROM booking.stylist_claims WHERE appointment_id = %s", (appointment.id,)
    ) is None
    assert data.scalar(
        "SELECT count(*) FROM booking.appointment_items WHERE appointment_id = %s",
        (appointment.id,),
    ) == 1
    assert data.scalar(
        "SELECT count(*) FROM messaging.email_outbox WHERE kind = 'booking_confirmed'"
        " AND appointment_id = %s",
        (appointment.id,),
    ) == 1
    assert data.scalar(
        "SELECT count(*) FROM audit.events WHERE action = 'booking.confirmed'"
        " AND entity_id = %s",
        (appointment.id,),
    ) == 1


def test_confirming_twice_is_idempotent(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer)
    first = _confirm(api, salon, customer=customer, hold_id=hold.id)
    second = _confirm(api, salon, customer=customer, hold_id=hold.id)
    assert second.id == first.id
    assert data.scalar(
        "SELECT count(*) FROM booking.appointments WHERE customer_id = %s", (customer,)
    ) == 1


def test_confirming_an_expired_hold_is_refused(api, salon, data, su):
    customer = data.user()
    hold = _hold(api, salon, customer=customer)
    su.execute(
        "UPDATE booking.holds SET expires_at = clock_timestamp() - interval '1 second'"
        " WHERE id = %s",
        (hold.id,),
    )
    with pytest.raises(booking.HoldNotLive):
        _confirm(api, salon, customer=customer, hold_id=hold.id)


def test_confirming_an_unknown_hold_is_not_found(api, salon, data):
    customer = data.user()
    with pytest.raises(booking.HoldNotFound):
        _confirm(api, salon, customer=customer, hold_id=uuid4())


def test_reusing_a_confirm_key_on_a_different_hold_is_refused(api, salon, data):
    customer = data.user()
    key = uuid4()
    first = _hold(api, salon, customer=customer, stylist_id=salon.stylist, hour=11)
    _confirm(api, salon, customer=customer, hold_id=first.id, confirm_request_id=key)
    second = _hold(api, salon, customer=customer, stylist_id=salon.colleague, hour=13)
    with pytest.raises(booking.ConfirmRequestReused):
        _confirm(api, salon, customer=customer, hold_id=second.id, confirm_request_id=key)


def test_confirming_after_the_stylist_is_deactivated_is_refused(api, salon, data, su):
    customer = data.user()
    hold = _hold(api, salon, customer=customer, stylist_id=salon.stylist)
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.stylist,))
    with pytest.raises(booking.SlotUnavailable):
        _confirm(api, salon, customer=customer, hold_id=hold.id)


# --- release_hold (design 4.3) ---------------------------------------------------------------


def test_release_frees_the_slot(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer)
    _release(api, salon, customer=customer, hold_id=hold.id)
    assert data.scalar("SELECT status FROM booking.holds WHERE id = %s", (hold.id,)) == "released"
    assert data.scalar(
        "SELECT count(*) FROM booking.stylist_claims WHERE hold_id = %s", (hold.id,)
    ) == 0
    with api.transaction(DbRole.CUSTOMER, Scope(user_id=customer, tenant_id=salon.tenant)) as s:
        assert booking.get_active_hold(s, salon.tenant, customer) is None


def test_releasing_an_unknown_hold_is_not_found(api, salon, data):
    customer = data.user()
    with pytest.raises(booking.HoldNotFound):
        _release(api, salon, customer=customer, hold_id=uuid4())


def test_releasing_twice_is_harmless(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer)
    _release(api, salon, customer=customer, hold_id=hold.id)
    _release(api, salon, customer=customer, hold_id=hold.id)  # no error


def test_releasing_a_confirmed_hold_is_harmless_and_keeps_the_appointment(api, salon, data):
    customer = data.user()
    hold = _hold(api, salon, customer=customer)
    appointment = _confirm(api, salon, customer=customer, hold_id=hold.id)
    _release(api, salon, customer=customer, hold_id=hold.id)
    assert data.scalar(
        "SELECT status FROM booking.appointments WHERE id = %s", (appointment.id,)
    ) == "confirmed"


# --- cancel_appointment (design 4.5) ----------------------------------------------------------


def _soon_appointment(api, salon, data, *, customer, minutes_out=180):
    """Moves a confirmed appointment to start soon, to test the cancel cutoff.

    One statement updates both the appointment and its claim: the admin connection is
    autocommit, so two separate statements would each commit on their own, and the deferred
    claim-sync trigger would see a mismatch at the first statement's commit.
    """
    hold = _hold(api, salon, customer=customer)
    appointment = _confirm(api, salon, customer=customer, hold_id=hold.id)
    starts = datetime.now(tz=timezone.utc) + timedelta(minutes=minutes_out)
    ends = starts + timedelta(minutes=30)
    data.connection.execute(
        "WITH appt AS ("
        " UPDATE booking.appointments SET starts_at = %s, ends_at = %s WHERE id = %s"
        " RETURNING id"
        ") UPDATE booking.stylist_claims SET during = tstzrange(%s, %s, '[)')"
        " WHERE appointment_id = (SELECT id FROM appt)",
        (starts, ends, appointment.id, starts, ends),
    )
    return appointment.id


def test_cancel_outside_the_cutoff(api, salon, data):
    customer = data.user()
    appointment_id = _soon_appointment(api, salon, data, customer=customer, minutes_out=180)
    cancelled = _cancel(api, salon, customer=customer, appointment_id=appointment_id)
    assert cancelled.status == "cancelled"
    assert data.scalar(
        "SELECT count(*) FROM booking.stylist_claims WHERE appointment_id = %s", (appointment_id,)
    ) == 0
    assert data.scalar(
        "SELECT count(*) FROM messaging.email_outbox WHERE kind = 'booking_cancelled'"
        " AND appointment_id = %s",
        (appointment_id,),
    ) == 1
    assert data.scalar(
        "SELECT count(*) FROM audit.events WHERE action = 'booking.cancelled'"
        " AND entity_id = %s",
        (appointment_id,),
    ) == 1


def test_cancel_inside_the_cutoff_is_refused(api, salon, data):
    customer = data.user()
    appointment_id = _soon_appointment(api, salon, data, customer=customer, minutes_out=30)
    with pytest.raises(booking.AppointmentNotCancellable):
        _cancel(api, salon, customer=customer, appointment_id=appointment_id)
    assert data.scalar(
        "SELECT status FROM booking.appointments WHERE id = %s", (appointment_id,)
    ) == "confirmed"


def test_cancelling_twice_is_idempotent(api, salon, data):
    customer = data.user()
    appointment_id = _soon_appointment(api, salon, data, customer=customer, minutes_out=180)
    first = _cancel(api, salon, customer=customer, appointment_id=appointment_id)
    second = _cancel(api, salon, customer=customer, appointment_id=appointment_id)
    assert first.id == second.id == appointment_id


def test_cancelling_an_unknown_appointment_is_not_found(api, salon, data):
    customer = data.user()
    with pytest.raises(booking.AppointmentNotFound):
        _cancel(api, salon, customer=customer, appointment_id=uuid4())


def test_cancelling_a_completed_appointment_is_refused(api, salon, data, su):
    customer = data.user()
    appointment_id = _soon_appointment(api, salon, data, customer=customer, minutes_out=180)
    su.execute(
        "UPDATE booking.appointments SET status = 'completed' WHERE id = %s", (appointment_id,)
    )
    with pytest.raises(booking.AppointmentNotCancellable):
        _cancel(api, salon, customer=customer, appointment_id=appointment_id)
