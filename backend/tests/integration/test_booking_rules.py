"""Customer booking obeys date hours, blocks and each stylist's booking rules.

Real routes, real roles and real concurrent transactions against PostgreSQL.
"""

# ruff: noqa: F811 (the fixtures imported from the neighbouring module)

import threading
from datetime import date, datetime
from uuid import uuid4

import pytest

from app.booking.slots import INDIA, instant
from app.booking.slots import slot_id as make_slot_id
from app.core.permissions import Role
from app.db.days_off import appointments_on_day
from app.db.roles import DbRole
from app.db.session import advisory_lock
from app.modules.booking import repository as repo
from app.modules.booking import service as booking_service
from app.modules.booking.stylist_day import STYLIST_LOCK, stylist_day

from .conftest import bearer, caller_headers, token_for
from .test_booking_stylist_day import (
    MONDAY,
    TEN,
    TUESDAY,
    availability,
    close,
    confirm,
    customer,  # noqa: F401 (fixture)
    headers,  # noqa: F401 (fixture)
    held_stylist,
    hold,
    in_thread,
    leave,
    refused,
    salon,  # noqa: F401 (fixture)
    wait_for_lock_waiter,
)


def ids(*minutes, day=MONDAY):
    return [make_slot_id(instant(day, minute)) for minute in minutes]


def date_hours(su, salon, start, end, *, stylist=None, day=MONDAY):
    su.execute(
        "INSERT INTO salon.stylist_date_hours"
        " (tenant_id, stylist_id, on_date, start_minute, end_minute)"
        " VALUES (%s, %s, %s, %s, %s)",
        (salon.tenant, stylist or salon.stylist, day, start, end),
    )


def block(su, salon, start, end, *, stylist=None, day=MONDAY):
    su.execute(
        "INSERT INTO salon.stylist_time_blocks"
        " (tenant_id, stylist_id, on_date, start_minute, end_minute, group_id, reason)"
        " VALUES (%s, %s, %s, %s, %s, %s, 'private')",
        (salon.tenant, stylist or salon.stylist, day, start, end, uuid4()),
    )


def rules(su, salon, *, stylist=None, interval=15, notice=60, accepts=True):
    su.execute(
        "INSERT INTO salon.stylist_booking_rules (tenant_id, stylist_id, slot_interval_minutes,"
        " advance_notice_minutes, accepts_bookings) VALUES (%s, %s, %s, %s, %s)",
        (salon.tenant, stylist or salon.stylist, interval, notice, accepts),
    )


def exclude(su, salon, *, stylist=None, service=None):
    su.execute(
        "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
        " VALUES (%s, %s, %s)",
        (salon.tenant, stylist or salon.stylist, service or salon.service),
    )


@pytest.fixture
def freeze_now(monkeypatch):
    """Freezes the booking service's `datetime.now` at an India time on MONDAY."""

    def freeze(hour, minute=0, day=MONDAY):
        moment = datetime(day.year, day.month, day.day, hour, minute, tzinfo=INDIA)

        class Frozen(datetime):
            @classmethod
            def now(cls, tz=None):
                return moment.astimezone(tz)

        monkeypatch.setattr(booking_service, "datetime", Frozen)

    return freeze


def mine(client, headers, salon):
    return availability(client, headers, salon, salon.stylist)


def hold_mine(client, headers, salon, minute, **options):
    return hold(client, headers, salon, stylist=salon.stylist, minute=minute, **options)


def test_with_no_new_rows_the_times_are_as_before(client, salon, headers):
    every_quarter = ids(*range(600, 871, 15))
    assert mine(client, headers, salon) == every_quarter
    assert availability(client, headers, salon) == every_quarter


def test_date_hours_replace_the_weekly_hours(client, su, salon, headers):
    date_hours(su, salon, 720, 780)
    assert mine(client, headers, salon) == ids(720, 735, 750)
    refused(hold_mine(client, headers, salon, TEN))
    assert hold_mine(client, headers, salon, 720).status_code == 200


def test_date_hours_open_a_weekday_that_is_otherwise_closed(client, su, salon, headers):
    refused(hold_mine(client, headers, salon, TEN, day=TUESDAY))
    date_hours(su, salon, 600, 660, day=TUESDAY)
    assert hold_mine(client, headers, salon, TEN, day=TUESDAY).status_code == 200


@pytest.mark.parametrize("shut", ["leave", "holiday"])
def test_leave_and_holidays_come_before_date_hours(client, su, salon, headers, shut):
    date_hours(su, salon, 600, 900)
    leave(su, salon, salon.stylist) if shut == "leave" else close(su, salon)
    assert mine(client, headers, salon) == []
    refused(hold_mine(client, headers, salon, TEN))


def test_a_block_is_taken_out_of_the_day(client, su, salon, headers):
    block(su, salon, 630, 840)
    assert mine(client, headers, salon) == ids(600, 840, 855, 870)
    refused(hold_mine(client, headers, salon, 615))
    assert hold_mine(client, headers, salon, 840).status_code == 200


def test_the_interval_sets_the_start_times(client, su, salon, headers):
    rules(su, salon, interval=60)
    assert mine(client, headers, salon) == ids(600, 660, 720, 780, 840)
    refused(hold_mine(client, headers, salon, 615))


def test_a_five_minute_interval_allows_a_hold_off_the_quarter_hour(client, su, salon, headers):
    refused(hold_mine(client, headers, salon, 605))
    rules(su, salon, interval=5)
    assert hold_mine(client, headers, salon, 605).status_code == 200


@pytest.mark.parametrize(("notice", "first"), [(0, 600), (60, 660), (120, 720)])
def test_the_notice_sets_the_earliest_start(client, su, salon, headers, freeze_now, notice, first):
    freeze_now(10)
    rules(su, salon, notice=notice)
    assert mine(client, headers, salon)[0] == ids(first)[0]
    if first > 600:
        refused(hold_mine(client, headers, salon, first - 15))
    assert hold_mine(client, headers, salon, first).status_code == 200


def test_a_stylist_who_is_not_accepting_is_closed(client, su, salon, headers):
    rules(su, salon, accepts=False)
    assert mine(client, headers, salon) == []
    refused(hold_mine(client, headers, salon, TEN))


def test_a_stylist_is_not_offered_for_an_excluded_service(client, su, salon, headers):
    exclude(su, salon)
    assert mine(client, headers, salon) == []
    refused(hold_mine(client, headers, salon, TEN))


@pytest.mark.parametrize(
    "change",
    [
        lambda su, salon: date_hours(su, salon, 800, 900),
        lambda su, salon: rules(su, salon, interval=60, notice=120, accepts=False),
        exclude,
    ],
    ids=["date-hours", "rules", "services"],
)
def test_a_live_hold_survives_a_change_of_hours_or_rules(client, su, salon, headers, change):
    held = hold_mine(client, headers, salon, 615).json()
    change(su, salon)
    response = confirm(client, headers, held["id"])
    assert response.status_code == 200, response.text


def test_confirm_refuses_a_block_added_after_the_hold(client, su, salon, headers):
    held = hold_mine(client, headers, salon, TEN).json()
    block(su, salon, 615, 660)
    response = confirm(client, headers, held["id"])
    refused(response)
    assert "no longer available at this time" in response.json()["error"]["message"]


def test_a_block_next_to_the_hold_does_not_stop_it(client, su, salon, headers):
    held = hold_mine(client, headers, salon, TEN).json()
    block(su, salon, 630, 660)
    assert confirm(client, headers, held["id"]).status_code == 200


def test_an_override_replaces_date_hours_in_a_preview(app, su, salon):
    date_hours(su, salon, 720, 780)

    def day(**options):
        with app.state.services.api.transaction(DbRole.TENANT, salon.owner_scope) as session:
            return stylist_day(session, salon.tenant, salon.stylist, MONDAY, **options)

    assert day().windows == [(720, 780)]
    assert day(own_hours=[(1, 840, 900)]).windows == [(840, 900)]
    assert day(own_hours=[(2, 840, 900)]).closed_reason == "closed"
    assert day(own_hours=[]).windows == [(540, 1080)]


def save_block(owner, salon):
    owner.connection().exec_driver_sql(
        "INSERT INTO salon.stylist_time_blocks"
        " (tenant_id, stylist_id, on_date, start_minute, end_minute, group_id)"
        " VALUES (%s, %s, %s, 600, 660, %s)",
        (salon.tenant, salon.stylist, MONDAY, uuid4()),
    )


def test_a_confirm_waits_for_a_block_being_saved_and_is_refused(client, app, su, salon, headers):
    held = hold_mine(client, headers, salon, TEN).json()
    db = app.state.services.api
    with db.transaction(DbRole.TENANT, salon.owner_scope) as owner:
        advisory_lock(owner, STYLIST_LOCK, salon.stylist)
        save_block(owner, salon)
        finish = in_thread(lambda: confirm(client, headers, held["id"]))
        wait_for_lock_waiter(su)
    refused(finish())


def test_a_block_saved_during_a_confirm_reports_the_booking(
    client, app, su, salon, headers, monkeypatch
):
    held = hold_mine(client, headers, salon, TEN).json()
    inside, go_on = threading.Event(), threading.Event()
    real = repo.confirm_hold

    def paused(*args, **kwargs):
        real(*args, **kwargs)
        inside.set()
        assert go_on.wait(15)

    monkeypatch.setattr(repo, "confirm_hold", paused)

    def owner_write():
        with app.state.services.api.transaction(DbRole.TENANT, salon.owner_scope) as owner:
            advisory_lock(owner, STYLIST_LOCK, salon.stylist)
            booked = appointments_on_day(owner, salon.stylist, MONDAY)
            if not booked:
                save_block(owner, salon)
            return booked

    finish_confirm = in_thread(lambda: confirm(client, headers, held["id"]))
    assert inside.wait(15)
    finish_owner = in_thread(owner_write)
    wait_for_lock_waiter(su)
    go_on.set()
    assert finish_confirm().status_code == 200
    assert finish_owner() == 1


# ---------------------------------------------------------------------------
# "Any stylist"
# ---------------------------------------------------------------------------


def second_service(su, salon):
    return su.execute(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " VALUES (%s, %s, 'Trim', 100, 15) RETURNING id",
        (salon.tenant, salon.category),
    ).fetchone()[0]


def any_stylist(client, headers, salon, services, minute=None):
    body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(service) for service in services],
        "date": str(MONDAY),
    }
    if minute is None:
        response = client.post("/api/v1/booking/availability", json=body, headers=headers)
        assert response.status_code == 200, response.text
        return [slot["id"] for slot in response.json()]
    body |= {"slot_id": ids(minute)[0], "request_id": str(uuid4())}
    return client.post("/api/v1/booking/holds", json=body, headers=headers)


def test_any_stylist_must_do_every_chosen_service(client, su, salon, headers):
    trim = second_service(su, salon)
    exclude(su, salon, stylist=salon.stylist, service=trim)
    date_hours(su, salon, 720, 780, stylist=salon.colleague)
    both = [salon.service, trim]
    assert any_stylist(client, headers, salon, both) == ids(720, 735)
    response = any_stylist(client, headers, salon, both, minute=720)
    assert response.status_code == 200, response.text
    assert held_stylist(su, response.json()["id"]) == salon.colleague
    exclude(su, salon, stylist=salon.colleague, service=salon.service)
    assert any_stylist(client, headers, salon, both) == []
    refused(any_stylist(client, headers, salon, both, minute=735))


def test_any_stylist_uses_each_ones_interval_and_notice(client, su, salon, headers, freeze_now):
    freeze_now(10)
    rules(su, salon, stylist=salon.stylist, interval=60, notice=0)  # 10:00, 11:00, ...
    rules(su, salon, stylist=salon.colleague, interval=20, notice=120)  # 12:00, 12:20, ...
    offered = any_stylist(client, headers, salon, [salon.service])
    assert offered[:4] == ids(600, 660, 720, 740)
    refused(any_stylist(client, headers, salon, [salon.service], minute=620))
    for minute, stylist in ((600, salon.stylist), (740, salon.colleague)):
        response = any_stylist(client, headers, salon, [salon.service], minute=minute)
        assert response.status_code == 200, response.text
        assert held_stylist(su, response.json()["id"]) == stylist


def test_any_stylist_passes_over_one_another_customer_holds(
    client, settings, su, salon, headers, people
):
    other = people.add()
    bff = caller_headers(settings)
    token = token_for(client, other.email, Role.CUSTOMER, headers=bff)
    first, second = sorted([salon.stylist, salon.colleague])
    taken = hold(client, {**bff, **bearer(token)}, salon, stylist=first)
    assert taken.status_code == 200, taken.text
    response = hold(client, headers, salon)
    assert response.status_code == 200, response.text
    assert held_stylist(su, response.json()["id"]) == second


# ---------------------------------------------------------------------------
# How far ahead the salon takes bookings
# ---------------------------------------------------------------------------


def window(su, salon, weeks):
    su.execute(
        "UPDATE salon.tenants SET advance_booking_weeks = %s WHERE id = %s", (weeks, salon.tenant)
    )


def test_a_date_beyond_the_window_has_no_times_and_cannot_be_held(
    client, su, salon, headers, freeze_now
):
    freeze_now(12, day=date(2026, 12, 31))  # MONDAY is in the following week
    window(su, salon, 1)
    assert mine(client, headers, salon) == []
    refused(hold_mine(client, headers, salon, TEN))
    window(su, salon, 2)
    assert mine(client, headers, salon)
    assert hold_mine(client, headers, salon, TEN).status_code == 200


def test_a_hold_survives_a_shorter_window(client, su, salon, headers, freeze_now):
    freeze_now(12, day=date(2026, 12, 31))
    held = hold_mine(client, headers, salon, TEN).json()
    window(su, salon, 1)
    freeze_now(12, day=date(2026, 12, 1))  # MONDAY is now well beyond the window
    response = confirm(client, headers, held["id"])
    assert response.status_code == 200, response.text
