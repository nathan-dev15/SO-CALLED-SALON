"""Stage 2 of `/api/v1/partner/availability`: hours of single dates, and blocks.

Contract: docs/superpowers/specs/2026-12-30-owner-availability-design.md, "Stages 2 and 3".
"""

# ruff: noqa: F811 - imported pytest fixtures are named again as arguments
from datetime import timedelta
from uuid import uuid4

import pytest

from .conftest import bearer, caller_headers
from .test_owner_availability import (  # noqa: F401 - fixtures
    MONDAY,
    OWN_WEEK,
    TODAY,
    URL,
    _at_once,
    _book,
    _check,
    _confirm,
    _days_off,
    _events,
    _get,
    _in_turn,
    _preview,
    _range,
    _stylist,
    _version,
    customer,
    data,
    held,
    other_salon,
    owner,
    salon,
    stylist,
)

NEXT = MONDAY + timedelta(days=7)
TEN_TO_TWELVE = [{"start_minute": 600, "end_minute": 720}]


def _date_hours(client, headers, stylist_id, dates, hours, version=None):
    return client.put(
        f"{URL}/{stylist_id}/date-hours",
        json={
            "version": version or _version(client, headers, stylist_id),
            "dates": [d.isoformat() for d in dates],
            "hours": hours,
        },
        headers=headers,
    )


def _block(client, headers, stylist_id, first=MONDAY, last=MONDAY, start=720, end=780,
           reason="Training"):
    return client.post(
        f"{URL}/{stylist_id}/blocks",
        json={**_range(first, last), "start_minute": start, "end_minute": end, "reason": reason},
        headers=headers,
    )


def _block_body(first=MONDAY, last=MONDAY, start=720, end=780):
    return {"block": {**_range(first, last), "start_minute": start, "end_minute": end}}


def _rows(su, table, stylist_id):
    return su.execute(
        f"SELECT on_date, start_minute, end_minute FROM salon.{table}"
        " WHERE stylist_id = %s ORDER BY 1, 2",
        (stylist_id,),
    ).fetchall()


def _code(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text


# ---------------------------------------------------------------------------
# Who may call
# ---------------------------------------------------------------------------


def _calls(stylist_id):
    base = f"{URL}/{stylist_id}"
    day = MONDAY.isoformat()
    return [
        ("PUT", f"{base}/date-hours", {"json": {"version": "x", "dates": [day], "hours": None}}),
        (
            "POST",
            f"{base}/blocks",
            {"json": {"from": day, "to": day, "start_minute": 600, "end_minute": 660}},
        ),
        ("DELETE", f"{base}/blocks/{uuid4()}", {}),
    ]


def test_new_routes_refuse_no_token_stylist_and_foreign_ids(
    client, su, settings, salon, other_salon, owner, stylist, customer
):
    bff = caller_headers(settings)
    for method, url, options in _calls(salon.stylist):
        assert client.request(method, url, headers=bff, **options).status_code == 401, url
        assert client.request(method, url, headers=stylist, **options).status_code == 403, url
    for stylist_id in (other_salon.stylist, uuid4()):
        for method, url, options in _calls(stylist_id):
            assert client.request(method, url, headers=owner, **options).status_code == 404, url
    assert _events(su, other_salon.tenant) == []


def test_a_customer_is_403(client, settings, salon, customer):
    from app.core.permissions import Role

    from .conftest import token_for

    bff = caller_headers(settings)
    headers = {**bff, **bearer(token_for(client, customer.email, Role.CUSTOMER, headers=bff))}
    for method, url, options in _calls(salon.stylist):
        assert client.request(method, url, headers=headers, **options).status_code == 403, url


def test_another_salons_block_is_not_removed(client, su, salon, other_salon, owner):
    group = uuid4()
    su.execute(
        "INSERT INTO salon.stylist_time_blocks"
        " (tenant_id, stylist_id, on_date, start_minute, end_minute, group_id)"
        " VALUES (%s, %s, %s, 600, 660, %s)",
        (other_salon.tenant, other_salon.stylist, MONDAY, group),
    )
    response = client.delete(f"{URL}/{salon.stylist}/blocks/{group}", headers=owner)
    assert (response.status_code, response.json()) == (200, {"removed": 0})
    assert len(_rows(su, "stylist_time_blocks", other_salon.stylist)) == 1


# ---------------------------------------------------------------------------
# Date hours
# ---------------------------------------------------------------------------


def test_date_hours_replace_those_dates_and_are_logged(client, su, salon, owner):
    before = _version(client, owner, salon.stylist)

    response = _date_hours(client, owner, salon.stylist, [NEXT, MONDAY], TEN_TO_TWELVE, before)

    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["changed"] is True
    assert answer["version"] == _version(client, owner, salon.stylist) != before
    assert _rows(su, "stylist_date_hours", salon.stylist) == [
        (MONDAY, 600, 720), (NEXT, 600, 720)
    ]
    body = _get(client, owner, _range(MONDAY, MONDAY))
    mine = _stylist(body, salon.stylist)
    assert mine["date_hours"] == [{"date": MONDAY.isoformat(), **TEN_TO_TWELVE[0]}]
    assert mine["hours"] == OWN_WEEK
    [event] = _events(su, salon.tenant)
    assert event[:3] == ("stylist_date_hours.replaced", "stylist", salon.stylist)
    assert event[3] == {
        "dates": [MONDAY.isoformat(), NEXT.isoformat()],
        "before": {MONDAY.isoformat(): [], NEXT.isoformat(): []},
        "after": [{"start": "10:00", "end": "12:00"}],
    }


def test_saving_the_same_date_hours_changes_nothing(client, su, salon, owner):
    _date_hours(client, owner, salon.stylist, [MONDAY], TEN_TO_TWELVE)
    again = _date_hours(client, owner, salon.stylist, [MONDAY], TEN_TO_TWELVE, "stale")
    reset_of_nothing = _date_hours(client, owner, salon.stylist, [NEXT], None, "stale")
    assert again.status_code == 200 and again.json()["changed"] is False
    assert reset_of_nothing.status_code == 200 and reset_of_nothing.json()["changed"] is False
    assert len(_events(su, salon.tenant)) == 1


def test_null_returns_the_dates_to_the_weekly_hours(client, su, salon, owner):
    first = _version(client, owner, salon.stylist)
    _date_hours(client, owner, salon.stylist, [MONDAY], TEN_TO_TWELVE)

    response = _date_hours(client, owner, salon.stylist, [MONDAY], None)

    assert response.json()["changed"] is True
    assert response.json()["version"] == first
    assert _rows(su, "stylist_date_hours", salon.stylist) == []


def test_a_stale_date_save_is_409(client, su, salon, owner):
    old = _version(client, owner, salon.stylist)
    _date_hours(client, owner, salon.stylist, [MONDAY], TEN_TO_TWELVE, old)

    response = _date_hours(client, owner, salon.stylist, [NEXT], TEN_TO_TWELVE, old)

    _code(response, 409, "stale_version")
    assert len(_rows(su, "stylist_date_hours", salon.stylist)) == 1


@pytest.mark.parametrize(
    "dates, hours",
    [
        ([], TEN_TO_TWELVE),
        ([MONDAY, MONDAY], TEN_TO_TWELVE),
        ([TODAY - timedelta(days=1)], TEN_TO_TWELVE),
        ([TODAY + timedelta(days=367)], TEN_TO_TWELVE),
        ([TODAY + timedelta(days=n) for n in range(32)], TEN_TO_TWELVE),
        ([MONDAY], []),
        ([MONDAY], [{"start_minute": 600, "end_minute": 600}]),
        ([MONDAY], [{"start_minute": 600, "end_minute": 1441}]),
        ([MONDAY], [*TEN_TO_TWELVE, {"start_minute": 700, "end_minute": 800}]),
        ([MONDAY], [{"start_minute": n * 60, "end_minute": n * 60 + 30} for n in range(5)]),
    ],
)
def test_bad_date_hours_are_422(client, su, salon, owner, dates, hours):
    assert _date_hours(client, owner, salon.stylist, dates, hours).status_code == 422
    assert _rows(su, "stylist_date_hours", salon.stylist) == []


def test_more_than_four_periods_on_a_weekday_are_422(client, salon, owner):
    hours = [
        {"weekday": 1, "start_minute": n * 60, "end_minute": n * 60 + 30} for n in range(5)
    ]
    url = f"{URL}/{salon.stylist}/hours"
    body = {"version": _version(client, owner, salon.stylist), "hours": hours}
    assert client.put(url, json=body, headers=owner).status_code == 422


def test_date_hours_that_would_strand_a_booking_are_refused(
    client, su, data, salon, owner, customer
):
    booking = _book(data, salon, customer.id, MONDAY, 780)
    body = {"date_hours": {"dates": [MONDAY.isoformat()], "hours": TEN_TO_TWELVE}}

    assert [c["id"] for c in _check(client, owner, salon.stylist, body)] == [str(booking)]
    response = _date_hours(client, owner, salon.stylist, [MONDAY], TEN_TO_TWELVE)

    _code(response, 409, "booking_conflict")
    assert _rows(su, "stylist_date_hours", salon.stylist) == []
    assert _events(su, salon.tenant) == []


def test_a_weekly_change_leaves_dates_with_their_own_hours_alone(
    client, data, salon, owner, customer
):
    """Rule 15: the booking sits in the date's own hours, so the week cannot strand it."""
    _date_hours(client, owner, salon.stylist, [MONDAY], [{"start_minute": 960, "end_minute": 1020}])
    _book(data, salon, customer.id, MONDAY, 960)
    morning = [{"weekday": 1, "start_minute": 600, "end_minute": 660}]

    assert _check(client, owner, salon.stylist, {"hours": morning}) == []
    reset = {"date_hours": {"dates": [MONDAY.isoformat()], "hours": None}}
    assert len(_check(client, owner, salon.stylist, reset)) == 1
    _code(_date_hours(client, owner, salon.stylist, [MONDAY], None), 409, "booking_conflict")


# ---------------------------------------------------------------------------
# Leave by dates
# ---------------------------------------------------------------------------


def test_leave_on_chosen_dates_is_all_or_nothing(client, su, data, salon, owner, customer):
    url = f"{URL}/{salon.stylist}/leave"
    dates = [MONDAY.isoformat(), NEXT.isoformat()]
    booking = _book(data, salon, customer.id, NEXT, 660)

    found = _check(client, owner, salon.stylist, {"leave": {"dates": dates}})
    refused = client.post(url, json={"dates": dates}, headers=owner)

    assert [c["id"] for c in found] == [str(booking)]
    _code(refused, 409, "booking_conflict")
    assert _days_off(su, salon.stylist) == []

    su.execute("UPDATE booking.appointments SET status = 'completed' WHERE id = %s", (booking,))
    saved = client.post(url, json={"dates": dates, "reason": "Away"}, headers=owner)
    again = client.post(url, json={"dates": dates}, headers=owner)

    assert (saved.json(), again.json()) == ({"added": 2}, {"added": 0})
    assert _days_off(su, salon.stylist) == [MONDAY, NEXT]


@pytest.mark.parametrize(
    "body",
    [
        {"dates": []},
        {"dates": [MONDAY.isoformat()] * 2},
        {"dates": [(TODAY - timedelta(days=1)).isoformat()]},
        {"dates": [(TODAY + timedelta(days=n)).isoformat() for n in range(63)]},
        {"dates": [MONDAY.isoformat()], "from": MONDAY.isoformat(), "to": MONDAY.isoformat()},
    ],
)
def test_bad_leave_dates_are_422(client, su, salon, owner, body):
    url = f"{URL}/{salon.stylist}/leave"
    assert client.post(url, json=body, headers=owner).status_code == 422
    check = f"{URL}/{salon.stylist}/check"
    assert client.post(check, json={"leave": body}, headers=owner).status_code == 422
    assert _days_off(su, salon.stylist) == []


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------


def test_a_block_is_added_once_logged_without_its_reason_and_removed_once(
    client, su, salon, owner
):
    last = MONDAY + timedelta(days=2)
    days = [MONDAY + timedelta(days=n) for n in range(3)]

    first = _block(client, owner, salon.stylist, MONDAY, last, reason="  Surgery ")
    again = _block(client, owner, salon.stylist, MONDAY, last, reason="Surgery")

    assert first.status_code == 200, first.text
    group = first.json()["group_id"]
    assert first.json() == {"added": 3, "group_id": group}
    assert again.json() == {"added": 0, "group_id": group}
    assert _rows(su, "stylist_time_blocks", salon.stylist) == [(d, 720, 780) for d in days]
    # Every day of a block that touches the range is returned.
    body = _get(client, owner, _range(last, last))
    assert _stylist(body, salon.stylist)["blocks"] == [
        {
            "group_id": group, "date": d.isoformat(), "start_minute": 720,
            "end_minute": 780, "reason": "Surgery",
        }
        for d in days
    ]

    url = f"{URL}/{salon.stylist}/blocks/{group}"
    removed, gone = client.delete(url, headers=owner), client.delete(url, headers=owner)

    assert (removed.json(), gone.json()) == ({"removed": 3}, {"removed": 0})
    logged = {"dates": [d.isoformat() for d in days], "start": "12:00", "end": "13:00"}
    assert [(e[0], e[1], e[3]) for e in _events(su, salon.tenant)] == [
        ("stylist_block.created", "stylist", logged),
        ("stylist_block.deleted", "stylist", logged),
    ]


def test_an_overlapping_block_saves_nothing(client, su, salon, owner):
    _block(client, owner, salon.stylist, NEXT, NEXT)

    for response in (
        _block(client, owner, salon.stylist, MONDAY, NEXT, 750, 810),
        _block(client, owner, salon.stylist, NEXT, NEXT, reason="Other"),
        _block(client, owner, salon.stylist, MONDAY, NEXT),  # covers the saved one and more
    ):
        _code(response, 409, "block_overlap")

    assert _rows(su, "stylist_time_blocks", salon.stylist) == [(NEXT, 720, 780)]
    assert _block(client, owner, salon.stylist, NEXT, NEXT, 780, 840).json()["added"] == 1


@pytest.mark.parametrize(
    "change",
    [
        {"start_minute": 780},
        {"end_minute": 1441},
        {"start_minute": -1},
        {"reason": "x" * 81},
        {"reason": "a\x00"},
        {"from": (TODAY - timedelta(days=1)).isoformat()},
        {"to": (MONDAY + timedelta(days=62)).isoformat()},
        {"extra": 1},
    ],
)
def test_bad_blocks_are_422(client, su, salon, owner, change):
    body = {**_range(), "start_minute": 720, "end_minute": 780, **change}
    url = f"{URL}/{salon.stylist}/blocks"
    assert client.post(url, json=body, headers=owner).status_code == 422
    assert _rows(su, "stylist_time_blocks", salon.stylist) == []


def test_a_block_for_today_must_end_later(client, salon, owner):
    now = _get(client, owner)["now_minute"]
    if now == 0:
        pytest.skip("India midnight")
    assert _block(client, owner, salon.stylist, TODAY, TODAY, 0, now).status_code == 422
    body = _block_body(TODAY, TODAY, 0, now)
    url = f"{URL}/{salon.stylist}/check"
    assert client.post(url, json=body, headers=owner).status_code == 422


def test_a_block_over_a_booking_is_refused(client, su, data, salon, owner, customer):
    booking = _book(data, salon, customer.id, NEXT, 720)
    body = _block_body(MONDAY, NEXT)

    assert [c["id"] for c in _check(client, owner, salon.stylist, body)] == [str(booking)]
    _code(_block(client, owner, salon.stylist, MONDAY, NEXT), 409, "booking_conflict")

    assert _rows(su, "stylist_time_blocks", salon.stylist) == []
    assert _events(su, salon.tenant) == []
    # A block that ends as the booking starts is fine.
    assert _check(client, owner, salon.stylist, _block_body(NEXT, NEXT, 660, 720)) == []


def test_preview_uses_saved_date_hours_and_blocks(client, salon, owner):
    _date_hours(client, owner, salon.stylist, [MONDAY], [{"start_minute": 600, "end_minute": 780}])
    _block(client, owner, salon.stylist, MONDAY, MONDAY, 660, 720)

    preview = _preview(client, owner, salon.stylist, salon.service)

    reasons = {s["start_minute"]: s["reason"] for s in preview["slots"]}
    assert list(reasons) == list(range(600, 751, 15))
    assert {m for m, r in reasons.items() if r == "blocked"} == {645, 660, 675, 690, 705}
    assert reasons[600] is None and reasons[720] is None
    # The weekly override replaces the date's hours; only its weekday's ranges count.
    hours = [{"weekday": 1, "start_minute": 840, "end_minute": 900}]
    override = _preview(client, owner, salon.stylist, salon.service, hours=hours)
    assert override["slots"][0]["start_minute"] == 840


@pytest.mark.parametrize(
    "body",
    [
        {"block": None},
        {"date_hours": None},
        {"block": {**_range(), "start_minute": 1, "end_minute": 2}, "hours": None},
    ],
)
def test_check_takes_exactly_one_proposal(client, salon, owner, body):
    url = f"{URL}/{salon.stylist}/check"
    assert client.post(url, json=body, headers=owner).status_code == 422


# ---------------------------------------------------------------------------
# Two requests at once
# ---------------------------------------------------------------------------


def test_the_same_block_twice_at_once_is_added_once(database, app, su, salon, owner):
    responses = _at_once(
        database, app, salon.stylist, [lambda c: _block(c, owner, salon.stylist)] * 2
    )
    assert sorted(r.json()["added"] for r in responses) == [0, 1]
    assert len({r.json()["group_id"] for r in responses}) == 1
    assert len(_events(su, salon.tenant)) == 1


def test_two_date_saves_with_one_version_apply_once(database, app, client, su, salon, owner):
    version = _version(client, owner, salon.stylist)
    responses = _at_once(
        database, app, salon.stylist,
        [
            lambda c, d=day: _date_hours(c, owner, salon.stylist, [d], TEN_TO_TWELVE, version)
            for day in (MONDAY, NEXT)
        ],
    )
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(_rows(su, "stylist_date_hours", salon.stylist)) == 1


@pytest.mark.parametrize("confirm_first", [True, False])
def test_a_block_saved_while_a_customer_confirms(
    database, app, su, salon, owner, held, confirm_first
):
    hold_id, headers = held  # 11:00 on MONDAY
    save = lambda c: _block(c, owner, salon.stylist, start=660, end=720)  # noqa: E731
    if confirm_first:
        confirmed, saved = _in_turn(
            database, app,
            ("SELECT 1 FROM booking.holds WHERE id = %s FOR UPDATE", (hold_id,)),
            _confirm(headers, hold_id), save,
        )
        assert confirmed.status_code == 200, confirmed.text
        _code(saved, 409, "booking_conflict")
        assert _rows(su, "stylist_time_blocks", salon.stylist) == []
    else:
        saved, confirmed = _in_turn(
            database, app, ("LOCK TABLE audit.events IN EXCLUSIVE MODE",), save,
            _confirm(headers, hold_id),
        )
        assert saved.status_code == 200, saved.text
        _code(confirmed, 409, "slot_unavailable")
