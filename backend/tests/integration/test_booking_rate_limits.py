"""Booking-specific rate limits against a real PostgreSQL server (design 9).

Availability, hold and confirm/release/cancel each get a per-account limit tighter than the
generic `ACCOUNT_READS`/`ACCOUNT_WRITES` every signed-in call already counts against (see
`app/core/rate_limit.py`, `app/modules/booking/router.py`). Confirm, release and cancel share
one bucket (design 9 lists them as a single row, not three), which
`test_confirm_release_and_cancel_share_one_limit` checks directly by mixing the three calls.

Fixtures and the fixed reference date (2027-03-10, a Monday) mirror
`tests/integration/test_booking_cancel_reschedule.py`'s `test_5_upcoming_limit_via_hold_route`
so these tests do not depend on business outcomes -- a 404/409 from an already-released or
unknown hold still counts against the limit; only the hold test replays the same `request_id`
so every call is a clean 200 and the limit is isolated from idempotency or conflict handling.
"""

from datetime import date
from uuid import uuid4

import pytest

from app.booking.slots import instant
from app.booking.slots import slot_id as make_slot_id
from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import People, bearer, caller_headers, token_for

# 2027-03-10 (this file's original date) is actually a Wednesday and, as of 2026-12-18, more
# than 60 days out -- start_allowed()'s booking-horizon check 409s before these tests ever
# reach the rate limiter. 2027-01-11 is a real Monday, within the horizon (see the same fix
# in test_booking_reschedule.py).
MONDAY = date(2027, 1, 11)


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


def _availability_body(salon):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": MONDAY.isoformat(),
    }


def _hold_body(salon, *, hour_minute=11 * 60, request_id=None):
    slot = make_slot_id(instant(MONDAY, hour_minute))
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "date": MONDAY.isoformat(),
        "slot_id": slot,
        "request_id": str(request_id or uuid4()),
    }


def _availability(client, settings, tok, salon):
    return client.post(
        "/api/v1/booking/availability",
        json=_availability_body(salon),
        headers=_headers(settings, tok),
    )


def _create_hold(client, settings, tok, salon, request_id=None):
    return client.post(
        "/api/v1/booking/holds",
        json=_hold_body(salon, request_id=request_id),
        headers=_headers(settings, tok),
    )


def _confirm(client, settings, tok, hold_id=None):
    body = {"hold_id": str(hold_id or uuid4()), "request_id": str(uuid4())}
    return client.post("/api/v1/booking/confirm", json=body, headers=_headers(settings, tok))


def _release(client, settings, tok, hold_id=None):
    body = {"hold_id": str(hold_id or uuid4())}
    return client.post("/api/v1/booking/release", json=body, headers=_headers(settings, tok))


def _cancel(client, settings, tok, appointment_id=None):
    body = {"appointment_id": str(appointment_id or uuid4())}
    return client.post("/api/v1/booking/cancel", json=body, headers=_headers(settings, tok))


def test_availability_is_limited_to_sixty_per_minute(client, settings, salon, tok):
    for _ in range(60):
        response = _availability(client, settings, tok, salon)
        assert response.status_code == 200, response.text

    blocked = _availability(client, settings, tok, salon)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_hold_creation_is_limited_to_ten_per_minute(client, settings, salon, tok):
    request_id = uuid4()  # same id each time: every call replays the same hold, always 200
    for _ in range(10):
        response = _create_hold(client, settings, tok, salon, request_id=request_id)
        assert response.status_code == 200, response.text

    blocked = _create_hold(client, settings, tok, salon, request_id=request_id)
    assert blocked.status_code == 429


def test_confirm_release_and_cancel_share_one_limit(client, settings, tok):
    # Calls do not need to succeed to count: an unknown hold/appointment id 404s but the
    # booking-specific limit is counted by a dependency that runs before the route body.
    for _ in range(7):
        assert _release(client, settings, tok).status_code == 404
    for _ in range(7):
        assert _cancel(client, settings, tok).status_code == 404
    for _ in range(6):
        assert _confirm(client, settings, tok).status_code == 404
    # 20 calls counted across the three actions; the 21st, on yet another action, is refused.
    blocked = _release(client, settings, tok)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_availability_and_hold_limits_are_independent_buckets(client, settings, salon, tok):
    request_id = uuid4()
    for _ in range(10):
        assert _create_hold(client, settings, tok, salon, request_id=request_id).status_code == 200
    assert _create_hold(client, settings, tok, salon, request_id=request_id).status_code == 429
    # The hold limit is exhausted, but availability (a different bucket) is unaffected.
    assert _availability(client, settings, tok, salon).status_code == 200
