"""Integration tests for T4 (hold, confirm, release) against a real Postgres role.

T4's own "425 unit tests pass" claim never ran against a real `salon_customer` role: every
existing booking test for these three routes is either mocked (unit) or exercises cancel/
reschedule/appointment-list (`test_booking_cancel_reschedule.py`), never a plain hold. A real
`salon_customer` connection enforces column-level GRANTs that a mock cannot catch -- which is
exactly how the `updated_at` grant mismatch in `repository.py` (release_active_hold,
confirm_hold, release_hold all set it explicitly; the grant in migrations/versions/0007_booking.py
only allows `status, confirm_request_id, appointment_id`) went unnoticed: it 500s every single
hold request with `psycopg.errors.InsufficientPrivilege`.
"""

from uuid import uuid4

import pytest

from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import caller_headers, token_for


@pytest.fixture
def salon(su):
    return make_salon(Data(su))


@pytest.fixture
def customer(su, people):
    return people.add()


@pytest.fixture
def tok(client, settings, customer):
    return token_for(client, customer.email, Role.CUSTOMER, headers=caller_headers(settings))


def _availability_body(salon, *, stylist_id=None):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(stylist_id) if stylist_id else None,
        "date": "2027-01-04",  # a Monday; matches make_salon's weekday=1 hours
    }


def _first_slot_id(client, tok, salon):
    response = client.post(
        "/api/v1/booking/availability", json=_availability_body(salon), headers=bearer(tok)
    )
    assert response.status_code == 200, response.text
    slots = response.json()
    assert slots, "fixture's working/stylist hours should offer at least one slot"
    return slots[0]["id"]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_a_plain_hold_does_not_500(client, salon, tok):
    """The actual bug: `release_active_hold` runs on every hold call and used to 500."""
    slot_id = _first_slot_id(client, tok, salon)
    body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    response = client.post("/api/v1/booking/holds", json=body, headers=bearer(tok))
    assert response.status_code == 200, response.text
    hold = response.json()
    assert {"id", "expires_at", "total", "currency"} <= set(hold)


def test_hold_then_confirm_does_not_500(client, salon, tok):
    slot_id = _first_slot_id(client, tok, salon)
    hold_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    hold = client.post("/api/v1/booking/holds", json=hold_body, headers=bearer(tok)).json()

    response = client.post(
        "/api/v1/booking/confirm",
        json={"hold_id": hold["id"], "request_id": str(uuid4())},
        headers=bearer(tok),
    )
    assert response.status_code == 200, response.text
    appointment = response.json()
    assert appointment["status"] == "confirmed"


def test_hold_then_release_does_not_500(client, salon, tok):
    slot_id = _first_slot_id(client, tok, salon)
    hold_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    hold = client.post("/api/v1/booking/holds", json=hold_body, headers=bearer(tok)).json()

    response = client.post(
        "/api/v1/booking/release", json={"hold_id": hold["id"]}, headers=bearer(tok)
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"released": True}


def test_a_second_hold_releases_the_first_without_500(client, salon, tok):
    """`release_active_hold` is the exact call site that used to 500 on every hold."""
    slot_id = _first_slot_id(client, tok, salon)
    first_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": str(salon.stylist),
        "date": "2027-01-04",
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    first = client.post("/api/v1/booking/holds", json=first_body, headers=bearer(tok))
    assert first.status_code == 200, first.text

    second_body = {**first_body, "stylist_id": str(salon.colleague), "request_id": str(uuid4())}
    second = client.post("/api/v1/booking/holds", json=second_body, headers=bearer(tok))
    assert second.status_code == 200, second.text
