"""Integration tests for the reschedule-confirm fix (S4-05).

DATABASE_DESIGN.md 4.5 and BACKEND_API_DESIGN.md both require that confirming a
reschedule hold (`reschedule_id` set) moves the EXISTING appointment and keeps its id --
it must not create a second appointment and leave the original (and its stylist claim)
live. Before this fix, `confirm()` always inserted a new appointment regardless of
`reschedule_id`, leaving the customer double-booked and the old slot permanently blocked
(found and reproduced against real Postgres while verifying development's T5 claim).

Covers R1, R5, R8 and R9 from BOOKING_SCENARIOS.md section 5, plus the email snapshot
(M11/`previous_starts_at`) and D-018 rule 3 (a reschedule may change the service).
"""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.booking.slots import instant
from app.booking.slots import slot_id as make_slot_id
from app.core.permissions import Role
from tests.db.salon_data import make_salon

from .conftest import People, bearer, caller_headers, token_for

# Monday, within 60 days of "today" in this sandbox, within the fixture stylist's
# 10:00-15:00 IST hours (see tests/db/salon_data.py).
TARGET_DATE = date(2027, 1, 4)


@pytest.fixture
def salon(su):
    from tests.db.conftest import Data

    return make_salon(Data(su))


@pytest.fixture
def customer(su):
    p = People(su)
    return p.add()


@pytest.fixture
def tok(client, settings, customer):
    headers = caller_headers(settings)
    return token_for(client, customer.email, Role.CUSTOMER, headers=headers)


def _bff(settings):
    return caller_headers(settings)


def _appt_at(su, salon, customer_id, offset_hours: float, length_min: int = 30):
    """Insert a confirmed appointment (with its claim and one item) directly."""
    start = datetime.now(UTC) + timedelta(hours=offset_hours)
    end = start + timedelta(minutes=length_min)
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id,"
            " starts_at, ends_at, total, status)"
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
    return appt_id, start, end


def _reschedule_hold(client, settings, tok, salon, appt_id, minute_of_day, *, service_id=None):
    slot = make_slot_id(instant(TARGET_DATE, minute_of_day))
    return client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(service_id or salon.service)],
            "date": str(TARGET_DATE),
            "slot_id": slot,
            "request_id": str(uuid4()),
            "reschedule_id": str(appt_id),
        },
        headers={**_bff(settings), **bearer(tok)},
    )


def _confirm(client, settings, tok, hold_id):
    return client.post(
        "/api/v1/booking/confirm",
        json={"hold_id": hold_id, "request_id": str(uuid4())},
        headers={**_bff(settings), **bearer(tok)},
    )


# ---------------------------------------------------------------------------
# R1 / R5: new time taken and old time freed in one transaction; appointment keeps its id
# ---------------------------------------------------------------------------


def test_r5_reschedule_confirm_moves_the_same_appointment(
    client, su, settings, salon, customer, tok
):
    appt_id, orig_start, _orig_end = _appt_at(su, salon, customer.id, offset_hours=4)

    hold_resp = _reschedule_hold(client, settings, tok, salon, appt_id, 11 * 60)
    assert hold_resp.status_code == 200, hold_resp.text
    hold_id = hold_resp.json()["id"]

    confirm_resp = _confirm(client, settings, tok, hold_id)
    assert confirm_resp.status_code == 200, confirm_resp.text
    body = confirm_resp.json()

    # The appointment keeps its id -- no second appointment was created.
    assert body["id"] == str(appt_id)

    appt_rows = su.execute(
        "SELECT id, starts_at, status FROM booking.appointments WHERE customer_id = %s",
        (customer.id,),
    ).fetchall()
    assert len(appt_rows) == 1, f"expected exactly one appointment row, found: {appt_rows}"
    assert appt_rows[0][0] == appt_id
    assert appt_rows[0][1] != orig_start, "the appointment's time must have actually moved"
    assert appt_rows[0][2] == "confirmed"

    # The old slot is freed: exactly one live claim for this appointment, at the new time. The
    # reschedule may pick the colleague, so the claim is found by appointment, not by stylist.
    claim_rows = su.execute(
        "SELECT appointment_id, lower(during) FROM booking.stylist_claims"
        " WHERE appointment_id = %s",
        (appt_id,),
    ).fetchall()
    assert len(claim_rows) == 1, f"expected exactly one stylist claim, found: {claim_rows}"
    assert claim_rows[0][0] == appt_id
    assert claim_rows[0][1] != orig_start

    # One booking_rescheduled row, carrying the previous time (M11-style snapshot).
    outbox_rows = su.execute(
        "SELECT kind, appointment_id, snapshot FROM messaging.email_outbox"
        " WHERE user_id = %s",
        (customer.id,),
    ).fetchall()
    assert len(outbox_rows) == 1, f"expected exactly one outbox row, found: {outbox_rows}"
    assert outbox_rows[0][0] == "booking_rescheduled"
    assert outbox_rows[0][1] == appt_id
    assert "previous_starts_at" in outbox_rows[0][2]


def test_r1_new_time_may_overlap_the_appointments_own_old_time(
    client, su, settings, salon, customer, tok
):
    """R1: rescheduling into a time that overlaps the appointment's own current time
    is allowed -- the hold's own-appointment exclusion (service._pick_stylist) must
    still let it through, and confirm must not self-conflict when swapping the claim.
    """
    orig_start = instant(TARGET_DATE, 10 * 60)  # 10:00 IST -- on the grid
    orig_end = orig_start + timedelta(minutes=30)
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id,"
            " starts_at, ends_at, total, status)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, 'confirmed')",
            (appt_id, salon.tenant, customer.id, salon.branch, salon.stylist,
             orig_start, orig_end),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, appointment_id)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, salon.stylist, orig_start, orig_end, appt_id, appt_id),
        )
    overlapping_start = orig_start + timedelta(minutes=15)  # still 10:00-15:00 IST, on grid

    hold_resp = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "date": str(TARGET_DATE),
            "slot_id": make_slot_id(overlapping_start),
            "request_id": str(uuid4()),
            "reschedule_id": str(appt_id),
        },
        headers={**_bff(settings), **bearer(tok)},
    )
    assert hold_resp.status_code == 200, hold_resp.text
    confirm_resp = _confirm(client, settings, tok, hold_resp.json()["id"])
    assert confirm_resp.status_code == 200, confirm_resp.text
    assert confirm_resp.json()["id"] == str(appt_id)


# ---------------------------------------------------------------------------
# D-018 rule 3: a reschedule may change the service -- items must be replaced, not merged
# ---------------------------------------------------------------------------


def test_reschedule_with_a_different_service_replaces_the_items(
    client, su, settings, salon, customer, tok
):
    appt_id, _orig_start, _orig_end = _appt_at(su, salon, customer.id, offset_hours=4)
    other_service = su.execute(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " VALUES (%s, (SELECT category_id FROM salon.services WHERE id = %s),"
        " 'Colour', 500, 30) RETURNING id",
        (salon.tenant, salon.service),
    ).fetchone()[0]

    hold_resp = _reschedule_hold(
        client, settings, tok, salon, appt_id, 11 * 60, service_id=other_service
    )
    assert hold_resp.status_code == 200, hold_resp.text
    confirm_resp = _confirm(client, settings, tok, hold_resp.json()["id"])
    assert confirm_resp.status_code == 200, confirm_resp.text
    body = confirm_resp.json()

    assert body["id"] == str(appt_id)
    assert body["services"] == ["Colour"]
    assert body["total"] == "500.00"

    item_rows = su.execute(
        "SELECT service_name FROM booking.appointment_items WHERE appointment_id = %s",
        (appt_id,),
    ).fetchall()
    assert [r[0] for r in item_rows] == ["Colour"], "the old item must be gone, not kept"


# ---------------------------------------------------------------------------
# D-018 rule 2 / G12: same services keep the original price; changed services are
# re-priced from the catalog
# ---------------------------------------------------------------------------


def test_reschedule_same_services_keeps_the_original_price(
    client, su, settings, salon, customer, tok
):
    """The appointment's own `total` must be carried over, not recomputed from the
    catalog -- proven here by bumping the catalog price AFTER the original booking, so a
    naive re-price would show up as 450.00 on the hold and the confirmed appointment.
    """
    appt_id, _orig_start, _orig_end = _appt_at(su, salon, customer.id, offset_hours=4)

    su.execute(
        "UPDATE salon.services SET price = 450 WHERE id = %s", (salon.service,)
    )

    hold_resp = _reschedule_hold(client, settings, tok, salon, appt_id, 11 * 60)
    assert hold_resp.status_code == 200, hold_resp.text
    hold_body = hold_resp.json()
    assert hold_body["total"] == "300.00", "same services must keep the original price"

    confirm_resp = _confirm(client, settings, tok, hold_body["id"])
    assert confirm_resp.status_code == 200, confirm_resp.text
    body = confirm_resp.json()
    assert body["id"] == str(appt_id)
    assert body["services"] == ["Haircut"]
    assert body["total"] == "300.00"

    row = su.execute(
        "SELECT total FROM booking.appointments WHERE id = %s", (appt_id,)
    ).fetchone()
    assert row[0] == 300


def test_reschedule_different_services_uses_the_current_catalog_price(
    client, su, settings, salon, customer, tok
):
    """Changing the set of services (D-018 rule 3) means the new total is priced from
    today's catalog, not carried over from the original appointment.
    """
    appt_id, _orig_start, _orig_end = _appt_at(su, salon, customer.id, offset_hours=4)
    other_service = su.execute(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " VALUES (%s, (SELECT category_id FROM salon.services WHERE id = %s),"
        " 'Colour', 500, 30) RETURNING id",
        (salon.tenant, salon.service),
    ).fetchone()[0]

    hold_resp = _reschedule_hold(
        client, settings, tok, salon, appt_id, 11 * 60, service_id=other_service
    )
    assert hold_resp.status_code == 200, hold_resp.text
    hold_body = hold_resp.json()
    assert hold_body["total"] == "500.00", "a changed service set must be re-priced"

    confirm_resp = _confirm(client, settings, tok, hold_body["id"])
    assert confirm_resp.status_code == 200, confirm_resp.text
    body = confirm_resp.json()
    assert body["id"] == str(appt_id)
    assert body["services"] == ["Colour"]
    assert body["total"] == "500.00"

    row = su.execute(
        "SELECT total FROM booking.appointments WHERE id = %s", (appt_id,)
    ).fetchone()
    assert row[0] == 500


# ---------------------------------------------------------------------------
# R8: cancel racing a reschedule confirm -- cancel first means confirm is refused
# ---------------------------------------------------------------------------


def test_r8_cancel_before_confirm_refuses_the_reschedule(
    client, su, settings, salon, customer, tok
):
    appt_id, _orig_start, _orig_end = _appt_at(su, salon, customer.id, offset_hours=4)

    hold_resp = _reschedule_hold(client, settings, tok, salon, appt_id, 11 * 60)
    assert hold_resp.status_code == 200, hold_resp.text
    hold_id = hold_resp.json()["id"]

    cancel_resp = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert cancel_resp.status_code == 200, cancel_resp.text
    assert cancel_resp.json()["status"] == "cancelled"

    # W6 already releases the reschedule hold on cancel, so this is refused as an
    # inactive hold -- the original must stay cancelled, no appointment gets moved.
    confirm_resp = _confirm(client, settings, tok, hold_id)
    assert confirm_resp.status_code == 409, confirm_resp.text

    row = su.execute(
        "SELECT status FROM booking.appointments WHERE id = %s", (appt_id,)
    ).fetchone()
    assert row[0] == "cancelled"
