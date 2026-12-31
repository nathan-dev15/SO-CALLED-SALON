"""Stage 3 of `/api/v1/partner/availability`: booking rules and the salon's settings.

Contract: docs/superpowers/specs/2026-12-30-owner-availability-design.md, "Stages 2 and 3".
"""

# ruff: noqa: F811 - imported pytest fixtures are named again as arguments
from datetime import timedelta
from uuid import uuid4

import pytest

from .conftest import caller_headers
from .test_owner_availability import (  # noqa: F401 - fixtures
    MONDAY,
    OWN_WEEK,
    TODAY,
    URL,
    _at_once,
    _book,
    _events,
    _get,
    _in_turn,
    _preview,
    _range,
    _stylist,
    _version,
    customer,
    data,
    other_salon,
    owner,
    salon,
    stylist,
)

PORTAL = "/api/v1/stylist/availability"
DAY_OFF = "/api/v1/stylist/day-off"
SETTINGS = f"{URL}/settings"


def _mine(client, owner, stylist_id):
    return _stylist(_get(client, owner), stylist_id)


def _rules_body(client, owner, stylist_id, **changes):
    saved = _mine(client, owner, stylist_id)["rules"]
    return {**saved, **changes}


def _put_rules(client, owner, stylist_id, **changes):
    return client.put(
        f"{URL}/{stylist_id}/rules",
        json=_rules_body(client, owner, stylist_id, **changes),
        headers=owner,
    )


def _settings(client, headers, **body):
    return client.put(SETTINGS, json=body, headers=headers)


def _hours_body(client, owner, stylist_id, hours=OWN_WEEK, **more):
    return {"version": _version(client, owner, stylist_id), "hours": hours, **more}


def _portal_create(client, headers):
    values = {"day": "Tuesday", "start": "10:00", "end": "11:00"}
    return client.post(PORTAL, json={"values": values}, headers=headers)


def _code(response, status, code):
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code, response.text


def _rule_rows(su, stylist_id):
    return su.execute(
        "SELECT slot_interval_minutes, advance_notice_minutes, accepts_bookings"
        " FROM salon.stylist_booking_rules WHERE stylist_id = %s",
        (stylist_id,),
    ).fetchall()


def _excluded(su, stylist_id):
    return su.execute(
        "SELECT service_id FROM salon.stylist_service_exclusions WHERE stylist_id = %s",
        (stylist_id,),
    ).fetchall()


def _new_service(su, tenant_id, active=True):
    return su.execute(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes, active)"
        " SELECT tenant_id, category_id, %s, 100, 30, %s FROM salon.services"
        " WHERE tenant_id = %s LIMIT 1 RETURNING id",
        (f"Extra {uuid4()}", active, tenant_id),
    ).fetchone()[0]


# ---------------------------------------------------------------------------
# Who may call
# ---------------------------------------------------------------------------


def test_rules_and_settings_refuse_the_wrong_callers(
    client, su, settings, salon, other_salon, owner, stylist
):
    body = _rules_body(client, owner, salon.stylist)
    bff = caller_headers(settings)
    for url, json in ((f"{URL}/{salon.stylist}/rules", body), (SETTINGS, {
        "stylists_can_edit": False
    })):
        assert client.put(url, json=json, headers=bff).status_code == 401
        assert client.put(url, json=json, headers=stylist).status_code == 403
    for stylist_id in (other_salon.stylist, uuid4()):
        response = client.put(f"{URL}/{stylist_id}/rules", json=body, headers=owner)
        assert response.status_code == 404
    assert _rule_rows(su, other_salon.stylist) == []
    assert _events(su, salon.tenant) == []


# ---------------------------------------------------------------------------
# What the screen reads
# ---------------------------------------------------------------------------


def test_get_gives_defaults_switch_and_window(client, salon, owner):
    body = _get(client, owner)

    assert body["stylists_can_edit"] is True
    window = body["advance_booking"]
    assert window["weeks"] is None and window["next_opening"] is None
    assert window["open_until"] == (TODAY + timedelta(days=60)).isoformat()
    assert [c["weeks"] for c in window["choices"]] == [1, 2, 3, 4, None]
    next_monday = TODAY + timedelta(days=7 - TODAY.weekday())
    assert window["choices"][0] == {
        "weeks": 1,
        "open_until": (next_monday - timedelta(days=1)).isoformat(),
        "next_opening": next_monday.isoformat(),
    }
    rules = _stylist(body, salon.stylist)["rules"]
    version = rules.pop("version")
    assert version and rules == {
        "slot_interval_minutes": 15,
        "advance_notice_minutes": 60,
        "accepts_bookings": True,
        "excluded_service_ids": [],
    }


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


def test_rules_are_saved_once_and_logged(client, su, salon, owner):
    extra = _new_service(su, salon.tenant)
    old = _rules_body(client, owner, salon.stylist)
    new = {
        **old,
        "slot_interval_minutes": 30,
        "advance_notice_minutes": 0,
        "excluded_service_ids": [str(extra)],
    }
    url = f"{URL}/{salon.stylist}/rules"

    first = client.put(url, json=new, headers=owner)
    again = client.put(url, json=new, headers=owner)  # a retry, with the old version

    assert first.status_code == 200, first.text
    assert first.json()["changed"] is True
    assert first.json()["version"] != old["version"]
    assert again.json() == {"version": first.json()["version"], "changed": False}
    saved = _mine(client, owner, salon.stylist)["rules"]
    assert saved == {**new, "version": first.json()["version"]}
    [event] = _events(su, salon.tenant)
    assert event[:3] == ("stylist_rules.updated", "stylist", salon.stylist)
    assert event[3]["before"]["slot_interval_minutes"] == 15
    assert event[3]["after"]["excluded_service_ids"] == [str(extra)]
    _code(client.put(url, json={**old, "slot_interval_minutes": 60}, headers=owner),
          409, "stale_version")
    assert _rule_rows(su, salon.stylist) == [(30, 0, True)]


def test_saving_the_defaults_writes_nothing(client, su, salon, owner):
    assert _put_rules(client, owner, salon.stylist).json()["changed"] is False
    assert _rule_rows(su, salon.stylist) == []
    assert _events(su, salon.tenant) == []


def test_exclusions_of_inactive_services_are_hidden_and_kept(client, su, salon, owner):
    active, inactive = _new_service(su, salon.tenant), _new_service(su, salon.tenant, False)
    su.execute(
        "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
        " VALUES (%s, %s, %s)",
        (salon.tenant, salon.stylist, inactive),
    )
    assert _mine(client, owner, salon.stylist)["rules"]["excluded_service_ids"] == []

    response = _put_rules(client, owner, salon.stylist, excluded_service_ids=[str(active)])

    assert response.status_code == 200, response.text
    assert sorted(_excluded(su, salon.stylist)) == sorted([(active,), (inactive,)])


def test_a_foreign_or_inactive_service_is_404(client, su, salon, other_salon, owner):
    for service_id in (other_salon.service, uuid4(), _new_service(su, salon.tenant, False)):
        response = _put_rules(
            client, owner, salon.stylist, excluded_service_ids=[str(service_id)]
        )
        assert response.status_code == 404, service_id
    assert _excluded(su, salon.stylist) == []


def test_accepting_needs_a_service(client, su, salon, owner):
    every = [s["id"] for s in _get(client, owner)["services"]]

    assert _put_rules(
        client, owner, salon.stylist, excluded_service_ids=every
    ).status_code == 422
    off = _put_rules(
        client, owner, salon.stylist, excluded_service_ids=every, accepts_bookings=False
    )
    assert off.status_code == 200, off.text


@pytest.mark.parametrize(
    "change",
    [
        {"slot_interval_minutes": 25},
        {"advance_notice_minutes": 45},
        {"accepts_bookings": "yes"},
        {"excluded_service_ids": ["x"]},
        {"extra": 1},
    ],
)
def test_bad_rules_are_422(client, su, salon, owner, change):
    assert _put_rules(client, owner, salon.stylist, **change).status_code == 422
    assert _rule_rows(su, salon.stylist) == []


def test_changing_rules_never_conflicts_and_preview_follows(
    client, data, salon, owner, customer
):
    _book(data, salon, customer.id, MONDAY, 660)

    _put_rules(client, owner, salon.stylist, slot_interval_minutes=60)
    preview = _preview(client, owner, salon.stylist, salon.service)
    assert [s["start_minute"] for s in preview["slots"]] == [600, 660, 720, 780, 840]

    off = _put_rules(client, owner, salon.stylist, accepts_bookings=False)
    assert off.status_code == 200, off.text
    preview = _preview(client, owner, salon.stylist, salon.service)
    assert preview == {"slots": [], "closed_reason": "not_accepting"}


def test_preview_of_an_excluded_service(client, su, salon, owner):
    _new_service(su, salon.tenant)
    saved = _put_rules(
        client, owner, salon.stylist, excluded_service_ids=[str(salon.service)]
    )
    assert saved.status_code == 200, saved.text

    preview = _preview(client, owner, salon.stylist, salon.service)

    assert preview == {"slots": [], "closed_reason": "service_not_offered"}


# ---------------------------------------------------------------------------
# Slot interval sent with a save of hours
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["hours", "date-hours"])
def test_hours_carry_the_interval_in_one_save(client, su, salon, owner, path):
    url = f"{URL}/{salon.stylist}/{path}"
    new = {"weekday": 1, "start_minute": 600, "end_minute": 720}
    body = _hours_body(client, owner, salon.stylist, [new], slot_interval_minutes=20)
    if path == "date-hours":
        body["hours"] = [{"start_minute": 600, "end_minute": 720}]
        body["dates"] = [MONDAY.isoformat()]

    first = client.put(url, json=body, headers=owner)
    again = client.put(url, json=body, headers=owner)

    assert first.status_code == 200, first.text
    rules_version = _mine(client, owner, salon.stylist)["rules"]["version"]
    assert first.json()["changed"] is True
    assert first.json()["rules_version"] == rules_version
    assert again.json() == {**first.json(), "changed": False}
    assert _rule_rows(su, salon.stylist) == [(20, 60, True)]
    saved_as = "stylist_hours" if path == "hours" else "stylist_date_hours"
    assert sorted(e[0] for e in _events(su, salon.tenant)) == sorted(
        [f"{saved_as}.replaced", "stylist_rules.updated"]
    )
    # The interval alone is a change, whatever version of the hours is sent.
    only = client.put(
        url, json={**body, "version": "old", "slot_interval_minutes": 30}, headers=owner
    )
    assert only.status_code == 200 and only.json()["changed"] is True, only.text
    assert only.json()["version"] == first.json()["version"]


def test_a_refused_save_of_hours_keeps_the_interval(client, su, data, salon, owner, customer):
    _book(data, salon, customer.id, MONDAY, 780)
    new = {"weekday": 1, "start_minute": 600, "end_minute": 660}
    body = _hours_body(client, owner, salon.stylist, [new], slot_interval_minutes=20)

    response = client.put(f"{URL}/{salon.stylist}/hours", json=body, headers=owner)

    _code(response, 409, "booking_conflict")
    assert _rule_rows(su, salon.stylist) == []


# ---------------------------------------------------------------------------
# Settings of the salon
# ---------------------------------------------------------------------------


def test_settings_change_once_and_are_logged(client, su, salon, other_salon, owner):
    body = {"stylists_can_edit": False, "advance_booking_weeks": 2}

    first, again = _settings(client, owner, **body), _settings(client, owner, **body)

    assert first.status_code == 200, first.text
    assert (first.json(), again.json()) == ({"changed": True}, {"changed": False})
    got = _get(client, owner, _range())
    assert got["stylists_can_edit"] is False
    assert got["advance_booking"]["weeks"] == 2
    events = su.execute(
        "SELECT action, changes FROM audit.events WHERE tenant_id = %s"
        " AND action LIKE 'salon.%%' ORDER BY action",
        (salon.tenant,),
    ).fetchall()
    assert [tuple(e) for e in events] == [
        ("salon.advance_booking_changed", {"before": None, "after": 2}),
        ("salon.stylists_can_edit_changed", {"before": True, "after": False}),
    ]
    assert su.execute(
        "SELECT stylists_can_edit, advance_booking_weeks FROM salon.tenants WHERE id = %s",
        (other_salon.tenant,),
    ).fetchone() == (True, None)
    assert _settings(client, owner, advance_booking_weeks=None).json() == {"changed": True}
    assert _get(client, owner)["advance_booking"]["weeks"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"stylists_can_edit": None},
        {"stylists_can_edit": "no"},
        {"advance_booking_weeks": 0},
        {"advance_booking_weeks": 5},
        {"advance_booking_weeks": "2"},
        {"stylists_can_edit": True, "extra": 1},
    ],
)
def test_bad_settings_are_422(client, salon, owner, body):
    assert client.put(SETTINGS, json=body, headers=owner).status_code == 422


def test_preview_beyond_the_window_is_too_far(client, salon, owner):
    _settings(client, owner, advance_booking_weeks=1)
    day = (MONDAY + timedelta(days=14)).isoformat()

    preview = _preview(client, owner, salon.stylist, salon.service, date=day)

    assert preview == {"slots": [], "closed_reason": "too_far"}


def test_with_editing_off_the_stylist_portal_is_refused(client, su, salon, owner, stylist):
    listed = client.get(PORTAL, headers=stylist).json()["rows"]
    _settings(client, owner, stylists_can_edit=False)

    change = {"id": listed[0]["id"], "values": {"end": "14:00"}}
    _code(_portal_create(client, stylist), 403, "stylist_editing_off")
    _code(client.patch(PORTAL, json=change, headers=stylist), 403, "stylist_editing_off")
    assert client.get(PORTAL, headers=stylist).json()["rows"] == listed

    _settings(client, owner, stylists_can_edit=True)
    assert _portal_create(client, stylist).status_code < 300


def _day_off(client, headers):
    return client.post(DAY_OFF, json={"date": MONDAY.isoformat()}, headers=headers)


@pytest.mark.parametrize("write", [_portal_create, _day_off])
def test_switching_off_waits_for_a_stylist_write_in_progress(
    database, app, client, salon, owner, stylist, write
):
    saved, switched = _in_turn(
        database, app, ("LOCK TABLE audit.events IN EXCLUSIVE MODE",),
        lambda c: write(c, stylist),
        lambda c: _settings(c, owner, stylists_can_edit=False),
    )
    assert saved.status_code < 300, saved.text
    assert switched.json() == {"changed": True}, switched.text


@pytest.mark.parametrize("write", [_portal_create, _day_off])
def test_a_stylist_write_during_the_switch_is_refused_not_broken(
    database, app, salon, owner, stylist, write
):
    switched, refused = _in_turn(
        database, app, ("LOCK TABLE audit.events IN EXCLUSIVE MODE",),
        lambda c: _settings(c, owner, stylists_can_edit=False),
        lambda c: write(c, stylist),
    )
    assert switched.json() == {"changed": True}, switched.text
    _code(refused, 403, "stylist_editing_off")


def test_the_same_rules_twice_at_once_change_once(database, app, client, su, salon, owner):
    body = _rules_body(client, owner, salon.stylist, slot_interval_minutes=30)
    url = f"{URL}/{salon.stylist}/rules"
    responses = _at_once(
        database, app, salon.stylist,
        [lambda c: c.put(url, json=body, headers=owner)] * 2,
    )
    assert sorted(r.json()["changed"] for r in responses) == [False, True]
    assert len(_events(su, salon.tenant)) == 1
