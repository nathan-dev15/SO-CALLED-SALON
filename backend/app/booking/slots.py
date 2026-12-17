"""Pure slot computation (D-018, G9). No database, no clock: the caller passes `now`.

Rules: 15-minute grid from 00:00 India time, start at least 60 minutes ahead (inclusive),
at most 60 India days ahead (inclusive), a service never crosses midnight or closing time,
a slot overlapping busy time is not offered. Weekday and closures come from the India date.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

INDIA = ZoneInfo("Asia/Kolkata")
GRID_MINUTES = 15
NOTICE = timedelta(minutes=60)
HORIZON_DAYS = 60
DAY_MINUTES = 24 * 60


class PastDate(ValueError):
    """The date is before today in India (422)."""


class BadSlotId(ValueError):
    """The slot id cannot be read (404)."""


class OffGrid(ValueError):
    """Readable, but not on the 15-minute grid (409)."""


@dataclass(frozen=True)
class Busy:
    """Occupied time of one stylist. `customer_id` and `appointment_id` let the caller's own
    live hold and the appointment being moved be ignored."""

    start: datetime
    end: datetime
    customer_id: UUID | None = None
    appointment_id: UUID | None = None
    is_hold: bool = False


def india_today(now: datetime) -> date:
    return now.astimezone(INDIA).date()


def instant(day: date, minute: int) -> datetime:
    """The instant `minute` minutes after 00:00 India time on `day` (may be 1440)."""
    midnight = datetime(day.year, day.month, day.day, tzinfo=INDIA)
    return (midnight + timedelta(minutes=minute)).astimezone(UTC)


def slot_id(start: datetime) -> str:
    return start.astimezone(UTC).strftime("%Y%m%dT%H%MZ")


def parse_slot_id(value: str) -> datetime:
    try:
        parsed = datetime.strptime(value, "%Y%m%dT%H%MZ").replace(tzinfo=UTC)
    except ValueError as error:
        raise BadSlotId(value) from error
    if slot_id(parsed) != value:
        raise BadSlotId(value)
    return parsed


def check_on_grid(start: datetime) -> None:
    local = start.astimezone(INDIA)
    if local.second or local.microsecond or (local.hour * 60 + local.minute) % GRID_MINUTES:
        raise OffGrid(slot_id(start))


def check_date(day: date, now: datetime) -> bool:
    """Raise `PastDate` for a past day; True when the day is within 60 days, else False."""
    today = india_today(now)
    if day < today:
        raise PastDate(day.isoformat())
    return day <= today + timedelta(days=HORIZON_DAYS)


def start_allowed(start: datetime, now: datetime) -> bool:
    """Notice and horizon check used by both availability and hold (G9)."""
    if start < now + NOTICE:
        return False
    return start.astimezone(INDIA).date() <= india_today(now) + timedelta(days=HORIZON_DAYS)


def intersect(
    first: Sequence[tuple[int, int]], second: Sequence[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Overlap of two lists of (start_minute, end_minute) periods."""
    result = []
    for a_start, a_end in first:
        for b_start, b_end in second:
            start, end = max(a_start, b_start), min(a_end, b_end)
            if start < end:
                result.append((start, end))
    return sorted(result)


def _ignored(busy: Busy, customer_id: UUID | None, reschedule_id: UUID | None) -> bool:
    if reschedule_id is not None and busy.appointment_id == reschedule_id:
        return True
    return busy.is_hold and customer_id is not None and busy.customer_id == customer_id


def slots(
    day: date,
    now: datetime,
    windows: Iterable[tuple[int, int]],
    duration_minutes: int,
    busy: Iterable[Busy] = (),
    *,
    customer_id: UUID | None = None,
    reschedule_id: UUID | None = None,
    closed: bool = False,
    bookable: bool = True,
) -> list[datetime]:
    """Start instants (UTC) a stylist can begin a booking of `duration_minutes` on `day`.

    `windows` are the stylist's bookable periods for that India date as minutes from midnight
    (already the intersection of opening and stylist hours). Raises `PastDate` for a past day.
    """
    within_horizon = check_date(day, now)
    if not bookable or closed or not within_horizon or duration_minutes <= 0:
        return []
    blocking = [b for b in busy if not _ignored(b, customer_id, reschedule_id)]
    found = []
    for window_start, window_end in sorted(windows):
        first = -(-max(window_start, 0) // GRID_MINUTES) * GRID_MINUTES
        last = min(window_end, DAY_MINUTES) - duration_minutes
        for minute in range(first, last + 1, GRID_MINUTES):
            start = instant(day, minute)
            end = start + timedelta(minutes=duration_minutes)
            if not start_allowed(start, now):
                continue
            if any(b.start < end and start < b.end for b in blocking):
                continue
            found.append(start)
    return sorted(set(found))


def merge_any(per_stylist: Iterable[Sequence[datetime]]) -> list[datetime]:
    """"Any stylist": a start is offered when at least one stylist can take it."""
    return sorted({start for starts in per_stylist for start in starts})
