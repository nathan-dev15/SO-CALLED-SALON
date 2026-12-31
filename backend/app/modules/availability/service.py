"""Hours and holidays. Overlapping periods and two closures on one day are refused by the
database and answered with 409.

A stylist session works on its own hours; an owner session on the opening hours. A change of
the opening hours or of a holiday is refused when a confirmed appointment would lose its place
(`salon_check`), and saving what is already stored changes and logs nothing.
"""

from dataclasses import replace
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.paging import Page
from app.core.permissions import Role
from app.core.schemas import ModuleData, Row
from app.db.session import advisory_lock
from app.modules.availability import day_off_repository, repository, salon_check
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
    """Before anything is read. The opening hours decide which appointments still fit. A
    stylist's own hours are also written by the owner's availability screen, and the owner
    can switch the stylist's writes off."""
    if _stylist(actor) is None:
        salon_check.lock_salon(session, actor.tenant_id)
        return
    advisory_lock(session, STYLIST_LOCK, _stylist(actor))
    if not day_off_repository.editing_allowed(session):
        raise AppError(
            403,
            code="stylist_editing_off",
            message="The salon owner has switched off editing for stylists.",
        )


def _logged_period(weekday: int, start_minute: int, end_minute: int) -> dict[str, str]:
    return {"day": WEEKDAYS[weekday - 1], "start": clock(start_minute), "end": clock(end_minute)}


def _check_hours(session: Session, actor: Actor, old: tuple | None, new: tuple) -> None:
    """`old` and `new` are (weekday, start_minute, end_minute) of one opening period."""

    def changed(schedule):
        week = list(schedule.salon_hours)
        if old is not None:
            week.remove(old)
        return replace(schedule, salon_hours=[*week, new])

    salon_check.refuse_lost_bookings(session, actor.tenant_id, changed)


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
        changes = None
        if _stylist(actor) is None:
            same = repository.same_period(session, actor.tenant_id, **columns)
            if same is not None:
                return _one_period(session, actor, same)
            new_period = (columns["weekday"], columns["start_minute"], columns["end_minute"])
            _check_hours(session, actor, None, new_period)
            changes = {"before": None, "after": _logged_period(*new_period)}
        period_id = repository.add_period(session, actor.tenant_id, _stylist(actor), **columns)
        actor.audit(
            session, f"{_entity(actor)}.created", _entity(actor), period_id, changes=changes
        )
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
        changes = None
        if stylist_id is None:
            old = (stored.weekday, stored.start_minute, stored.end_minute)
            new = (
                columns.get("weekday", stored.weekday),
                columns.get("start_minute", stored.start_minute),
                columns.get("end_minute", stored.end_minute),
            )
            if new == old:
                return _one_period(session, actor, period_id)
            _check_hours(session, actor, old, new)
            changes = {"before": _logged_period(*old), "after": _logged_period(*new)}
        if columns:
            repository.update_period(session, actor.tenant_id, stylist_id, period_id, **columns)
            actor.audit(
                session,
                f"{_entity(actor)}.updated",
                _entity(actor),
                period_id,
                changes=changes,
            )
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


def _logged_holiday(name: str, on_date: date) -> dict[str, str]:
    return {"name": name, "date": on_date.isoformat()}


def _check_holiday(session: Session, actor: Actor, old: date | None, new: date) -> None:
    def changed(schedule):
        return replace(schedule, closures=(schedule.closures - {old}) | {new})

    salon_check.refuse_lost_bookings(session, actor.tenant_id, changed)


def create_holiday(actor: Actor, new: NewHoliday) -> ModuleData:
    columns = _holiday_columns(new.given())
    with actor.db.transaction() as session:
        salon_check.lock_salon(session, actor.tenant_id)
        same = repository.same_closure(session, actor.tenant_id, **columns)
        if same is not None:
            return _one_holiday(session, actor, same)
        _check_holiday(session, actor, None, columns["on_date"])
        closure_id = repository.add_closure(session, actor.tenant_id, **columns)
        actor.audit(
            session,
            "holiday.created",
            "closure",
            closure_id,
            changes={"before": None, "after": _logged_holiday(**columns)},
        )
        return _one_holiday(session, actor, closure_id)


def update_holiday(actor: Actor, closure_id: UUID, changes: HolidayChanges) -> ModuleData:
    values = _holiday_columns(changes.given())
    with actor.db.transaction() as session:
        salon_check.lock_salon(session, actor.tenant_id)
        stored = repository.closure(session, actor.tenant_id, closure_id)
        if stored is None:
            raise AppError(404)
        old = {"name": stored.name, "on_date": stored.on_date}
        new = old | values
        if new != old:
            if new["on_date"] != old["on_date"]:
                _check_holiday(session, actor, old["on_date"], new["on_date"])
            repository.update_closure(session, actor.tenant_id, closure_id, **values)
            actor.audit(
                session,
                "holiday.updated",
                "closure",
                closure_id,
                changes={"before": _logged_holiday(**old), "after": _logged_holiday(**new)},
            )
        return _one_holiday(session, actor, closure_id)


def _one_holiday(session: Session, actor: Actor, closure_id: UUID) -> ModuleData:
    return ModuleData(
        rows=[_holiday_row(repository.closure(session, actor.tenant_id, closure_id))]
    )
