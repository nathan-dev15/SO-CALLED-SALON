"""Booking business logic: availability, hold, confirm, release.

Decision refs: G1-G19 in BOOKING_SCENARIOS.md, D-018, BOOKING_API_PREP.md T3/T4.
"""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.booking.slots import (
    BadSlotId,
    OffGrid,
    PastDate,
    check_on_grid,
    india_today,
    instant,
    merge_any,
    parse_slot_id,
    slots,
    start_allowed,
)
from app.booking.slots import slot_id as make_slot_id
from app.core.errors import AppError
from app.db.models.messaging import EmailKind
from app.modules.booking import repository as repo
from app.modules.booking.repository import BranchInfo, StylistInfo
from app.modules.booking.schemas import (
    AppointmentResponse,
    HoldResponse,
    ReleaseResponse,
    SlotResponse,
)

INDIA = ZoneInfo("Asia/Kolkata")


def _can_cancel(starts_at: datetime, server_now: datetime, status: str) -> bool:
    if status != "confirmed":
        return False
    return server_now <= starts_at - timedelta(hours=2)


def _can_reschedule(
    starts_at: datetime, server_now: datetime, status: str, bookable: bool
) -> bool:
    return _can_cancel(starts_at, server_now, status) and bookable


def _windows_for_stylist(
    weekday: int,
    working_hours: list,
    stylist_hours: list,
) -> list[tuple[int, int]]:
    """The bookable window for a stylist on a given ISO weekday (G18).

    If the stylist has ANY hours configured, use them; a weekday without a row is a day off.
    Otherwise fall back to branch working hours.
    """
    source = stylist_hours if stylist_hours else working_hours
    return [(r[1], r[2]) for r in source if r[0] == weekday]


def _parse_date(date_str: str) -> date:
    try:
        return date.fromisoformat(date_str)
    except ValueError as e:
        raise AppError(
            422, code="validation_error", message=f"Invalid date: {date_str}"
        ) from e


def _check_date_range(req_date: date, now: datetime) -> bool:
    """Returns True if within 60 days. Raises PastDate if past."""
    today = india_today(now)
    if req_date < today:
        raise PastDate(req_date.isoformat())
    return req_date <= today + timedelta(days=60)


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def availability(
    session: Session,
    *,
    customer_id: UUID,
    branch_id: UUID,
    service_ids: list[UUID],
    stylist_id: UUID | None,
    date_str: str,
) -> list[SlotResponse]:
    """POST /api/v1/booking/availability — T3."""
    req_date = _parse_date(date_str)
    now = datetime.now(UTC)

    try:
        within_horizon = _check_date_range(req_date, now)
    except PastDate as e:
        raise AppError(422, code="validation_error", message=str(e)) from e

    branch = repo.get_branch(session, branch_id)
    if branch is None:
        raise AppError(404)
    if not branch.bookable:
        return []

    svcs = repo.get_services(session, branch.tenant_id, service_ids)
    if len(svcs) != len(service_ids):
        raise AppError(404, message="One or more services not found")
    if any(not s.active for s in svcs):
        raise AppError(404, message="One or more services not active")
    total_duration = sum(s.duration_minutes for s in svcs)

    stylists = repo.get_stylists_for_branch(session, branch.tenant_id, branch_id, stylist_id)
    if stylist_id is not None and not stylists:
        raise AppError(404, message="Stylist not found on this branch")

    working_hours = repo.get_working_hours(session, branch.tenant_id)
    closed = repo.has_closure_on(session, branch.tenant_id, req_date)

    if not within_horizon or closed:
        return []

    india_weekday = req_date.isoweekday()
    day_start = instant(req_date, 0)
    day_end = instant(req_date, 24 * 60)

    per_stylist: list[list[datetime]] = []

    for stylist in stylists:
        stylist_hrs = repo.get_stylist_hours(session, branch.tenant_id, stylist.id)
        windows = _windows_for_stylist(india_weekday, working_hours, stylist_hrs)

        busy = repo.get_busy_for_stylist(
            session, branch.tenant_id, stylist.id, day_start, day_end
        )

        starts = slots(
            req_date,
            now,
            windows,
            total_duration,
            busy,
            customer_id=customer_id,
            closed=False,
            bookable=True,
        )
        per_stylist.append(starts)

    combined = merge_any(per_stylist)

    return [
        SlotResponse(
            id=make_slot_id(start),
            start=start,
            end=start + timedelta(minutes=total_duration),
        )
        for start in combined
    ]


def hold(
    session: Session,
    *,
    customer_id: UUID,
    branch_id: UUID,
    service_ids: list[UUID],
    stylist_id: UUID | None,
    date_str: str,
    slot_id_str: str,
    request_id: UUID,
    reschedule_id: UUID | None,
) -> HoldResponse:
    """POST /api/v1/booking/holds — T4."""
    now = datetime.now(UTC)

    try:
        slot_start = parse_slot_id(slot_id_str)
    except BadSlotId as e:
        raise AppError(404, message=f"Invalid slot id: {slot_id_str}") from e

    try:
        check_on_grid(slot_start)
    except OffGrid as e:
        raise AppError(409, code="slot_unavailable", message="Slot not on grid") from e

    req_date = _parse_date(date_str)

    try:
        _check_date_range(req_date, now)
    except PastDate as e:
        raise AppError(422, code="validation_error", message=str(e)) from e

    if not start_allowed(slot_start, now):
        raise AppError(409, code="slot_unavailable", message="Slot outside booking window")

    req_hash = repo.request_hash(branch_id, service_ids, stylist_id, slot_id_str, reschedule_id)
    existing = repo.get_hold_by_request(session, customer_id, request_id)

    if existing is not None:
        if existing[4] != req_hash:
            raise AppError(
                422,
                code="request_id_reused",
                message="request_id already used with different parameters",
            )
        if existing[1] == "active":
            return HoldResponse(
                id=existing[0],
                expires_at=_to_utc(existing[2]),
                total=existing[3],
            )
        raise AppError(
            409,
            code="slot_unavailable",
            message="Hold no longer active; use a new request_id",
        )

    branch = repo.get_branch(session, branch_id)
    if branch is None:
        raise AppError(404)
    if not branch.bookable:
        raise AppError(409, code="salon_not_bookable", message="Salon not accepting bookings")

    svcs = repo.get_services(session, branch.tenant_id, service_ids)
    if len(svcs) != len(service_ids):
        raise AppError(404, message="One or more services not found")
    if any(not s.active for s in svcs):
        raise AppError(409, code="slot_unavailable", message="A service is no longer active")
    total_duration = sum(s.duration_minutes for s in svcs)
    total_price = sum(s.price for s in svcs)

    slot_end = slot_start + timedelta(minutes=total_duration)

    if reschedule_id is not None:
        appt = repo.get_appointment_for_reschedule(session, customer_id, reschedule_id)
        if appt is None:
            raise AppError(404, message="Appointment not found or not reschedule-eligible")
        if str(appt[2]) != str(branch_id):
            raise AppError(
                422, code="reschedule_not_allowed", message="Must stay in same branch"
            )
        appt_start = _to_utc(appt[3])
        if now > appt_start - timedelta(hours=2):
            raise AppError(
                422,
                code="reschedule_not_allowed",
                message="Cannot reschedule within 2 hours of start",
            )

    if stylist_id is not None:
        stylists = repo.get_stylists_for_branch(
            session, branch.tenant_id, branch_id, stylist_id
        )
        if not stylists:
            raise AppError(404, message="Stylist not found")
        chosen_stylist = stylists[0]
    else:
        all_stylists = repo.get_stylists_for_branch(session, branch.tenant_id, branch_id)
        if not all_stylists:
            raise AppError(409, code="slot_unavailable", message="No stylists available")
        chosen_stylist = _pick_stylist(
            session,
            branch,
            all_stylists,
            slot_start,
            slot_end,
            req_date,
            reschedule_id,
            customer_id,
        )

    if chosen_stylist is None:
        raise AppError(409, code="slot_unavailable", message="Slot is not available")

    repo.release_active_hold(session, customer_id)

    hold_id = repo.insert_hold(
        session,
        tenant_id=branch.tenant_id,
        customer_id=customer_id,
        branch_id=branch_id,
        stylist_id=chosen_stylist.id,
        starts_at=slot_start,
        ends_at=slot_end,
        total=total_price,
        request_id=request_id,
        req_hash=req_hash,
        reschedule_id=reschedule_id,
    )
    repo.insert_hold_items(session, branch.tenant_id, hold_id, svcs)

    hold_row = repo.get_hold_by_request(session, customer_id, request_id)
    expires_at = (
        _to_utc(hold_row[2]) if hold_row else datetime.now(UTC) + timedelta(seconds=120)
    )

    repo.insert_stylist_claim_for_hold(
        session,
        tenant_id=branch.tenant_id,
        stylist_id=chosen_stylist.id,
        hold_id=hold_id,
        starts_at=slot_start,
        ends_at=slot_end,
        expires_at=expires_at,
    )

    return HoldResponse(id=hold_id, expires_at=expires_at, total=total_price)


def _pick_stylist(
    session: Session,
    branch: BranchInfo,
    stylists: list[StylistInfo],
    slot_start: datetime,
    slot_end: datetime,
    req_date: date,
    reschedule_id: UUID | None,
    customer_id: UUID,
) -> StylistInfo | None:
    """Find first stylist who can handle this slot."""
    working_hours = repo.get_working_hours(session, branch.tenant_id)
    india_weekday = req_date.isoweekday()
    day_start = instant(req_date, 0)
    day_end = instant(req_date, 24 * 60)

    for stylist in stylists:
        stylist_hrs = repo.get_stylist_hours(session, branch.tenant_id, stylist.id)
        windows = _windows_for_stylist(india_weekday, working_hours, stylist_hrs)
        if not windows:
            continue

        busy = repo.get_busy_for_stylist(
            session, branch.tenant_id, stylist.id, day_start, day_end
        )
        blocking = [
            b
            for b in busy
            if not (b.is_hold and b.customer_id == customer_id)
            and not (b.appointment_id == reschedule_id)
        ]

        if any(b.start < slot_end and slot_start < b.end for b in blocking):
            continue

        slot_local = slot_start.astimezone(INDIA)
        m = slot_local.hour * 60 + slot_local.minute
        in_window = any(ws <= m < we for ws, we in windows)
        if not in_window:
            continue

        return stylist
    return None


def confirm(
    session: Session,
    *,
    customer_id: UUID,
    hold_id: UUID,
    request_id: UUID,
) -> AppointmentResponse:
    """POST /api/v1/booking/confirm — T4."""
    now = datetime.now(UTC)

    hold_row = repo.get_hold_for_confirm(session, customer_id, hold_id)
    if hold_row is None:
        raise AppError(404)

    (
        h_id,
        h_tenant_id,
        _h_customer_id,
        h_branch_id,
        h_stylist_id,
        h_starts_at,
        h_ends_at,
        h_total,
        h_status,
        h_expires_at,
        h_reschedule_id,
        h_appointment_id,
        h_confirm_request_id,
        _h_request_hash,
    ) = hold_row

    if h_status == "confirmed" and h_appointment_id is not None:
        if h_confirm_request_id is not None and h_confirm_request_id != request_id:
            raise AppError(
                422,
                code="request_id_reused",
                message="request_id used for another hold",
            )
        return _build_appointment_response(
            session, h_tenant_id, h_appointment_id, customer_id, now
        )

    if h_status != "active":
        raise AppError(409, code="hold_not_active", message="Hold is not active")

    if now >= _to_utc(h_expires_at):
        raise AppError(409, code="hold_expired", message="Hold has expired")

    # G10: confirm rechecks branch + services still active
    branch = repo.get_branch(session, h_branch_id)
    if branch is None or not branch.active:
        raise AppError(409, code="salon_not_bookable", message="Salon is no longer active")
    if not branch.bookable:
        raise AppError(409, code="salon_not_bookable", message="Salon not accepting bookings")

    h_starts_at_utc = _to_utc(h_starts_at)
    h_ends_at_utc = _to_utc(h_ends_at)

    # Insert appointment + items + outbox atomically (FK constraint on outbox)
    appt_id = repo.insert_appointment(
        session,
        tenant_id=h_tenant_id,
        customer_id=customer_id,
        branch_id=h_branch_id,
        stylist_id=h_stylist_id,
        starts_at=h_starts_at_utc,
        ends_at=h_ends_at_utc,
        total=h_total,
    )

    repo.insert_appointment_items(session, h_tenant_id, appt_id, h_id)

    # Move the stylist claim from hold to appointment
    repo.delete_hold_claim(session, h_id)
    repo.insert_stylist_claim_for_appointment(
        session,
        tenant_id=h_tenant_id,
        stylist_id=h_stylist_id,
        appointment_id=appt_id,
        starts_at=h_starts_at_utc,
        ends_at=h_ends_at_utc,
    )

    repo.confirm_hold(session, h_id, appt_id, request_id)

    kind = (
        EmailKind.BOOKING_CONFIRMED
        if h_reschedule_id is None
        else EmailKind.BOOKING_RESCHEDULED
    )
    repo.enqueue_booking_email(
        session,
        tenant_id=h_tenant_id,
        customer_id=customer_id,
        appointment_id=appt_id,
        kind=kind,
        event_id=h_id,
        snapshot={
            "starts_at": h_starts_at_utc.isoformat(),
            "ends_at": h_ends_at_utc.isoformat(),
            "total": str(h_total),
        },
    )

    return _build_appointment_response(session, h_tenant_id, appt_id, customer_id, now)


def _build_appointment_response(
    session: Session,
    tenant_id: UUID,
    appointment_id: UUID,
    customer_id: UUID,
    now: datetime,
) -> AppointmentResponse:
    row = repo.get_appointment(session, tenant_id, appointment_id, customer_id)
    if row is None:
        raise AppError(404)

    (
        a_id,
        branch_id,
        branch_name,
        starts_at,
        status,
        total,
        stylist_name,
        _ends_at,
        server_now,
    ) = row
    starts_at_utc = _to_utc(starts_at)
    server_now_utc = _to_utc(server_now)

    service_names = repo.get_appointment_service_names(session, tenant_id, appointment_id)

    branch = repo.get_branch(session, branch_id)
    bookable = branch is not None and branch.bookable

    return AppointmentResponse(
        id=a_id,
        salon_id=branch_id,
        salon_name=branch_name,
        start=starts_at_utc,
        status=status,
        total=total,
        can_cancel=_can_cancel(starts_at_utc, server_now_utc, status),
        can_reschedule=_can_reschedule(starts_at_utc, server_now_utc, status, bookable),
        stylist_name=stylist_name,
        services=service_names,
    )


def release(
    session: Session,
    *,
    customer_id: UUID,
    hold_id: UUID,
) -> ReleaseResponse:
    """POST /api/v1/booking/release — T4."""
    hold_row = repo.get_hold_for_release(session, customer_id, hold_id)
    if hold_row is None:
        raise AppError(404)

    _h_id, h_status, _h_appointment_id = hold_row

    if h_status == "confirmed":
        return ReleaseResponse(released=False)

    if h_status == "active":
        repo.release_hold(session, hold_id)

    return ReleaseResponse(released=True)
