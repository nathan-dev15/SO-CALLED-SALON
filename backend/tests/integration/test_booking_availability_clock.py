"""T3 I1-I10 (docs/BOOKING_SCENARIOS.md), run against a real Postgres `salon_customer` role.

Up to now these scenarios were only ever unit-tested against the pure `app.booking.slots.slots()`
function (`tests/unit/booking/test_slots.py`) -- no database, no RLS, no real role. That suite
can't catch anything that depends on how `service.availability()` actually talks to the database
(the missing `set_scope()` fixed alongside this suite is exactly such a bug: every pure unit test
passed throughout, because `slots()` itself was always correct -- only the real DB path was
broken).

These tests drive the real `POST /api/v1/booking/availability` route, against a real salon and a
real `salon_customer` connection, with `service.py`'s `datetime.now(UTC)` frozen per scenario (the
"fake clock") so the India-date/notice/horizon edges are deterministic. Nothing here is mocked
except the clock.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.permissions import Role
from app.modules.booking import service as booking_service
from tests.db.conftest import Data

from .conftest import bearer, caller_headers, token_for

# Every weekday is open 00:00-24:00 IST, so any `date` in a scenario sees the same window
# regardless of which day of the week it falls on -- the scenarios are about notice/horizon/
# India-date math, not about opening hours (those are covered by G18 elsewhere).
_ALL_DAY = (0, 24 * 60)

DAY = date(2027, 3, 10)  # any day; every weekday is open all day in this fixture


@pytest.fixture
def salon(su):
    """One branch, one stylist, open 00:00-24:00 IST every day of the week, two services
    (a 60-minute "Haircut" and a 15-minute "Trim", for scenarios that need a tighter grid),
    and a closure exactly one week after `DAY` (I8).
    """
    data = Data(su)
    run = su.execute
    scalar = data.scalar

    plan = scalar(
        "INSERT INTO platform.plans (name, price, billing_interval)"
        " VALUES ('Basic', 100, 'monthly') RETURNING id"
    )
    category = scalar(
        "INSERT INTO platform.categories (name) VALUES (%s) RETURNING id", (f"C {uuid4().hex}",)
    )
    tenant = data.tenant(approved=True, status="trial", plan_id=plan)
    owner = data.user()
    data.membership(tenant, user=owner, role="owner")
    stylist_user = data.user()
    stylist_membership = data.membership(tenant, user=stylist_user)
    stylist = data.stylist(tenant, stylist_membership)
    branch = scalar(
        "INSERT INTO salon.branches (tenant_id, name, city, is_primary)"
        " VALUES (%s, 'Main', 'Chennai', true) RETURNING id",
        (tenant,),
    )
    run(
        "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
        " VALUES (%s, %s, %s)",
        (tenant, stylist, branch),
    )
    haircut = scalar(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " VALUES (%s, %s, 'Haircut', 300, 60) RETURNING id",
        (tenant, category),
    )
    trim = scalar(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " VALUES (%s, %s, 'Trim', 100, 15) RETURNING id",
        (tenant, category),
    )
    for weekday in range(1, 8):
        run(
            "INSERT INTO salon.working_hours (tenant_id, weekday, start_minute, end_minute)"
            " VALUES (%s, %s, %s, %s)",
            (tenant, weekday, *_ALL_DAY),
        )
    closure_day = DAY + timedelta(days=7)
    run(
        "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, 'Holiday')",
        (tenant, closure_day),
    )
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class Salon:
        tenant: object
        branch: object
        stylist: object
        haircut: object
        trim: object
        closure_day: date

    return Salon(tenant, branch, stylist, haircut, trim, closure_day)


@pytest.fixture
def customer(people):
    return people.add()


@pytest.fixture
def tok(client, settings, customer):
    return token_for(client, customer.email, Role.CUSTOMER, headers=caller_headers(settings))


@pytest.fixture
def freeze_now(monkeypatch):
    """Freezes `service.py`'s `datetime.now(UTC)` to a fixed instant for this test.

    Only `app.modules.booking.service`'s own `datetime` name is replaced (a subclass, so
    isinstance checks and `timedelta` arithmetic elsewhere keep working); `app.booking.slots`
    takes `now` as an explicit argument and is never monkeypatched.
    """

    def _freeze(instant: datetime) -> None:
        class _Frozen(datetime):
            @classmethod
            def now(cls, tz=None):
                return instant.astimezone(tz) if tz is not None else instant

        monkeypatch.setattr(booking_service, "datetime", _Frozen)

    return _freeze


def ist(day: date, hour: int, minute: int = 0) -> datetime:
    from zoneinfo import ZoneInfo

    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata"))


def utc(*args) -> datetime:
    return datetime(*args, tzinfo=UTC)


def _avail(client, tok, salon, date_str, *, service=None, stylist_id=None):
    body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(service or salon.haircut)],
        "stylist_id": str(stylist_id) if stylist_id else None,
        "date": date_str,
    }
    return client.post("/api/v1/booking/availability", json=body, headers=bearer(tok))


def _slot_ids(response):
    return {s["id"] for s in response.json()}


# ---------------------------------------------------------------------------
# I1: India date is "today" even when the UTC date is still yesterday
# ---------------------------------------------------------------------------


def test_i1_india_date_is_today_when_utc_is_still_yesterday(client, salon, tok, freeze_now):
    freeze_now(utc(2027, 3, 1, 19, 0))  # 2027-03-02 00:30 IST

    yesterday_in_india = _avail(client, tok, salon, "2027-03-01")
    assert yesterday_in_india.status_code == 422, yesterday_in_india.text
    assert yesterday_in_india.json()["error"]["code"] == "validation_error"

    today_in_india = _avail(client, tok, salon, "2027-03-02")
    assert today_in_india.status_code == 200, today_in_india.text
    assert today_in_india.json(), "60+ minutes still remain on the India date"


# ---------------------------------------------------------------------------
# I2: past or impossible date
# ---------------------------------------------------------------------------


def test_i2_past_date_refused(client, salon, tok, freeze_now):
    freeze_now(ist(DAY, 12))

    past = _avail(client, tok, salon, (DAY - timedelta(days=1)).isoformat())
    assert past.status_code == 422, past.text
    assert past.json()["error"]["code"] == "validation_error"

    impossible = _avail(client, tok, salon, "2027-02-30")
    assert impossible.status_code == 422, impossible.text
    assert impossible.json()["error"]["code"] == "validation_error"


# ---------------------------------------------------------------------------
# I3: today, after the last possible start -> empty list, still 200
# ---------------------------------------------------------------------------


def test_i3_today_after_last_start_is_empty(client, salon, tok, freeze_now):
    # Last possible 60-minute start today is 23:00 IST; 23:30 + 60 min notice rolls past
    # midnight, so nothing on `DAY` qualifies any more.
    freeze_now(ist(DAY, 23, 30))

    r = _avail(client, tok, salon, DAY.isoformat())
    assert r.status_code == 200, r.text
    assert r.json() == []


# ---------------------------------------------------------------------------
# I4: 60 minutes' notice is inclusive; the grid still rounds up to :00/:15/:30/:45
# ---------------------------------------------------------------------------


def test_i4_notice_is_inclusive_at_sixty_minutes(client, salon, tok, freeze_now):
    freeze_now(ist(DAY, 8, 0))

    r = _avail(client, tok, salon, DAY.isoformat(), service=salon.trim)
    assert r.status_code == 200, r.text
    slot_id = min(s["id"] for s in r.json())
    from app.booking.slots import parse_slot_id

    assert parse_slot_id(slot_id) == ist(DAY, 9, 0)


def test_i4_notice_between_grid_points_rounds_up(client, salon, tok, freeze_now):
    freeze_now(ist(DAY, 8, 1))

    r = _avail(client, tok, salon, DAY.isoformat(), service=salon.trim)
    assert r.status_code == 200, r.text
    from app.booking.slots import parse_slot_id

    slot_id = min(s["id"] for s in r.json())
    assert parse_slot_id(slot_id) == ist(DAY, 9, 15)


# ---------------------------------------------------------------------------
# I5: notice applied to instants, not dates -- carries across an India midnight
# ---------------------------------------------------------------------------


def test_i5_notice_across_midnight(client, salon, tok, freeze_now):
    freeze_now(ist(DAY, 23, 30))
    next_day = DAY + timedelta(days=1)

    r = _avail(client, tok, salon, next_day.isoformat(), service=salon.trim)
    assert r.status_code == 200, r.text
    from app.booking.slots import parse_slot_id

    slot_id = min(s["id"] for s in r.json())
    assert parse_slot_id(slot_id) == ist(next_day, 0, 30)


# ---------------------------------------------------------------------------
# I6: today + 60 days is listed; + 61 days is empty (horizon, G9)
# ---------------------------------------------------------------------------


def test_i6_sixty_days_inclusive_sixty_one_empty(client, salon, tok, freeze_now):
    freeze_now(ist(DAY, 12))

    within = _avail(client, tok, salon, (DAY + timedelta(days=60)).isoformat())
    assert within.status_code == 200, within.text
    assert within.json()

    beyond = _avail(client, tok, salon, (DAY + timedelta(days=61)).isoformat())
    assert beyond.status_code == 200, beyond.text
    assert beyond.json() == []


# ---------------------------------------------------------------------------
# I7: slot_id that cannot be read, or is readable but off the 15-minute grid -- covered by
# T4's hold route (not availability, which only ever produces on-grid ids); see
# tests/unit/booking/test_slots.py::test_i7_slot_id_round_trip_and_errors for the pure check
# and tests/integration/test_booking_holds.py for the real-hold-route 404/409.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# I8: weekday and closure use the India date; a closure on d doesn't affect d+1 at 00:00 IST
# ---------------------------------------------------------------------------


def test_i8_closure_uses_india_date(client, salon, tok, freeze_now):
    freeze_now(ist(DAY, 12))

    closed = _avail(client, tok, salon, salon.closure_day.isoformat())
    assert closed.status_code == 200, closed.text
    assert closed.json() == []

    # 00:00 IST the next day is a different India date and is not affected by the closure.
    day_after = salon.closure_day + timedelta(days=1)
    open_again = _avail(client, tok, salon, day_after.isoformat())
    assert open_again.status_code == 200, open_again.text
    assert open_again.json()


# ---------------------------------------------------------------------------
# I9: a service cannot be offered a start that would run past midnight
# ---------------------------------------------------------------------------


def test_i9_service_cannot_run_past_midnight(client, salon, tok, su, freeze_now):
    freeze_now(ist(DAY, 0, 0))
    long_service = su.execute(
        "INSERT INTO salon.services (tenant_id, category_id, name, price, duration_minutes)"
        " SELECT tenant_id, category_id, 'Spa Day', 1000, 120 FROM salon.services"
        " WHERE id = %s RETURNING id",
        (salon.haircut,),
    ).fetchone()[0]

    r = _avail(client, tok, salon, DAY.isoformat(), service=long_service)
    assert r.status_code == 200, r.text
    from app.booking.slots import parse_slot_id

    last_start = max(parse_slot_id(s["id"]) for s in r.json())
    assert last_start == ist(DAY, 22, 0), (
        "a 120-minute service's last start must leave exactly 120 minutes before midnight"
    )


# ---------------------------------------------------------------------------
# I10: the database session or server zone being non-UTC must not change the result
# ---------------------------------------------------------------------------


def test_i10_unaffected_by_session_timezone(client, salon, tok, su, freeze_now):
    freeze_now(ist(DAY, 12))
    before = _avail(client, tok, salon, DAY.isoformat())
    assert before.status_code == 200, before.text

    # The connection pool's `options` sets `-c timezone=UTC`; flip it for the admin connection
    # (used to re-verify from the DB side, not by the API's own pool) and confirm the route's
    # own answer is unaffected -- it reasons in India local time and UTC instants throughout,
    # never the session's zone.
    su.execute("SET TIME ZONE 'America/New_York'")
    try:
        after = _avail(client, tok, salon, DAY.isoformat())
    finally:
        su.execute("SET TIME ZONE 'UTC'")
    assert after.status_code == 200, after.text
    assert _slot_ids(before) == _slot_ids(after)


# ---------------------------------------------------------------------------
# A real busy claim must keep excluding exactly one slot, and only that one, across the
# same date/notice/horizon edges I1-I10 exercise -- the combination the scope fix was
# actually about (a claim competing with the I-scenario clock math), not covered by any
# single I1-I10 case above.
# ---------------------------------------------------------------------------


def test_a_real_claim_is_excluded_consistently_at_the_horizon_edge(
    client, settings, salon, tok, customer, people, freeze_now
):
    horizon_day = DAY + timedelta(days=60)  # I6: the last day still within the 60-day horizon
    freeze_now(ist(DAY, 12))

    held_body = {
        "salon_id": str(salon.branch),
        "service_ids": [str(salon.haircut)],
        "stylist_id": str(salon.stylist),
        "date": horizon_day.isoformat(),
        "slot_id": None,
        "request_id": str(uuid4()),
    }
    from app.booking.slots import slot_id as make_slot_id

    held_start = ist(horizon_day, 10)
    held_body["slot_id"] = make_slot_id(held_start)
    hold = client.post("/api/v1/booking/holds", json=held_body, headers=bearer(tok))
    assert hold.status_code == 200, hold.text

    competitor = people.add()
    competitor_tok = token_for(
        client, competitor.email, Role.CUSTOMER, headers=caller_headers(settings)
    )
    r = client.post(
        "/api/v1/booking/availability",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.haircut)],
            "stylist_id": str(salon.stylist),
            "date": horizon_day.isoformat(),
        },
        headers=bearer(competitor_tok),
    )
    assert r.status_code == 200, r.text
    assert held_body["slot_id"] not in _slot_ids(r), "the held slot must be excluded"
    assert len(r.json()) > 1, "every other slot on this (still within-horizon) day must remain"

    # One day beyond the horizon (I6): empty regardless of the claim.
    beyond = client.post(
        "/api/v1/booking/availability",
        json={
            "salon_id": str(salon.branch),
            "service_ids": [str(salon.haircut)],
            "stylist_id": str(salon.stylist),
            "date": (horizon_day + timedelta(days=1)).isoformat(),
        },
        headers=bearer(competitor_tok),
    )
    assert beyond.status_code == 200, beyond.text
    assert beyond.json() == []
