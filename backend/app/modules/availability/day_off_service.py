"""A stylist's own days off (docs/sprints/sprint-04/DAY_OFF_API.md).

The same rows as the owner's leave, so the same lock and log entries. A day with confirmed
bookings is refused, and nothing is written while the owner has switched stylist editing off.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.booking.slots import india_today
from app.core.errors import AppError
from app.db.session import advisory_lock
from app.modules.availability import day_off_repository as repo
from app.modules.booking.stylist_day import STYLIST_LOCK
from app.modules.identity.actor import Actor

DAYS_AHEAD = 366


def _open_for_edit(session: Session, stylist_id: UUID) -> None:
    """Waits for any other write or confirm for this stylist, then checks the owner's switch."""
    advisory_lock(session, STYLIST_LOCK, stylist_id)
    if not repo.editing_allowed(session):
        raise AppError(
            403,
            code="stylist_editing_off",
            message="The salon owner has switched off editing for stylists.",
        )


def upcoming(actor: Actor) -> list[dict]:
    today = india_today(datetime.now(UTC))
    with actor.db.transaction() as session:
        found = repo.upcoming(session, actor.principal.stylist_id, today, DAYS_AHEAD)
        return [dict(row._mapping) for row in found]


def add(actor: Actor, day: date, note: str) -> dict:
    now = datetime.now(UTC)
    today = india_today(now)
    if not today <= day <= today + timedelta(days=DAYS_AHEAD):
        raise AppError(422, message="Choose a date from today up to a year ahead")
    stylist_id = actor.principal.stylist_id
    with actor.db.transaction() as session:
        _open_for_edit(session, stylist_id)
        day_off_id = repo.add(session, actor.tenant_id, stylist_id, day, note)
        if day_off_id is None:
            raise AppError(
                409, code="day_off_exists", message="This date is already a day off."
            )
        # A refusal rolls the row back.
        if repo.bookings_on(session, stylist_id, day, now):
            raise AppError(
                409,
                code="day_off_has_bookings",
                message="This date has confirmed bookings, so it cannot be a day off.",
            )
        _log(actor, session, "created", day)
        return {"id": day_off_id, "date": day, "note": note}


def remove(actor: Actor, day_off_id: UUID) -> None:
    today = india_today(datetime.now(UTC))
    stylist_id = actor.principal.stylist_id
    with actor.db.transaction() as session:
        _open_for_edit(session, stylist_id)
        day = repo.remove(session, stylist_id, day_off_id, today)
        if day is None:
            raise AppError(404)
        _log(actor, session, "deleted", day)


def _log(actor: Actor, session: Session, what: str, day: date) -> None:
    actor.audit(
        session,
        f"stylist_day_off.{what}",
        "stylist",
        actor.principal.stylist_id,
        changes={"dates": [day.isoformat()]},  # never the note
    )
