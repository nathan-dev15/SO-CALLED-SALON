"""The booking check on the salon's working hours and holidays.

Contract: docs/superpowers/specs/2026-12-31-advance-booking-design.md, "Booking check on salon
Working hours and Holidays". Real routes, real roles and real concurrent transactions.
"""

# ruff: noqa: F811 (the fixtures imported from the neighbouring modules)

import threading
from datetime import datetime, timedelta

import pytest

from app.booking.slots import INDIA, instant
from app.core.permissions import Role
from app.db.roles import DbRole
from app.db.session import advisory_lock
from app.modules.availability import repository
from app.modules.booking import repository as booking_repo
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import People
from .test_booking_stylist_day import (
    confirm,
    headers,  # noqa: F401 (fixture)
    hold,
    in_thread,
    refused,
    salon,  # noqa: F401 (fixture)
    wait_for_lock_waiter,
)
from .test_owner_availability import _book, _sign_in

HOURS = "/api/v1/partner/working-hours"
HOLIDAYS = "/api/v1/partner/holidays"
TODAY = datetime.now(INDIA).date()
# make_salon: the salon opens Mondays 09:00-18:00, both stylists work Mondays 10:00-15:00.
MONDAY = TODAY + timedelta(days=7 + (7 - TODAY.weekday()) % 7)
NEXT_MONDAY = MONDAY + timedelta(days=7)
TEN, FOUR_PM, SEVEN_PM = 600, 960, 1140


@pytest.fixture
def data(su) -> Data:
    return Data(su)


@pytest.fixture
def customer(su):
    return People(su).add(name="Alice Smith")


@pytest.fixture
def owner(client, settings, su, salon):
    return _sign_in(client, settings, su, salon.owner, Role.TENANT_ADMIN)


@pytest.fixture
def on_salon_hours(su, salon):
    """The colleague has no hours of their own, so the salon's apply to them."""
    su.execute("DELETE FROM salon.stylist_hours WHERE stylist_id = %s", (salon.colleague,))
    su.execute(
        "UPDATE salon.stylists SET display_name = 'Meena' WHERE id = %s", (salon.colleague,)
    )
    return salon.colleague


def change_hours(client, owner, salon, start="09:00", end="12:00", day="Monday"):
    return client.patch(
        HOURS,
        json={
            "id": str(salon.working_hours),
            "values": {"day": day, "start": start, "end": end},
        },
        headers=owner,
    )


def add_hours(client, owner, start, end, day="Monday"):
    return client.post(
        HOURS, json={"values": {"day": day, "start": start, "end": end}}, headers=owner
    )


def add_holiday(client, owner, day=MONDAY, name="Pongal"):
    return client.post(
        HOLIDAYS, json={"values": {"name": name, "date": day.isoformat()}}, headers=owner
    )


def move_holiday(client, owner, holiday_id, day, name="Holiday"):
    return client.patch(
        HOLIDAYS,
        json={"id": str(holiday_id), "values": {"name": name, "date": day.isoformat()}},
        headers=owner,
    )


def stored_hours(su, salon):
    return su.execute(
        "SELECT weekday, start_minute, end_minute FROM salon.working_hours"
        " WHERE tenant_id = %s ORDER BY 1, 2",
        (salon.tenant,),
    ).fetchall()


def holidays(su, salon, day=MONDAY):
    return su.execute(
        "SELECT count(*) FROM salon.closures WHERE tenant_id = %s AND on_date = %s",
        (salon.tenant, day),
    ).fetchone()[0]


def events(su, salon):
    return su.execute(
        "SELECT action, changes FROM audit.events WHERE tenant_id = %s"
        " AND (action LIKE 'working_hours%%' OR action LIKE 'holiday%%') ORDER BY occurred_at",
        (salon.tenant,),
    ).fetchall()


def clash(response, total=1):
    assert response.status_code == 409, response.text
    error = response.json()["error"]
    assert error["code"] == "booking_conflict", response.text
    assert error["message"] and error["request_id"] is not None
    assert error["total"] == total
    return error["conflicts"]


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()["rows"][0]


# ---------------------------------------------------------------------------
# Working hours
# ---------------------------------------------------------------------------


def test_shorter_hours_are_refused_with_the_booking_in_the_way(
    client, su, data, salon, owner, customer, on_salon_hours
):
    booking = _book(data, salon, customer.id, MONDAY, FOUR_PM, stylist=on_salon_hours)

    [conflict] = clash(change_hours(client, owner, salon))

    assert conflict == {
        "id": str(booking),
        "customer_name": "Alice Smith",
        "stylist_name": "Meena",
        "starts_at": conflict["starts_at"],
        "ends_at": conflict["ends_at"],
    }
    assert datetime.fromisoformat(conflict["starts_at"]) == instant(MONDAY, FOUR_PM)
    assert datetime.fromisoformat(conflict["ends_at"]) == instant(MONDAY, FOUR_PM + 30)
    assert stored_hours(su, salon) == [(1, 540, 1080)]
    assert events(su, salon) == []


def test_moving_the_hours_to_another_day_is_refused(
    client, data, salon, owner, customer, on_salon_hours
):
    _book(data, salon, customer.id, MONDAY, TEN, stylist=on_salon_hours)
    clash(change_hours(client, owner, salon, "09:00", "18:00", day="Tuesday"))


def test_hours_that_still_fit_are_saved_and_logged(
    client, su, data, salon, owner, customer, on_salon_hours
):
    _book(data, salon, customer.id, MONDAY, TEN, stylist=on_salon_hours)

    ok(change_hours(client, owner, salon, "10:00", "17:00"))

    assert stored_hours(su, salon) == [(1, 600, 1020)]
    assert events(su, salon) == [
        (
            "working_hours.updated",
            {
                "before": {"day": "Monday", "start": "09:00", "end": "18:00"},
                "after": {"day": "Monday", "start": "10:00", "end": "17:00"},
            },
        )
    ]


def test_new_hours_are_saved_and_logged(client, su, data, salon, owner, customer, on_salon_hours):
    _book(data, salon, customer.id, MONDAY, TEN, stylist=on_salon_hours)

    ok(add_hours(client, owner, "19:00", "20:00"), 201)

    assert events(su, salon) == [
        (
            "working_hours.created",
            {"before": None, "after": {"day": "Monday", "start": "19:00", "end": "20:00"}},
        )
    ]


def test_a_stylist_with_own_hours_is_not_affected(
    client, data, salon, owner, customer, on_salon_hours
):
    _book(data, salon, customer.id, MONDAY, TEN, stylist=salon.stylist)
    ok(change_hours(client, owner, salon, "17:00", "18:00"))


def test_a_date_with_its_own_hours_is_not_affected(
    client, su, data, salon, owner, customer, on_salon_hours
):
    su.execute(
        "INSERT INTO salon.stylist_date_hours"
        " (tenant_id, stylist_id, on_date, start_minute, end_minute)"
        " VALUES (%s, %s, %s, 600, 1020)",
        (salon.tenant, on_salon_hours, MONDAY),
    )
    _book(data, salon, customer.id, MONDAY, FOUR_PM, stylist=on_salon_hours)
    ok(change_hours(client, owner, salon))


def test_bookings_that_are_not_standing_never_block(
    client, data, salon, owner, customer, on_salon_hours
):
    who = {"stylist": on_salon_hours}
    _book(data, salon, customer.id, MONDAY, SEVEN_PM, **who)  # already outside the hours
    _book(data, salon, customer.id, MONDAY, FOUR_PM, status="cancelled", **who)
    _book(data, salon, customer.id, TODAY - timedelta(days=TODAY.weekday() + 7), FOUR_PM, **who)
    ok(change_hours(client, owner, salon))


def test_only_the_first_twenty_conflicts_are_listed(
    client, data, salon, owner, customer, on_salon_hours
):
    made = [
        _book(data, salon, customer.id, MONDAY, 780 + 10 * n, 10, stylist=on_salon_hours)
        for n in range(22)
    ]
    conflicts = clash(change_hours(client, owner, salon), total=22)
    assert [c["id"] for c in conflicts] == [str(booking) for booking in made[:20]]


def test_the_same_hours_again_change_nothing(
    client, su, data, salon, owner, customer, on_salon_hours
):
    # A booking outside the hours does not turn a repeat into a refusal.
    _book(data, salon, customer.id, MONDAY, SEVEN_PM, stylist=on_salon_hours)

    row = ok(change_hours(client, owner, salon, "09:00", "18:00"))
    assert row["id"] == str(salon.working_hours)
    assert ok(add_hours(client, owner, "09:00", "18:00"), 201)["id"] == str(salon.working_hours)

    assert stored_hours(su, salon) == [(1, 540, 1080)]
    assert events(su, salon) == []


def test_overlapping_hours_stay_a_conflict(client, owner):
    response = add_hours(client, owner, "10:00", "18:00")
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "conflict"
    assert set(response.json()["error"]) == {"code", "message", "request_id"}


def test_another_salon_is_out_of_reach(
    client, su, data, salon, owner, customer, on_salon_hours
):
    other = make_salon(data)
    _book(data, other, customer.id, MONDAY, FOUR_PM)
    ok(change_hours(client, owner, salon))
    for response in (
        client.patch(
            HOURS,
            json={"id": str(other.working_hours), "values": {"end": "12:00"}},
            headers=owner,
        ),
        move_holiday(client, owner, other.closure, MONDAY),
    ):
        assert response.status_code == 404, response.text
    assert stored_hours(su, other) == [(1, 540, 1080)]


# ---------------------------------------------------------------------------
# Holidays
# ---------------------------------------------------------------------------


def test_a_holiday_over_bookings_is_refused_for_every_stylist(
    client, su, data, salon, owner, customer, on_salon_hours
):
    first = _book(data, salon, customer.id, MONDAY, TEN, stylist=salon.stylist)
    second = _book(data, salon, customer.id, MONDAY, FOUR_PM, stylist=on_salon_hours)

    conflicts = clash(add_holiday(client, owner), total=2)

    assert [c["id"] for c in conflicts] == [str(first), str(second)]
    assert [c["stylist_name"] for c in conflicts] == ["Test Stylist", "Meena"]
    assert holidays(su, salon) == 0
    assert events(su, salon) == []


def test_a_deactivated_stylists_booking_still_blocks_a_holiday(
    client, su, data, salon, owner, customer
):
    _book(data, salon, customer.id, MONDAY, TEN)
    su.execute("UPDATE salon.stylists SET active = false WHERE id = %s", (salon.stylist,))
    clash(add_holiday(client, owner))


def test_a_holiday_over_a_booking_that_already_does_not_fit_is_saved(
    client, su, data, salon, owner, customer
):
    _book(data, salon, customer.id, MONDAY, SEVEN_PM)

    row = ok(add_holiday(client, owner), 201)

    assert row["values"] == {"name": "Pongal", "date": MONDAY.isoformat()}
    assert events(su, salon) == [
        ("holiday.created", {"before": None, "after": {"name": "Pongal", "date": str(MONDAY)}})
    ]


def test_moving_a_holiday_onto_a_booking_is_refused(client, su, data, salon, owner, customer):
    _book(data, salon, customer.id, MONDAY, TEN)
    clash(move_holiday(client, owner, salon.closure, MONDAY))
    assert holidays(su, salon) == 0


def test_moving_a_holiday_away_or_renaming_it_is_saved(
    client, su, data, salon, owner, customer
):
    su.execute("UPDATE salon.closures SET on_date = %s WHERE id = %s", (MONDAY, salon.closure))
    _book(data, salon, customer.id, MONDAY, TEN)  # already on a holiday

    ok(move_holiday(client, owner, salon.closure, MONDAY, name="Renamed"))
    ok(move_holiday(client, owner, salon.closure, NEXT_MONDAY, name="Renamed"))

    assert [changes for _, changes in events(su, salon)] == [
        {
            "before": {"name": "Holiday", "date": str(MONDAY)},
            "after": {"name": "Renamed", "date": str(MONDAY)},
        },
        {
            "before": {"name": "Renamed", "date": str(MONDAY)},
            "after": {"name": "Renamed", "date": str(NEXT_MONDAY)},
        },
    ]


def test_the_same_holiday_again_changes_nothing(client, su, salon, owner):
    first = ok(add_holiday(client, owner), 201)
    assert ok(add_holiday(client, owner), 201) == first
    assert ok(move_holiday(client, owner, first["id"], MONDAY, name="Pongal")) == first
    assert [action for action, _ in events(su, salon)] == ["holiday.created"]


def test_another_holiday_on_the_same_date_stays_a_conflict(client, owner):
    ok(add_holiday(client, owner), 201)
    response = add_holiday(client, owner, name="Diwali")
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "conflict"


# ---------------------------------------------------------------------------
# Races on two real connections
# ---------------------------------------------------------------------------


def pause_after(monkeypatch, module, name):
    """The first call of `module.name` waits, inside its transaction, until released."""
    inside, go_on = threading.Event(), threading.Event()
    real = getattr(module, name)

    def paused(*args, **kwargs):
        result = real(*args, **kwargs)
        inside.set()
        assert go_on.wait(15)
        return result

    monkeypatch.setattr(module, name, paused)
    return inside, go_on


@pytest.mark.parametrize("change", ["holiday", "hours"])
def test_a_save_during_a_confirm_reports_the_booking(
    client, su, salon, owner, headers, on_salon_hours, monkeypatch, change
):
    held = hold(client, headers, salon, stylist=on_salon_hours, day=MONDAY).json()
    inside, go_on = pause_after(monkeypatch, booking_repo, "confirm_hold")

    finish_confirm = in_thread(lambda: confirm(client, headers, held["id"]))
    assert inside.wait(15)
    if change == "holiday":
        finish_save = in_thread(lambda: add_holiday(client, owner))
    else:
        finish_save = in_thread(lambda: change_hours(client, owner, salon, "12:00", "18:00"))
    wait_for_lock_waiter(su)  # the save waits for the confirm
    go_on.set()

    assert finish_confirm().status_code == 200
    clash(finish_save())
    assert holidays(su, salon) == 0
    assert stored_hours(su, salon) == [(1, 540, 1080)]


def test_a_confirm_during_a_holiday_save_is_refused(
    client, su, salon, owner, headers, monkeypatch
):
    held = hold(client, headers, salon, stylist=salon.colleague, day=MONDAY).json()
    inside, go_on = pause_after(monkeypatch, repository, "add_closure")

    finish_save = in_thread(lambda: add_holiday(client, owner))
    assert inside.wait(15)
    finish_confirm = in_thread(lambda: confirm(client, headers, held["id"]))
    wait_for_lock_waiter(su)  # the confirm waits for the save
    go_on.set()

    ok(finish_save(), 201)
    refused(finish_confirm())


def test_a_save_waits_for_every_stylists_lock(client, app, su, salon, owner):
    db = app.state.services.api
    for stylist in (salon.stylist, salon.colleague):
        with db.transaction(DbRole.TENANT, salon.owner_scope) as other:
            advisory_lock(other, "stylist", stylist, shared=True)
            finish = in_thread(lambda: change_hours(client, owner, salon, "09:00", "17:00"))
            wait_for_lock_waiter(su)
        ok(finish())


@pytest.mark.parametrize(
    "write, save, action",
    [
        ("add_closure", lambda c, o, s: add_holiday(c, o), "holiday.created"),
        (
            "update_closure",
            lambda c, o, s: move_holiday(c, o, s.closure, MONDAY),
            "holiday.updated",
        ),
        ("add_period", lambda c, o, s: add_hours(c, o, "19:00", "20:00"), "working_hours.created"),
        ("update_period", lambda c, o, s: change_hours(c, o, s), "working_hours.updated"),
    ],
)
def test_two_identical_saves_make_one_change_and_one_log_entry(
    client, su, salon, owner, monkeypatch, write, save, action
):
    inside, go_on = pause_after(monkeypatch, repository, write)

    first = in_thread(lambda: save(client, owner, salon))
    assert inside.wait(15)
    second = in_thread(lambda: save(client, owner, salon))
    wait_for_lock_waiter(su)
    go_on.set()

    one, two = first(), second()
    assert one.status_code in (200, 201), one.text
    assert (two.status_code, two.json()) == (one.status_code, one.json())
    assert [name for name, _ in events(su, salon)] == [action]
