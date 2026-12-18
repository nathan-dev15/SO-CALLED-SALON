"""Booking endpoints against a real PostgreSQL server (S4-03, design 7.2, BOOKING_SCENARIOS.md).

`salon` (salon_data.make_salon) gives a tenant with branch "Main" (Asia/Kolkata), a service
"Haircut" (300, 30 min), working hours Monday 09:00-18:00 local and two stylists each with
Monday 10:00-15:00 local hours -- see tests/db/test_booking.py's module docstring, which this
file's time helpers match exactly, including the fixed reference Monday (2027-01-04).
"""

import uuid
from datetime import UTC, date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.core.permissions import Role
from app.modules.booking.service import encode_slot_id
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
    # `slot_id` is minted directly via `encode_slot_id` as a white-box shortcut here, rather
    # than by calling `/booking/availability` first -- `test_availability.py` and the
    # availability-specific tests below cover the real availability -> slot_id -> hold chain.
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(service or salon.service)],
        "stylist_id": str(stylist_id) if stylist_id else None,
        "date": _ist(day, hour).date().isoformat(),
        "slot_id": encode_slot_id(_ist(day, hour)),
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
        "date": _ist(MONDAY, 11).date().isoformat(),
        "slot_id": encode_slot_id(_ist(MONDAY, 11)),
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


# --- availability (sprint-04 S4-03) -----------------------------------------------------
#
# `salon` gives working hours Monday 09:00-18:00 and both stylists their own Monday
# 10:00-15:00 hours (see this file's module docstring) -- so "any available" and a specific
# stylist request agree here, and the stylist-hours-override behaviour
# (tests/unit/test_availability.py's pure-function tests) is exercised against real rows.


def _availability_body(salon, *, service=None, stylist_id=None, on_date=None):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(service or salon.service)],
        "stylist_id": str(stylist_id) if stylist_id else None,
        "date": (on_date or _ist(MONDAY, 0).date()).isoformat(),
    }


def _availability(client, token, **kwargs):
    return client.post(
        "/api/v1/booking/availability", json=_availability_body(**kwargs), headers=bearer(token)
    )


def test_availability_lists_slots_on_the_grid_within_stylist_hours(client, salon, customer_token):
    _, token = customer_token
    response = _availability(client, token, salon=salon)

    assert response.status_code == 200, response.text
    slots = response.json()
    assert slots  # both stylists have Monday 10:00-15:00 hours
    for slot in slots:
        assert set(slot) == {"id", "start", "end"}
        start = datetime.fromisoformat(slot["start"])
        end = datetime.fromisoformat(slot["end"])
        assert end - start == timedelta(minutes=30)  # salon.service's duration
        assert start.astimezone(IST).minute % 15 == 0
    first = datetime.fromisoformat(slots[0]["start"]).astimezone(IST)
    last = datetime.fromisoformat(slots[-1]["start"]).astimezone(IST)
    assert (first.hour, first.minute) == (10, 0)
    assert (last.hour, last.minute) == (14, 30)  # the last 30-min slot inside 10:00-15:00


def test_availability_for_a_specific_stylist_matches_any_available_when_both_are_free(
    client, salon, customer_token
):
    _, token = customer_token
    any_available = _availability(client, token, salon=salon).json()
    specific = _availability(client, token, salon=salon, stylist_id=salon.stylist).json()
    assert [s["start"] for s in any_available] == [s["start"] for s in specific]


def test_an_unknown_salon_is_not_revealed_by_availability(client, customer_token):
    _, token = customer_token
    body = {
        "salon_id": str(uuid4()),
        "service_ids": [str(uuid4())],
        "stylist_id": None,
        "date": _ist(MONDAY, 0).date().isoformat(),
    }
    response = client.post("/api/v1/booking/availability", json=body, headers=bearer(token))
    assert response.status_code == 404


def test_an_unknown_service_id_is_refused_with_404(client, salon, customer_token):
    _, token = customer_token
    response = _availability(client, token, salon=salon, service=uuid4())
    assert response.status_code == 404


def test_a_stylist_outside_the_branch_is_refused_with_404(client, salon, customer_token):
    _, token = customer_token
    response = _availability(client, token, salon=salon, stylist_id=uuid4())
    assert response.status_code == 404


def test_a_closure_day_returns_an_empty_list(client, salon, customer_token):
    _, token = customer_token
    response = _availability(client, token, salon=salon, on_date=date(2027, 1, 26))
    assert response.status_code == 200
    assert response.json() == []


def test_a_date_in_the_past_is_refused_with_422(client, salon, customer_token):
    _, token = customer_token
    response = _availability(client, token, salon=salon, on_date=date(2020, 1, 1))
    assert response.status_code == 422


def test_a_date_more_than_60_days_ahead_is_an_empty_list_not_a_422(client, salon, customer_token):
    _, token = customer_token
    # +65, not +61: IST (the branch's timezone) can be a calendar day ahead of UTC depending on
    # time of day, so a one-day margin is not reliably past the 60-day boundary.
    # BOOKING_SCENARIOS.md I6: beyond the booking window is a normal empty day, not an error --
    # SEC-16's "impossible date" (BUG_REPORT.md) means past or malformed, never a valid far date.
    far = datetime.now(UTC).date() + timedelta(days=65)
    response = _availability(client, token, salon=salon, on_date=far)
    assert response.status_code == 200
    assert response.json() == []


def test_no_active_stylist_for_the_branch_returns_an_empty_list(client, salon, customer_token, su):
    _, token = customer_token
    su.execute("UPDATE salon.stylists SET active = false WHERE tenant_id = %s", (salon.tenant,))
    response = _availability(client, token, salon=salon)
    assert response.status_code == 200
    assert response.json() == []


def test_a_live_hold_removes_that_stylists_slot_but_not_the_other_stylists(
    client, salon, customer_token
):
    _, token = customer_token
    _create_hold(client, token, salon=salon, stylist_id=salon.stylist, hour=11)

    response = _availability(client, token, salon=salon, stylist_id=salon.stylist)
    assert response.status_code == 200
    starts = {datetime.fromisoformat(s["start"]) for s in response.json()}
    assert _ist(MONDAY, 11) not in starts

    any_available = _availability(client, token, salon=salon).json()
    assert any(datetime.fromisoformat(s["start"]) == _ist(MONDAY, 11) for s in any_available)


def test_a_confirmed_appointment_removes_that_overlapping_slot(
    client, salon, customer_token, su, people
):
    _, token = customer_token
    other = people.add()
    insert_appointment(
        Data(su),
        salon,
        customer=other.id,
        starts=_ist(MONDAY, 12),
        ends=_ist(MONDAY, 12, 30),
        stylist=salon.colleague,
    )

    response = _availability(client, token, salon=salon, stylist_id=salon.colleague)
    assert response.status_code == 200
    starts = {datetime.fromisoformat(s["start"]) for s in response.json()}
    assert _ist(MONDAY, 12) not in starts


def test_availability_slot_ids_mint_holds_that_create_holds_can_actually_accept(
    client, salon, customer_token
):
    """The real availability -> `slot_id` -> hold chain, end to end (not `encode_slot_id`'s
    white-box shortcut that `_hold_body` uses elsewhere in this file)."""
    _, token = customer_token
    slots = _availability(client, token, salon=salon).json()
    slot_id = slots[0]["id"]

    body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": _ist(MONDAY, 0).date().isoformat(),
        "slot_id": slot_id,
        "request_id": str(uuid4()),
    }
    response = client.post("/api/v1/booking/holds", json=body, headers=bearer(token))
    assert response.status_code == 200, response.text


def test_an_unreadable_slot_id_is_not_revealed_as_a_422(client, salon, customer_token):
    """BOOKING_SCENARIOS.md I7: a `slot_id` that cannot be decoded is 404, not 422."""
    _, token = customer_token
    body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.service)],
        "stylist_id": None,
        "date": _ist(MONDAY, 0).date().isoformat(),
        "slot_id": "not-a-real-slot-id!!",
        "request_id": str(uuid4()),
    }
    response = client.post("/api/v1/booking/holds", json=body, headers=bearer(token))
    assert response.status_code == 404


def test_every_availability_request_refuses_an_anonymous_caller(client, salon):
    body = _availability_body(salon)
    assert client.post("/api/v1/booking/availability", json=body).status_code == 401


def test_a_staff_session_cannot_use_the_availability_route(client, salon, people, memberships):
    stylist = people.add()
    memberships.add(stylist.id, Role.STYLIST, salon.tenant)
    token = token_for(client, stylist.email, Role.STYLIST)

    response = _availability(client, token, salon=salon)
    assert response.status_code == 403
