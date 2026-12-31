"""Price, duration and buffer of a stylist, the buffer and daily limit in free times, and
which stylist "any stylist" takes (stylist pricing contract, "Meaning" and "Engine")."""

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from app.booking import slots as s
from app.booking.terms import Terms, quote

DAY = date(2027, 3, 10)
NOW = s.instant(date(2027, 3, 1), 12 * 60)
ME = uuid4()


@dataclass(frozen=True)
class Service:
    id: UUID
    name: str
    price: Decimal
    duration_minutes: int


CUT = Service(uuid4(), "Cut", Decimal("200.00"), 30)
COLOUR = Service(uuid4(), "Colour", Decimal("900.00"), 60)


def at(minute, day=DAY):
    return s.instant(day, minute)


def claim(start, end, **options):
    return s.Busy(at(start), at(end), **options)


def minutes(starts, day=DAY):
    return [int((start - at(0, day)).total_seconds() // 60) for start in starts]


def free(duration=30, busy=(), windows=((600, 720),), **options):
    return minutes(s.slots(DAY, NOW, windows, duration, busy, **options))


# -- Quote ---------------------------------------------------------------------


def test_with_nothing_saved_the_services_own_terms_apply():
    found = quote([CUT, COLOUR], {})
    assert found.total == Decimal("1100.00")
    assert (found.duration_minutes, found.buffer_minutes) == (90, 0)
    assert [(i.id, i.name, i.price, i.duration_minutes) for i in found.items] == [
        (CUT.id, "Cut", CUT.price, 30),
        (COLOUR.id, "Colour", COLOUR.price, 60),
    ]


def test_saved_terms_replace_what_they_name_and_null_follows_the_service():
    terms = {
        CUT.id: Terms(price=Decimal("250.00"), buffer_minutes=10),
        COLOUR.id: Terms(duration_minutes=75, buffer_minutes=15),
    }
    found = quote([CUT, COLOUR], terms)
    assert found.total == Decimal("1150.00")
    assert found.duration_minutes == 105
    assert found.buffer_minutes == 15  # the longest one, once


def test_a_saved_price_of_zero_is_a_price():
    assert quote([CUT], {CUT.id: Terms(price=Decimal("0.00"))}).total == 0


# -- Buffer --------------------------------------------------------------------


def test_the_buffer_must_stay_clear_of_a_later_booking():
    busy = [claim(660, 690)]
    assert free(busy=busy) == [600, 615, 630, 690]
    assert free(busy=busy, buffer_minutes=15) == [600, 615, 690]


def test_the_buffer_may_run_past_closing_and_into_a_block():
    assert free(windows=((600, 660),), buffer_minutes=30) == [600, 615, 630]
    assert free(blocked=[claim(660, 690)], buffer_minutes=30) == [600, 615, 630, 690]


def test_an_earlier_booking_holds_its_own_buffer():
    assert free(busy=[claim(600, 645)])[0] == 645  # the claim already includes the buffer


# -- Daily limit ---------------------------------------------------------------


def test_a_day_at_the_limit_has_no_times():
    busy = [claim(600, 630), claim(660, 690)]
    assert free(busy=busy, daily_limit=3)
    assert free(busy=busy, daily_limit=2) == []


def test_the_callers_hold_and_the_appointment_being_moved_are_not_counted():
    moved = uuid4()
    busy = [
        claim(600, 630, customer_id=ME, is_hold=True),
        claim(630, 660, appointment_id=moved),
        claim(660, 690, is_hold=True),  # someone else's live hold counts
    ]
    assert s.booked_on(DAY, busy, ME, moved) == 1
    assert s.booked_on(DAY, busy, ME, None) == 2
    assert free(busy=busy, daily_limit=2, customer_id=ME, reschedule_id=moved)


def test_bookings_are_counted_on_the_india_date_they_start():
    busy = [
        s.Busy(at(1425, DAY - timedelta(days=1)), at(15)),  # started yesterday
        claim(1425, 1455),
        s.Busy(at(0, DAY + timedelta(days=1)), at(30, DAY + timedelta(days=1))),
    ]
    assert s.booked_on(DAY, busy, ME, None) == 1


# -- Any stylist ---------------------------------------------------------------


def test_each_time_is_listed_once_with_the_first_stylist_that_is_free():
    offers = [([at(600), at(660)], "first"), ([at(630), at(660)], "second")]
    assert s.first_free(offers) == [(at(600), "first"), (at(630), "second"), (at(660), "first")]


# -- Properties ----------------------------------------------------------------


def fits(minute, closes, duration, buffer, busy, blocked):
    """The rule of the contract, stated again for one start."""
    start, end = at(minute), at(minute + duration)
    kept = end + timedelta(minutes=buffer)
    return (
        minute + duration <= closes
        and not any(b.start < end and start < b.end for b in blocked)
        and not any(b.start < kept and start < b.end for b in busy)
    )


def test_every_offered_time_obeys_the_rules_and_no_other_time_does():
    pick = random.Random(7)
    for _ in range(400):
        opens = pick.randrange(0, 1200, 15)
        closes = pick.randrange(opens + 15, 1441, 15)
        duration = pick.choice([15, 30, 45, 90])
        buffer = pick.choice([0, 5, 30, 120])
        limit = pick.choice([None, 1, 3, 6])

        def periods(count):
            made = []
            for _ in range(count):
                start = pick.randrange(0, 1430, 5)
                made.append(claim(start, start + pick.randrange(5, 120, 5)))
            return made

        busy, blocked = periods(pick.randrange(0, 6)), periods(pick.randrange(0, 3))
        found = free(
            duration, busy, ((opens, closes),),
            blocked=blocked, buffer_minutes=buffer, daily_limit=limit,
        )

        expected = [
            m for m in range(opens, 1440, 15) if fits(m, closes, duration, buffer, busy, blocked)
        ]
        if limit is not None and len(busy) >= limit:
            expected = []
        assert found == expected, (opens, closes, duration, buffer, limit, busy, blocked)
