from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest

from app.booking import slots as s

DAY = date(2027, 3, 10)
FULL = [(9 * 60, 18 * 60)]


def utc(*args):
    return datetime(*args, tzinfo=UTC)


def ist(day, hour, minute=0):
    return s.instant(day, hour * 60 + minute)


NOW = ist(date(2027, 3, 1), 12)  # 2027-03-01 12:00 IST


def starts(day=DAY, now=NOW, windows=FULL, duration=60, **kw):
    return s.slots(day, now, windows, duration, **kw)


def test_i1_india_date_is_today_when_utc_is_still_yesterday():
    now = utc(2027, 3, 1, 19, 0)  # 00:30 IST on 2 March
    assert s.india_today(now) == date(2027, 3, 2)
    with pytest.raises(s.PastDate):
        s.check_date(date(2027, 3, 1), now)
    assert s.check_date(date(2027, 3, 2), now) is True


def test_i2_past_date_refused():
    with pytest.raises(s.PastDate):
        starts(day=date(2027, 2, 28))


def test_i3_today_after_last_start_is_empty():
    now = ist(DAY, 17, 30)
    assert starts(now=now) == []


def test_i4_notice_is_inclusive_at_sixty_minutes():
    now = ist(DAY, 8, 0)
    found = starts(now=now, windows=[(0, 24 * 60)], duration=15)
    assert found[0] == ist(DAY, 9, 0)
    assert s.start_allowed(ist(DAY, 9, 0), now)
    assert not s.start_allowed(ist(DAY, 8, 59), now)


def test_i4_notice_between_grid_points_rounds_up():
    now = ist(DAY, 8, 1)
    assert starts(now=now, duration=15)[0] == ist(DAY, 9, 15)


def test_i5_notice_across_midnight():
    now = ist(DAY, 23, 30)
    next_day = DAY + timedelta(days=1)
    found = starts(day=next_day, now=now, windows=[(0, 24 * 60)], duration=15)
    assert found[0] == ist(next_day, 0, 30)


def test_i6_sixty_days_inclusive_sixty_one_empty():
    today = s.india_today(NOW)
    assert starts(day=today + timedelta(days=60))
    assert starts(day=today + timedelta(days=61)) == []
    assert not s.start_allowed(ist(today + timedelta(days=61), 10), NOW)
    assert s.start_allowed(ist(today + timedelta(days=60), 10), NOW)


def test_i7_slot_id_round_trip_and_errors():
    start = ist(DAY, 10)
    assert s.parse_slot_id(s.slot_id(start)) == start
    for bad in ["", "abc", "20270310T1030", "20270230T0000Z", "20270310T0430Zx"]:
        with pytest.raises(s.BadSlotId):
            s.parse_slot_id(bad)


def test_i8_closure_uses_india_date():
    assert starts(closed=True) == []
    assert starts(closed=False)  # a closure on d-1 or d+1 is the caller's data for that date


def test_i9_service_cannot_run_past_closing_or_midnight():
    assert starts(duration=120)[-1] == ist(DAY, 16)
    assert ist(DAY, 17, 15) not in starts(duration=60)
    assert starts(duration=60)[-1] == ist(DAY, 17)
    late = starts(windows=[(22 * 60, 24 * 60)], duration=45)
    assert late[-1] == ist(DAY, 23, 15) and all(
        x + timedelta(minutes=45) <= s.instant(DAY, 1440) for x in late
    )


def test_i10_unaffected_by_the_zone_of_now():
    from zoneinfo import ZoneInfo

    local = NOW.astimezone(ZoneInfo("America/New_York"))
    assert starts(now=local) == starts()
    assert all(x.tzinfo is not None for x in starts())


def test_grid_is_15_minutes_from_midnight_india():
    found = starts(windows=[(9 * 60 + 5, 10 * 60)], duration=15)
    assert found == [ist(DAY, 9, 15), ist(DAY, 9, 30), ist(DAY, 9, 45)]


def test_busy_blocks_overlap_but_touching_is_fine():
    busy = [s.Busy(ist(DAY, 10), ist(DAY, 11))]
    found = starts(busy=busy)
    assert ist(DAY, 9) in found and ist(DAY, 11) in found
    assert ist(DAY, 9, 15) not in found and ist(DAY, 10, 45) not in found


def test_own_live_hold_is_ignored_but_others_are_not():
    me, other = uuid4(), uuid4()
    mine = s.Busy(ist(DAY, 10), ist(DAY, 11), customer_id=me, is_hold=True)
    theirs = s.Busy(ist(DAY, 10), ist(DAY, 11), customer_id=other, is_hold=True)
    booked = s.Busy(ist(DAY, 10), ist(DAY, 11), customer_id=me)  # appointment, not a hold
    assert ist(DAY, 10) in starts(busy=[mine], customer_id=me)
    assert ist(DAY, 10) not in starts(busy=[theirs], customer_id=me)
    assert ist(DAY, 10) not in starts(busy=[booked], customer_id=me)


def test_reschedule_id_frees_own_time_only():
    mine, other = uuid4(), uuid4()
    own = s.Busy(ist(DAY, 10), ist(DAY, 11), appointment_id=mine)
    foreign = s.Busy(ist(DAY, 12), ist(DAY, 13), appointment_id=other)
    assert ist(DAY, 10) not in starts(busy=[own])
    found = starts(busy=[own, foreign], reschedule_id=mine)
    assert ist(DAY, 10) in found and ist(DAY, 12) not in found


def test_suspended_or_not_bookable_gives_empty():
    assert starts(bookable=False) == []


def test_intersect_and_merge_any():
    assert s.intersect([(540, 1080)], [(600, 700), (1000, 1200)]) == [(600, 700), (1000, 1080)]
    assert s.intersect([(0, 10)], [(10, 20)]) == []
    a, b = [ist(DAY, 9), ist(DAY, 10)], [ist(DAY, 10), ist(DAY, 11)]
    assert s.merge_any([a, b]) == [ist(DAY, 9), ist(DAY, 10), ist(DAY, 11)]


def test_interval_and_notice_default_to_the_fixed_rules():
    now = ist(DAY, 9, 0)
    windows = [(9 * 60, 12 * 60)]
    assert s.slots(DAY, now, windows, 30) == s.slots(
        DAY, now, windows, 30, interval=15, notice=timedelta(minutes=60)
    )
    assert s.slots(DAY, now, windows, 30, interval=60, notice=timedelta(0)) == [
        ist(DAY, hour) for hour in (9, 10, 11)
    ]
