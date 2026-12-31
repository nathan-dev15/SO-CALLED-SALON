"""`/api/v1/partner/availability` against a real Postgres with the real database roles.

Contract: docs/superpowers/specs/2026-12-30-owner-availability-design.md, "Stage 1 contract".
"""

import threading
from datetime import date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.booking.slots import INDIA, instant, slot_id
from app.core.permissions import Role
from tests.db.booking_data import BASE, appointment
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import PASSWORD_HASH, People, bearer, caller_headers, token_for

URL = "/api/v1/partner/availability"
TODAY = datetime.now(INDIA).date()
# make_salon: the salon opens Mondays 09:00-18:00, both stylists work Mondays 10:00-15:00.
MONDAY = TODAY + timedelta(days=7 + (7 - TODAY.weekday()) % 7)
OWN_WEEK = [{"weekday": 1, "start_minute": 600, "end_minute": 900}]
SALON_WEEK = [{"weekday": 1, "start_minute": 540, "end_minute": 1080}]


@pytest.fixture
def data(su) -> Data:
    return Data(su)


@pytest.fixture
def salon(data):
    return make_salon(data)


@pytest.fixture
def other_salon(data):
    return make_salon(data)


@pytest.fixture
def customer(su):
    return People(su).add(name="Alice Smith")


def _sign_in(client, settings, su, user_id, role) -> dict[str, str]:
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)",
        (user_id, PASSWORD_HASH),
    )
    su.execute("UPDATE identity.users SET email_verified_at = now() WHERE id = %s", (user_id,))
    bff = caller_headers(settings)
    token = token_for(client, f"{user_id.hex}@example.test", role, headers=bff)
    return {**bff, **bearer(token)}


@pytest.fixture
def owner(client, settings, su, salon):
    return _sign_in(client, settings, su, salon.owner, Role.TENANT_ADMIN)


@pytest.fixture
def stylist(client, settings, su, salon):
    return _sign_in(client, settings, su, salon.stylist_user, Role.STYLIST)


def _book(data, salon, customer_id, day: date, minute: int, length: int = 30, **options):
    start = int((instant(day, minute) - BASE).total_seconds() // 60)
    return appointment(data, salon, customer_id, start, length, **options)


def _range(first=MONDAY, last=MONDAY):
    return {"from": first.isoformat(), "to": last.isoformat()}


def _get(client, headers, params=None):
    response = client.get(URL, params=params or _range(), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _stylist(body, stylist_id):
    return next(s for s in body["stylists"] if s["id"] == str(stylist_id))


def _version(client, headers, stylist_id) -> str:
    return _stylist(_get(client, headers), stylist_id)["version"]


def _put(client, headers, stylist_id, hours, version=None):
    version = version or _version(client, headers, stylist_id)
    return client.put(
        f"{URL}/{stylist_id}/hours",
        json={"version": version, "hours": hours},
        headers=headers,
    )


def _leave(client, headers, stylist_id, first=MONDAY, last=MONDAY, reason="Fever"):
    return client.post(
        f"{URL}/{stylist_id}/leave",
        json={**_range(first, last), "reason": reason},
        headers=headers,
    )


def _unleave(client, headers, stylist_id, first=MONDAY, last=MONDAY):
    return client.delete(f"{URL}/{stylist_id}/leave", params=_range(first, last), headers=headers)


def _check(client, headers, stylist_id, body):
    response = client.post(f"{URL}/{stylist_id}/check", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["conflicts"]


def _preview(client, headers, stylist_id, service_id, day=MONDAY, **extra):
    response = client.post(
        f"{URL}/{stylist_id}/preview",
        json={"date": day.isoformat(), "service_id": str(service_id), **extra},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


def _events(su, tenant):
    return su.execute(
        "SELECT action, entity_type, entity_id, changes, actor_user_id FROM audit.events"
        " WHERE tenant_id = %s AND action LIKE 'stylist%%' ORDER BY occurred_at, action",
        (tenant,),
    ).fetchall()


def _rows(su, stylist_id):
    return su.execute(
        "SELECT weekday, start_minute, end_minute FROM salon.stylist_hours"
        " WHERE stylist_id = %s ORDER BY 1, 2",
        (stylist_id,),
    ).fetchall()


def _days_off(su, stylist_id):
    return [
        r[0]
        for r in su.execute(
            "SELECT on_date FROM salon.stylist_days_off WHERE stylist_id = %s ORDER BY 1",
            (stylist_id,),
        ).fetchall()
    ]


# ---------------------------------------------------------------------------
# GET
# ---------------------------------------------------------------------------


def test_the_screen_data(client, su, data, salon, other_salon, owner, customer):
    su.execute("DELETE FROM salon.stylist_hours WHERE stylist_id = %s", (salon.colleague,))
    su.execute(
        "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, 'Pongal')",
        (salon.tenant, MONDAY + timedelta(days=1)),
    )
    su.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date, reason)"
        " VALUES (%s, %s, %s, 'Trip')",
        (salon.tenant, salon.stylist, MONDAY + timedelta(days=2)),
    )
    booking = _book(data, salon, customer.id, MONDAY, 660)
    _book(data, salon, customer.id, MONDAY, 720, status="cancelled")
    _book(data, other_salon, customer.id, MONDAY, 780)

    body = _get(client, owner, _range(MONDAY, MONDAY + timedelta(days=6)))

    assert set(body) == {
        "today", "now_minute", "salon_name", "branches", "services", "salon_hours",
        "closures", "stylists", "bookings", "stylists_can_edit", "advance_booking",
    }
    assert body["today"] == TODAY.isoformat()
    assert 0 <= body["now_minute"] < 1440
    assert body["branches"] == [{"id": str(salon.branch), "name": "Main"}]
    assert body["services"] == [
        {"id": str(salon.service), "name": "Haircut", "duration_minutes": 30}
    ]
    assert body["salon_hours"] == SALON_WEEK
    assert body["closures"] == [
        {"date": (MONDAY + timedelta(days=1)).isoformat(), "name": "Pongal"}
    ]
    assert {s["id"] for s in body["stylists"]} == {str(salon.stylist), str(salon.colleague)}
    mine = _stylist(body, salon.stylist)
    assert set(mine) == {
        "id", "name", "specialty", "branch_ids", "own_hours", "version", "hours", "leave",
        "date_hours", "blocks", "rules",
    }
    assert mine["own_hours"] is True
    assert mine["hours"] == OWN_WEEK
    assert mine["leave"] == [
        {"date": (MONDAY + timedelta(days=2)).isoformat(), "reason": "Trip"}
    ]
    assert mine["branch_ids"] == [str(salon.branch)]
    theirs = _stylist(body, salon.colleague)
    assert theirs["own_hours"] is False
    assert theirs["hours"] == SALON_WEEK
    assert theirs["version"] != mine["version"]
    assert body["bookings"] == [
        {
            "id": str(booking),
            "stylist_id": str(salon.stylist),
            "customer_name": "Alice Smith",
            "starts_at": body["bookings"][0]["starts_at"],
            "ends_at": body["bookings"][0]["ends_at"],
            "status": "confirmed",
        }
    ]
    assert datetime.fromisoformat(body["bookings"][0]["starts_at"]) == instant(MONDAY, 660)


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"from": "2027-03-02", "to": "2027-03-01"},
        {"from": "2027-03-01", "to": "2027-05-02"},  # 63 days
        {"from": "2027-03-01", "to": "2027-03-01T00:00:00"},
    ],
)
def test_rejected_ranges(client, owner, params):
    assert client.get(URL, params=params, headers=owner).status_code == 422


# ---------------------------------------------------------------------------
# Who may call
# ---------------------------------------------------------------------------


def _calls(stylist_id, service_id):
    base = f"{URL}/{stylist_id}"
    day = MONDAY.isoformat()
    return [
        ("PUT", f"{base}/hours", {"json": {"version": "x", "hours": None}}),
        ("POST", f"{base}/leave", {"json": {"from": day, "to": day}}),
        ("DELETE", f"{base}/leave", {"params": {"from": day, "to": day}}),
        ("POST", f"{base}/check", {"json": {"hours": None}}),
        ("POST", f"{base}/preview", {"json": {"date": day, "service_id": str(service_id)}}),
    ]


def test_no_token_is_401(client, settings, salon):
    headers = caller_headers(settings)
    calls = [("GET", URL, {"params": _range()}), *_calls(salon.stylist, salon.service)]
    for method, url, options in calls:
        response = client.request(method, url, headers=headers, **options)
        assert response.status_code == 401, (method, url)


def test_a_stylist_and_a_customer_are_403(client, settings, salon, stylist, customer):
    bff = caller_headers(settings)
    token = token_for(client, customer.email, Role.CUSTOMER, headers=bff)
    calls = [("GET", URL, {"params": _range()}), *_calls(salon.stylist, salon.service)]
    for headers in (stylist, {**bff, **bearer(token)}):
        for method, url, options in calls:
            response = client.request(method, url, headers=headers, **options)
            assert response.status_code == 403, (method, url)


def test_another_salons_stylist_is_404(client, su, salon, other_salon, owner):
    for stylist_id in (other_salon.stylist, uuid4()):
        for method, url, options in _calls(stylist_id, salon.service):
            response = client.request(method, url, headers=owner, **options)
            assert response.status_code == 404, (method, url, response.text)
    assert _rows(su, other_salon.stylist) == [(1, 600, 900)]
    assert _days_off(su, other_salon.stylist) == []
    assert _events(su, other_salon.tenant) == []


def test_preview_of_a_foreign_or_inactive_service_is_404(
    client, su, salon, other_salon, owner
):
    url = f"{URL}/{salon.stylist}/preview"
    for service_id in (other_salon.service, uuid4()):
        body = {"date": MONDAY.isoformat(), "service_id": str(service_id)}
        assert client.post(url, json=body, headers=owner).status_code == 404
    su.execute("UPDATE salon.services SET active = false WHERE id = %s", (salon.service,))
    body = {"date": MONDAY.isoformat(), "service_id": str(salon.service)}
    assert client.post(url, json=body, headers=owner).status_code == 404


# ---------------------------------------------------------------------------
# Hours
# ---------------------------------------------------------------------------


def test_hours_replace_the_week_and_are_logged(client, su, salon, owner):
    hours = [
        {"weekday": 2, "start_minute": 840, "end_minute": 1440},
        {"weekday": 2, "start_minute": 540, "end_minute": 780},
    ]
    before = _version(client, owner, salon.stylist)

    response = _put(client, owner, salon.stylist, hours, before)

    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["changed"] is True
    assert answer["version"] == _version(client, owner, salon.stylist) != before
    assert _rows(su, salon.stylist) == [(2, 540, 780), (2, 840, 1440)]
    assert _events(su, salon.tenant) == [
        (
            "stylist_hours.replaced",
            "stylist",
            salon.stylist,
            {
                "before": [{"day": "Monday", "start": "10:00", "end": "15:00"}],
                "after": [
                    {"day": "Tuesday", "start": "09:00", "end": "13:00"},
                    {"day": "Tuesday", "start": "14:00", "end": "24:00"},
                ],
            },
            salon.owner,
        )
    ]


def test_saving_the_stored_week_changes_and_logs_nothing(client, su, salon, owner):
    response = _put(client, owner, salon.stylist, OWN_WEEK, "stale-version")
    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer.pop("rules_version")
    assert answer == {"version": _version(client, owner, salon.stylist), "changed": False}
    assert _events(su, salon.tenant) == []


def test_salon_hours_and_back(client, su, salon, owner):
    assert _put(client, owner, salon.stylist, None).json()["changed"] is True
    assert _rows(su, salon.stylist) == []
    again = _put(client, owner, salon.stylist, None, "stale-version")
    assert again.json()["changed"] is False
    # A copy of the salon hours is the stylist's own week: it differs from no rows.
    empty = _version(client, owner, salon.stylist)
    copy = _put(client, owner, salon.stylist, SALON_WEEK, empty).json()
    assert copy["changed"] is True and copy["version"] != empty


def test_a_stale_version_is_409(client, su, salon, owner):
    old = _version(client, owner, salon.stylist)
    assert _put(client, owner, salon.stylist, SALON_WEEK, old).status_code == 200

    response = _put(client, owner, salon.stylist, None, old)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "stale_version"
    assert _rows(su, salon.stylist) == [(1, 540, 1080)]
    assert len(_events(su, salon.tenant)) == 1


@pytest.mark.parametrize(
    "hours",
    [
        [],  # every day closed would mean salon hours
        [{"weekday": 0, "start_minute": 600, "end_minute": 900}],
        [{"weekday": 8, "start_minute": 600, "end_minute": 900}],
        [{"weekday": 1, "start_minute": -1, "end_minute": 900}],
        [{"weekday": 1, "start_minute": 600, "end_minute": 1441}],
        [{"weekday": 1, "start_minute": 600, "end_minute": 600}],
        [
            {"weekday": 1, "start_minute": 600, "end_minute": 900},
            {"weekday": 1, "start_minute": 899, "end_minute": 960},
        ],
        [{"weekday": 1, "start_minute": n * 10, "end_minute": n * 10 + 5} for n in range(29)],
    ],
)
def test_bad_hours_are_422(client, su, salon, owner, hours):
    assert _put(client, owner, salon.stylist, hours).status_code == 422
    url = f"{URL}/{salon.stylist}/check"
    assert client.post(url, json={"hours": hours}, headers=owner).status_code == 422
    assert _rows(su, salon.stylist) == [(1, 600, 900)]


def test_hours_that_would_strand_a_booking_are_refused(
    client, su, data, salon, owner, customer
):
    booking = _book(data, salon, customer.id, MONDAY, 870)  # 14:30-15:00
    shorter = [{"weekday": 1, "start_minute": 600, "end_minute": 885}]  # ends 14:45

    conflicts = _check(client, owner, salon.stylist, {"hours": shorter})
    response = _put(client, owner, salon.stylist, shorter)

    assert [set(c) for c in conflicts] == [{"id", "customer_name", "starts_at", "ends_at"}]
    assert conflicts[0]["id"] == str(booking)
    assert conflicts[0]["customer_name"] == "Alice Smith"
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "booking_conflict"
    assert _rows(su, salon.stylist) == [(1, 600, 900)]
    assert _events(su, salon.tenant) == []
    assert _check(client, owner, salon.stylist, {"hours": None}) == []


def test_bookings_that_do_not_block(client, data, salon, owner, customer):
    """Already outside the hours, finished, or another stylist's."""
    _book(data, salon, customer.id, MONDAY, 960)  # 16:00, outside already
    _book(data, salon, customer.id, MONDAY, 660, status="completed")
    _book(data, salon, customer.id, TODAY - timedelta(days=7), 660)
    _book(data, salon, customer.id, MONDAY, 720, stylist=salon.colleague)
    tuesday = [{"weekday": 2, "start_minute": 600, "end_minute": 900}]

    assert _check(client, owner, salon.stylist, {"hours": tuesday}) == []
    assert _put(client, owner, salon.stylist, tuesday).status_code == 200


# ---------------------------------------------------------------------------
# Leave
# ---------------------------------------------------------------------------


def test_leave_is_added_once_and_logged_without_the_reason(client, su, salon, owner):
    last = MONDAY + timedelta(days=2)
    days = [MONDAY + timedelta(days=n) for n in range(3)]
    su.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date, reason)"
        " VALUES (%s, %s, %s, 'Kept')",
        (salon.tenant, salon.stylist, last),
    )

    first = _leave(client, owner, salon.stylist, MONDAY, last, reason="Surgery")
    second = _leave(client, owner, salon.stylist, MONDAY, last, reason="Surgery")

    assert (first.status_code, first.json()) == (200, {"added": 2})
    assert (second.status_code, second.json()) == (200, {"added": 0})
    assert _days_off(su, salon.stylist) == days
    assert _events(su, salon.tenant) == [
        (
            "stylist_day_off.created",
            "stylist",
            salon.stylist,
            {"dates": [d.isoformat() for d in days[:2]]},
            salon.owner,
        )
    ]


def test_leave_is_removed_once_and_logged(client, su, salon, owner):
    last = MONDAY + timedelta(days=1)
    _leave(client, owner, salon.stylist, MONDAY, last)

    first = _unleave(client, owner, salon.stylist, MONDAY, last)
    second = _unleave(client, owner, salon.stylist, MONDAY, last)

    assert (first.status_code, first.json()) == (200, {"removed": 2})
    assert (second.status_code, second.json()) == (200, {"removed": 0})
    assert _days_off(su, salon.stylist) == []
    deleted = [e for e in _events(su, salon.tenant) if e[0] == "stylist_day_off.deleted"]
    assert [e[3] for e in deleted] == [{"dates": [MONDAY.isoformat(), last.isoformat()]}]


def test_leave_over_a_booking_is_refused(client, su, data, salon, owner, customer):
    booking = _book(data, salon, customer.id, MONDAY, 660)
    body = {"leave": _range()}

    assert [c["id"] for c in _check(client, owner, salon.stylist, body)] == [str(booking)]
    response = _leave(client, owner, salon.stylist)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "booking_conflict"
    assert _days_off(su, salon.stylist) == []
    assert _events(su, salon.tenant) == []


@pytest.mark.parametrize(
    "first, last",
    [
        (-1, 0),  # starts yesterday
        (2, 1),
        (0, 62),  # 63 days
        (366, 367),
    ],
)
def test_bad_leave_ranges_are_422(client, su, salon, owner, first, last):
    first, last = TODAY + timedelta(days=first), TODAY + timedelta(days=last)
    assert _leave(client, owner, salon.stylist, first, last).status_code == 422
    assert _unleave(client, owner, salon.stylist, first, last).status_code == 422
    assert _days_off(su, salon.stylist) == []


def test_leave_range_limits_that_are_accepted(client, salon, owner):
    assert _leave(client, owner, salon.stylist, TODAY, TODAY + timedelta(days=61)).json() == {
        "added": 62
    }
    last = TODAY + timedelta(days=366)
    assert _leave(client, owner, salon.stylist, last, last).json() == {"added": 1}


def test_bad_leave_bodies_are_422(client, salon, owner):
    url = f"{URL}/{salon.stylist}/leave"
    day = MONDAY.isoformat()
    for body in (
        {"from": day, "to": day, "reason": "x" * 81},
        {"from": day, "to": day, "reason": "a\x00b"},
        {"from": day},
        {"from": day, "to": day, "extra": 1},
    ):
        assert client.post(url, json=body, headers=owner).status_code == 422, body
    check = f"{URL}/{salon.stylist}/check"
    for body in ({}, {"hours": None, "leave": {"from": day, "to": day}}, {"leave": None}):
        assert client.post(check, json=body, headers=owner).status_code == 422, body


# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------


def test_preview_marks_each_start(client, data, salon, owner, customer):
    _book(data, salon, customer.id, MONDAY, 660)  # 11:00-11:30
    hours = [
        {"weekday": 1, "start_minute": 600, "end_minute": 720},
        {"weekday": 1, "start_minute": 780, "end_minute": 840},
    ]

    preview = _preview(client, owner, salon.stylist, salon.service, hours=hours)

    assert preview["closed_reason"] is None
    reasons = {s["start_minute"]: s["reason"] for s in preview["slots"]}
    assert list(reasons) == list(range(600, 811, 15))
    assert {m for m, r in reasons.items() if r == "booked"} == {645, 660, 675}
    assert {m for m, r in reasons.items() if r == "break"} == {705, 720, 735, 750, 765}
    assert reasons[600] is None and reasons[810] is None


def test_preview_offers_what_a_customer_gets(client, settings, data, salon, owner, customer):
    _book(data, salon, customer.id, MONDAY, 660)
    preview = _preview(client, owner, salon.stylist, salon.service)
    bff = caller_headers(settings)
    token = token_for(client, customer.email, Role.CUSTOMER, headers=bff)

    offered = client.post(
        "/api/v1/booking/availability",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(salon.stylist),
            "date": MONDAY.isoformat(),
        },
        headers={**bff, **bearer(token)},
    )

    assert offered.status_code == 200, offered.text
    assert [datetime.fromisoformat(s["start"]) for s in offered.json()] == [
        instant(MONDAY, s["start_minute"]) for s in preview["slots"] if s["reason"] is None
    ]


def test_preview_of_salon_hours_and_stored_hours(client, salon, owner):
    stored = _preview(client, owner, salon.stylist, salon.service)
    salon_week = _preview(client, owner, salon.stylist, salon.service, hours=None)
    assert stored["slots"][0]["start_minute"] == 600
    assert salon_week["slots"][0]["start_minute"] == 540


def test_preview_today_marks_past_and_too_soon(client, su, salon, owner):
    all_day = [
        {"weekday": TODAY.isoweekday(), "start_minute": 0, "end_minute": 1440}
    ]
    before = datetime.now(INDIA)
    preview = _preview(client, owner, salon.stylist, salon.service, TODAY, hours=all_day)
    after = datetime.now(INDIA)
    if before.date() != after.date() or before.date() != TODAY:
        pytest.skip("India midnight passed during the test")
    for slot in preview["slots"]:
        start = instant(TODAY, slot["start_minute"])
        if start < before:
            assert slot["reason"] == "past"
        elif start >= after and start < before + timedelta(minutes=60):
            assert slot["reason"] == "too_soon"
        elif start >= after + timedelta(minutes=60):
            assert slot["reason"] is None


def test_preview_closed_reasons(client, su, salon, owner):
    def reason(day, **extra):
        preview = _preview(client, owner, salon.stylist, salon.service, day, **extra)
        assert preview["slots"] == []
        return preview["closed_reason"]

    assert reason(TODAY - timedelta(days=1)) == "past"
    assert reason(TODAY + timedelta(days=61)) == "too_far"
    assert reason(MONDAY + timedelta(days=1)) == "closed"
    su.execute(
        "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
        " VALUES (%s, %s, %s)",
        (salon.tenant, salon.stylist, MONDAY),
    )
    assert reason(MONDAY) == "leave"
    su.execute(
        "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, 'Holiday')",
        (salon.tenant, MONDAY),
    )
    assert reason(MONDAY) == "holiday"


def test_preview_and_check_count_as_reads(client, salon, owner):
    """60 writes a minute per account would stop the screen while the owner drags hours."""
    for _ in range(31):
        _preview(client, owner, salon.stylist, salon.service)
        _check(client, owner, salon.stylist, {"hours": None})


# ---------------------------------------------------------------------------
# Two requests at once
# ---------------------------------------------------------------------------


def _at_once(database, app, stylist_id, calls):
    """Runs `calls` while another session holds the stylist's lock, then lets them go.

    Returns their responses. Every call must be waiting on the lock before it is released.
    """
    responses = [None] * len(calls)

    def run(index):
        responses[index] = calls[index](TestClient(app))

    threads = [threading.Thread(target=run, args=(n,)) for n in range(len(calls))]
    with database.superuser() as holder, database.superuser() as watcher:
        with holder.transaction():
            holder.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (f"stylist:{stylist_id}",),
            )
            for thread in threads:
                thread.start()
            waiting = 0
            for _ in range(200):
                waiting = watcher.execute(
                    "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted"
                ).fetchone()[0]
                if waiting == len(calls):
                    break
                threading.Event().wait(0.01)
            assert waiting == len(calls), "a write did not wait for the stylist's lock"
    for thread in threads:
        thread.join(timeout=30)
    return responses


def test_two_different_weeks_at_once_apply_once(database, app, client, su, salon, owner):
    version = _version(client, owner, salon.stylist)
    weeks = [SALON_WEEK, [{"weekday": 2, "start_minute": 600, "end_minute": 900}]]

    responses = _at_once(
        database, app, salon.stylist,
        [lambda c, w=week: _put(c, owner, salon.stylist, w, version) for week in weeks],
    )

    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(_rows(su, salon.stylist)) == 1
    assert len(_events(su, salon.tenant)) == 1


def test_a_double_submit_of_hours_applies_once(database, app, client, su, salon, owner):
    version = _version(client, owner, salon.stylist)

    responses = _at_once(
        database, app, salon.stylist,
        [lambda c: _put(c, owner, salon.stylist, SALON_WEEK, version)] * 2,
    )

    assert [r.status_code for r in responses] == [200, 200]
    assert sorted(r.json()["changed"] for r in responses) == [False, True]
    assert len(_events(su, salon.tenant)) == 1


def test_a_double_submit_of_leave_applies_once(database, app, su, salon, owner):
    responses = _at_once(
        database, app, salon.stylist, [lambda c: _leave(c, owner, salon.stylist)] * 2
    )

    assert sorted(r.json()["added"] for r in responses) == [0, 1]
    assert len(_events(su, salon.tenant)) == 1


def test_stylist_portal_writes_take_the_same_lock(database, app, su, salon, stylist):
    create = {"values": {"day": "Tuesday", "start": "10:00", "end": "12:00"}}
    change = {"id": str(salon.stylist_hours), "values": {"end": "16:00"}}

    responses = _at_once(
        database, app, salon.stylist,
        [
            lambda c: c.post("/api/v1/stylist/availability", json=create, headers=stylist),
            lambda c: c.patch("/api/v1/stylist/availability", json=change, headers=stylist),
        ],
    )

    assert [r.status_code for r in responses] == [201, 200], [r.text for r in responses]


# ---------------------------------------------------------------------------
# Leave saved while a customer confirms (rule 17), in both orders
# ---------------------------------------------------------------------------


@pytest.fixture
def held(client, settings, su, salon, customer):
    """A customer's live hold with the stylist on `MONDAY`, and the headers to confirm it."""
    bff = caller_headers(settings)
    token = token_for(client, customer.email, Role.CUSTOMER, headers=bff)
    headers = {**bff, **bearer(token)}
    response = client.post(
        "/api/v1/booking/holds",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.service)],
            "stylist_id": str(salon.stylist),
            "date": MONDAY.isoformat(),
            "slot_id": slot_id(instant(MONDAY, 660)),
            "request_id": str(uuid4()),
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    yield response.json()["id"], headers
    # A hold left active would later expire in the database the worker tests share.
    su.execute(
        "DELETE FROM booking.stylist_claims WHERE tenant_id = %s AND hold_id IS NOT NULL",
        (salon.tenant,),
    )
    su.execute(
        "UPDATE booking.holds SET status = 'released' WHERE tenant_id = %s AND status = 'active'",
        (salon.tenant,),
    )


def _in_turn(database, app, block, first, second):
    """Stops `first` part way with `block`, a statement another session holds, starts
    `second` once `first` is waiting, and lets both go when `second` is waiting too."""
    responses = [None, None]

    def run(index, call):
        responses[index] = call(TestClient(app))

    threads = [threading.Thread(target=run, args=pair) for pair in enumerate((first, second))]
    with database.superuser() as holder, database.superuser() as watcher:
        with holder.transaction():
            holder.execute(*block)
            for count, thread in enumerate(threads, start=1):
                thread.start()
                waiting = 0
                for _ in range(200):
                    waiting = watcher.execute(
                        "SELECT count(*) FROM pg_stat_activity"
                        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    ).fetchone()[0]
                    if waiting == count:
                        break
                    threading.Event().wait(0.01)
                assert waiting == count, f"request {count} did not wait"
    for thread in threads:
        thread.join(timeout=30)
    return responses


def _confirm(headers, hold_id):
    return lambda c: c.post(
        "/api/v1/booking/confirm",
        json={"hold_id": hold_id, "request_id": str(uuid4())},
        headers=headers,
    )


def _appointments(su, tenant) -> int:
    return su.execute(
        "SELECT count(*) FROM booking.appointments WHERE tenant_id = %s", (tenant,)
    ).fetchone()[0]


def test_leave_saved_while_a_confirm_is_running_reports_the_booking(
    database, app, su, salon, owner, held
):
    hold_id, headers = held

    # The confirm has taken the stylist lock and waits for its hold's row.
    confirmed, saved = _in_turn(
        database,
        app,
        ("SELECT 1 FROM booking.holds WHERE id = %s FOR UPDATE", (hold_id,)),
        _confirm(headers, hold_id),
        lambda c: _leave(c, owner, salon.stylist),
    )

    assert confirmed.status_code == 200, confirmed.text
    assert saved.status_code == 409, saved.text
    assert saved.json()["error"]["code"] == "booking_conflict"
    assert _days_off(su, salon.stylist) == []
    assert _appointments(su, salon.tenant) == 1


def test_a_confirm_while_leave_is_being_saved_is_refused(
    database, app, su, salon, owner, held
):
    hold_id, headers = held

    # The save has taken the stylist lock and written the leave, and waits to log it.
    saved, confirmed = _in_turn(
        database,
        app,
        ("LOCK TABLE audit.events IN EXCLUSIVE MODE",),
        lambda c: _leave(c, owner, salon.stylist),
        _confirm(headers, hold_id),
    )

    assert (saved.status_code, saved.json()) == (200, {"added": 1})
    assert confirmed.status_code == 409, confirmed.text
    assert confirmed.json()["error"]["code"] == "slot_unavailable"
    assert _days_off(su, salon.stylist) == [MONDAY]
    assert _appointments(su, salon.tenant) == 0
