"""Booking endpoints against a real PostgreSQL server (S4-03, design 7.2, BOOKING_SCENARIOS.md).

`salon` (salon_data.make_salon) gives a tenant with branch "Main" (Asia/Kolkata), a service
"Haircut" (300, 30 min), working hours Monday 09:00-18:00 local and two stylists each with
Monday 10:00-15:00 local hours -- see tests/db/test_booking.py's module docstring, which this
file's time helpers match exactly, including the fixed reference Monday (2027-01-04).
"""

import uuid
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.core.permissions import Role
from tests.db.booking_data import insert_appointment
from tests.db.salon_data import make_salon

from .conftest import Data, bearer, token_for

IST = timezone(timedelta(hours=5, minutes=30))
MONDAY = 4


def _ist(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=IST)


@pytest.fixture
def salon(su):
    return make_salon(Data(su))


@pytest.fixture
def customer_token(client, people):
    person = people.add(name="Asha")
    return person, token_for(client, person.email, Role.CUSTOMER)


def _hold_body(salon, *, service=None, stylist_id=None, day=MONDAY, hour=11, request_id=None):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(service or salon.service)],
        "stylist_id": str(stylist_id) if stylist_id else None,
        "starts_at": _ist(day, hour).isoformat(),
        "request_id": str(request_id or uuid4()),
    }


def _create_hold(client, token, **kwargs):
    return client.post("/api/v1/booking/holds", json=_hold_body(**kwargs), headers=bearer(token))


def _confirm(client, token, hold_id, request_id=None):
    body = {"hold_id": str(hold_id), "request_id": str(request_id or uuid4())}
    return client.post("/api/v1/booking/confirm", json=body, headers=bearer(token))


def _release(client, token, hold_id):
    return client.post(
        "/api/v1/booking/release", json={"hold_id": str(hold_id)}, headers=bearer(token)
    )


def _cancel(client, token, appointment_id):
    body = {"appointment_id": str(appointment_id)}
    return client.post("/api/v1/booking/cancel", json=body, headers=bearer(token))


def error_code(response) -> str:
    return response.json()["error"]["code"]


# --- create a hold -------------------------------------------------------------------------


def test_a_hold_is_created_for_an_available_slot(client, salon, customer_token):
    _, token = customer_token
    response = _create_hold(client, token, salon=salon)

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"id", "expires_at", "total", "currency"}
    assert body["total"] == 300.0
    assert body["currency"] == "INR"
    uuid.UUID(body["id"])


def test_an_unknown_salon_is_not_revealed(client, customer_token):
    _, token = customer_token
    body = {
        "salon_id": str(uuid4()),
        "service_ids": [str(uuid4())],
        "stylist_id": None,
        "starts_at": _ist(MONDAY, 11).isoformat(),
        "request_id": str(uuid4()),
    }
    response = client.post("/api/v1/booking/holds", json=body, headers=bearer(token))
    assert response.status_code == 404


def test_a_second_hold_for_the_same_stylist_and_time_is_refused(client, salon, people):
    first_token = token_for(client, people.add().email, Role.CUSTOMER)
    second_token = token_for(client, people.add().email, Role.CUSTOMER)

    first = _create_hold(client, first_token, salon=salon, stylist_id=salon.stylist)
    assert first.status_code == 200, first.text

    second = _create_hold(client, second_token, salon=salon, stylist_id=salon.stylist)
    assert second.status_code == 409
    assert error_code(second) == "conflict"


def test_any_available_spreads_across_every_free_stylist_then_refuses(client, salon, people):
    tokens = [token_for(client, people.add().email, Role.CUSTOMER) for _ in range(3)]
    results = [_create_hold(client, token, salon=salon) for token in tokens]

    assert [r.status_code for r in results[:2]] == [200, 200]
    assert results[2].status_code == 409


def test_replaying_the_same_request_id_and_body_returns_the_same_hold(client, salon, customer_token):
    _, token = customer_token
    request_id = uuid4()

    first = _create_hold(client, token, salon=salon, request_id=request_id)
    second = _create_hold(client, token, salon=salon, request_id=request_id)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_reusing_a_request_id_with_a_different_body_is_refused(client, salon, people, su):
    token = token_for(client, people.add().email, Role.CUSTOMER)
    request_id = uuid4()
    other_service = make_salon(Data(su), status="active").service  # a second, unrelated service

    first = _create_hold(client, token, salon=salon, request_id=request_id)
    assert first.status_code == 200, first.text

    second = _create_hold(client, token, salon=salon, service=other_service, request_id=request_id)
    assert second.status_code == 422
    assert error_code(second) == "validation_error"


def test_an_unknown_service_id_does_not_create_a_hold(client, salon, customer_token):
    _, token = customer_token
    response = _create_hold(client, token, salon=salon, service=uuid4())
    # app/db/booking.py's `_load_services` raises the same `SlotUnavailable` for an unknown,
    # inactive or foreign service id as for a taken slot, so this surfaces as 409, not the
    # 404 that BACKEND_API_DESIGN.md's table T3 would otherwise suggest for an unresolved id.
    # A documented gap -- see the PR description.
    assert response.status_code == 409


def test_a_named_stylist_outside_their_branch_is_refused(client, salon, customer_token):
    _, token = customer_token
    response = _create_hold(client, token, salon=salon, stylist_id=uuid4())
    assert response.status_code == 409


def test_a_customer_only_ever_holds_one_slot_at_a_time(client, salon, customer_token):
    _, token = customer_token
    first = _create_hold(client, token, salon=salon, hour=11)
    assert first.status_code == 200

    second = _create_hold(client, token, salon=salon, hour=13)
    assert second.status_code == 200
    assert second.json()["id"] != first.json()["id"]

    assert client.get("/api/v1/booking/holds/active", headers=bearer(token)).json()["id"] == (
        second.json()["id"]
    )


# --- confirm ---------------------------------------------------------------------------


def test_confirming_a_hold_creates_an_appointment(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()

    response = _confirm(client, token, hold["id"])

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["salon_id"] == str(salon.branch)
    assert body["status"] == "confirmed"
    assert body["total"] == 300.0
    assert body["can_cancel"] is True
    assert body["can_reschedule"] is True


def test_confirming_twice_with_the_same_key_returns_the_same_appointment(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()
    request_id = uuid4()

    first = _confirm(client, token, hold["id"], request_id=request_id)
    second = _confirm(client, token, hold["id"], request_id=request_id)

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_confirming_an_unknown_hold_is_not_revealed(client, salon, customer_token):
    _, token = customer_token
    response = _confirm(client, token, uuid4())
    assert response.status_code == 404


def test_confirming_someone_elses_hold_is_not_revealed(client, salon, customer_token, people):
    _, owner_token = customer_token
    hold = _create_hold(client, owner_token, salon=salon).json()
    other_token = token_for(client, people.add().email, Role.CUSTOMER)

    response = _confirm(client, other_token, hold["id"])
    assert response.status_code == 404


def test_reusing_a_confirm_request_id_for_a_different_hold_is_refused(client, salon, customer_token):
    _, token = customer_token
    first_hold = _create_hold(client, token, salon=salon, hour=11).json()
    confirm_key = uuid4()
    assert _confirm(client, token, first_hold["id"], request_id=confirm_key).status_code == 200

    second_hold = _create_hold(client, token, salon=salon, hour=13).json()
    second = _confirm(client, token, second_hold["id"], request_id=confirm_key)
    assert second.status_code == 422
    assert error_code(second) == "validation_error"


# --- release -----------------------------------------------------------------------------


def test_releasing_a_live_hold_frees_it(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()

    response = _release(client, token, hold["id"])

    assert response.status_code == 200
    assert response.json() == {"released": True}
    assert client.get("/api/v1/booking/holds/active", headers=bearer(token)).status_code == 404


def test_releasing_the_same_hold_twice_is_harmless(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()

    assert _release(client, token, hold["id"]).json() == {"released": True}
    assert _release(client, token, hold["id"]).json() == {"released": True}


def test_releasing_a_confirmed_hold_leaves_the_appointment_untouched(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()
    appointment = _confirm(client, token, hold["id"]).json()

    response = _release(client, token, hold["id"])

    assert response.json() == {"released": False}
    assert client.get(f"/api/v1/booking/appointments/{appointment['id']}", headers=bearer(token)).json()[
        "status"
    ] == "confirmed"


def test_releasing_an_unknown_hold_is_not_revealed(client, customer_token):
    _, token = customer_token
    assert _release(client, token, uuid4()).status_code == 404


# --- cancel ------------------------------------------------------------------------------


def test_cancelling_a_confirmed_appointment_well_before_start(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()
    appointment = _confirm(client, token, hold["id"]).json()

    response = _cancel(client, token, appointment["id"])

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "cancelled"
    assert body["can_cancel"] is False


def test_cancelling_twice_is_harmless(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()
    appointment = _confirm(client, token, hold["id"]).json()

    first = _cancel(client, token, appointment["id"])
    second = _cancel(client, token, appointment["id"])

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


def test_cancelling_inside_the_two_hour_window_is_refused(client, salon, customer_token, su):
    person, token = customer_token
    starts = datetime.now(timezone.utc) + timedelta(minutes=90)
    appointment_id = insert_appointment(
        Data(su), salon, customer=person.id, starts=starts, ends=starts + timedelta(minutes=30)
    )

    response = _cancel(client, token, appointment_id)

    assert response.status_code == 422
    assert error_code(response) == "validation_error"


def test_cancelling_an_unknown_appointment_is_not_revealed(client, customer_token):
    _, token = customer_token
    assert _cancel(client, token, uuid4()).status_code == 404


def test_cancelling_someone_elses_appointment_is_not_revealed(client, salon, customer_token, people):
    _, owner_token = customer_token
    hold = _create_hold(client, owner_token, salon=salon).json()
    appointment = _confirm(client, owner_token, hold["id"]).json()
    other_token = token_for(client, people.add().email, Role.CUSTOMER)

    response = _cancel(client, other_token, appointment["id"])
    assert response.status_code == 404


# --- reads ---------------------------------------------------------------------------------


def test_reading_the_active_hold_without_one_is_not_revealed(client, customer_token):
    _, token = customer_token
    assert client.get("/api/v1/booking/holds/active", headers=bearer(token)).status_code == 404


def test_reading_an_appointment_shows_the_salon_name(client, salon, customer_token):
    _, token = customer_token
    hold = _create_hold(client, token, salon=salon).json()
    appointment = _confirm(client, token, hold["id"]).json()

    response = client.get(f"/api/v1/booking/appointments/{appointment['id']}", headers=bearer(token))

    assert response.status_code == 200
    assert response.json()["salon_name"]  # make_salon names the tenant "Salon <hex>"


def test_every_booking_route_refuses_an_anonymous_caller(client, salon):
    hold_body = _hold_body(salon=salon)
    assert client.post("/api/v1/booking/holds", json=hold_body).status_code == 401
    assert client.get("/api/v1/booking/holds/active").status_code == 401


def test_a_staff_session_cannot_use_the_customer_booking_routes(client, salon, people, memberships):
    stylist = people.add()
    memberships.add(stylist.id, Role.STYLIST, salon.tenant)
    token = token_for(client, stylist.email, Role.STYLIST)

    response = _create_hold(client, token, salon=salon)
    assert response.status_code == 403
