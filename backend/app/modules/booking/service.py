"""Hold, confirm, release, cancel and the two reads, wrapping `app.db.booking` (design 7.2).

Every write here needs `app.tenant_id` set correctly before it touches `booking.stylist_claims`,
because that table's row security checks `tenant_id = app.current_tenant_id()` on insert,
update and delete (migration 0005's `OWN_TENANT`). `app.db.booking`'s functions all take
`tenant_id` as an explicit argument for the same reason. But the client never sends a tenant
id (the contract's booking calls carry `salon_id` only on `POST /booking/holds`; every other
call carries only `hold_id` or `appointment_id`), so each function below resolves the tenant
first and sets the scope before calling into `app.db.booking`:

    "A customer's `app.tenant_id` is taken from a branch the server has checked is bookable,
    or from the customer's own hold or appointment." (DATABASE_DESIGN.md 6)

`booking.holds` and `booking.appointments` SELECT for `salon_customer` is `customer_id =
app.current_user_id()` only (migration 0005's `OWN_CUSTOMER`) -- not tenant-scoped -- so the
lookups below that resolve a tenant from a hold or appointment id need no tenant context of
their own, and `_active_hold`/`_appointment_by_id` can read across tenants directly instead of
going through `app.db.booking.get_active_hold`/`get_appointment`, which both require a
tenant id the caller does not have yet. See the PR description for this gap.
"""

import base64
import binascii
import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.api.scope import CallerDatabase
from app.core.caller import Caller
from app.core.errors import AppError
from app.db import booking as booking_db
from app.db.models.booking import Appointment, Hold, HoldStatus, StylistClaim
from app.db.models.salon import (
    Branch,
    Closure,
    Service,
    Stylist,
    StylistBranch,
    StylistHours,
    Tenant,
    WorkingHours,
)
from app.db.session import Scope, set_scope
from app.modules.booking.schemas import (
    AppointmentResponse,
    AvailabilityRequest,
    CancelRequest,
    ConfirmRequest,
    HoldCreateRequest,
    HoldResponse,
    ReleaseRequest,
    ReleaseResponse,
    Slot,
)

_HASH_SEPARATOR = "\x1f"  # ASCII unit separator: none of these fields can contain it
MAX_DAYS_AHEAD = 60  # BACKEND_API_DESIGN.md 7.2 / sprint-04 TASK_QUEUE.md S4-03
STEP_MINUTES = 15
MIN_NOTICE_MINUTES = 60
MINUTES_PER_DAY = 24 * 60


def not_found() -> AppError:
    return AppError(404)


def conflict() -> AppError:
    return AppError(409)


def unprocessable() -> AppError:
    return AppError(422)


def compute_request_hash(
    *,
    salon_id: UUID,
    service_ids: Sequence[UUID],
    stylist_id: UUID | None,
    slot_id: str,
) -> str:
    """BOOKING_SCENARIOS.md G8: salon id, sorted service ids, stylist id as sent, slot id.

    No reschedule id term: the reschedule flow (sprint-04 task S4-05) does not exist yet.
    Documented gap.
    """
    parts = [
        str(salon_id),
        ",".join(sorted(str(service_id) for service_id in service_ids)),
        str(stylist_id) if stylist_id is not None else "",
        slot_id,
    ]
    return hashlib.sha256(_HASH_SEPARATOR.join(parts).encode()).hexdigest()


def encode_slot_id(starts_at: datetime) -> str:
    """Opaque: only `decode_slot_id` reads it back. Carries the start instant only -- every

    other input (`salon_id`, `service_ids`, `stylist_id`) is already sent directly alongside
    it in the hold request, and `create_hold` rechecks all of it fresh (BACKEND_API_DESIGN.md
    7.2: "the server recomputes and rechecks everything at hold time").
    """
    raw = base64.urlsafe_b64encode(starts_at.astimezone(UTC).isoformat().encode())
    return raw.decode("ascii").rstrip("=")


def decode_slot_id(slot_id: str) -> datetime | None:
    """`None` for anything that does not decode -- BOOKING_SCENARIOS.md I7: "cannot be read" is

    404, not 422; a readable but stale or off-grid instant is left to `create_hold`'s own
    recheck, which turns it into the usual `SlotUnavailable` (409).
    """
    try:
        padded = slot_id + "=" * (-len(slot_id) % 4)
        return datetime.fromisoformat(base64.urlsafe_b64decode(padded).decode("ascii"))
    except (ValueError, UnicodeDecodeError, binascii.Error):
        return None


def _tenant_of_branch(session: Session, branch_id: UUID) -> UUID | None:
    """The branch's tenant, only if this branch is one `salon_customer` may see (active and

    published; migration 0003's row policy) -- the "branch the server has checked is
    bookable" the database design calls for.
    """
    return session.execute(
        select(Branch.tenant_id).where(Branch.id == branch_id)
    ).scalar_one_or_none()


def _tenant_of_hold(session: Session, customer_id: UUID, hold_id: UUID) -> UUID | None:
    return session.execute(
        select(Hold.tenant_id).where(Hold.customer_id == customer_id, Hold.id == hold_id)
    ).scalar_one_or_none()


def _tenant_of_appointment(
    session: Session, customer_id: UUID, appointment_id: UUID
) -> UUID | None:
    return session.execute(
        select(Appointment.tenant_id).where(
            Appointment.customer_id == customer_id, Appointment.id == appointment_id
        )
    ).scalar_one_or_none()


def _hold_response(hold: Hold) -> HoldResponse:
    return HoldResponse(id=hold.id, expires_at=hold.expires_at, total=float(hold.total))


def _appointment_response(session: Session, appointment: Appointment) -> AppointmentResponse:
    """`can_cancel` reuses `app.db.booking`'s own cutoff constant, not a second copy of it."""
    can_cancel: bool = session.execute(
        text(
            "SELECT status = 'confirmed'"
            f" AND clock_timestamp() <= starts_at - {booking_db.CANCEL_CUTOFF_SQL}"
            " FROM booking.appointments WHERE tenant_id = :tenant_id AND id = :id"
        ),
        {"tenant_id": appointment.tenant_id, "id": appointment.id},
    ).scalar_one()
    salon_name = session.execute(
        select(Tenant.name).where(Tenant.id == appointment.tenant_id)
    ).scalar_one()
    return AppointmentResponse(
        id=appointment.id,
        salon_id=appointment.branch_id,
        salon_name=salon_name,
        start=appointment.starts_at,
        status=appointment.status,
        total=float(appointment.total),
        can_cancel=bool(can_cancel),
        can_reschedule=bool(can_cancel),  # see schemas.py's AppointmentResponse docstring
    )


def create_hold(db: CallerDatabase, *, customer_id: UUID, body: HoldCreateRequest) -> HoldResponse:
    starts_at = decode_slot_id(body.slot_id)
    if starts_at is None:
        raise not_found()  # BOOKING_SCENARIOS.md I7: unreadable slot_id is 404, not 422

    with db.transaction() as session:
        # A replay of an earlier `request_id` must be resolved in that hold's own tenant, not
        # necessarily `body.salon_id`'s: `holds_customer_request_key` is unique on
        # `(customer_id, request_id)` alone, with no tenant in it. Checking the replay case
        # first (same tenant-independent read as `_tenant_of_hold`) keeps a stale or mismatched
        # `request_id` from being scoped to the wrong tenant and failing as 409 "slot
        # unavailable" instead of the 422 `RequestMismatch` it should be.
        replayed_tenant = session.execute(
            select(Hold.tenant_id).where(
                Hold.customer_id == customer_id, Hold.request_id == body.request_id
            )
        ).scalar_one_or_none()
        tenant_id = (
            replayed_tenant
            if replayed_tenant is not None
            else _tenant_of_branch(session, body.salon_id)
        )
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        request_hash = compute_request_hash(
            salon_id=body.salon_id,
            service_ids=body.service_ids,
            stylist_id=body.stylist_id,
            slot_id=body.slot_id,
        )
        try:
            hold = booking_db.create_hold(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                branch_id=body.salon_id,
                stylist_id=body.stylist_id,
                service_ids=body.service_ids,
                starts_at=starts_at,
                request_id=body.request_id,
                request_hash=request_hash,
            )
        except booking_db.SlotUnavailable as error:
            raise conflict() from error
        except booking_db.RequestMismatch as error:
            raise unprocessable() from error
        except booking_db.RequestNoLongerLive as error:
            raise conflict() from error
        return _hold_response(hold)


def confirm_hold(
    db: CallerDatabase, *, customer_id: UUID, caller: Caller, body: ConfirmRequest
) -> AppointmentResponse:
    with db.transaction() as session:
        tenant_id = _tenant_of_hold(session, customer_id, body.hold_id)
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        try:
            appointment = booking_db.confirm_hold(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                hold_id=body.hold_id,
                confirm_request_id=body.request_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
        except booking_db.HoldNotFound as error:
            raise not_found() from error
        except booking_db.SlotUnavailable as error:
            raise conflict() from error
        except booking_db.ConfirmRequestReused as error:
            raise unprocessable() from error
        except booking_db.HoldNotLive as error:
            raise conflict() from error
        return _appointment_response(session, appointment)


def release_hold(db: CallerDatabase, *, customer_id: UUID, body: ReleaseRequest) -> ReleaseResponse:
    with db.transaction() as session:
        tenant_id = _tenant_of_hold(session, customer_id, body.hold_id)
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        try:
            booking_db.release_hold(
                session, tenant_id=tenant_id, customer_id=customer_id, hold_id=body.hold_id
            )
        except booking_db.HoldNotFound as error:
            raise not_found() from error

        # Read after the call, inside the same transaction and advisory lock, so this reflects
        # whatever actually happened (BOOKING_SCENARIOS E7-E9) and not a stale pre-call status.
        status = session.execute(
            select(Hold.status).where(Hold.id == body.hold_id)
        ).scalar_one()
        return ReleaseResponse(released=status != HoldStatus.CONFIRMED)


def cancel_appointment(
    db: CallerDatabase, *, customer_id: UUID, caller: Caller, body: CancelRequest
) -> AppointmentResponse:
    with db.transaction() as session:
        tenant_id = _tenant_of_appointment(session, customer_id, body.appointment_id)
        if tenant_id is None:
            raise not_found()
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))

        try:
            appointment = booking_db.cancel_appointment(
                session,
                tenant_id=tenant_id,
                customer_id=customer_id,
                appointment_id=body.appointment_id,
                request_id=caller.request_id,
                source_ip=caller.source_ip,
            )
        except booking_db.AppointmentNotFound as error:
            raise not_found() from error
        except booking_db.AppointmentNotCancellable as error:
            raise unprocessable() from error
        return _appointment_response(session, appointment)


def active_hold(db: CallerDatabase, *, customer_id: UUID) -> HoldResponse | None:
    """The caller's own live hold, with any salon -- see the module docstring for why this

    does not call `app.db.booking.get_active_hold` (which needs a tenant id up front).
    """
    with db.transaction() as session:
        hold = session.execute(
            select(Hold).where(
                Hold.customer_id == customer_id,
                Hold.status == HoldStatus.ACTIVE,
                Hold.expires_at > text("clock_timestamp()"),
            )
        ).scalar_one_or_none()
        return _hold_response(hold) if hold is not None else None


def get_appointment(
    db: CallerDatabase, *, customer_id: UUID, appointment_id: UUID
) -> AppointmentResponse | None:
    """A single appointment of the caller's own -- see the module docstring for why this does

    not call `app.db.booking.get_appointment` directly (same reason as `active_hold`).
    """
    with db.transaction() as session:
        appointment = session.execute(
            select(Appointment).where(
                Appointment.customer_id == customer_id, Appointment.id == appointment_id
            )
        ).scalar_one_or_none()
        return _appointment_response(session, appointment) if appointment is not None else None


# --- availability (sprint-04 task S4-03 proper) ---------------------------------------------
#
# Pure computation, no database writes (TASK_QUEUE.md's S4-03). "Branch working hours
# intersected with stylist availability" (BACKEND_API_DESIGN.md 7.2) is, in the code that
# actually governs what a hold will accept, an OR-fallback, not a set intersection:
# `app.db.booking._eligible_stylists` offers a stylist's own hours when they have any rows at
# all for that branch's tenant, and only falls back to the branch's working hours when they
# have none. `compute_available_starts` below mirrors that real behaviour exactly, so a slot
# this endpoint offers is one a hold request for the same instant will actually accept.


@dataclass(frozen=True)
class _Period:
    start_minute: int
    end_minute: int


def _slot_is_free(
    periods: Sequence[_Period],
    busy: Sequence[tuple[int, int]],
    *,
    start_minute: int,
    end_minute: int,
) -> bool:
    fits = any(p.start_minute <= start_minute and end_minute <= p.end_minute for p in periods)
    if not fits:
        return False
    return not any(busy_start < end_minute and start_minute < busy_end for busy_start, busy_end in busy)


def compute_available_starts(
    *,
    duration_minutes: int,
    branch_periods: Sequence[_Period],
    stylist_periods: Mapping[UUID, Sequence[_Period] | None],
    stylist_ids: Sequence[UUID],
    busy: Mapping[UUID, Sequence[tuple[int, int]]],
    cutoff_minute: int,
    step_minutes: int = STEP_MINUTES,
) -> list[int]:
    """Local minutes-since-midnight a start is offered at, ascending, for one calendar day.

    `stylist_periods[id]` is `None` when that stylist has no `stylist_hours` rows at all (branch
    hours apply, `StylistHours`'s own docstring); an empty sequence when they have rows for
    other weekdays but none for this one (a day off, BOOKING_SCENARIOS.md G18). A start is
    offered if at least one of `stylist_ids` is free for it -- the caller passes every active
    stylist of the branch for "any available", or just the one requested stylist otherwise, so
    this one loop serves both (BACKEND_API_DESIGN.md 7.2's "any available" fallthrough).

    No minimum-notice or past-date logic beyond `cutoff_minute`: for a date other than today,
    the caller passes a `cutoff_minute` that this loop's minutes (always `0` to `1439`) cannot
    reach, so nothing is filtered -- a past date is a whole-request 422 the caller checks before
    this ever runs, and a date beyond the 60-day window short-circuits to `[]` before this runs
    at all (BOOKING_SCENARIOS.md I6; SEC-16 per BUG_REPORT.md only covers a date in the past or
    not a valid calendar date, never a valid far-future one).
    """
    effective: dict[UUID, Sequence[_Period]] = {}
    for stylist_id in stylist_ids:
        own_periods = stylist_periods.get(stylist_id)
        effective[stylist_id] = branch_periods if own_periods is None else own_periods
    starts: list[int] = []
    for start_minute in range(0, MINUTES_PER_DAY, step_minutes):
        if start_minute < cutoff_minute:
            continue
        end_minute = start_minute + duration_minutes
        if end_minute > MINUTES_PER_DAY:
            continue  # BOOKING_SCENARIOS.md I9: a range never crosses midnight
        if any(
            _slot_is_free(
                effective[stylist_id],
                busy.get(stylist_id, ()),
                start_minute=start_minute,
                end_minute=end_minute,
            )
            for stylist_id in stylist_ids
        ):
            starts.append(start_minute)
    return starts


def _branch_context(session: Session, branch_id: UUID) -> tuple[UUID, str] | None:
    """Like `_tenant_of_branch`, but also the timezone -- kept separate so a bug here cannot

    affect `create_hold`'s own, narrower lookup.
    """
    row = session.execute(
        select(Branch.tenant_id, Branch.timezone).where(Branch.id == branch_id)
    ).first()
    return (row.tenant_id, row.timezone) if row is not None else None


def _service_durations(
    session: Session, tenant_id: UUID, service_ids: Sequence[UUID]
) -> list[int] | None:
    """`None` for any unresolved, inactive or foreign service id."""
    rows = session.execute(
        select(Service.id, Service.duration_minutes).where(
            Service.tenant_id == tenant_id,
            Service.id.in_(service_ids),
            Service.active.is_(True),
        )
    ).all()
    found = {row.id: row.duration_minutes for row in rows}
    if len(found) != len(set(service_ids)):
        return None
    return [found[service_id] for service_id in service_ids]


def _branch_stylists(session: Session, tenant_id: UUID, branch_id: UUID) -> list[UUID]:
    """Active stylists assigned to the branch, ascending id (matches `_eligible_stylists`'s own

    fairness order, though order does not affect this endpoint's result, only db/booking.py's).
    """
    return list(
        session.execute(
            select(Stylist.id)
            .join(
                StylistBranch,
                (StylistBranch.tenant_id == Stylist.tenant_id)
                & (StylistBranch.stylist_id == Stylist.id),
            )
            .where(
                Stylist.tenant_id == tenant_id,
                StylistBranch.branch_id == branch_id,
                Stylist.active.is_(True),
            )
            .order_by(Stylist.id)
        ).scalars()
    )


def _working_hours(session: Session, tenant_id: UUID, weekday: int) -> list[_Period]:
    rows = session.execute(
        select(WorkingHours.start_minute, WorkingHours.end_minute).where(
            WorkingHours.tenant_id == tenant_id, WorkingHours.weekday == weekday
        )
    ).all()
    return [_Period(row.start_minute, row.end_minute) for row in rows]


def _stylist_hours(
    session: Session, tenant_id: UUID, stylist_ids: Sequence[UUID], weekday: int
) -> dict[UUID, list[_Period] | None]:
    if not stylist_ids:
        return {}
    rows = session.execute(
        select(
            StylistHours.stylist_id, StylistHours.weekday,
            StylistHours.start_minute, StylistHours.end_minute,
        ).where(StylistHours.tenant_id == tenant_id, StylistHours.stylist_id.in_(stylist_ids))
    ).all()
    has_rows = {row.stylist_id for row in rows}
    today_periods: dict[UUID, list[_Period]] = {stylist_id: [] for stylist_id in has_rows}
    for row in rows:
        if row.weekday == weekday:
            today_periods[row.stylist_id].append(_Period(row.start_minute, row.end_minute))
    return {
        stylist_id: (today_periods[stylist_id] if stylist_id in has_rows else None)
        for stylist_id in stylist_ids
    }


def _is_closed(session: Session, tenant_id: UUID, on_date: date) -> bool:
    return session.execute(
        select(Closure.id).where(Closure.tenant_id == tenant_id, Closure.on_date == on_date)
    ).first() is not None


def _busy_minutes(
    session: Session,
    tenant_id: UUID,
    stylist_ids: Sequence[UUID],
    *,
    day_start: datetime,
    day_end: datetime,
) -> dict[UUID, list[tuple[int, int]]]:
    """Occupied ranges from `booking.stylist_claims` -- confirmed appointments and live,

    unexpired holds alike (TASK_QUEUE.md's S4-03 acceptance criteria): the one table that
    already merges both, per its own model docstring.
    """
    busy: dict[UUID, list[tuple[int, int]]] = {stylist_id: [] for stylist_id in stylist_ids}
    if not stylist_ids:
        return busy
    rows = session.execute(
        select(
            StylistClaim.stylist_id,
            func.lower(StylistClaim.during),
            func.upper(StylistClaim.during),
        ).where(
            StylistClaim.tenant_id == tenant_id,
            StylistClaim.stylist_id.in_(stylist_ids),
            StylistClaim.during.op("&&")(func.tstzrange(day_start, day_end, "[)")),
            or_(
                StylistClaim.appointment_id.is_not(None),
                StylistClaim.expires_at > text("clock_timestamp()"),
            ),
        )
    ).all()
    for stylist_id, starts_at, ends_at in rows:
        start_minute = max(0, int((starts_at - day_start).total_seconds() // 60))
        end_minute = min(MINUTES_PER_DAY, int((ends_at - day_start).total_seconds() // 60))
        if end_minute > start_minute:
            busy[stylist_id].append((start_minute, end_minute))
    return busy


def get_availability(
    db: CallerDatabase,
    *,
    customer_id: UUID,
    body: AvailabilityRequest,
    now: datetime | None = None,
) -> list[Slot]:
    now = now or datetime.now(UTC)
    with db.transaction() as session:
        branch = _branch_context(session, body.salon_id)
        if branch is None:
            raise not_found()
        tenant_id, tz_name = branch
        # No policy this function reads actually depends on `app.user_id` (all of them key on
        # tenant existence, publication, or active stylist id), but `customer_id` is kept so
        # the scope stays fully populated, consistent with every other function here.
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))
        tz = ZoneInfo(tz_name)

        today = now.astimezone(tz).date()
        days_ahead = (body.date - today).days
        # Only a date in the past is "impossible" (SEC-16: BUG_REPORT.md's own repro is a past
        # date or a malformed calendar date, never a valid far-future one). Beyond the booking
        # window is a normal empty day, per BOOKING_SCENARIOS.md I6 (61 days ahead -> 200 []).
        if days_ahead < 0:
            raise unprocessable()
        if days_ahead > MAX_DAYS_AHEAD:
            return []

        durations = _service_durations(session, tenant_id, body.service_ids)
        if durations is None:
            raise not_found()
        duration_minutes = sum(durations)

        branch_stylists = _branch_stylists(session, tenant_id, body.salon_id)
        if body.stylist_id is not None:
            if body.stylist_id not in branch_stylists:
                raise not_found()
            stylist_ids = [body.stylist_id]
        else:
            if not branch_stylists:
                return []
            stylist_ids = branch_stylists

        if _is_closed(session, tenant_id, body.date):
            return []

        weekday = body.date.isoweekday()
        midnight = datetime.combine(body.date, time(0, 0), tzinfo=tz)
        day_end = midnight + timedelta(days=1)
        # Rounded up, not down: the minimum notice must never be understated by a fraction of
        # a minute just because `now` fell mid-minute.
        now_minute = math.ceil((now.astimezone(tz) - midnight).total_seconds() / 60)
        cutoff_minute = now_minute + MIN_NOTICE_MINUTES

        branch_periods = _working_hours(session, tenant_id, weekday)
        stylist_periods = _stylist_hours(session, tenant_id, stylist_ids, weekday)
        busy = _busy_minutes(session, tenant_id, stylist_ids, day_start=midnight, day_end=day_end)

        starts = compute_available_starts(
            duration_minutes=duration_minutes,
            branch_periods=branch_periods,
            stylist_periods=stylist_periods,
            stylist_ids=stylist_ids,
            busy=busy,
            cutoff_minute=cutoff_minute,
        )
        return [
            Slot(
                id=encode_slot_id(midnight + timedelta(minutes=start_minute)),
                start=midnight + timedelta(minutes=start_minute),
                end=midnight + timedelta(minutes=start_minute + duration_minutes),
            )
            for start_minute in starts
        ]
