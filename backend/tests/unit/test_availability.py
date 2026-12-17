"""Slot calculation, pure (sprint-04 S4-03 acceptance criteria): no database, no real clock.

Everything here is expressed in minutes-since-local-midnight, exactly as `service.py`'s
`get_availability` converts real rows and a real clock into before calling
`compute_available_starts`. `_Period`, `_slot_is_free` and `compute_available_starts` are the
module's private pure-computation layer; importing them directly (rather than going through
`get_availability`) is deliberate here, per TASK_QUEUE.md's S4-03: "slot calculation with a
fake clock and static hours data. No real database needed."
"""

from uuid import uuid4

from app.modules.booking.service import (
    MINUTES_PER_DAY,
    _Period,
    _slot_is_free,
    compute_available_starts,
)

NINE_TO_SIX = [_Period(9 * 60, 18 * 60)]  # 540..1080, the typical branch working-hours row
TEN_TO_THREE = [_Period(10 * 60, 15 * 60)]  # 600..900, a typical stylist_hours row


# --- _slot_is_free -----------------------------------------------------------------------


def test_a_slot_is_free_when_it_fits_a_period_and_nothing_is_busy():
    assert _slot_is_free(NINE_TO_SIX, [], start_minute=540, end_minute=570)


def test_a_slot_is_not_free_when_it_starts_before_every_period():
    assert not _slot_is_free(NINE_TO_SIX, [], start_minute=500, end_minute=530)


def test_a_slot_is_not_free_when_it_ends_after_every_period():
    assert not _slot_is_free(NINE_TO_SIX, [], start_minute=1060, end_minute=1090)


def test_a_slot_is_not_free_when_it_overlaps_a_busy_range():
    busy = [(600, 630)]
    assert not _slot_is_free(NINE_TO_SIX, busy, start_minute=615, end_minute=645)


def test_a_slot_touching_but_not_overlapping_a_busy_range_is_free():
    # [600, 630) busy; a slot starting exactly when it ends, or ending exactly when it starts,
    # does not overlap it (half-open ranges, same convention as `stylist_claims.during`).
    busy = [(600, 630)]
    assert _slot_is_free(NINE_TO_SIX, busy, start_minute=630, end_minute=660)
    assert _slot_is_free(NINE_TO_SIX, busy, start_minute=570, end_minute=600)


def test_a_slot_with_no_periods_at_all_is_never_free():
    assert not _slot_is_free([], [], start_minute=540, end_minute=570)


# --- compute_available_starts -------------------------------------------------------------


def _one_stylist(periods=None, busy=None, **kwargs):
    stylist_id = uuid4()
    return compute_available_starts(
        stylist_ids=[stylist_id],
        stylist_periods={stylist_id: periods},
        busy={stylist_id: busy or []},
        **kwargs,
    )


def test_a_full_open_day_offers_every_grid_start_that_fits_the_duration():
    starts = _one_stylist(
        periods=None,
        branch_periods=NINE_TO_SIX,
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert starts[0] == 540
    assert starts[-1] == 1050  # 1050 + 30 = 1080, the last start that still fits
    assert len(starts) == (1050 - 540) // 15 + 1
    assert all(start % 15 == 0 for start in starts)


def test_a_duration_that_would_cross_midnight_is_never_offered():
    starts = compute_available_starts(
        stylist_ids=[uuid4()],
        stylist_periods={},
        branch_periods=[_Period(0, MINUTES_PER_DAY)],
        busy={},
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert max(starts) + 30 <= MINUTES_PER_DAY
    assert MINUTES_PER_DAY - 15 not in starts  # would end at 1 minute past midnight


def test_a_busy_range_removes_only_the_starts_it_overlaps():
    starts = _one_stylist(
        periods=None,
        branch_periods=NINE_TO_SIX,
        busy=[(600, 630)],  # 10:00-10:30
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert 570 in starts  # 09:30-10:00, ends exactly when the busy range starts
    assert 585 not in starts  # 09:45-10:15, overlaps the busy range
    assert 600 not in starts
    assert 615 not in starts
    assert 630 in starts  # 10:30-11:00, starts exactly when the busy range ends


def test_the_minimum_notice_cutoff_removes_only_earlier_starts():
    starts = _one_stylist(
        periods=None,
        branch_periods=NINE_TO_SIX,
        duration_minutes=30,
        cutoff_minute=600,  # 10:00
    )
    assert 585 not in starts
    assert 600 in starts
    assert 615 in starts


def test_a_cutoff_outside_the_whole_day_filters_nothing_for_a_future_date():
    # `get_availability` passes a `cutoff_minute` this far out of range for any date other than
    # today, so the 60-minute minimum notice only ever bites on the current date.
    starts = _one_stylist(
        periods=None,
        branch_periods=NINE_TO_SIX,
        duration_minutes=30,
        cutoff_minute=-10_000,
    )
    assert starts[0] == 540


def test_a_stylist_with_their_own_hours_uses_them_instead_of_branch_hours():
    # BOOKING_SCENARIOS.md G18 / `app.db.booking._eligible_stylists`: a stylist's own
    # `stylist_hours` rows for the day override the branch's `working_hours` entirely --
    # an OR-fallback, not a set intersection.
    starts = _one_stylist(
        periods=TEN_TO_THREE,
        branch_periods=NINE_TO_SIX,
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert 540 not in starts  # 09:00, inside branch hours but before this stylist's own 10:00
    assert 600 in starts
    assert 870 in starts  # 14:30-15:00, the last slot that fits this stylist's own hours
    assert 885 not in starts  # would run past 15:00


def test_a_stylist_with_no_hours_rows_at_all_falls_back_to_branch_hours():
    # `stylist_periods[id] is None` means "zero `stylist_hours` rows at all" here.
    starts = _one_stylist(
        periods=None,
        branch_periods=NINE_TO_SIX,
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert 540 in starts
    assert 1050 in starts


def test_a_stylist_with_rows_for_other_days_but_not_today_has_the_day_off():
    # `stylist_periods[id] == []` (rows exist, just none for this weekday) is a real day off,
    # not a branch-hours fallback -- distinct from the `None` case above.
    starts = _one_stylist(
        periods=[],
        branch_periods=NINE_TO_SIX,
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert starts == []


def test_any_available_offers_a_start_if_at_least_one_stylist_is_free():
    busy_stylist, free_stylist = uuid4(), uuid4()
    starts = compute_available_starts(
        stylist_ids=[busy_stylist, free_stylist],
        stylist_periods={busy_stylist: None, free_stylist: None},
        branch_periods=NINE_TO_SIX,
        busy={busy_stylist: [(540, 1080)], free_stylist: []},
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert 540 in starts  # the busy stylist is out all day, but the free one is not


def test_any_available_offers_nothing_when_every_stylist_is_busy_at_that_start():
    a, b = uuid4(), uuid4()
    starts = compute_available_starts(
        stylist_ids=[a, b],
        stylist_periods={a: None, b: None},
        branch_periods=NINE_TO_SIX,
        busy={a: [(540, 570)], b: [(540, 570)]},
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert 540 not in starts
    assert 570 in starts


def test_no_working_hours_at_all_offers_nothing():
    starts = _one_stylist(
        periods=None,
        branch_periods=[],
        duration_minutes=30,
        cutoff_minute=0,
    )
    assert starts == []


def test_a_longer_duration_shrinks_the_window_of_valid_starts():
    short = _one_stylist(periods=None, branch_periods=NINE_TO_SIX, duration_minutes=15, cutoff_minute=0)
    long = _one_stylist(periods=None, branch_periods=NINE_TO_SIX, duration_minutes=120, cutoff_minute=0)
    assert long[-1] < short[-1]
    assert long[-1] == 1080 - 120
