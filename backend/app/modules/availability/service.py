"""Hours and holidays. Overlapping periods and two closures on one day are refused by the
database and answered with 409.

A stylist session works on its own hours; an owner session on the opening hours.
"""

from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.permissions import Role
from app.core.schemas import ModuleData, Row
from app.db.session import advisory_lock
from app.modules.availability import day_off_repository, repository
from app.modules.availability.schemas import (
    WEEKDAYS,
    HolidayChanges,
    HoursChanges,
    NewHoliday,
    NewHours,
    clock,
    minutes,
)
from app.modules.booking.stylist_day import STYLIST_LOCK
from app.modules.identity.actor import Actor


def _stylist(actor: Actor) -> UUID | None:
    return actor.principal.stylist_id if actor.principal.role is Role.STYLIST else None


def _entity(actor: Actor) -> str:
    return "working_hours" if _stylist(actor) is None else "stylist_hours"


def _lock(session: Session, actor: Actor) -> None:
    """A stylist's own hours are also written by the owner's availability screen, and the
    owner can switch the stylist's writes off."""
    if _stylist(actor) is None:
        return
    advisory_lock(session, STYLIST_LOCK, _stylist(actor))
    if not day_off_repository.editing_allowed(session):
        raise AppError(
            403,
            code="stylist_editing_off",
            message="The salon owner has switched off editing for stylists.",
        )


def _hours_row(found) -> Row:
    return Row(
        id=str(found.id),
        values={
            "day": WEEKDAYS[found.weekday - 1],
            "start": clock(found.start_minute),
            "end": clock(found.end_minute),
        },
    )


def _columns(values: dict) -> dict:
    columns = {}
    if "day" in values:
        columns["weekday"] = WEEKDAYS.index(values["day"]) + 1
    if "start" in values:
        columns["start_minute"] = minutes(values["start"])
    if "end" in values:
        columns["end_minute"] = minutes(values["end"])
    return columns


def _ordered(start: int, end: int) -> None:
    if end <= start:
        raise AppError(422, message="The end time must be after the start time")


def list_hours(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.hours(
            session, actor.tenant_id, _stylist(actor), limit=page.limit + 1, offset=page.offset
        )
    return ModuleData(
        rows=[_hours_row(h) for h in found[: page.limit]], next_cursor=page.next_cursor(found)
    )


def create_hours(actor: Actor, new: NewHours) -> ModuleData:
    columns = _columns(new.given())
    _ordered(columns["start_minute"], columns["end_minute"])
    with actor.db.transaction() as session:
        _lock(session, actor)
        period_id = repository.add_period(session, actor.tenant_id, _stylist(actor), **columns)
        actor.audit(session, f"{_entity(actor)}.created", _entity(actor), period_id)
        return _one_period(session, actor, period_id)


def update_hours(actor: Actor, period_id: UUID, changes: HoursChanges) -> ModuleData:
    columns = _columns(changes.given())
    with actor.db.transaction() as session:
        stylist_id = _stylist(actor)
        _lock(session, actor)
        stored = repository.period(session, actor.tenant_id, stylist_id, period_id)
        if stored is None:
            raise AppError(404)
        _ordered(
            columns.get("start_minute", stored.start_minute),
            columns.get("end_minute", stored.end_minute),
        )
        if columns:
            repository.update_period(session, actor.tenant_id, stylist_id, period_id, **columns)
            actor.audit(session, f"{_entity(actor)}.updated", _entity(actor), period_id)
        return _one_period(session, actor, period_id)


def _one_period(session: Session, actor: Actor, period_id: UUID) -> ModuleData:
    found = repository.period(session, actor.tenant_id, _stylist(actor), period_id)
    return ModuleData(rows=[_hours_row(found)])


def _holiday_row(found) -> Row:
    return Row(
        id=str(found.id), values={"name": found.name, "date": found.on_date.isoformat()}
    )


def _holiday_columns(values: dict) -> dict:
    if "date" in values:
        values["on_date"] = values.pop("date")
    return values


def list_holidays(actor: Actor, page: Page) -> ModuleData:
    with actor.db.transaction() as session:
        found = repository.closures(
            session, actor.tenant_id, limit=page.limit + 1, offset=page.offset
        )
    return ModuleData(
        rows=[_holiday_row(c) for c in found[: page.limit]],
        next_cursor=page.next_cursor(found),
    )


def create_holiday(actor: Actor, new: NewHoliday) -> ModuleData:
    with actor.db.transaction() as session:
        closure_id = repository.add_closure(
            session, actor.tenant_id, **_holiday_columns(new.given())
        )
        actor.audit(session, "holiday.created", "closure", closure_id)
        return _one_holiday(session, actor, closure_id)


def update_holiday(actor: Actor, closure_id: UUID, changes: HolidayChanges) -> ModuleData:
    values = _holiday_columns(changes.given())
    with actor.db.transaction() as session:
        if repository.closure(session, actor.tenant_id, closure_id) is None:
            raise AppError(404)
        if values:
            repository.update_closure(session, actor.tenant_id, closure_id, **values)
            actor.audit(session, "holiday.updated", "closure", closure_id)
        return _one_holiday(session, actor, closure_id)


def _one_holiday(session: Session, actor: Actor, closure_id: UUID) -> ModuleData:
    return ModuleData(
        rows=[_holiday_row(repository.closure(session, actor.tenant_id, closure_id))]
    )
