"""Booking-specific rate limits against a real PostgreSQL server (design 9, S4-rate-limits).

Availability, hold and confirm/release/cancel each get a per-account limit tighter than the
generic `ACCOUNT_READS`/`ACCOUNT_WRITES` every signed-in call already counts against (see
`app/core/rate_limit.py`, `app/modules/booking/router.py`). Confirm, release and cancel share
one bucket (design 9 lists them as a single row, not three), which `test_confirm_release_and_
cancel_share_one_limit` below checks directly by mixing the three calls.

Fixtures and helpers mirror `tests/integration/test_booking.py` (same reference Monday,
`salon` layout and `_create_hold`/`_release`/`_confirm`/`_cancel` bodies) so these tests do not
depend on business outcomes (a 404/409 from an already-released or unknown hold still counts
against the limit; only the hold test uses a replayed `request_id` so every call is a clean 200
and the limit is isolated from idempotency or conflict handling).
"""

from datetime import timedelta, timezone
from uuid import uuid4

import pytest

from app.core.permissions import Role
from app.modules.booking.service import encode_slot_id
from tests.db.salon_data import make_salon

from .conftest import Data, bearer, token_for

IST = timezone(timedelta(hours=5, minutes=30))
MONDAY = 4


def _ist(day, hour, minute=0):
    from datetime import datetime

    return datetime(2027, 1, day, hour, minute, tzinfo=IST)


@pytest.fixture
def salon(su):
    return make_salon(Data(su))


@pytest.fixture
def customer_token(client, people):
    person = people.add(name="Asha")
    return person, token_for(client, person.email, Role.CUSTOMER)


def _availability_body(salon, *, day=MONDAY):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": _ist(day, 11).date().isoformat(),
    }


def _hold_body(salon, *, day=MONDAY, hour=11, request_id=None):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": _ist(day, hour).date().isoformat(),
        "slot_id": encode_slot_id(_ist(day, hour)),
        "request_id": str(request_id or uuid4()),
    }


def _availability(client, token, salon):
    return client.post(
        "/api/v1/booking/availability", json=_availability_body(salon), headers=bearer(token)
    )


def _create_hold(client, token, salon, request_id=None):
    return client.post(
        "/api/v1/booking/holds",
        json=_hold_body(salon, request_id=request_id),
        headers=bearer(token),
    )


def _confirm(client, token, hold_id=None):
    body = {"hold_id": str(hold_id or uuid4()), "request_id": str(uuid4())}
    return client.post("/api/v1/booking/confirm", json=body, headers=bearer(token))


def _release(client, token, hold_id=None):
    return client.post(
        "/api/v1/booking/release",
        json={"hold_id": str(hold_id or uuid4())},
        headers=bearer(token),
    )


def _cancel(client, token, appointment_id=None):
    return client.post(
        "/api/v1/booking/cancel",
        json={"appointment_id": str(appointment_id or uuid4())},
        headers=bearer(token),
    )


def test_availability_is_limited_to_sixty_per_minute(client, salon, customer_token):
    _, token = customer_token
    for _ in range(60):
        response = _availability(client, token, salon)
        assert response.status_code == 200, response.text

    blocked = _availability(client, token, salon)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_hold_creation_is_limited_to_ten_per_minute(client, salon, customer_token):
    _, token = customer_token
    request_id = uuid4()  # same id each time: every call replays the same hold, always 200
    for _ in range(10):
        response = _create_hold(client, token, salon, request_id=request_id)
        assert response.status_code == 200, response.text

    blocked = _create_hold(client, token, salon, request_id=request_id)
    assert blocked.status_code == 429


def test_confirm_release_and_cancel_share_one_limit(client, salon, customer_token):
    _, token = customer_token
    # Calls do not need to succeed to count: an unknown hold/appointment id 404s but the
    # booking-specific limit is counted by a dependency that runs before the route body.
    for _ in range(7):
        assert _release(client, token).status_code == 404
    for _ in range(7):
        assert _cancel(client, token).status_code == 404
    for _ in range(6):
        assert _confirm(client, token).status_code == 404
    # 20 calls counted across the three actions; the 21st, on yet another action, is refused.
    blocked = _release(client, token)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"


def test_availability_and_hold_limits_are_independent_buckets(client, salon, customer_token):
    _, token = customer_token
    request_id = uuid4()
    for _ in range(10):
        assert _create_hold(client, token, salon, request_id=request_id).status_code == 200
    assert _create_hold(client, token, salon, request_id=request_id).status_code == 429
    # The hold limit is exhausted, but availability (a different bucket) is unaffected.
    assert _availability(client, token, salon).status_code == 200
