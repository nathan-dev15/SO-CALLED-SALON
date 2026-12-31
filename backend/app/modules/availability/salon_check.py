"""The booking check on the salon's working hours and holidays.

A write of either takes `lock_salon` before reading anything, so that no customer confirms
between the check and the commit, and two writes of one salon follow each other.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.booking.slots import INDIA
from app.core.errors import AppError
from app.db.session import advisory_lock
from app.modules.availability import repository
from app.modules.booking.stylist_day import STYLIST_LOCK, Schedule, load_schedule, within

# advisory_lock namespace, by tenant id, for writes that concern the whole salon.
SALON_LOCK = "salon"
CONFLICT_LIMIT = 20


def lock_salon(session: Session, tenant_id: UUID) -> None:
    """The salon, then every stylist by ascending id: the booking lock order (design 4.2).

    Deactivated stylists too, because their confirmed appointments are still honoured.
    """
    advisory_lock(session, SALON_LOCK, tenant_id)
    for stylist_id in repository.stylist_ids(session, tenant_id):
        advisory_lock(session, STYLIST_LOCK, stylist_id)


def _fits(schedule: Schedule, appointment) -> bool:
    day = appointment.starts_at.astimezone(INDIA).date()
    return schedule.shut_reason(appointment.stylist_id, day) is None and within(
        appointment.starts_at,
        appointment.ends_at,
        schedule.hours(appointment.stylist_id, day),
    )


def _listed(appointment) -> dict[str, str]:
    return {
        "id": str(appointment.id),
        "customer_name": appointment.customer_name,
        "stylist_name": appointment.stylist_name,
        "starts_at": appointment.starts_at.astimezone(UTC).isoformat(),
        "ends_at": appointment.ends_at.astimezone(UTC).isoformat(),
    }


def refuse_lost_bookings(
    session: Session, tenant_id: UUID, change: Callable[[Schedule], Schedule]
) -> None:
    """Raise 409 `booking_conflict` when a future confirmed appointment that fits now would
    not fit the schedule that `change` returns."""
    upcoming = repository.upcoming_confirmed(session, tenant_id, datetime.now(UTC))
    if not upcoming:
        return
    days = [a.starts_at.astimezone(INDIA).date() for a in upcoming]
    before = load_schedule(
        session, tenant_id, {a.stylist_id for a in upcoming}, min(days), max(days)
    )
    after = change(before)
    lost = [a for a in upcoming if _fits(before, a) and not _fits(after, a)]
    if lost:
        raise AppError(
            409,
            code="booking_conflict",
            message="Confirmed bookings would no longer fit. Move or cancel them first.",
            extra={
                "conflicts": [_listed(a) for a in lost[:CONFLICT_LIMIT]],
                "total": len(lost),
            },
        )
