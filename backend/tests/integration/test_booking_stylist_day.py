"""Customer booking obeys stylist leave, salon closures and the ends of a stylist's windows.

Real routes, real roles and real concurrent transactions against PostgreSQL.
"""

import threading
import time
from datetime import date
from uuid import uuid4

import pytest

from app.booking.slots import instant
from app.booking.slots import slot_id as make_slot_id
from app.core.permissions import Role
from app.db.days_off import appointments_on_day
from app.db.roles import DbRole
from app.db.session import advisory_lock
from app.modules.booking import repository as repo
from app.modules.booking.stylist_day import stylist_day
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import bearer, caller_headers, token_for

MONDAY = date(2027, 1, 4)  # the fixture's stylists work Mondays 10:00-15:00 India time
TUESDAY = date(2027, 1, 5)
TEN = 10 * 60


@pytest.fixture
def salon(su):
    made = make_salon(Data(su))
    yield made
    # A hold left active would expire later and be counted by the cleanup worker's tests.
    su.execute(
        "DELETE FROM booking.stylist_claims WHERE tenant_id = %s AND hold_id IS NOT NULL",
        (made.tenant,),
    )
    su.execute(
        "UPDATE booking.holds SET status = 'released' WHERE tenant_id = %s AND status = 'active'",
        (made.tenant,),
    )


@pytest.fixture
def customer(people):
    return people.add()


@pytest.fixture
def headers(client, settings, customer):
    bff = caller_headers(settings)
    token = token_for(client, customer.email, Role.CUSTOMER, headers=bff)
    return {**bff, **bearer(token)}


def leave(su, salon, stylist, day=MONDAY):
    su.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date) VALUES (%s, %s, %s)",
        (salon.tenant, stylist, day),
    )


def close(su, salon, day=MONDAY):
    su.execute(
        "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, 'Shut')",
        (salon.tenant, day),
    )


def availability(client, headers, salon, stylist=None):
    response = client.post(
        "/api/v1/booking/availability",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(stylist) if stylist else None,
            "date": str(MONDAY),
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return [slot["id"] for slot in response.json()]


def hold(client, headers, salon, *, stylist=None, minute=TEN, day=MONDAY, date_sent=None):
    return client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(stylist) if stylist else None,
            "date": str(date_sent or day),
            "slot_id": make_slot_id(instant(day, minute)),
            "request_id": str(uuid4()),
        },
        headers=headers,
    )


def confirm(client, headers, hold_id, request_id=None):
    return client.post(
        "/api/v1/booking/confirm",
        json={"hold_id": hold_id, "request_id": str(request_id or uuid4())},
        headers=headers,
    )


def held_stylist(su, hold_id):
    return su.execute("SELECT stylist_id FROM booking.holds WHERE id = %s", (hold_id,)).fetchone()[
        0
    ]


def refused(response):
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "slot_unavailable", response.text


# ---------------------------------------------------------------------------
# Availability
# ---------------------------------------------------------------------------


def test_availability_offers_nothing_for_a_stylist_on_leave(client, su, salon, headers):
    assert availability(client, headers, salon, salon.stylist)
    leave(su, salon, salon.stylist)
    assert availability(client, headers, salon, salon.stylist) == []
    assert availability(client, headers, salon)  # the colleague still works
    leave(su, salon, salon.colleague)
    assert availability(client, headers, salon) == []


def test_availability_offers_nothing_on_a_closure(client, su, salon, headers):
    close(su, salon)
    assert availability(client, headers, salon) == []


# ---------------------------------------------------------------------------
# Hold
# ---------------------------------------------------------------------------


def test_a_hold_refuses_a_named_stylist_on_leave(client, su, salon, headers):
    leave(su, salon, salon.stylist)
    refused(hold(client, headers, salon, stylist=salon.stylist))


def test_any_stylist_skips_the_one_on_leave(client, su, salon, headers):
    first, second = sorted([salon.stylist, salon.colleague])
    leave(su, salon, first)
    response = hold(client, headers, salon)
    assert response.status_code == 200, response.text
    assert held_stylist(su, response.json()["id"]) == second
    leave(su, salon, second)
    refused(hold(client, headers, salon))


@pytest.mark.parametrize("named", [True, False])
def test_a_hold_refuses_a_closure(client, su, salon, headers, named):
    close(su, salon)
    refused(hold(client, headers, salon, stylist=salon.stylist if named else None))


@pytest.mark.parametrize("named", [True, False])
@pytest.mark.parametrize(
    "minute",
    [9 * 60 + 45, 14 * 60 + 45, 16 * 60],
    ids=["starts-before", "runs-past-the-end", "outside"],
)
def test_a_hold_needs_the_whole_service_inside_a_window(client, salon, headers, named, minute):
    refused(hold(client, headers, salon, stylist=salon.stylist if named else None, minute=minute))


def test_a_hold_may_end_exactly_when_the_window_ends(client, salon, headers):
    response = hold(client, headers, salon, stylist=salon.stylist, minute=14 * 60 + 30)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("named", [True, False])
def test_a_hold_refuses_a_service_that_runs_into_a_break(client, su, salon, headers, named):
    su.execute("DELETE FROM salon.stylist_hours WHERE tenant_id = %s", (salon.tenant,))
    for stylist in (salon.stylist, salon.colleague):
        for start, end in ((600, 780), (840, 900)):
            su.execute(
                "INSERT INTO salon.stylist_hours"
                " (tenant_id, stylist_id, weekday, start_minute, end_minute)"
                " VALUES (%s, %s, 1, %s, %s)",
                (salon.tenant, stylist, start, end),
            )
    refused(hold(client, headers, salon, stylist=salon.stylist if named else None, minute=765))


def test_a_hold_judges_the_day_of_the_slot_not_the_date_sent(client, salon, headers):
    refused(hold(client, headers, salon, day=TUESDAY, date_sent=MONDAY))


# ---------------------------------------------------------------------------
# Confirm
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("change", ["leave", "closure"])
def test_confirm_refuses_leave_or_closure_added_after_the_hold(client, su, salon, headers, change):
    held = hold(client, headers, salon, stylist=salon.stylist).json()
    if change == "leave":
        leave(su, salon, salon.stylist)
    else:
        close(su, salon)
    response = confirm(client, headers, held["id"])
    refused(response)
    said = "salon is closed" if change == "closure" else "stylist is no longer available"
    assert said in response.json()["error"]["message"]
    count = su.execute(
        "SELECT count(*) FROM booking.appointments WHERE tenant_id = %s", (salon.tenant,)
    ).fetchone()[0]
    assert count == 0


def test_confirm_keeps_a_hold_whose_hours_changed(client, su, salon, headers):
    """G10: a change to opening or stylist hours does not cancel a live hold."""
    held = hold(client, headers, salon, stylist=salon.stylist).json()
    su.execute(
        "UPDATE salon.stylist_hours SET start_minute = 780 WHERE tenant_id = %s", (salon.tenant,)
    )
    response = confirm(client, headers, held["id"])
    assert response.status_code == 200, response.text


def test_a_repeated_confirm_still_answers_after_leave_is_added(client, su, salon, headers):
    held = hold(client, headers, salon, stylist=salon.stylist).json()
    request_id = uuid4()
    first = confirm(client, headers, held["id"], request_id)
    assert first.status_code == 200, first.text
    leave(su, salon, salon.stylist)
    again = confirm(client, headers, held["id"], request_id)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == first.json()["id"]


def test_a_refused_reschedule_leaves_the_appointment_where_it_was(client, su, salon, headers):
    held = hold(client, headers, salon, stylist=salon.stylist).json()
    first = confirm(client, headers, held["id"])
    appointment_id = first.json()["id"]
    moved = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(salon.stylist),
            "date": str(MONDAY),
            "slot_id": make_slot_id(instant(MONDAY, 12 * 60)),
            "request_id": str(uuid4()),
            "reschedule_id": appointment_id,
        },
        headers=headers,
    )
    assert moved.status_code == 200, moved.text
    leave(su, salon, salon.stylist)
    refused(confirm(client, headers, moved.json()["id"]))
    starts_at = su.execute(
        "SELECT starts_at FROM booking.appointments WHERE id = %s", (appointment_id,)
    ).fetchone()[0]
    assert starts_at == instant(MONDAY, TEN)


# ---------------------------------------------------------------------------
# The shared helper
# ---------------------------------------------------------------------------


def test_stylist_day_names_why_a_day_is_closed(app, su, salon):
    def day(on=MONDAY, **options):
        with app.state.services.api.transaction(DbRole.TENANT, salon.owner_scope) as session:
            return stylist_day(session, salon.tenant, salon.stylist, on, **options)

    assert (day().windows, day().closed_reason) == ([(600, 900)], None)
    assert day(TUESDAY).closed_reason == "closed"
    # Proposed hours replace the stored ones; no rows means the salon's hours.
    assert day(own_hours=[(1, 720, 780)]).windows == [(720, 780)]
    assert day(own_hours=[]).windows == [(540, 1080)]
    leave(su, salon, salon.stylist)
    assert (day().windows, day().closed_reason) == ([], "leave")
    close(su, salon)
    assert day().closed_reason == "holiday"


# ---------------------------------------------------------------------------
# Races with the owner's writes, on real concurrent connections
# ---------------------------------------------------------------------------


def wait_for_lock_waiter(su):
    for _ in range(200):
        waiting = su.execute(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
        ).fetchone()[0]
        if waiting:
            return
        time.sleep(0.05)
    raise AssertionError("nothing is waiting for the stylist lock")


def in_thread(work):
    result = {}

    def run():
        try:
            result["value"] = work()
        except BaseException as error:  # handed back to the test thread
            result["error"] = error

    thread = threading.Thread(target=run, daemon=True)
    thread.start()

    def finish():
        thread.join(15)
        assert not thread.is_alive(), "the thread is still blocked"
        if "error" in result:
            raise result["error"]
        return result["value"]

    return finish


@pytest.mark.parametrize("step", ["hold", "confirm"])
def test_booking_waits_for_an_owner_write_and_then_sees_it(client, app, su, salon, headers, step):
    if step == "confirm":
        held = hold(client, headers, salon, stylist=salon.stylist).json()
    db = app.state.services.api
    with db.transaction(DbRole.TENANT, salon.owner_scope) as owner:
        advisory_lock(owner, "stylist", salon.stylist)
        owner.connection().exec_driver_sql(
            "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
            " VALUES (%s, %s, %s)",
            (salon.tenant, salon.stylist, MONDAY),
        )
        if step == "hold":
            finish = in_thread(lambda: hold(client, headers, salon, stylist=salon.stylist))
        else:
            finish = in_thread(lambda: confirm(client, headers, held["id"]))
        wait_for_lock_waiter(su)  # blocked while the leave is not yet committed
    refused(finish())


def test_leave_saved_during_a_confirm_reports_the_booking(
    client, app, su, salon, headers, monkeypatch
):
    held = hold(client, headers, salon, stylist=salon.stylist).json()
    inside, go_on = threading.Event(), threading.Event()
    real = repo.confirm_hold

    def paused(*args, **kwargs):
        real(*args, **kwargs)
        inside.set()
        assert go_on.wait(15)

    monkeypatch.setattr(repo, "confirm_hold", paused)

    def owner_write():
        db = app.state.services.api
        with db.transaction(DbRole.TENANT, salon.owner_scope) as owner:
            advisory_lock(owner, "stylist", salon.stylist)
            booked = appointments_on_day(owner, salon.stylist, MONDAY)
            if not booked:  # an owner write saves leave only over a free day
                owner.connection().exec_driver_sql(
                    "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
                    " VALUES (%s, %s, %s)",
                    (salon.tenant, salon.stylist, MONDAY),
                )
            return booked

    finish_confirm = in_thread(lambda: confirm(client, headers, held["id"]))
    assert inside.wait(15)
    finish_owner = in_thread(owner_write)
    wait_for_lock_waiter(su)
    go_on.set()
    assert finish_confirm().status_code == 200
    assert finish_owner() == 1  # the save sees the booking and does not add leave
    saved = su.execute(
        "SELECT count(*) FROM salon.stylist_days_off WHERE tenant_id = %s", (salon.tenant,)
    ).fetchone()[0]
    assert saved == 0
