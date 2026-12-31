"""The owner availability screen: weekly hours, leave, conflict check and preview.

Every write takes the stylist's lock before reading, so the version check, the conflict
check and the write see one state. What a stylist's day holds comes from
`app.modules.booking.stylist_day`, which customer booking uses too.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.booking.slots import (
    INDIA,
    Busy,
    india_today,
    instant,
    last_open_date,
    next_opening,
)
from app.core.errors import AppError
from app.db.session import advisory_lock
from app.modules.availability import owner_repository as repo
from app.modules.availability.owner_schemas import (
    LEAVE_DAYS,
    Added,
    Availability,
    BlockAdded,
    BlockSpan,
    Check,
    Conflicts,
    DateRange,
    Hours,
    HoursSaved,
    LeaveDays,
    NewBlock,
    NewLeave,
    Preview,
    PreviewAnswer,
    Removed,
    Saved,
    SaveDateHours,
    SaveHours,
    SaveRules,
    SaveSettings,
    SettingsSaved,
    Slot,
)
from app.modules.availability.schemas import WEEKDAYS, clock
from app.modules.booking.stylist_day import (
    STYLIST_LOCK,
    Rules,
    Schedule,
    load_schedule,
    stylist_day,
    within,
)
from app.modules.identity.actor import Actor

LEAVE_HORIZON = timedelta(days=366)
SETTINGS_LOCK = "salon_settings"  # advisory_lock namespace, by tenant id
WINDOW_CHOICES = (1, 2, 3, 4, None)  # weeks; None is the rolling 60 days

Week = list[tuple[int, int, int]]  # (weekday, start_minute, end_minute), sorted
Change = Callable[[Schedule], Schedule]  # the schedule as it would be after a save


def _week(rows) -> Week:
    return sorted((r.weekday, r.start_minute, r.end_minute) for r in rows)


Dated = list[tuple[str, int, int]]  # (ISO date, start_minute, end_minute), sorted


def _hash(value: object) -> str:
    return hashlib.sha256(json.dumps(value).encode()).hexdigest()[:16]


def _version(own: Week, dated: Dated) -> str:
    """Of a stylist's hours: the weekly rows and the rows of single dates."""
    return _hash([own, dated])


def _dated(rows) -> Dated:
    return sorted((r.date.isoformat(), r.start_minute, r.end_minute) for r in rows)


def _stored_version(session: Session, stylist_id: UUID) -> str:
    return _version(
        _week(repo.own_hours(session, stylist_id)),
        _dated(repo.date_hours(session, stylist_id)),
    )


def _stale() -> AppError:
    return AppError(
        409,
        code="stale_version",
        message="These hours were changed meanwhile. Reload and try again.",
    )


StoredRules = tuple[Rules, list[UUID]]  # the rules and the excluded active services


def _rules_version(rules: Rules, excluded: list[UUID]) -> str:
    return _hash(
        [
            rules.slot_interval_minutes,
            rules.advance_notice_minutes,
            rules.accepts_bookings,
            sorted(str(service) for service in excluded),
        ]
    )


def _as_rules(row) -> Rules:
    return Rules(row.slot_interval_minutes, row.advance_notice_minutes, row.accepts_bookings)


def _stored_rules(session: Session, stylist_id: UUID) -> StoredRules:
    """The defaults when none are saved."""
    found = [_as_rules(row) for row in repo.rules(session, stylist_id)]
    excluded = [row.service_id for row in repo.exclusions(session, stylist_id)]
    return (found[0] if found else Rules()), excluded


def _rules_logged(rules: Rules, excluded: list[UUID]) -> dict:
    return {
        "slot_interval_minutes": rules.slot_interval_minutes,
        "advance_notice_minutes": rules.advance_notice_minutes,
        "accepts_bookings": rules.accepts_bookings,
        "excluded_service_ids": [str(service) for service in excluded],
    }


def _log_rules(
    actor: Actor, session: Session, stylist_id: UUID, before: dict, after: dict
) -> None:
    actor.audit(
        session,
        "stylist_rules.updated",
        "stylist",
        stylist_id,
        changes={"before": before, "after": after},
    )


def _set_interval(
    actor: Actor, session: Session, stylist_id: UUID, interval: int | None
) -> bool:
    """The slot interval sent with a save of hours. True when it changed."""
    rules, _ = _stored_rules(session, stylist_id)
    if interval is None or interval == rules.slot_interval_minutes:
        return False
    repo.save_rules(
        session,
        actor.tenant_id,
        stylist_id,
        interval,
        rules.advance_notice_minutes,
        rules.accepts_bookings,
    )
    _log_rules(
        actor,
        session,
        stylist_id,
        {"slot_interval_minutes": rules.slot_interval_minutes},
        {"slot_interval_minutes": interval},
    )
    return True


def _hours_saved(session: Session, stylist_id: UUID, changed: bool) -> HoursSaved:
    return HoursSaved(
        version=_stored_version(session, stylist_id),
        changed=changed,
        rules_version=_rules_version(*_stored_rules(session, stylist_id)),
    )


def _window(now: datetime, weeks: int | None) -> dict:
    return {
        "weeks": weeks,
        "open_until": last_open_date(now, weeks),
        "next_opening": next_opening(now, weeks),
    }


def _times(periods) -> list[dict]:
    return [{"start": clock(start), "end": clock(end)} for start, end in periods]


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


def _fits(schedule: Schedule, stylist_id: UUID, appointment) -> bool:
    day = _date_of(appointment)
    start, end = appointment.starts_at, appointment.ends_at
    return (
        schedule.shut_reason(stylist_id, day) is None
        and within(start, end, schedule.hours(stylist_id, day))
        and not schedule.day(stylist_id, day).blocked(start, end)
    )


def _conflicts(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    now: datetime,
    change: Change,
) -> list:
    """Future confirmed appointments that fit now and would not with `change`. Booking rules
    and services never count."""
    found = repo.future_confirmed(session, stylist_id, now)
    if not found:
        return []
    last = max(_date_of(row) for row in found)
    before = load_schedule(session, tenant_id, [stylist_id], india_today(now), last)
    after = change(before)
    return [
        row
        for row in found
        if _fits(before, stylist_id, row) and not _fits(after, stylist_id, row)
    ]


def _weekly_change(stylist_id: UUID, week: Week) -> Change:
    """Dates with their own hours keep them (rule 15)."""
    return lambda s: replace(s, weekly={**s.weekly, stylist_id: week})


def _dates_change(stylist_id: UUID, days: list[date], periods: list[tuple[int, int]]) -> Change:
    def change(schedule: Schedule) -> Schedule:
        dated = dict(schedule.date_hours)
        for day in days:
            dated[stylist_id, day] = periods  # empty: back to the weekly hours
        return replace(schedule, date_hours=dated)

    return change


def _leave_change(stylist_id: UUID, days: list[date]) -> Change:
    return lambda s: replace(s, leave=s.leave | {(stylist_id, day) for day in days})


def _block_change(stylist_id: UUID, days: list[date], start: int, end: int) -> Change:
    def change(schedule: Schedule) -> Schedule:
        blocks = dict(schedule.blocks)
        for day in days:
            blocks[stylist_id, day] = [*blocks.get((stylist_id, day), []), (start, end)]
        return replace(schedule, blocks=blocks)

    return change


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
        dated: dict[UUID, list] = {}
        for row in repo.date_hours(session):
            dated.setdefault(row.stylist_id, []).append(row)
        blocks: dict[UUID, list] = {}
        for row in repo.blocks(session, first, last):
            blocks.setdefault(row.stylist_id, []).append(dict(row._mapping))
        rules = {row.stylist_id: _as_rules(row) for row in repo.rules(session)}
        excluded: dict[UUID, list] = {}
        for row in repo.exclusions(session):
            excluded.setdefault(row.stylist_id, []).append(row.service_id)
        stylists = []
        for row in repo.stylists(session):
            mine = rules.get(row.id, Rules())
            without = excluded.get(row.id, [])
            week = own.get(row.id, [])
            days = dated.get(row.id, [])
            stylists.append(
                {
                    **row._mapping,
                    "own_hours": bool(week),
                    "version": _version(week, _dated(days)),
                    "hours": _hours(week or salon),
                    "leave": leave.get(row.id, []),
                    "date_hours": [
                        dict(r._mapping) for r in days if first <= r.date <= last
                    ],
                    "blocks": blocks.get(row.id, []),
                    "rules": {
                        **_rules_logged(mine, without),
                        "version": _rules_version(mine, without),
                    },
                }
            )
        listed = {stylist["id"] for stylist in stylists}
        salon_settings = repo.settings(session)
        weeks = salon_settings.advance_booking_weeks
        return Availability(
            today=local.date(),
            now_minute=local.hour * 60 + local.minute,
            salon_name=repo.salon_name(session),
            branches=[dict(r._mapping) for r in repo.branches(session)],
            services=[dict(r._mapping) for r in repo.services(session)],
            salon_hours=_hours(salon),
            stylists_can_edit=salon_settings.stylists_can_edit,
            advance_booking={
                **_window(now, weeks),
                "choices": [_window(now, choice) for choice in WINDOW_CHOICES],
            },
            closures=[dict(r._mapping) for r in repo.closures(session, first, last)],
            stylists=stylists,
            bookings=[
                dict(r._mapping)
                for r in repo.bookings(session, first, last)
                if r.stylist_id in listed
            ],
        )


def save_hours(actor: Actor, stylist_id: UUID, body: SaveHours) -> HoursSaved:
    now = datetime.now(UTC)
    new = _week(body.hours or [])
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        own = _week(repo.own_hours(session, stylist_id))
        if own != new:
            if body.version != _stored_version(session, stylist_id):
                raise _stale()
            change = _weekly_change(stylist_id, new)
            _refuse(_conflicts(session, actor.tenant_id, stylist_id, now, change))
            repo.replace_hours(session, actor.tenant_id, stylist_id, new)
            actor.audit(
                session,
                "stylist_hours.replaced",
                "stylist",
                stylist_id,
                changes={"before": _logged(own), "after": _logged(new)},
            )
        interval = _set_interval(actor, session, stylist_id, body.slot_interval_minutes)
        return _hours_saved(session, stylist_id, own != new or interval)


def _future(days: list[date], today: date) -> list[date]:
    if not all(today <= day <= today + LEAVE_HORIZON for day in days):
        raise AppError(422, message="Choose dates from today up to a year ahead")
    return days


def save_date_hours(actor: Actor, stylist_id: UUID, body: SaveDateHours) -> HoursSaved:
    now = datetime.now(UTC)
    days = _future(body.dates, india_today(now))
    new = [(p.start_minute, p.end_minute) for p in body.hours or []]
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        stored: dict[date, list] = {day: [] for day in days}
        for row in repo.date_hours(session, stylist_id):
            if row.date in stored:
                stored[row.date].append((row.start_minute, row.end_minute))
        differing = [day for day in days if stored[day] != new]
        if differing:
            if body.version != _stored_version(session, stylist_id):
                raise _stale()
            change = _dates_change(stylist_id, differing, new)
            _refuse(_conflicts(session, actor.tenant_id, stylist_id, now, change))
            repo.replace_date_hours(session, actor.tenant_id, stylist_id, differing, new)
            actor.audit(
                session,
                "stylist_date_hours.replaced",
                "stylist",
                stylist_id,
                changes={
                    "dates": [day.isoformat() for day in differing],
                    "before": {day.isoformat(): _times(stored[day]) for day in differing},
                    "after": _times(new),
                },
            )
        interval = _set_interval(actor, session, stylist_id, body.slot_interval_minutes)
        return _hours_saved(session, stylist_id, bool(differing) or interval)


def _days(first: date, last: date, today: date) -> list[date]:
    """The days of a range: today to a year ahead, at most 62 of them."""
    if not today <= first <= last <= today + LEAVE_HORIZON:
        raise AppError(422, message="Choose dates from today up to a year ahead")
    count = (last - first).days + 1
    if count > LEAVE_DAYS:
        raise AppError(422, message=f"A range covers at most {LEAVE_DAYS} days")
    return [first + timedelta(days=n) for n in range(count)]


def _leave_request(body: LeaveDays, today: date) -> list[date]:
    if body.dates is not None:
        return _future(body.dates, today)
    return _days(body.first, body.last, today)


def add_leave(actor: Actor, stylist_id: UUID, body: NewLeave) -> Added:
    now = datetime.now(UTC)
    days = _leave_request(body, india_today(now))
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        stored = _leave_days(session, stylist_id, days[0], days[-1])
        new = [day for day in days if day not in stored]
        if new:
            change = _leave_change(stylist_id, new)
            _refuse(_conflicts(session, actor.tenant_id, stylist_id, now, change))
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
    _days(period.first, period.last, india_today(datetime.now(UTC)))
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


def _block_days(body: BlockSpan, now: datetime) -> list[date]:
    today = india_today(now)
    days = _days(body.first, body.last, today)
    if days[0] == today and instant(today, body.end_minute) <= now:
        raise AppError(422, message="A block for today must end after the present time")
    return days


def _block_logged(days: list[date], start: int, end: int) -> dict:  # never the reason
    return {"dates": [day.isoformat() for day in days], "start": clock(start), "end": clock(end)}


def add_block(actor: Actor, stylist_id: UUID, body: NewBlock) -> BlockAdded:
    now = datetime.now(UTC)
    days = _block_days(body, now)
    start, end = body.start_minute, body.end_minute
    wanted = {(day, start, end, body.reason) for day in days}
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        saved: dict[UUID, set] = {}
        for row in repo.blocks(session, days[0], days[-1], stylist_id):
            saved.setdefault(row.group_id, set()).add(
                (row.date, row.start_minute, row.end_minute, row.reason)
            )
        for group_id, rows in saved.items():
            if rows == wanted:
                return BlockAdded(added=0, group_id=group_id)
        if any(
            day in days and opens < end and start < closes
            for rows in saved.values()
            for day, opens, closes, _ in rows
        ):
            raise AppError(
                409,
                code="block_overlap",
                message="This overlaps a block that is already saved.",
            )
        change = _block_change(stylist_id, days, start, end)
        _refuse(_conflicts(session, actor.tenant_id, stylist_id, now, change))
        group_id = uuid4()
        repo.add_block(
            session, actor.tenant_id, stylist_id, group_id, days, start, end, body.reason
        )
        actor.audit(
            session,
            "stylist_block.created",
            "stylist",
            stylist_id,
            changes=_block_logged(days, start, end),
        )
        return BlockAdded(added=len(days), group_id=group_id)


def remove_block(actor: Actor, stylist_id: UUID, group_id: UUID) -> Removed:
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        rows = repo.remove_block(session, stylist_id, group_id)
        if rows:
            days = sorted(row.date for row in rows)
            actor.audit(
                session,
                "stylist_block.deleted",
                "stylist",
                stylist_id,
                changes=_block_logged(days, rows[0].start_minute, rows[0].end_minute),
            )
        return Removed(removed=len(rows))


def save_rules(actor: Actor, stylist_id: UUID, body: SaveRules) -> Saved:
    new = Rules(
        body.slot_interval_minutes, body.advance_notice_minutes, body.accepts_bookings
    )
    chosen = body.excluded_service_ids
    with actor.db.transaction() as session:
        advisory_lock(session, STYLIST_LOCK, stylist_id)
        _stylist(session, stylist_id)
        offered = {row.id for row in repo.services(session)}
        if not offered.issuperset(chosen):
            raise AppError(404)
        rules, excluded = _stored_rules(session, stylist_id)
        version = _rules_version(rules, excluded)
        if (rules, set(excluded)) == (new, set(chosen)):
            return Saved(version=version, changed=False)
        if new.accepts_bookings and offered and offered.issubset(chosen):
            raise AppError(422, message="Offer at least one service while accepting bookings")
        if body.version != version:
            raise _stale()
        repo.save_rules(
            session,
            actor.tenant_id,
            stylist_id,
            new.slot_interval_minutes,
            new.advance_notice_minutes,
            new.accepts_bookings,
        )
        repo.replace_exclusions(
            session,
            actor.tenant_id,
            stylist_id,
            sorted(set(excluded) - set(chosen)),
            sorted(set(chosen) - set(excluded)),
        )
        _log_rules(
            actor,
            session,
            stylist_id,
            _rules_logged(rules, excluded),
            _rules_logged(new, chosen),
        )
        return Saved(version=_rules_version(new, chosen), changed=True)


def save_settings(actor: Actor, body: SaveSettings) -> SettingsSaved:
    given = body.model_fields_set
    with actor.db.transaction() as session:
        advisory_lock(session, SETTINGS_LOCK, actor.tenant_id)
        stored = repo.settings(session)
        can_edit = stored.stylists_can_edit
        weeks = stored.advance_booking_weeks
        changes = []
        if "stylists_can_edit" in given and body.stylists_can_edit != can_edit:
            changes.append(("stylists_can_edit_changed", can_edit, body.stylists_can_edit))
            can_edit = body.stylists_can_edit
            # A stylist write holds its stylist's lock from its check of the switch to its
            # commit, so none is half way when the switch turns.
            for stylist_id in repo.every_stylist_id(session):
                advisory_lock(session, STYLIST_LOCK, stylist_id)
        if "advance_booking_weeks" in given and body.advance_booking_weeks != weeks:
            changes.append(("advance_booking_changed", weeks, body.advance_booking_weeks))
            weeks = body.advance_booking_weeks
        if changes:
            repo.save_settings(session, actor.tenant_id, can_edit, weeks)
        for action, before, after in changes:
            actor.audit(
                session,
                f"salon.{action}",
                "salon",
                actor.tenant_id,
                changes={"before": before, "after": after},
            )
        return SettingsSaved(changed=bool(changes))


def check(actor: Actor, stylist_id: UUID, body: Check) -> Conflicts:
    now = datetime.now(UTC)
    today = india_today(now)
    if body.leave is not None:
        change = _leave_change(stylist_id, _leave_request(body.leave, today))
    elif body.date_hours is not None:
        periods = [(p.start_minute, p.end_minute) for p in body.date_hours.hours or []]
        change = _dates_change(stylist_id, _future(body.date_hours.dates, today), periods)
    elif body.block is not None:
        block = body.block
        days = _block_days(block, now)
        change = _block_change(stylist_id, days, block.start_minute, block.end_minute)
    else:
        change = _weekly_change(stylist_id, _week(body.hours or []))
    with actor.db.transaction() as session:
        _stylist(session, stylist_id)
        found = _conflicts(session, actor.tenant_id, stylist_id, now, change)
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

        if day < india_today(now):
            return closed("past")
        proposed = _week(body.hours or []) if "hours" in body.model_fields_set else None
        worked = stylist_day(
            session,
            actor.tenant_id,
            stylist_id,
            day,
            service_ids=(body.service_id,),
            own_hours=proposed,
        )
        if day > last_open_date(now, worked.advance_weeks):
            return closed("too_far")
        if worked.closed_reason:
            return closed(worked.closed_reason)
        busy = [Busy(r.starts_at, r.ends_at) for r in repo.occupied(session, stylist_id, day, day)]

    bookable = set(worked.starts(now, duration, busy))
    interval = worked.rules.slot_interval_minutes
    notice = timedelta(minutes=worked.rules.advance_notice_minutes)
    first = -(-worked.windows[0][0] // interval) * interval
    last = max(end for _, end in worked.windows) - duration
    found = []
    for minute in range(first, last + 1, interval):
        start = instant(day, minute)
        end = start + timedelta(minutes=duration)
        if not within(start, end, worked.windows):
            reason = "break"
        elif worked.blocked(start, end):
            reason = "blocked"
        elif start in bookable:
            reason = None
        elif start < now:
            reason = "past"
        elif start < now + notice:
            reason = "too_soon"
        else:
            reason = "booked"
        found.append(Slot(start_minute=minute, reason=reason))
    return PreviewAnswer(slots=found, closed_reason=None)
