"""How far ahead a salon takes bookings (advance booking contract, "Rule")."""

from datetime import date, datetime, timedelta

import pytest

from app.booking import slots as s


def india(day: date, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=s.INDIA)


@pytest.mark.parametrize(
    ("today", "last_days"),
    [
        (date(2026, 12, 31), [(1, 3), (2, 10), (3, 17), (4, 24)]),  # Thursday
        (date(2027, 1, 3), [(1, 3), (2, 10), (3, 17), (4, 24)]),  # Sunday
        (date(2027, 1, 4), [(1, 10), (2, 17), (3, 24), (4, 31)]),  # Monday
    ],
)
def test_the_table_of_the_contract(today, last_days):
    for weeks, january in last_days:
        assert s.last_open_date(india(today), weeks) == date(2027, 1, january)


def test_new_dates_open_on_monday_at_midnight_india():
    sunday = india(date(2027, 1, 3), 23, 59)
    monday = sunday + timedelta(minutes=1)
    assert s.last_open_date(sunday, 1) == date(2027, 1, 3)
    assert s.last_open_date(monday, 1) == date(2027, 1, 10)
    assert s.next_opening(sunday, 1) == date(2027, 1, 4)
    assert s.next_opening(monday, 1) == date(2027, 1, 11)
    # The same instants given in UTC: Sunday 18:29 and 18:30.
    assert s.last_open_date(sunday.astimezone(s.UTC), 1) == date(2027, 1, 3)
    assert s.last_open_date(monday.astimezone(s.UTC), 1) == date(2027, 1, 10)


def test_across_the_year_end():
    assert s.last_open_date(india(date(2026, 12, 28)), 1) == date(2027, 1, 3)
    assert s.last_open_date(india(date(2026, 12, 27)), 2) == date(2027, 1, 3)


def test_null_is_sixty_days_with_no_next_opening():
    now = india(date(2026, 12, 31))
    assert s.last_open_date(now, None) == date(2027, 3, 1)
    assert s.next_opening(now, None) is None


def test_slots_and_holds_end_with_the_window():
    now = india(date(2026, 12, 31))
    day = date(2027, 1, 4)
    assert s.slots(day, now, [(600, 660)], 60, weeks=1) == []
    assert s.slots(day, now, [(600, 660)], 60, weeks=2) == [s.instant(day, 600)]
    assert not s.start_allowed(s.instant(day, 600), now, weeks=1)
    assert s.start_allowed(s.instant(day, 600), now, weeks=2)
