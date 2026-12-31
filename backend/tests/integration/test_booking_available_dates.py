"""`POST /api/v1/booking/available-dates`: the dates with at least one free time.

Real routes and real roles against PostgreSQL.
"""

# ruff: noqa: F811 (the fixtures imported from the neighbouring module)

import random
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import event

from app.booking.slots import india_today, instant, last_open_date, next_opening
from app.core.permissions import Role
from tests.db.conftest import Data

from .conftest import bearer, caller_headers, token_for
from .test_booking_stylist_day import (
    customer,  # noqa: F401 (fixture)
    headers,  # noqa: F401 (fixture)
    salon,  # noqa: F401 (fixture)
)

DATES = "/api/v1/booking/available-dates"
TIMES = "/api/v1/booking/availability"


def today():
    return india_today(datetime.now(UTC))


def body(salon, *, stylist=None, services=None, **extra):
    return {
        "salon_id": str(salon.branch),
        "service_ids": [str(service) for service in services or [salon.service]],
        "stylist_id": str(stylist) if stylist else None,
        **extra,
    }


def dates(client, headers, salon, **options):
    response = client.post(DATES, json=body(salon, **options), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def has_times(client, su, headers, salon, day, **options):
    su.execute("DELETE FROM identity.rate_limits")  # one date after another, not a flood
    response = client.post(
        TIMES, json=body(salon, date=day.isoformat(), **options), headers=headers
    )
    assert response.status_code == 200, response.text
    return bool(response.json())


def open_every_day(su, tenant, stylist, start=600, end=900):
    su.execute("DELETE FROM salon.stylist_hours WHERE stylist_id = %s", (stylist,))
    for weekday in range(1, 8):
        su.execute(
            "INSERT INTO salon.stylist_hours"
            " (tenant_id, stylist_id, weekday, start_minute, end_minute)"
            " VALUES (%s, %s, %s, %s, %s)",
            (tenant, stylist, weekday, start, end),
        )


def booking(su, salon, customer_id, stylist, day, start, end):
    appointment = uuid4()
    starts_at, ends_at = instant(day, start), instant(day, end)
    with su.transaction():
        su.execute(
            "INSERT INTO booking.appointments (id, tenant_id, customer_id, branch_id,"
            " stylist_id, starts_at, ends_at, total, status)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 300, 'confirmed')",
            (appointment, salon.tenant, customer_id, salon.branch, stylist, starts_at, ends_at),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, appointment_id)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s)",
            (salon.tenant, stylist, starts_at, ends_at, appointment, appointment),
        )
    return appointment


def block(su, salon, stylist, day, start=0, end=1440):
    su.execute(
        "INSERT INTO salon.stylist_time_blocks"
        " (tenant_id, stylist_id, on_date, start_minute, end_minute, group_id)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        (salon.tenant, stylist, day, start, end, uuid4()),
    )


def fill(su, salon, people, seed):
    """Random leave, holidays, date hours, blocks and bookings over the next ten weeks."""
    pick = random.Random(seed)
    stylists = (salon.stylist, salon.colleague)
    for stylist in stylists:
        open_every_day(su, salon.tenant, stylist)
    for offset in range(70):
        day = today() + timedelta(days=offset)
        if pick.random() < 0.08:
            su.execute(
                "INSERT INTO salon.closures (tenant_id, on_date, name) VALUES (%s, %s, 'H')"
                " ON CONFLICT DO NOTHING",
                (salon.tenant, day),
            )
        for stylist in stylists:
            roll = pick.random()
            if roll < 0.2:
                su.execute(
                    "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date)"
                    " VALUES (%s, %s, %s)",
                    (salon.tenant, stylist, day),
                )
            elif roll < 0.4:
                block(su, salon, stylist, day)  # the whole day
            elif roll < 0.55:
                booking(su, salon, people.add().id, stylist, day, 600, 900)  # fully booked
            elif roll < 0.65:
                su.execute(
                    "INSERT INTO salon.stylist_date_hours"
                    " (tenant_id, stylist_id, on_date, start_minute, end_minute)"
                    " VALUES (%s, %s, %s, 600, %s)",
                    (salon.tenant, stylist, day, pick.choice([615, 660])),  # 615: too short
                )
            elif roll < 0.75:
                booking(su, salon, people.add().id, stylist, day, 600, 870)  # one gap left


@pytest.mark.parametrize(
    ("seed", "weeks", "named"), [(1, None, False), (2, 3, True), (3, 1, False)]
)
def test_a_date_is_listed_exactly_when_it_has_a_time(
    client, su, salon, headers, people, seed, weeks, named
):
    fill(su, salon, people, seed)
    su.execute(
        "UPDATE salon.tenants SET advance_booking_weeks = %s WHERE id = %s", (weeks, salon.tenant)
    )
    chosen = {"stylist": salon.stylist} if named else {}

    answer = dates(client, headers, salon, **chosen)

    now = datetime.now(UTC)
    last = last_open_date(now, weeks)
    assert answer["open_until"] == last.isoformat()
    opening = next_opening(now, weeks)
    assert answer["next_opening"] == (opening and opening.isoformat())
    every = [today() + timedelta(days=n) for n in range((last - today()).days + 4)]
    expected = [
        day.isoformat() for day in every if has_times(client, su, headers, salon, day, **chosen)
    ]
    assert answer["dates"] == expected
    if weeks is None:
        assert 0 < len(expected) < 61  # the data really shuts some dates


def test_no_free_date_is_an_empty_list(client, su, salon, headers):
    su.execute(
        "INSERT INTO salon.stylist_booking_rules (tenant_id, stylist_id, accepts_bookings)"
        " VALUES (%s, %s, false), (%s, %s, false)",
        (salon.tenant, salon.stylist, salon.tenant, salon.colleague),
    )
    assert dates(client, headers, salon)["dates"] == []


def test_available_dates_needs_a_signed_in_customer(client, settings, salon, people):
    bff = caller_headers(settings)
    assert client.post(DATES, json=body(salon), headers=bff).status_code == 401
    su_person = people.add()
    token = token_for(client, su_person.email, Role.CUSTOMER, headers=bff)
    assert client.post(DATES, json=body(salon), headers={**bff, **bearer(token)}).status_code == 200


def test_available_dates_refuses_an_owner(client, settings, two_tenants, salon):
    owner = two_tenants[0]
    response = client.post(
        DATES, json=body(salon), headers={**caller_headers(settings), **bearer(owner.owner_token)}
    )
    assert response.status_code == 403, response.text


@pytest.mark.parametrize("field", ["salon_id", "service_ids", "stylist_id"])
def test_available_dates_answers_404_like_availability(client, salon, headers, field):
    sent = body(salon)
    sent[field] = [str(uuid4())] if field == "service_ids" else str(uuid4())
    assert client.post(DATES, json=sent, headers=headers).status_code == 404


def test_available_dates_is_limited_to_sixty_per_minute(
    client, salon, headers, frozen_rate_limit_clock
):
    for _ in range(60):
        assert client.post(DATES, json=body(salon), headers=headers).status_code == 200
    assert client.post(DATES, json=body(salon), headers=headers).status_code == 429


@pytest.mark.parametrize("full", [False, True], ids=["typical", "everything-booked"])
def test_ten_stylists_over_sixty_one_days(client, app, su, salon, headers, people, full):
    """The speed check of the plan; the numbers are printed with `-s`."""
    stylists = [salon.stylist, salon.colleague]
    data = Data(su)
    for _ in range(8):
        stylist = data.stylist(salon.tenant, data.membership(salon.tenant))
        su.execute(
            "INSERT INTO salon.stylist_branches (tenant_id, stylist_id, branch_id)"
            " VALUES (%s, %s, %s)",
            (salon.tenant, stylist, salon.branch),
        )
        stylists.append(stylist)
    customer_id = people.add().id
    for number, stylist in enumerate(stylists):
        open_every_day(su, salon.tenant, stylist, 540, 1260)
        for offset in range(61):
            day = today() + timedelta(days=offset)
            if full:
                su.execute(
                    "INSERT INTO salon.stylist_time_blocks"
                    " (tenant_id, stylist_id, on_date, start_minute, end_minute, group_id)"
                    " VALUES (%s, %s, %s, 540, 1260, %s)",
                    (salon.tenant, stylist, day, uuid4()),
                )
            else:  # one booking a stylist a day, none overlapping for the customer
                start = 540 + number * 30
                booking(su, salon, customer_id, stylist, day, start, start + 30)

    queries = []

    def count(*args):
        queries.append(args[2])

    engine = app.state.services.api.engine
    dates(client, headers, salon)  # warm up: sign-in caches and the connection
    event.listen(engine, "before_cursor_execute", count)
    try:
        started = time.perf_counter()
        answer = dates(client, headers, salon)
        took = time.perf_counter() - started
    finally:
        event.remove(engine, "before_cursor_execute", count)

    print(f"\n10 stylists, 61 days, full={full}: {took:.2f}s, {len(queries)} queries")
    days = len(answer["dates"])  # today drops out late in the day
    assert days == 0 if full else days in (60, 61)
    assert len(queries) < 30  # read once, not once per date or per stylist
    assert took < 10


# ---------------------------------------------------------------------------
# Moving an appointment: its own time counts as free
# ---------------------------------------------------------------------------


def fully_booked_day(su, salon, customer_id):
    """One stylist, open only today + 3, whose single period is the customer's appointment."""
    day = today() + timedelta(days=3)
    su.execute("DELETE FROM salon.stylist_hours WHERE stylist_id = %s", (salon.stylist,))
    su.execute(
        "INSERT INTO salon.stylist_hours (tenant_id, stylist_id, weekday, start_minute,"
        " end_minute) VALUES (%s, %s, %s, 600, 630)",
        (salon.tenant, salon.stylist, day.isoweekday()),
    )
    su.execute(
        "UPDATE salon.tenants SET advance_booking_weeks = NULL WHERE id = %s", (salon.tenant,)
    )
    return day, booking(su, salon, customer_id, salon.stylist, day, 600, 630)


def test_the_appointment_being_moved_counts_as_free(client, su, salon, headers, customer):
    day, mine = fully_booked_day(su, salon, customer.id)
    chosen = {"stylist": salon.stylist}
    assert day.isoformat() not in dates(client, headers, salon, **chosen)["dates"]
    assert not has_times(client, su, headers, salon, day, **chosen)

    moving = {**chosen, "reschedule_id": str(mine)}
    assert day.isoformat() in dates(client, headers, salon, **moving)["dates"]
    assert has_times(client, su, headers, salon, day, **moving)


@pytest.mark.parametrize("path", [DATES, TIMES])
def test_only_the_callers_own_confirmed_appointment_can_be_moved(
    client, su, salon, headers, people, path
):
    day, theirs = fully_booked_day(su, salon, people.add().id)
    for reschedule_id in (theirs, uuid4()):
        sent = body(salon, reschedule_id=str(reschedule_id))
        if path == TIMES:
            sent["date"] = day.isoformat()
        response = client.post(path, json=sent, headers=headers)
        assert response.status_code == 404, response.text
