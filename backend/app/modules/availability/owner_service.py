"""The owner availability screen: weekly hours, leave, conflict check and preview.

Every write takes the stylist's lock before reading, so the version check, the conflict
check and the write see one state. What a stylist's day holds comes from
`app.modules.booking.stylist_day`, which customer booking uses too.
"""

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from sqlalchemy.orm import Session

from app.booking.slots import (
    GRID_MINUTES,
    HORIZON_DAYS,
    INDIA,
    NOTICE,
    Busy,
    india_today,
    instant,
)
from app.core.errors import AppError
from app.db.session import advisory_lock
from app.modules.availability import owner_repository as repo
from app.modules.availability.owner_schemas import (
    LEAVE_DAYS,
    Added,
    Availability,
    Check,
    Conflicts,
    DateRange,
    Hours,
    NewLeave,
    Preview,
    PreviewAnswer,
    Removed,
    Saved,
    SaveHours,
    Slot,
)
from app.modules.availability.schemas import WEEKDAYS, clock
from app.modules.booking.stylist_day import (
    STYLIST_LOCK,
    StylistDay,
    stylist_day,
    within,
)
from app.modules.identity.actor import Actor

LEAVE_HORIZON = timedelta(days=366)

Week = list[tuple[int, int, int]]  # (weekday, start_minute, end_minute), sorted


def _week(rows) -> Week:
    return sorted((r.weekday, r.start_minute, r.end_minute) for r in rows)


def _version(own: Week) -> str:
    return hashlib.sha256(json.dumps(own).encode()).hexdigest()[:16]


def _hours(week: Week) -> list[Hours]:
    return [Hours(weekday=d, start_minute=s, end_minute=e) for d, s, e in week]


def _logged(week: Week) -> list[dict]:
    return [{"day": WEEKDAYS[d - 1], "start": clock(s), "end": clock(e)} for d, s, e in week]


def _stylist(session: Session, stylist_id: UUID) -> None:
    if not repo.is_stylist(session, stylist_id):
        raise AppError(404)


def _leave_days(session: Session, stylist_id: UUID, first: date, last: date) -> set[date]:
    return {r.date for r in repo.leave(session, first, last) if r.stylist_id == stylist_id}


def _date_of(appointment) -> date:
    return appointment.starts_at.astimezone(INDIA).date()


def _outside(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    appointments: Sequence,
    own_hours: Week | None = None,
) -> list:
    """The appointments that do not fit the stylist's day, with the stored weekly hours or
    with `own_hours` instead (empty: the salon's)."""
    days: dict[date, StylistDay] = {}
    outside = []
    for appointment in appointments:
        day = _date_of(appointment)
        if day not in days:
            days[day] = stylist_day(session, tenant_id, stylist_id, day, own_hours=own_hours)
        if not days[day].fits(appointment.starts_at, appointment.ends_at):
            outside.append(appointment)
    return outside


def _standing(
    session: Session, tenant_id: UUID, stylist_id: UUID, now: datetime
) -> list:
    """Future confirmed appointments that fit now: only these can stop fitting."""
    found = repo.future_confirmed(session, stylist_id, now)
    outside = {row.id for row in _outside(session, tenant_id, stylist_id, found)}
    return [row for row in found if row.id not in outside]


def _hours_conflicts(
    session: Session, tenant_id: UUID, stylist_id: UUID, new: Week, now: datetime
) -> list:
    standing = _standing(session, tenant_id, stylist_id, now)
    return _outside(session, tenant_id, stylist_id, standing, own_hours=new)


def _leave_conflicts(
    session: Session, tenant_id: UUID, stylist_id: UUID, days: set[date], now: datetime
) -> list:
    standing = _standing(session, tenant_id, stylist_id, now)
    return [row for row in standing if _date_of(row) in days]


def _refuse(conflicts) -> None:
    if conflicts:
        raise AppError(
            409,
            code="booking_conflict",
            message="Confirmed bookings would no longer fit. Move or cancel them first.",
        )


def overview(actor: Actor, first: date, last: date) -> Availability:
    now = datetime.now(UTC)
    local = now.astimezone(INDIA)
    with actor.db.transaction() as session:
        salon = _week(repo.salon_hours(session))
        own: dict[UUID, Week] = {}
        for row in repo.own_hours(session):
            own.setdefault(row.stylist_id, []).append(
                (row.weekday, row.start_minute, row.end_minute)
            )
        leave: dict[UUID, list] = {}
        for row in repo.leave(session, first, last):
            leave.setdefault(row.stylist_id, []).append({"date": row.date, "reason": row.reason})
        stylists = []
        for row in repo.stylists(session):
            week = own.get(row.id, [])
            stylists.append(
                {
                    **row._mapping,
                    "own_hours": bool(week),
                    "version": _version(week),
                    "hours": _hours(week or salon),
                    "leave": leave.get(row.id, []),
                }
            )
        listed = {stylist["id"] for stylist in stylists}
        return Availability(
            today=local.date(),
            now_minute=local.hour * 60 + local.minute,
            salon_name=repo.salon_name(session),
            branches=[dict(r._mapping) for r in repo.branches(session)],
            services=[dict(r._mapping) for r in repo.services(session)],
            salon_hours=_hours(salon),
            closures=[dict(r._mapping) for r in repo.closures(session, first, last)],
            stylists=stylists,
            bookings=[
                dict(r._mapping)
                for r in repo.bookings(session, first, last)
                if r.stylist_id in listed
            ],
        )


def save_hours(actor: Actor, stylist_id: UUID, body: SaveHours) -> Saved:
    now = datetime.now(UTC)
    new = _week(body.hours or [])
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        own = _week(repo.own_hours(session, stylist_id))
        if own == new:
            return Saved(version=_version(own), changed=False)
        if body.version != _version(own):
            raise AppError(
                409,
                code="stale_version",
                message="These hours were changed meanwhile. Reload and try again.",
            )
        _refuse(_hours_conflicts(session, actor.tenant_id, stylist_id, new, now))
        repo.replace_hours(session, actor.tenant_id, stylist_id, new)
        actor.audit(
            session,
            "stylist_hours.replaced",
            "stylist",
            stylist_id,
            changes={"before": _logged(own), "after": _logged(new)},
        )
        return Saved(version=_version(new), changed=True)


def _span(period: DateRange, today: date) -> list[date]:
    """The days of a leave request: today to a year ahead, at most 62 of them."""
    if not today <= period.first <= period.last <= today + LEAVE_HORIZON:
        raise AppError(422, message="Choose dates from today up to a year ahead")
    count = (period.last - period.first).days + 1
    if count > LEAVE_DAYS:
        raise AppError(422, message=f"A range covers at most {LEAVE_DAYS} days")
    return [period.first + timedelta(days=n) for n in range(count)]


def add_leave(actor: Actor, stylist_id: UUID, body: NewLeave) -> Added:
    now = datetime.now(UTC)
    days = _span(body, india_today(now))
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        stored = _leave_days(session, stylist_id, body.first, body.last)
        new = [day for day in days if day not in stored]
        if new:
            _refuse(_leave_conflicts(session, actor.tenant_id, stylist_id, set(new), now))
            repo.add_leave(session, actor.tenant_id, stylist_id, new, body.reason)
            actor.audit(
                session,
                "stylist_day_off.created",
                "stylist",
                stylist_id,
                changes={"dates": [day.isoformat() for day in new]},  # never the reason
            )
        return Added(added=len(new))


def remove_leave(actor: Actor, stylist_id: UUID, period: DateRange) -> Removed:
    _span(period, india_today(datetime.now(UTC)))
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        removed = repo.remove_leave(session, stylist_id, period.first, period.last)
        if removed:
            actor.audit(
                session,
                "stylist_day_off.deleted",
                "stylist",
                stylist_id,
                changes={"dates": [day.isoformat() for day in removed]},
            )
        return Removed(removed=len(removed))


def check(actor: Actor, stylist_id: UUID, body: Check) -> Conflicts:
    now = datetime.now(UTC)
    with actor.db.transaction() as session:
        _stylist(session, stylist_id)
        if body.leave is not None:
            days = set(_span(body.leave, india_today(now)))
            found = _leave_conflicts(session, actor.tenant_id, stylist_id, days, now)
        else:
            new = _week(body.hours or [])
            found = _hours_conflicts(session, actor.tenant_id, stylist_id, new, now)
        return Conflicts(conflicts=[dict(row._mapping) for row in found])


def preview(actor: Actor, stylist_id: UUID, body: Preview) -> PreviewAnswer:
    now = datetime.now(UTC)
    day = body.date
    with actor.db.transaction() as session:
        _stylist(session, stylist_id)
        duration = repo.service_minutes(session, body.service_id)
        if duration is None:
            raise AppError(404)

        def closed(reason: str) -> PreviewAnswer:
            return PreviewAnswer(slots=[], closed_reason=reason)

        today = india_today(now)
        if day < today:
            return closed("past")
        if day > today + timedelta(days=HORIZON_DAYS):
            return closed("too_far")
        proposed = _week(body.hours or []) if "hours" in body.model_fields_set else None
        worked = stylist_day(
            session,
            actor.tenant_id,
            stylist_id,
            day,
            service_ids=(body.service_id,),
            own_hours=proposed,
        )
        if worked.closed_reason:
            return closed(worked.closed_reason)
        busy = [Busy(r.starts_at, r.ends_at) for r in repo.occupied(session, stylist_id, day, day)]

    bookable = set(worked.starts(now, duration, busy))
    first = -(-worked.windows[0][0] // GRID_MINUTES) * GRID_MINUTES
    last = max(end for _, end in worked.windows) - duration
    found = []
    for minute in range(first, last + 1, GRID_MINUTES):
        start = instant(day, minute)
        if not within(start, start + timedelta(minutes=duration), worked.windows):
            reason = "break"
        elif start in bookable:
            reason = None
        elif start < now:
            reason = "past"
        elif start < now + NOTICE:
            reason = "too_soon"
        else:
            reason = "booked"
        found.append(Slot(start_minute=minute, reason=reason))
    return PreviewAnswer(slots=found, closed_reason=None)
