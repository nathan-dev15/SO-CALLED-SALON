"""Customer booking follows each stylist's price, duration, buffer and daily limit.

Real routes, real roles and real concurrent transactions against PostgreSQL.
"""

# ruff: noqa: F811 (the fixtures imported from the neighbouring module)

import threading
import time
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.booking.slots import instant
from app.db.roles import DbRole
from app.db.session import advisory_lock
from app.modules.booking import repository as repo
from app.modules.booking.stylist_day import CAPACITY_LOCK, STYLIST_LOCK, StylistDay

from .conftest import bearer, caller_headers, token_for
from .test_booking_stylist_day import (
    MONDAY,
    TEN,
    confirm,
    customer,  # noqa: F401 (fixture)
    headers,  # noqa: F401 (fixture)
    held_stylist,
    hold,
    in_thread,
    refused,
    salon,  # noqa: F401 (fixture)
)


def terms(su, salon, stylist=None, *, price=None, duration=None, buffer=0):
    su.execute(
        "INSERT INTO salon.stylist_service_terms"
        " (tenant_id, stylist_id, service_id, price, duration_minutes, buffer_minutes)"
        " VALUES (%s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (tenant_id, stylist_id, service_id) DO UPDATE SET price = excluded.price,"
        " duration_minutes = excluded.duration_minutes, buffer_minutes = excluded.buffer_minutes",
        (salon.tenant, stylist or salon.stylist, salon.service, price, duration, buffer),
    )


def limit(su, salon, most, stylist=None):
    su.execute(
        "INSERT INTO salon.stylist_daily_limits (tenant_id, stylist_id, daily_limit)"
        " VALUES (%s, %s, %s)",
        (salon.tenant, stylist or salon.stylist, most),
    )


def times(client, headers, salon, stylist=None, **extra):
    """Offered starts as {minute of MONDAY: (length in minutes, total)}."""
    response = client.post(
        "/api/v1/booking/availability",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(stylist) if stylist else None,
            "date": str(MONDAY),
            **extra,
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    found = {}
    for slot in response.json():
        start, end = (datetime.fromisoformat(slot[key]) for key in ("start", "end"))
        minute = int((start - instant(MONDAY, 0)).total_seconds() // 60)
        assert minute not in found, "a time is listed once"
        found[minute] = (int((end - start).total_seconds() // 60), Decimal(slot["total"]))
    return found


def listed_dates(client, headers, salon, stylist=None):
    response = client.post(
        "/api/v1/booking/available-dates",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(stylist) if stylist else None,
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()["dates"]


def stored(su, table, key):
    """(minutes, buffer, total, minutes the claim keeps the stylist) of a hold or appointment."""
    column = "hold_id" if table == "holds" else "appointment_id"
    return su.execute(
        f"SELECT (extract(epoch FROM b.ends_at - b.starts_at) / 60)::int, b.buffer_minutes,"
        f" b.total, (extract(epoch FROM upper(c.during) - lower(c.during)) / 60)::int"
        f" FROM booking.{table} b JOIN booking.stylist_claims c ON c.{column} = b.id"
        f" WHERE b.id = %s",
        (key,),
    ).fetchone()


def hold_mine(client, headers, salon, minute=TEN, **options):
    return hold(client, headers, salon, stylist=salon.stylist, minute=minute, **options)


def held(response):
    assert response.status_code == 200, response.text
    return response.json()


def booked(client, headers, salon, minute=TEN, **options):
    found = held(hold_mine(client, headers, salon, minute, **options))
    response = confirm(client, headers, found["id"])
    assert response.status_code == 200, response.text
    return response.json()["id"]


@pytest.fixture
def other(client, settings, people):
    """A second customer's headers."""
    person = people.add()
    bff = caller_headers(settings)
    return {**bff, **bearer(token_for(client, person.email, "CUSTOMER", headers=bff))}


# -- Terms ---------------------------------------------------------------------


def test_with_nothing_saved_a_time_carries_the_services_price(client, salon, headers):
    assert times(client, headers, salon, salon.stylist)[TEN] == (30, Decimal(300))


def test_a_hold_and_its_appointment_keep_the_stylists_terms(client, su, salon, headers):
    terms(su, salon, price=450, duration=45, buffer=15)
    assert times(client, headers, salon, salon.stylist)[TEN] == (45, Decimal(450))

    found = held(hold_mine(client, headers, salon))
    assert Decimal(found["total"]) == 450
    assert stored(su, "holds", found["id"]) == (45, 15, Decimal(450), 60)
    item = su.execute(
        "SELECT price, duration_minutes FROM booking.hold_items WHERE hold_id = %s", (found["id"],)
    ).fetchone()
    assert item == (Decimal(450), 45)

    # Changed after the hold: neither the hold nor the appointment moves.
    terms(su, salon, price=999, duration=90, buffer=60)
    limit(su, salon, 1)
    appointment = confirm(client, headers, found["id"])
    assert appointment.status_code == 200, appointment.text
    assert Decimal(appointment.json()["total"]) == 450
    assert stored(su, "appointments", appointment.json()["id"]) == (45, 15, Decimal(450), 60)


def test_any_stylist_shows_the_terms_of_the_one_a_hold_would_pick(
    client, su, salon, headers, other
):
    first, second = sorted([salon.stylist, salon.colleague])
    terms(su, salon, first, price=400, duration=60)
    terms(su, salon, second, price=200, duration=15)
    offered = times(client, headers, salon)
    assert offered[TEN] == (60, Decimal(400))
    assert offered[885] == (15, Decimal(200))  # only the short one still fits

    held(hold(client, other, salon, stylist=first))
    assert times(client, headers, salon)[TEN] == (15, Decimal(200))
    found = held(hold(client, headers, salon))
    assert held_stylist(su, found["id"]) == second
    assert Decimal(found["total"]) == 200
    assert stored(su, "holds", found["id"])[0] == 15


def test_a_move_that_keeps_the_services_keeps_the_total(client, su, salon, headers):
    appointment = booked(client, headers, salon)
    terms(su, salon, price=999, buffer=15)
    moved = {"reschedule_id": appointment}
    assert times(client, headers, salon, salon.stylist, **moved)[720] == (30, Decimal(300))

    response = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(salon.stylist),
            "date": str(MONDAY),
            "slot_id": instant(MONDAY, 720).strftime("%Y%m%dT%H%MZ"),
            "request_id": str(uuid4()),
            "reschedule_id": appointment,
        },
        headers=headers,
    )
    assert Decimal(held(response)["total"]) == 300
    assert confirm(client, headers, response.json()["id"]).status_code == 200
    assert stored(su, "appointments", appointment) == (30, 15, Decimal(300), 45)


# -- Buffer --------------------------------------------------------------------


def test_the_buffer_keeps_the_stylist_free_on_both_sides(client, su, salon, headers, other):
    terms(su, salon, buffer=15)
    booked(client, headers, salon, 660)  # 11:00-11:30, kept to 11:45
    offered = times(client, other, salon, salon.stylist)
    assert 615 in offered and 705 in offered
    assert not {630, 645, 660, 675, 690} & set(offered)  # 10:30 would run its buffer into it
    refused(hold_mine(client, other, salon, 630))
    refused(hold_mine(client, other, salon, 690))
    assert hold_mine(client, other, salon, 705).status_code == 200


def test_the_buffer_may_run_past_closing(client, su, salon, headers):
    terms(su, salon, buffer=120)
    assert 870 in times(client, headers, salon, salon.stylist)
    found = held(hold_mine(client, headers, salon, 870))
    assert stored(su, "holds", found["id"]) == (30, 120, Decimal(300), 150)


def test_a_claim_that_wins_the_race_answers_slot_unavailable(
    client, su, salon, headers, other, monkeypatch
):
    held(hold_mine(client, headers, salon))
    monkeypatch.setattr(StylistDay, "takes", lambda *args, **options: True)
    refused(hold_mine(client, other, salon))


# -- Daily limit ---------------------------------------------------------------


def test_a_day_at_the_limit_offers_nothing(client, su, salon, headers, other):
    limit(su, salon, 1)
    booked(client, headers, salon)
    assert times(client, other, salon, salon.stylist) == {}
    assert str(MONDAY) not in listed_dates(client, other, salon, salon.stylist)
    refused(hold_mine(client, other, salon, 720))
    # "Any stylist" goes on to the colleague.
    found = held(hold(client, other, salon, minute=720))
    assert held_stylist(su, found["id"]) == salon.colleague


def test_another_customers_hold_takes_a_place_the_callers_own_does_not(
    client, su, salon, headers, other
):
    limit(su, salon, 1)
    held(hold_mine(client, headers, salon))
    assert times(client, headers, salon, salon.stylist)
    assert times(client, other, salon, salon.stylist) == {}
    held(hold_mine(client, headers, salon, 720))  # replaces the first
    refused(hold_mine(client, other, salon, 780))


def test_the_appointment_being_moved_is_not_counted(client, su, salon, headers):
    limit(su, salon, 1)
    appointment = booked(client, headers, salon)
    assert times(client, headers, salon, salon.stylist) == {}
    assert times(client, headers, salon, salon.stylist, reschedule_id=appointment)


# -- Races ---------------------------------------------------------------------


def wait_for_waiter(su):
    for _ in range(300):
        if su.execute("SELECT count(*) FROM pg_locks WHERE NOT granted").fetchone()[0]:
            return
        time.sleep(0.05)
    raise AssertionError("nothing is waiting for a lock")


def pause_after(monkeypatch, name):
    """The first call of `repo.<name>` stops, its transaction open, until told to go on."""
    inside, go_on = threading.Event(), threading.Event()
    real = getattr(repo, name)

    def paused(*args, **kwargs):
        real(*args, **kwargs)
        if not inside.is_set():
            inside.set()
            assert go_on.wait(20)

    monkeypatch.setattr(repo, name, paused)
    return inside, go_on


def test_the_last_place_of_a_day_is_taken_once(client, su, salon, headers, other, monkeypatch):
    limit(su, salon, 1)
    inside, go_on = pause_after(monkeypatch, "insert_stylist_claim_for_hold")
    first = in_thread(lambda: hold_mine(client, headers, salon, TEN))
    assert inside.wait(20)
    second = in_thread(lambda: hold_mine(client, other, salon, 720))  # another time
    wait_for_waiter(su)
    go_on.set()
    assert first().status_code == 200
    refused(second())


def test_two_bookings_cannot_share_a_buffer(client, su, salon, headers, other, monkeypatch):
    terms(su, salon, buffer=15)
    inside, go_on = pause_after(monkeypatch, "insert_stylist_claim_for_hold")
    first = in_thread(lambda: hold_mine(client, headers, salon, TEN))
    assert inside.wait(20)
    second = in_thread(lambda: hold_mine(client, other, salon, 630))  # back to back
    wait_for_waiter(su)
    go_on.set()
    assert first().status_code == 200
    refused(second())


def test_a_hold_cannot_expire_and_still_be_confirmed_past_the_limit(
    client, app, su, salon, headers
):
    limit(su, salon, 1)
    found = held(hold_mine(client, headers, salon))
    with app.state.services.api.transaction(DbRole.TENANT, salon.owner_scope) as holder:
        advisory_lock(holder, CAPACITY_LOCK, salon.stylist)  # stands for a booker counting
        finish = in_thread(lambda: confirm(client, headers, found["id"]))
        wait_for_waiter(su)
        su.execute(
            "UPDATE booking.holds SET expires_at = %s WHERE id = %s",
            (datetime.now(UTC), found["id"]),
        )
    response = finish()
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "hold_expired"


def test_an_owner_save_waits_for_a_confirm_and_a_hold_then_reads_it(
    client, app, su, salon, headers, other, monkeypatch
):
    found = held(hold_mine(client, headers, salon))
    inside, go_on = pause_after(monkeypatch, "confirm_hold")
    confirming = in_thread(lambda: confirm(client, headers, found["id"]))
    assert inside.wait(20)

    def owner_save():
        with app.state.services.api.transaction(DbRole.TENANT, salon.owner_scope) as owner:
            advisory_lock(owner, STYLIST_LOCK, salon.stylist)
            owner.connection().exec_driver_sql(
                "INSERT INTO salon.stylist_service_terms"
                " (tenant_id, stylist_id, service_id, price) VALUES (%s, %s, %s, 500)",
                (salon.tenant, salon.stylist, salon.service),
            )

    saving = in_thread(owner_save)
    wait_for_waiter(su)
    holding = in_thread(lambda: hold_mine(client, other, salon, 720))
    go_on.set()
    assert confirming().status_code == 200
    saving()
    assert Decimal(held(holding())["total"]) in (Decimal(300), Decimal(500))
    assert stored(su, "appointments", confirming().json()["id"])[2] == 300
    assert Decimal(held(hold_mine(client, other, salon, 780))["total"]) == 500
