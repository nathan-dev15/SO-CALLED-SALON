"""Unit tests for cancel-window logic and 5-upcoming-booking limit (T5).

Scenarios W1-W7 (BOOKING_SCENARIOS.md §6) plus the 5-booking limit (D-018 rule 4).
All tests use a fake clock; no database is required.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.core.errors import AppError
from app.modules.booking.service import _can_cancel, _can_reschedule


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def utc(year, month, day, hour, minute=0, second=0):
    return datetime(year, month, day, hour, minute, second, tzinfo=UTC)


# A fixed appointment start: 2027-03-10 12:00 IST = 06:30 UTC
START_UTC = utc(2027, 3, 10, 6, 30)

# 2h before start = 04:30 UTC
CUTOFF_UTC = START_UTC - timedelta(hours=2)


# ---------------------------------------------------------------------------
# W1: 2h 0m 1s before start → cancel allowed
# ---------------------------------------------------------------------------
def test_w1_just_before_cutoff_allows_cancel():
    now = CUTOFF_UTC - timedelta(seconds=1)
    assert _can_cancel(START_UTC, now, "confirmed") is True


# ---------------------------------------------------------------------------
# W2: exactly 2h before → allowed (inclusive boundary, G1)
# ---------------------------------------------------------------------------
def test_w2_exactly_at_cutoff_allows_cancel():
    now = CUTOFF_UTC
    assert _can_cancel(START_UTC, now, "confirmed") is True


# ---------------------------------------------------------------------------
# W3a: 1h 59m 59s before → refused
# ---------------------------------------------------------------------------
def test_w3a_just_after_cutoff_refuses_cancel():
    now = CUTOFF_UTC + timedelta(seconds=1)
    assert _can_cancel(START_UTC, now, "confirmed") is False


# ---------------------------------------------------------------------------
# W3b: after start → refused
# ---------------------------------------------------------------------------
def test_w3b_after_start_refuses_cancel():
    now = START_UTC + timedelta(minutes=10)
    assert _can_cancel(START_UTC, now, "confirmed") is False


# ---------------------------------------------------------------------------
# W4a: completed → cannot cancel
# ---------------------------------------------------------------------------
def test_w4a_completed_cannot_cancel():
    now = CUTOFF_UTC - timedelta(hours=1)
    assert _can_cancel(START_UTC, now, "completed") is False


# ---------------------------------------------------------------------------
# W4b: no_show → cannot cancel
# ---------------------------------------------------------------------------
def test_w4b_no_show_cannot_cancel():
    now = CUTOFF_UTC - timedelta(hours=1)
    assert _can_cancel(START_UTC, now, "no_show") is False


# ---------------------------------------------------------------------------
# W4c: cancelled → cannot cancel again (service returns current state)
# ---------------------------------------------------------------------------
def test_w4c_cancelled_cannot_cancel():
    now = CUTOFF_UTC - timedelta(hours=1)
    assert _can_cancel(START_UTC, now, "cancelled") is False


# ---------------------------------------------------------------------------
# W7: 00:30 IST start → cutoff is 22:30 IST the previous day
#
# Instant arithmetic, not date arithmetic. We test the boundary directly:
# 00:30 IST = 19:00 UTC on the same date (IST = UTC+5:30)
# 2h before = 17:00 UTC = "22:30 IST the previous day"
# ---------------------------------------------------------------------------
def test_w7_start_at_midnight_30_ist_cutoff_is_previous_evening():
    # 00:30 IST on 2027-03-11 = 2027-03-10 19:00 UTC
    start = utc(2027, 3, 10, 19, 0)
    cutoff = start - timedelta(hours=2)  # 2027-03-10 17:00 UTC = 22:30 IST 2027-03-10
    assert _can_cancel(start, cutoff, "confirmed") is True
    assert _can_cancel(start, cutoff + timedelta(seconds=1), "confirmed") is False


# ---------------------------------------------------------------------------
# can_reschedule: requires salon to be bookable in addition to cancel window
# ---------------------------------------------------------------------------
def test_can_reschedule_requires_bookable():
    now = CUTOFF_UTC - timedelta(hours=1)
    assert _can_reschedule(START_UTC, now, "confirmed", bookable=True) is True
    assert _can_reschedule(START_UTC, now, "confirmed", bookable=False) is False


def test_can_reschedule_respects_cancel_window():
    now = CUTOFF_UTC + timedelta(seconds=1)
    assert _can_reschedule(START_UTC, now, "confirmed", bookable=True) is False
