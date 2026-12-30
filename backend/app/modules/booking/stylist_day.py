"""When one stylist can be booked on one India date.

Customer booking (availability, hold, confirm) and the owner's preview share this, so all of
them judge closures, leave and hours alike. A new rule (date hours, blocks, interval, notice,
accepting bookings, excluded services) is read and applied here, not by the callers. Call it
inside a transaction that may read the salon's closures, days off and hours: a customer with
the tenant in scope, or the owner.

Order on one date: salon holiday, then full-day leave, then own weekly hours, else salon hours.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.booking.slots import INDIA, Busy, instant, slots
from app.db.days_off import is_day_off
from app.modules.booking import repository as repo

# advisory_lock namespace, by stylist id: booking takes it shared, owner writes exclusive.
STYLIST_LOCK = "stylist"

# What a customer reads when a live hold is stopped, by closed reason.
_STOPPED = {
    "holiday": "The salon is closed on this date. Please choose another date.",
    "leave": "This stylist is no longer available on this date. Please choose another time.",
}


def within(start: datetime, end: datetime, windows: Sequence[tuple[int, int]]) -> bool:
    """The whole of [start, end) lies inside one window of the India date of `start`."""
    day = start.astimezone(INDIA).date()
    return any(
        instant(day, opens) <= start and end <= instant(day, closes) for opens, closes in windows
    )


@dataclass(frozen=True)
class StylistDay:
    day: date
    windows: list[tuple[int, int]]  # (start_minute, end_minute); empty when closed
    closed_reason: str | None  # "holiday", "leave", "closed" or None

    def fits(self, start: datetime, end: datetime) -> bool:
        """`start` is on this day and the whole of [start, end) lies inside one window."""
        return start.astimezone(INDIA).date() == self.day and within(start, end, self.windows)

    def starts(
        self,
        now: datetime,
        duration_minutes: int,
        busy: Iterable[Busy] = (),
        *,
        customer_id: UUID | None = None,
        reschedule_id: UUID | None = None,
    ) -> list[datetime]:
        """The start times to offer on this day (see `app.booking.slots.slots`)."""
        return slots(
            self.day,
            now,
            self.windows,
            duration_minutes,
            busy,
            customer_id=customer_id,
            reschedule_id=reschedule_id,
        )


def date_closed_reason(
    session: Session, tenant_id: UUID, stylist_id: UUID, day: date
) -> str | None:
    """Holiday or leave: the date itself is shut, whatever the weekly hours say."""
    if repo.has_closure_on(session, tenant_id, day):
        return "holiday"
    if is_day_off(session, stylist_id, day):
        return "leave"
    return None


def confirm_refusal(
    session: Session, tenant_id: UUID, stylist_id: UUID, start: datetime, end: datetime
) -> str | None:
    """Why a live hold on [start, end) may no longer be confirmed, or None.

    Holidays and leave stop it. A change of hours does not (G10). The caller holds the
    stylist lock.
    """
    reason = date_closed_reason(session, tenant_id, stylist_id, start.astimezone(INDIA).date())
    return _STOPPED[reason] if reason else None


def windows_for_weekday(
    weekday: int, working_hours: Sequence, stylist_hours: Sequence
) -> list[tuple[int, int]]:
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
    service_ids: Sequence[UUID] = (),
    own_hours: Sequence[tuple[int, int, int]] | None = None,
) -> StylistDay:
    """The stylist's day for these services. `own_hours` previews unsaved weekly hours as
    (weekday, start_minute, end_minute) rows: None reads the stored ones, an empty list means
    the salon's hours. `service_ids` changes nothing until stylists can exclude services.
    """
    reason = date_closed_reason(session, tenant_id, stylist_id, day)
    if reason is not None:
        return StylistDay(day, [], reason)
    if own_hours is None:
        own_hours = repo.get_stylist_hours(session, tenant_id, stylist_id)
    windows = windows_for_weekday(
        day.isoweekday(), repo.get_working_hours(session, tenant_id), own_hours
    )
    return StylistDay(day, windows, None if windows else "closed")
