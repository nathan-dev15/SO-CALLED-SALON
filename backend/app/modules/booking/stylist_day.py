"""When one stylist can be booked on one India date.

Customer booking (dates, availability, hold, confirm) and the owner's preview and conflict
checks share this, so all of them judge the same way. Call it inside a transaction that may
read these tables: a customer with the tenant in scope, or the owner. Customers may not read
leave or block reasons, so no query here selects them.

Order on one date: salon holiday, then full-day leave, then date hours, else own weekly hours,
else salon hours. Blocks and bookings are then taken out; a stylist who accepts no bookings,
or does not perform a chosen service, is closed, and a day at the daily limit offers nothing.

What a booking costs and takes differs by stylist: `Schedule.quote` is the one place that
works it out.
"""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.booking.slots import (
    GRID_MINUTES,
    INDIA,
    NOTICE,
    Busy,
    booked_on,
    india_today,
    instant,
    slots,
)
from app.booking.terms import CatalogService, Quote, Terms, quote
from app.db.days_off import days_off
from app.modules.booking import repository as repo

# advisory_lock namespace, by stylist id: booking takes it shared, owner writes exclusive.
STYLIST_LOCK = "stylist"
# Taken exclusive by stylist id, after STYLIST_LOCK, by a booker of a stylist with a daily limit.
CAPACITY_LOCK = "stylist_capacity"

# What a customer reads when a live hold is stopped, by reason.
_STOPPED = {
    "holiday": "The salon is closed on this date. Please choose another date.",
    "leave": "This stylist is no longer available on this date. Please choose another time.",
    "blocked": "This stylist is no longer available at this time. Please choose another time.",
}

Periods = list[tuple[int, int]]  # (start_minute, end_minute)
Week = Sequence[tuple[int, int, int]]  # (weekday, start_minute, end_minute)


def within(start: datetime, end: datetime, windows: Sequence[tuple[int, int]]) -> bool:
    """The whole of [start, end) lies inside one window of the India date of `start`."""
    day = start.astimezone(INDIA).date()
    return any(
        instant(day, opens) <= start and end <= instant(day, closes) for opens, closes in windows
    )


@dataclass(frozen=True)
class Rules:
    """A stylist's booking rules; the defaults are those of a stylist with none saved."""

    slot_interval_minutes: int = GRID_MINUTES
    advance_notice_minutes: int = int(NOTICE.total_seconds() // 60)
    accepts_bookings: bool = True


@dataclass(frozen=True)
class StylistDay:
    day: date
    windows: Periods  # open hours before blocks; empty when closed
    # "holiday", "leave", "not_accepting", "service_not_offered", "closed" or None
    closed_reason: str | None
    blocks: Periods = field(default_factory=list)
    rules: Rules = field(default_factory=Rules)
    advance_weeks: int | None = None  # how far ahead the salon takes bookings
    daily_limit: int | None = None  # most bookings starting on this date

    def fits(self, start: datetime, end: datetime) -> bool:
        """`start` is on this day and the whole of [start, end) lies inside one window."""
        return start.astimezone(INDIA).date() == self.day and within(start, end, self.windows)

    def blocked(self, start: datetime, end: datetime) -> bool:
        return any(
            instant(self.day, opens) < end and start < instant(self.day, closes)
            for opens, closes in self.blocks
        )

    def full(
        self,
        busy: Iterable[Busy],
        *,
        customer_id: UUID | None = None,
        reschedule_id: UUID | None = None,
    ) -> bool:
        """The daily limit is reached. `busy` holds all of the day's bookings and holds."""
        return self.daily_limit is not None and (
            booked_on(self.day, busy, customer_id, reschedule_id) >= self.daily_limit
        )

    def starts(
        self,
        now: datetime,
        duration_minutes: int,
        busy: Iterable[Busy] = (),
        *,
        customer_id: UUID | None = None,
        reschedule_id: UUID | None = None,
        buffer_minutes: int = 0,
    ) -> list[datetime]:
        """The start times to offer on this day. Raises `PastDate` for a past day."""
        blocked = [
            Busy(instant(self.day, opens), instant(self.day, closes))
            for opens, closes in self.blocks
        ]
        return slots(
            self.day,
            now,
            self.windows,
            duration_minutes,
            busy,
            blocked=blocked,
            buffer_minutes=buffer_minutes,
            daily_limit=self.daily_limit,
            customer_id=customer_id,
            reschedule_id=reschedule_id,
            interval=self.rules.slot_interval_minutes,
            notice=timedelta(minutes=self.rules.advance_notice_minutes),
            weeks=self.advance_weeks,
        )

    def takes(
        self,
        start: datetime,
        now: datetime,
        duration_minutes: int,
        busy: Iterable[Busy] = (),
        *,
        customer_id: UUID | None = None,
        reschedule_id: UUID | None = None,
        buffer_minutes: int = 0,
    ) -> bool:
        """A hold may start at `start`: it is one of the times `starts` offers."""
        if self.day < india_today(now):
            return False
        return start in self.starts(
            now,
            duration_minutes,
            busy,
            customer_id=customer_id,
            reschedule_id=reschedule_id,
            buffer_minutes=buffer_minutes,
        )


@dataclass(frozen=True)
class Schedule:
    """Everything stored that decides some stylists' days between two dates.

    A conflict check can judge a change before saving it with `dataclasses.replace`.
    """

    closures: frozenset[date]
    leave: frozenset[tuple[UUID, date]]
    salon_hours: Week
    weekly: dict[UUID, Week]
    date_hours: dict[tuple[UUID, date], Periods]
    blocks: dict[tuple[UUID, date], Periods]
    rules: dict[UUID, Rules]
    excluded: dict[UUID, frozenset[UUID]]  # services a stylist does not perform
    advance_weeks: int | None = None  # the salon's booking window, see `last_open_date`
    terms: dict[UUID, dict[UUID, Terms]] = field(default_factory=dict)  # stylist, then service
    limits: dict[UUID, int] = field(default_factory=dict)  # bookings a day, by stylist

    def quote(self, stylist_id: UUID, services: Iterable[CatalogService]) -> Quote:
        """The price, duration and buffer of these services with this stylist."""
        return quote(services, self.terms.get(stylist_id, {}))

    def shut_reason(self, stylist_id: UUID, day: date) -> str | None:
        """Holiday or leave: the date itself is shut, whatever the hours say."""
        if day in self.closures:
            return "holiday"
        if (stylist_id, day) in self.leave:
            return "leave"
        return None

    def hours(self, stylist_id: UUID, day: date, *, own_hours: Week | None = None) -> Periods:
        """The opening periods of a date that is not shut: its date hours, else own weekly
        hours, else the salon's. `own_hours` replaces both the date's and the weekly hours:
        (weekday, start_minute, end_minute) rows, an empty list meaning the salon's hours.
        Booking rules play no part, so this is what a confirmed booking is judged against.
        """
        if own_hours is None:
            dated = self.date_hours.get((stylist_id, day))
            if dated:
                return sorted(dated)
            own_hours = self.weekly.get(stylist_id, ())
        return windows_for_weekday(day.isoweekday(), self.salon_hours, own_hours)

    def day(
        self,
        stylist_id: UUID,
        day: date,
        *,
        service_ids: Collection[UUID] = (),
        own_hours: Week | None = None,
    ) -> StylistDay:
        """The stylist's day for these services, for offering and holding times."""
        rules = self.rules.get(stylist_id, Rules())
        blocks = sorted(self.blocks.get((stylist_id, day), []))
        reason = self.shut_reason(stylist_id, day)
        if reason is None and not rules.accepts_bookings:
            reason = "not_accepting"
        if reason is None and self.excluded.get(stylist_id, frozenset()) & set(service_ids):
            reason = "service_not_offered"
        windows: Periods = []
        if reason is None:
            windows = self.hours(stylist_id, day, own_hours=own_hours)
            reason = None if windows else "closed"
        return StylistDay(
            day, windows, reason, blocks, rules, self.advance_weeks, self.limits.get(stylist_id)
        )


def load_schedule(
    session: Session, tenant_id: UUID, stylist_ids: Collection[UUID], first: date, last: date
) -> Schedule:
    """Read once for these stylists and `first` to `last`, both inclusive."""
    ids = list(stylist_ids)
    params = {"tenant": tenant_id, "stylists": ids, "first": first, "last": last}

    def rows(sql: str):
        return session.execute(text(sql), params).all()

    mine = " WHERE tenant_id = :tenant AND stylist_id = ANY(:stylists)"
    dated = mine + " AND on_date BETWEEN :first AND :last"
    closures = rows(
        "SELECT on_date FROM salon.closures"
        " WHERE tenant_id = :tenant AND on_date BETWEEN :first AND :last"
    )
    weekly: dict[UUID, list] = {}
    for row in rows("SELECT stylist_id, weekday, start_minute, end_minute"
                    " FROM salon.stylist_hours" + mine):
        weekly.setdefault(row.stylist_id, []).append(
            (row.weekday, row.start_minute, row.end_minute)
        )
    periods: list[dict[tuple[UUID, date], Periods]] = []
    for table in ("stylist_date_hours", "stylist_time_blocks"):
        found: dict[tuple[UUID, date], Periods] = {}
        for row in rows(
            f"SELECT stylist_id, on_date, start_minute, end_minute FROM salon.{table}" + dated
        ):
            key = (row.stylist_id, row.on_date)
            found.setdefault(key, []).append((row.start_minute, row.end_minute))
        periods.append(found)
    rules = {
        row.stylist_id: Rules(
            row.slot_interval_minutes, row.advance_notice_minutes, row.accepts_bookings
        )
        for row in rows(
            "SELECT stylist_id, slot_interval_minutes, advance_notice_minutes, accepts_bookings"
            " FROM salon.stylist_booking_rules" + mine
        )
    }
    excluded: dict[UUID, set[UUID]] = {}
    for row in rows(
        "SELECT stylist_id, service_id FROM salon.stylist_service_exclusions" + mine
    ):
        excluded.setdefault(row.stylist_id, set()).add(row.service_id)
    terms: dict[UUID, dict[UUID, Terms]] = {}
    for row in rows(
        "SELECT stylist_id, service_id, price, duration_minutes, buffer_minutes"
        " FROM salon.stylist_service_terms" + mine
    ):
        terms.setdefault(row.stylist_id, {})[row.service_id] = Terms(
            row.price, row.duration_minutes, row.buffer_minutes
        )
    limits = {
        row.stylist_id: row.daily_limit
        for row in rows("SELECT stylist_id, daily_limit FROM salon.stylist_daily_limits" + mine)
    }
    return Schedule(
        closures=frozenset(row.on_date for row in closures),
        leave=frozenset(days_off(session, ids, first, last)),
        salon_hours=[tuple(row) for row in repo.get_working_hours(session, tenant_id)],
        weekly=weekly,
        date_hours=periods[0],
        blocks=periods[1],
        rules=rules,
        excluded={stylist: frozenset(services) for stylist, services in excluded.items()},
        advance_weeks=repo.get_advance_booking_weeks(session, tenant_id),
        terms=terms,
        limits=limits,
    )


def windows_for_weekday(weekday: int, working_hours: Week, stylist_hours: Week) -> Periods:
    """The bookable windows on an ISO weekday (G18), from (weekday, start, end) rows.

    If the stylist has ANY hours configured, use them; a weekday without a row is a day off.
    Otherwise fall back to the salon's working hours.
    """
    source = stylist_hours if stylist_hours else working_hours
    return sorted((r[1], r[2]) for r in source if r[0] == weekday)


def stylist_day(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    day: date,
    *,
    service_ids: Collection[UUID] = (),
    own_hours: Week | None = None,
) -> StylistDay:
    """One stylist's day, read now. See `Schedule.day`."""
    schedule = load_schedule(session, tenant_id, [stylist_id], day, day)
    return schedule.day(stylist_id, day, service_ids=service_ids, own_hours=own_hours)


def date_closed_reason(
    session: Session, tenant_id: UUID, stylist_id: UUID, day: date
) -> str | None:
    """Holiday or leave on this date, or None."""
    return load_schedule(session, tenant_id, [stylist_id], day, day).shut_reason(stylist_id, day)


def confirm_refusal(
    session: Session, tenant_id: UUID, stylist_id: UUID, start: datetime, end: datetime
) -> str | None:
    """Why a live hold on [start, end) may no longer be confirmed, or None.

    Holidays, leave and blocks stop it. A change of hours, booking rules or services does not
    (G10). The caller holds the stylist lock.
    """
    day = start.astimezone(INDIA).date()
    schedule = load_schedule(session, tenant_id, [stylist_id], day, day)
    reason = schedule.shut_reason(stylist_id, day)
    if reason is None and schedule.day(stylist_id, day).blocked(start, end):
        reason = "blocked"
    return _STOPPED[reason] if reason else None
