"""Reschedule, end to end, against a real PostgreSQL server (BOOKING_SCENARIOS.md R1-R15).

T5's claimed "Done" status covers cancel, the appointment list, the 5-upcoming limit and
account deletion -- all of which `test_booking_cancel_reschedule.py` exercises against real
Postgres. Reschedule itself (the same T5 row: "reschedule (keep price rule 2, may change
service/stylist rule 3)") has no equivalent: `test_w6_cancel_releases_reschedule_hold` only
covers cancel's side effect on a *held* reschedule, and `test_r12_reschedule_id_of_another_
customer_gives_404` short-circuits on the ownership check before any of `hold()`'s or
`confirm()`'s actual reschedule-specific code runs. No test anywhere calls `POST .../holds`
with `reschedule_id` set and then `POST .../confirm` on the result -- the one sequence that
actually exercises a reschedule.

These two tests fill that gap and were written against the documented spec (BOOKING_SCENARIOS.md
section 5, R1 and R5), not against whatever the code currently does. Reading
`app/modules/booking/service.py` and `repository.py` (see the comments on each test below)
strongly suggests both are currently broken -- but neither test has been run against real
Postgres from this environment (no working `backend/.env` here); someone who can run `pytest`
against a real database should treat a failure here as confirming the reading, not as a test
bug, before assuming otherwise.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from app.booking.slots import instant
from app.booking.slots import slot_id as make_slot_id
from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import People, bearer, caller_headers, token_for

MONDAY = date(2027, 1, 11)  # a real Monday, working hours 09:00-18:00 IST, stylist 10:00-15:00 IST


@pytest.fixture
def salon(su):
    return make_salon(Data(su))


@pytest.fixture
def customer(su):
    return People(su).add()


@pytest.fixture
def tok(client, settings, customer):
    return token_for(client, customer.email, Role.CUSTOMER, headers=caller_headers(settings))


def _headers(settings, tok):
    return {**caller_headers(settings), **bearer(tok)}


def _insert_confirmed_appointment(su, salon, customer_id, start, end):
    """A confirmed appointment plus its matching stylist claim and item, inserted directly
    (as `test_booking_cancel_reschedule.py`'s `_appt_at`/`_appt_items` do), so the test starts
    from "a customer already has a confirmed booking" without going through hold/confirm.
    """
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id, starts_at, ends_at,"
            " total, status)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, 'confirmed')",
            (appt_id, salon.tenant, customer_id, salon.branch, salon.stylist, start, end),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, appointment_id)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, salon.stylist, start, end, appt_id, appt_id),
        )
        su.execute(
            "INSERT INTO booking.appointment_items"
            " (tenant_id, appointment_id, service_id, service_name, price, duration_minutes)"
            " VALUES (%s, %s, %s, 'Haircut', 300, 30)",
            (salon.tenant, appt_id, salon.service),
        )
    return appt_id


def test_reschedule_confirm_frees_the_old_time_and_appointment(
    client, su, settings, salon, customer, tok
):
    """R5: "New time taken and old time freed in one transaction; new items and total; one
    `booking_rescheduled` row." After confirming a reschedule hold, the original appointment
    must no longer be `confirmed` and its stylist claim must no longer exist -- otherwise the
    stylist is double-booked (the old slot stays claimed forever) and the customer ends up
    with two confirmed appointments for what should be one rescheduled booking.

    `confirm()` (service.py) never does this: on the `reschedule_id` branch it only picks a
    different email kind (BOOKING_RESCHEDULED); it calls `repo.insert_appointment(...)` --
    always a fresh row, no `reschedule_id`/old-appointment parameter exists on that function
    at all -- and never touches `h_reschedule_id`'s own row or its stylist claim. Nothing else
    in the codebase does either: `booking.appointments` has no trigger or column tying a new
    appointment back to the one it replaces (checked migrations/versions/0007_booking.py).
    Expected to fail at the first assertion below.
    """
    old_start = instant(MONDAY, 11 * 60)  # 11:00 IST
    old_end = old_start + timedelta(minutes=30)
    old_appt_id = _insert_confirmed_appointment(su, salon, customer.id, old_start, old_end)

    new_start = instant(MONDAY, 13 * 60)  # 13:00 IST: a different, non-overlapping slot
    hold = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "date": MONDAY.isoformat(),
            "slot_id": make_slot_id(new_start),
            "request_id": str(uuid4()),
            "reschedule_id": str(old_appt_id),
        },
        headers=_headers(settings, tok),
    )
    assert hold.status_code == 200, hold.text
    hold_id = hold.json()["id"]

    confirm = client.post(
        "/api/v1/booking/confirm",
        json={"hold_id": hold_id, "request_id": str(uuid4())},
        headers=_headers(settings, tok),
    )
    assert confirm.status_code == 200, confirm.text

    old_status = su.execute(
        "SELECT status FROM booking.appointments WHERE id = %s", (old_appt_id,)
    ).fetchone()
    assert old_status is not None
    assert old_status[0] != "confirmed", (
        "the original appointment is still 'confirmed' after its reschedule was confirmed -- "
        "the old time was never freed (BOOKING_SCENARIOS.md R5)"
    )

    old_claim = su.execute(
        "SELECT 1 FROM booking.stylist_claims WHERE appointment_id = %s", (old_appt_id,)
    ).fetchone()
    assert old_claim is None, (
        "the original appointment's stylist claim still exists -- the stylist's old slot "
        "stays blocked forever after the reschedule was confirmed (R5)"
    )

    confirmed_count = su.execute(
        "SELECT count(*) FROM booking.appointments WHERE customer_id = %s AND status = 'confirmed'",
        (customer.id,),
    ).scalar_one()
    assert confirmed_count == 1, (
        f"expected exactly 1 confirmed appointment after a reschedule, found {confirmed_count} "
        "-- reschedule-confirm appears to create a second appointment instead of moving the "
        "original one"
    )


def test_reschedule_hold_may_overlap_the_appointments_own_current_time(
    client, su, settings, salon, customer, tok
):
    """R1: "New time overlaps the appointment's own time | Allowed; others stay blocked from
    both ranges." Rescheduling to the exact time (or an overlapping time) the appointment
    already occupies must succeed, because it is the same booking moving, not two different
    bookings competing for the same stylist.

    migrations/versions/0007_booking.py documents the intended mechanism directly above
    `stylist_claims_no_overlap_excl`: "A reschedule hold shares its key with the appointment
    it moves" -- i.e. the hold's claim should carry `booking_key = reschedule_id` (the OLD
    appointment's id) so the GiST exclusion `(stylist_id WITH =, during WITH &&, booking_key
    WITH <>)` does not fire between the hold's claim and the appointment's own still-live
    claim. `insert_stylist_claim_for_hold` (repository.py) does not implement this: it always
    inserts `booking_key = hold_id`, a fresh id unrelated to `reschedule_id`, for every hold
    including reschedule holds. Against the appointment's own overlapping time, that leaves a
    same-stylist, overlapping-time, different-booking_key insert -- exactly what the exclusion
    constraint exists to reject. `hold()`'s own Python-side availability check (`_pick_stylist`,
    service.py) correctly excludes the appointment being rescheduled from "busy" first, so this
    gets past that check and as far as the database -- where, with no `IntegrityError` handling
    anywhere in this module, an exclusion violation is expected to surface as an unhandled 500,
    not the 200 R1 calls for.
    """
    start = instant(MONDAY, 11 * 60)  # 11:00 IST
    end = start + timedelta(minutes=30)
    appt_id = _insert_confirmed_appointment(su, salon, customer.id, start, end)

    # Ask to reschedule to the exact same time the appointment already holds.
    hold = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "date": MONDAY.isoformat(),
            "slot_id": make_slot_id(start),
            "request_id": str(uuid4()),
            "reschedule_id": str(appt_id),
        },
        headers=_headers(settings, tok),
    )
    assert hold.status_code == 200, (
        f"R1 says overlapping the appointment's own current time must be allowed, got "
        f"{hold.status_code}: {hold.text}"
    )
