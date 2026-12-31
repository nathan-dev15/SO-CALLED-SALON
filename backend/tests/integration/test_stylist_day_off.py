"""`/api/v1/stylist/day-off` against a real Postgres (docs/sprints/sprint-04/DAY_OFF_API.md)."""

# The fixtures come from the owner tests, so each use looks like a redefinition to ruff.
# ruff: noqa: F811

from datetime import timedelta
from uuid import uuid4

import pytest

from app.core.permissions import Role

from .test_owner_availability import (  # noqa: F401
    MONDAY,
    TODAY,
    _book,
    _confirm,
    _get,
    _in_turn,
    _leave,
    _sign_in,
    _stylist,
    customer,
    data,
    held,
    other_salon,
    owner,
    salon,
    stylist,
)

URL = "/api/v1/stylist/day-off"


def _add(client, headers, day=MONDAY, **extra):
    return client.post(URL, json={"date": day.isoformat(), **extra}, headers=headers)


def _rows(client, headers):
    response = client.get(URL, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["rows"]


def _stored(su, stylist_id):
    return su.execute(
        "SELECT on_date, reason FROM salon.stylist_days_off WHERE stylist_id = %s"
        " ORDER BY on_date",
        (stylist_id,),
    ).fetchall()


def _events(su, stylist_id):
    return su.execute(
        "SELECT action, changes FROM audit.events WHERE entity_id = %s"
        " AND action LIKE 'stylist_day_off.%%' ORDER BY occurred_at",
        (stylist_id,),
    ).fetchall()


def _code(response):
    return response.json()["error"]["code"]


def _editing(su, salon, on: bool):
    su.execute(
        "UPDATE salon.tenants SET stylists_can_edit = %s WHERE id = %s", (on, salon.tenant)
    )


def test_a_day_off_is_added_listed_seen_by_the_owner_and_removed(
    client, su, salon, stylist, owner
):
    added = _add(client, stylist, note="  Family function ")
    assert added.status_code == 201, added.text
    row = added.json()
    assert (row["date"], row["note"]) == (MONDAY.isoformat(), "Family function")
    assert _rows(client, stylist) == [row]
    assert _stylist(_get(client, owner), salon.stylist)["leave"] == [
        {"date": MONDAY.isoformat(), "reason": "Family function"}
    ]

    removed = client.delete(f"{URL}/{row['id']}", headers=stylist)
    assert (removed.status_code, removed.content) == (204, b"")
    assert _rows(client, stylist) == []
    assert client.delete(f"{URL}/{row['id']}", headers=stylist).status_code == 404

    events = _events(su, salon.stylist)
    assert [e[0] for e in events] == ["stylist_day_off.created", "stylist_day_off.deleted"]
    assert all(e[1] == {"dates": [MONDAY.isoformat()]} for e in events)


def test_the_list_starts_today_and_is_in_date_order(client, su, salon, stylist):
    for days in (9, -1, 0):
        su.execute(
            "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
            " VALUES (%s, %s, %s)",
            (salon.tenant, salon.stylist, TODAY + timedelta(days=days)),
        )
    assert [r["date"] for r in _rows(client, stylist)] == [
        TODAY.isoformat(),
        (TODAY + timedelta(days=9)).isoformat(),
    ]


def test_the_same_date_twice_is_refused_and_logged_once(client, su, salon, stylist):
    assert _add(client, stylist).status_code == 201
    again = _add(client, stylist, note="other")
    assert (again.status_code, _code(again)) == (409, "day_off_exists")
    assert _stored(su, salon.stylist) == [(MONDAY, "")]
    assert len(_events(su, salon.stylist)) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"date": (TODAY - timedelta(days=1)).isoformat()},
        {"date": (TODAY + timedelta(days=367)).isoformat()},
        {"date": "2027-02-30"},
        {"date": 20270101},
        {},
        {"date": MONDAY.isoformat(), "note": "x" * 81},
        {"date": MONDAY.isoformat(), "note": "a\x00b"},
        {"date": MONDAY.isoformat(), "stylist_id": str(uuid4())},
    ],
)
def test_bad_input_saves_nothing(client, su, salon, stylist, body):
    assert client.post(URL, json=body, headers=stylist).status_code == 422
    assert _stored(su, salon.stylist) == []


def test_the_last_allowed_day_and_the_longest_note_are_accepted(client, stylist):
    last = TODAY + timedelta(days=366)
    assert _add(client, stylist, last, note="é" * 80).status_code == 201


def test_a_date_with_a_confirmed_booking_is_refused(client, su, data, salon, stylist, customer):
    _book(data, salon, customer.id, MONDAY, 600)
    refused = _add(client, stylist)
    assert (refused.status_code, _code(refused)) == (409, "day_off_has_bookings")
    assert "Alice" not in refused.text
    assert _stored(su, salon.stylist) == []


def test_only_own_days_are_reached(client, settings, su, other_salon, stylist):
    colleague = _sign_in(client, settings, su, other_salon.stylist_user, Role.STYLIST)
    row = _add(client, colleague).json()
    assert _rows(client, stylist) == []
    assert client.delete(f"{URL}/{row['id']}", headers=stylist).status_code == 404
    assert client.delete(f"{URL}/{uuid4()}", headers=stylist).status_code == 404
    assert len(_rows(client, colleague)) == 1


def test_an_owner_cannot_use_the_stylist_routes(client, owner):
    assert client.get(URL, headers=owner).status_code == 403
    assert _add(client, owner).status_code == 403


def test_with_editing_off_a_stylist_reads_but_does_not_write(client, su, salon, stylist, owner):
    row = _add(client, stylist).json()
    _editing(su, salon, False)
    assert _rows(client, stylist) == [row]
    for refused in (
        _add(client, stylist, MONDAY + timedelta(days=1)),
        client.delete(f"{URL}/{row['id']}", headers=stylist),
    ):
        assert (refused.status_code, _code(refused)) == (403, "stylist_editing_off")
    assert _stored(su, salon.stylist) == [(MONDAY, "")]
    assert _leave(
        client, owner, salon.stylist, MONDAY + timedelta(days=1), MONDAY + timedelta(days=1)
    ).json() == {"added": 1}


def test_two_adds_at_once_save_one_day(database, app, su, salon, stylist):
    first, second = _in_turn(
        database,
        app,
        ("LOCK TABLE audit.events IN EXCLUSIVE MODE",),
        lambda c: _add(c, stylist),
        lambda c: _add(c, stylist),
    )
    assert (first.status_code, second.status_code) == (201, 409)
    assert _code(second) == "day_off_exists"
    assert len(_events(su, salon.stylist)) == 1


def test_a_day_off_added_while_a_confirm_is_running_is_refused(
    database, app, su, salon, stylist, held
):
    hold_id, headers = held
    confirmed, added = _in_turn(
        database,
        app,
        ("SELECT 1 FROM booking.holds WHERE id = %s FOR UPDATE", (hold_id,)),
        _confirm(headers, hold_id),
        lambda c: _add(c, stylist),
    )
    assert confirmed.status_code == 200, confirmed.text
    assert (added.status_code, _code(added)) == (409, "day_off_has_bookings")
    assert _stored(su, salon.stylist) == []


def test_a_confirm_while_a_day_off_is_being_added_is_refused(
    database, app, su, salon, stylist, held
):
    hold_id, headers = held
    added, confirmed = _in_turn(
        database,
        app,
        ("LOCK TABLE audit.events IN EXCLUSIVE MODE",),
        lambda c: _add(c, stylist),
        _confirm(headers, hold_id),
    )
    assert added.status_code == 201, added.text
    assert (confirmed.status_code, _code(confirmed)) == (409, "slot_unavailable")
    assert _stored(su, salon.stylist) == [(MONDAY, "")]
