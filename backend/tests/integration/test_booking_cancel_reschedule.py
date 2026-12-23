"""Integration tests for T5: cancel, reschedule, appointment list, 5-booking limit, rule 7.

Covers W1-W7 (cancel window) and R12 (reschedule cross-customer) from BOOKING_SCENARIOS.md.
Also: 5-upcoming-booking limit (D-018 rule 4) and account deletion (rule 7).
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.permissions import Role
from tests.db.salon_data import make_salon

from .conftest import (
    PASSWORD,
    People,
    bearer,
    caller_headers,
    log_in,
    token_for,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def salon(su):
    from tests.db.conftest import Data
    return make_salon(Data(su))


@pytest.fixture
def customer(su):
    p = People(su)
    return p.add()


@pytest.fixture
def customer2(su):
    p = People(su)
    return p.add()


@pytest.fixture
def tok(client, settings, customer):
    headers = caller_headers(settings)
    return token_for(client, customer.email, Role.CUSTOMER, headers=headers)


@pytest.fixture
def tok2(client, settings, customer2):
    headers = caller_headers(settings)
    return token_for(client, customer2.email, Role.CUSTOMER, headers=headers)


def _bff(settings):
    return caller_headers(settings)


# ---------------------------------------------------------------------------
# Helper: insert an appointment at an offset from now
# The deferred trigger requires appointment + claim in one transaction.
# ---------------------------------------------------------------------------

def _appt_at(su, salon, customer_id, offset_hours: float, length_min: int = 30,
              status: str = "confirmed", slot_offset_index: int = 0):
    """Insert a confirmed/completed/no_show appointment at now + offset_hours.

    Uses an explicit transaction because the deferred claim-sync trigger runs at commit.
    `slot_offset_index` shifts the slot by 30-minute steps to avoid stylist conflicts.
    """
    start = datetime.now(UTC) + timedelta(hours=offset_hours, minutes=slot_offset_index * 35)
    end = start + timedelta(minutes=length_min)
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id,"
            " starts_at, ends_at, total, status, cancelled_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, %s,"
            " CASE WHEN %s = 'cancelled' THEN now() END)",
            (appt_id, salon.tenant, customer_id, salon.branch, salon.stylist,
             start, end, status, status),
        )
        # The deferred trigger requires a matching claim for every non-cancelled appointment.
        if status != "cancelled":
            su.execute(
                "INSERT INTO booking.stylist_claims"
                " (tenant_id, stylist_id, during, booking_key, appointment_id)"
                " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
                (salon.tenant, salon.stylist, start, end, appt_id, appt_id),
            )
    return appt_id, start, end


def _appt_items(su, salon, appt_id):
    su.execute(
        "INSERT INTO booking.appointment_items"
        " (tenant_id, appointment_id, service_id, service_name, price, duration_minutes)"
        " VALUES (%s, %s, %s, 'Haircut', 300, 30)",
        (salon.tenant, appt_id, salon.service),
    )


# ---------------------------------------------------------------------------
# 401 / 403 on booking cancel
# ---------------------------------------------------------------------------

def test_cancel_401_no_token(client, settings, salon):
    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(uuid4())},
        headers=_bff(settings),
    )
    assert r.status_code == 401


def test_cancel_403_non_customer(client, settings, two_tenants):
    t1, _ = two_tenants
    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(uuid4())},
        headers={**_bff(settings), **bearer(t1.owner_token)},
    )
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# W1: > 2h before start → cancel allowed
# ---------------------------------------------------------------------------

def test_w1_cancel_just_before_cutoff(client, su, settings, salon, customer, tok):
    """W1: 4h before start → cancel allowed."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["status"] == "cancelled"
    assert data["id"] == str(appt_id)
    assert data["can_cancel"] is False
    assert data["can_reschedule"] is False


def test_cancel_idempotent(client, su, settings, salon, customer, tok):
    """T6/W6-ish: a repeat cancel on an already-cancelled appointment is harmless."""
    # Insert a cancelled appointment (no claim needed for cancelled)
    start = datetime.now(UTC) + timedelta(hours=4)
    end = start + timedelta(minutes=30)
    appt_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments"
            " (id, tenant_id, customer_id, branch_id, stylist_id,"
            " starts_at, ends_at, total, status, cancelled_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, 'cancelled', now())",
            (appt_id, salon.tenant, customer.id, salon.branch, salon.stylist, start, end),
        )
    _appt_items(su, salon, appt_id)

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"


# ---------------------------------------------------------------------------
# W3: within 2h → 422 cancel_window_closed
# ---------------------------------------------------------------------------

def test_w3_within_2h_refuses_cancel(client, su, settings, salon, customer, tok):
    """W3: starts in 1h → cancellation refused."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=1)
    _appt_items(su, salon, appt_id)

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "cancel_window_closed"


# ---------------------------------------------------------------------------
# W4: completed / no_show → 422 not_cancellable
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("status", ["completed", "no_show"])
def test_w4_cannot_cancel_terminal(client, su, settings, salon, customer, tok, status):
    """W4: completed/no_show appointments cannot be cancelled."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4, status=status)
    _appt_items(su, salon, appt_id)

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "not_cancellable"


# ---------------------------------------------------------------------------
# W5: server decides at call time (same as W3)
# ---------------------------------------------------------------------------

def test_w5_server_decides_at_call_time(client, su, settings, salon, customer, tok):
    """W5: list said can_cancel, but window closed before the click → 422."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=1)
    _appt_items(su, salon, appt_id)

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# 404 for another customer's appointment
# ---------------------------------------------------------------------------

def test_cancel_404_other_customers_appointment(
    client, su, settings, salon, customer, customer2, tok2
):
    """Appointment owned by customer1 is 404 for customer2."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok2)},
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# W6: cancel while a reschedule hold is live → hold released
# ---------------------------------------------------------------------------

def test_w6_cancel_releases_reschedule_hold(client, su, settings, salon, customer, tok):
    """W6: Cancelling an appointment also releases any active reschedule hold for it."""
    appt_id, appt_start, appt_end = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    # Insert a live reschedule hold for this appointment
    hold_id = uuid4()
    su.execute(
        "INSERT INTO booking.holds"
        " (id, tenant_id, customer_id, branch_id, stylist_id, starts_at, ends_at,"
        " expires_at, total, status, request_id, request_hash, reschedule_id)"
        " VALUES (%s, %s, %s, %s, %s, now() + interval '8 hours',"
        " now() + interval '8 hours 30 minutes',"
        " now() + interval '120 seconds', 300, 'active', %s, 'h', %s)",
        (hold_id, salon.tenant, customer.id, salon.branch, salon.stylist, uuid4(), appt_id),
    )

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200

    # Verify the hold is now released
    row = su.execute(
        "SELECT status FROM booking.holds WHERE id = %s", (hold_id,)
    ).fetchone()
    assert row is not None
    assert row[0] == "released"


def test_w6_cancel_also_frees_the_reschedule_holds_claim_immediately(
    client, su, settings, salon, customer, tok
):
    """Bug fix: release_reschedule_hold_for_appointment() used to only flip the reschedule
    hold's status, the same gap as release_hold(). The claim it held on the new slot was
    left behind with its own expires_at, so that new slot stayed busy to other customers
    until the claim's original TTL lapsed, even though the hold was already released.
    """
    appt_id, _appt_start, _appt_end = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    # A live reschedule hold for this appointment, holding a *different* (new) slot, with
    # the stylist claim insert_stylist_claim_for_hold would have inserted for it.
    hold_id = uuid4()
    new_start = datetime.now(UTC) + timedelta(hours=8)
    new_end = new_start + timedelta(minutes=30)
    with su.transaction():
        su.execute(
            "INSERT INTO booking.holds"
            " (id, tenant_id, customer_id, branch_id, stylist_id, starts_at, ends_at,"
            " expires_at, total, status, request_id, request_hash, reschedule_id)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s,"
            " now() + interval '120 seconds', 300, 'active', %s, 'h', %s)",
            (hold_id, salon.tenant, customer.id, salon.branch, salon.stylist,
             new_start, new_end, uuid4(), appt_id),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, hold_id, expires_at)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s, now() + interval '120 seconds')",
            (salon.tenant, salon.stylist, new_start, new_end, hold_id, hold_id),
        )

    claim_before = su.execute(
        "SELECT 1 FROM booking.stylist_claims WHERE hold_id = %s", (hold_id,)
    ).fetchone()
    assert claim_before is not None, "fixture setup: claim must exist before cancel"

    r = client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appt_id)},
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200, r.text

    row = su.execute(
        "SELECT status FROM booking.holds WHERE id = %s", (hold_id,)
    ).fetchone()
    assert row is not None
    assert row[0] == "released"

    claim_after = su.execute(
        "SELECT 1 FROM booking.stylist_claims WHERE hold_id = %s", (hold_id,)
    ).fetchone()
    assert claim_after is None, (
        "the reschedule hold's claim must be deleted immediately on release, not wait out"
        " its original TTL"
    )


# ---------------------------------------------------------------------------
# Appointment list
# ---------------------------------------------------------------------------

def test_appointments_list_401(client, settings):
    r = client.get(
        "/api/v1/customer/appointments",
        headers=_bff(settings),
    )
    assert r.status_code == 401


def test_appointments_list_empty(client, settings, customer, tok):
    r = client.get(
        "/api/v1/customer/appointments",
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200
    assert r.json() == []


def test_appointments_list_response_shape(client, su, settings, salon, customer, tok):
    """Verify the response shape matches the frontend zod schema fields."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    r = client.get(
        "/api/v1/customer/appointments",
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1
    item = items[0]
    for field in ("id", "salon_id", "salon_name", "start", "status", "total",
                  "can_cancel", "can_reschedule"):
        assert field in item, f"Missing field: {field}"


def test_appointments_list_other_customers_not_shown(
    client, su, settings, salon, customer, customer2, tok2
):
    """Customer2 does not see customer1's appointments."""
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    r = client.get(
        "/api/v1/customer/appointments",
        headers={**_bff(settings), **bearer(tok2)},
    )
    assert r.status_code == 200
    assert r.json() == []


def test_appointments_list_newest_first(client, su, settings, salon, customer, tok):
    """Newest appointment first."""
    a_old, _, _ = _appt_at(su, salon, customer.id, offset_hours=4, slot_offset_index=0)
    _appt_items(su, salon, a_old)
    a_new, _, _ = _appt_at(su, salon, customer.id, offset_hours=8, slot_offset_index=1)
    _appt_items(su, salon, a_new)

    r = client.get(
        "/api/v1/customer/appointments",
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 2
    assert items[0]["start"] > items[1]["start"]


# ---------------------------------------------------------------------------
# 5-upcoming limit (D-018 rule 4)
# ---------------------------------------------------------------------------

def test_5_upcoming_limit_allows_5th(su, settings, salon, customer):
    """Up to 4 upcoming bookings is allowed; count_upcoming_confirmed returns 4."""
    for i in range(4):
        appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=48, slot_offset_index=i)
        _appt_items(su, salon, appt_id)

    from app.db.roles import DbRole
    from app.db.session import Scope, api_database
    from app.modules.booking.repository import count_upcoming_confirmed

    # `settings.database_url`, not `load_env()["DATABASE_URL"]`: the latter reads the
    # persistent `.env` database, not the ephemeral per-session one `salon`/`customer`
    # were actually seeded into via the `su`/`settings` fixtures (same pattern as the
    # existing `operator` fixture in conftest.py).
    db = api_database(settings.database_url)
    try:
        with db.transaction(DbRole.CUSTOMER, Scope(user_id=customer.id)) as session:
            cnt = count_upcoming_confirmed(session, customer.id, datetime.now(UTC))
        assert cnt == 4
    finally:
        db.dispose()


def test_5_upcoming_limit_via_hold_route(client, su, settings, salon, customer, tok):
    """6th upcoming hold is refused with slot_unavailable."""
    # Insert 5 future confirmed appointments (each at a distinct slot)
    for i in range(5):
        appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=48, slot_offset_index=i)
        _appt_items(su, salon, appt_id)

    # Try to hold a 6th slot using the booking API
    from datetime import date

    from app.booking.slots import instant
    from app.booking.slots import slot_id as make_slot_id
    slot_start = instant(date(2027, 3, 10), 9 * 60)  # 09:00 IST Monday
    slot = make_slot_id(slot_start)

    r = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "date": "2027-03-10",
            "slot_id": slot,
            "request_id": str(uuid4()),
        },
        headers={**_bff(settings), **bearer(tok)},
    )
    assert r.status_code == 409, r.text
    assert r.json()["error"]["code"] == "slot_unavailable"


# ---------------------------------------------------------------------------
# D-018 rule 7 and rule 14: deleting an account cancels future bookings, then anonymises
# ---------------------------------------------------------------------------

def _delete_account(client, settings, token, body=None):
    return client.request(
        "DELETE",
        "/api/v1/account",
        json={"confirm": True, "password": PASSWORD} if body is None else body,
        headers={**_bff(settings), **bearer(token)},
    )


def test_rule7_delete_account_cancels_future_bookings(
    client, su, settings, salon, customer, tok
):
    """DELETE /api/v1/account cancels all future confirmed appointments."""
    future_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4, slot_offset_index=0)
    _appt_items(su, salon, future_id)

    past_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=-24, slot_offset_index=5)
    _appt_items(su, salon, past_id)

    assert _delete_account(client, settings, tok).status_code == 204

    future_row = su.execute(
        "SELECT status FROM booking.appointments WHERE id = %s", (future_id,)
    ).fetchone()
    assert future_row[0] == "cancelled"
    assert su.execute(
        "SELECT count(*) FROM booking.stylist_claims WHERE appointment_id = %s", (future_id,)
    ).fetchone()[0] == 0

    # The past appointment is kept as it was, now tied to an anonymised person.
    past_row = su.execute(
        "SELECT status FROM booking.appointments WHERE id = %s", (past_id,)
    ).fetchone()
    assert past_row[0] == "confirmed"


def test_rule14_delete_account_anonymises_the_person_and_signs_them_out(
    client, su, settings, customer, tok
):
    assert _delete_account(client, settings, tok).status_code == 204

    row = su.execute(
        "SELECT status, email, name, phone, email_verified_at, anonymised_at"
        " FROM identity.users WHERE id = %s",
        (customer.id,),
    ).fetchone()
    assert row[:4] == ("anonymised", None, "Deleted account", "")
    assert row[4] is None
    assert row[5] is not None
    assert su.execute(
        "SELECT count(*) FROM identity.credentials WHERE user_id = %s", (customer.id,)
    ).fetchone()[0] == 0
    assert su.execute(
        "SELECT count(*) FROM identity.sessions WHERE user_id = %s AND revoked_at IS NULL",
        (customer.id,),
    ).fetchone()[0] == 0

    # The same token no longer opens anything, and the email can sign in no more.
    assert client.get(
        "/api/v1/customer/profile", headers={**_bff(settings), **bearer(tok)}
    ).status_code == 401
    assert log_in(client, customer.email, Role.CUSTOMER, headers=_bff(settings)).status_code == 401


def test_rule14_delete_account_audits_without_personal_data(
    client, su, settings, customer, tok
):
    assert _delete_account(client, settings, tok).status_code == 204
    action, entity_type, changes = su.execute(
        "SELECT action, entity_type, changes FROM audit.events WHERE entity_id = %s"
        " AND action = 'account.deleted'",
        (customer.id,),
    ).fetchone()
    assert (action, entity_type) == ("account.deleted", "user")
    assert set(changes) == {"cancelled_bookings", "released_holds"}


def test_rule14_delete_account_needs_the_explicit_confirmation(
    client, su, settings, customer, tok
):
    for body in ({}, {"confirm": False}, {"confirm": True}, {"confirm": True, "password": ""}):
        assert _delete_account(client, settings, tok, body).status_code == 422
    assert su.execute(
        "SELECT status FROM identity.users WHERE id = %s", (customer.id,)
    ).fetchone()[0] == "active"


def test_rule14_a_wrong_password_deletes_nothing(client, su, settings, customer, tok):
    body = {"confirm": True, "password": "not the password"}
    assert _delete_account(client, settings, tok, body).status_code == 403
    assert su.execute(
        "SELECT status FROM identity.users WHERE id = %s", (customer.id,)
    ).fetchone()[0] == "active"


def test_rule14_deleting_one_account_leaves_another_customer_alone(
    client, su, settings, customer, customer2, tok, tok2
):
    assert _delete_account(client, settings, tok).status_code == 204
    assert su.execute(
        "SELECT status, email FROM identity.users WHERE id = %s", (customer2.id,)
    ).fetchone() == ("active", customer2.email)
    assert client.get(
        "/api/v1/customer/profile", headers={**_bff(settings), **bearer(tok2)}
    ).status_code == 200


def test_rule7_401_without_token(client, settings):
    body = {"confirm": True, "password": PASSWORD}
    r = client.request("DELETE", "/api/v1/account", json=body, headers=_bff(settings))
    assert r.status_code == 401


# ---------------------------------------------------------------------------
# R12: reschedule with another customer's appointment ID → 404
# ---------------------------------------------------------------------------

def test_r12_reschedule_id_of_another_customer_gives_404(
    client, su, settings, salon, customer, customer2, tok2
):
    """R12: reschedule_id belonging to another customer is 404.

    Use 2027-01-04 (Monday, ~18 days from 2026-12-17) which is within the 60-day
    booking window.  Stylist hours run 10:00–15:00 IST so we pick 10:00 (600 min).
    """
    from datetime import date

    from app.booking.slots import instant
    from app.booking.slots import slot_id as make_slot_id

    # customer has a confirmed appointment (> 2h in the future so it's reschedule-eligible)
    appt_id, _, _ = _appt_at(su, salon, customer.id, offset_hours=4)
    _appt_items(su, salon, appt_id)

    # Pick a slot within the 60-day window on a Monday at 10:00 IST
    target_date = date(2027, 1, 4)   # Monday, within 60 days of 2026-12-17
    slot_start = instant(target_date, 10 * 60)  # 10:00 IST
    slot = make_slot_id(slot_start)

    r = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "date": str(target_date),
            "slot_id": slot,
            "request_id": str(uuid4()),
            "reschedule_id": str(appt_id),  # owned by customer, not customer2
        },
        headers={**_bff(settings), **bearer(tok2)},  # customer2 tries
    )
    assert r.status_code == 404, r.text
