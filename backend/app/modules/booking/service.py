"""Booking business logic: availability, hold, confirm, release, cancel, list.

Decision refs: G1-G19 in BOOKING_SCENARIOS.md, D-018, BOOKING_API_PREP.md T3/T4/T5.
"""

from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.booking.slots import (
    BadSlotId,
    Busy,
    PastDate,
    check_date,
    first_free,
    india_today,
    instant,
    last_open_date,
    next_opening,
    parse_slot_id,
)
from app.booking.slots import slot_id as make_slot_id
from app.booking.terms import Quote
from app.core.errors import AppError
from app.db.models.messaging import EmailKind
from app.db.session import Scope, advisory_lock, set_scope
from app.modules.booking import repository as repo
from app.modules.booking.repository import BranchInfo, ServiceInfo, StylistInfo
from app.modules.booking.schemas import (
    AppointmentResponse,
    AvailableDatesResponse,
    HoldResponse,
    ReleaseResponse,
    SlotResponse,
)
from app.modules.booking.stylist_day import (
    CAPACITY_LOCK,
    STYLIST_LOCK,
    confirm_refusal,
    load_schedule,
)

INDIA = ZoneInfo("Asia/Kolkata")
# The longest buffer: claims this far past a day can still collide with its last booking.
MAX_BUFFER = timedelta(minutes=120)


def _can_cancel(starts_at: datetime, server_now: datetime, status: str) -> bool:
    if status != "confirmed":
        return False
    return server_now <= starts_at - timedelta(hours=2)


def _can_reschedule(
    starts_at: datetime, server_now: datetime, status: str, bookable: bool
) -> bool:
    return _can_cancel(starts_at, server_now, status) and bookable


def _india_date(moment: datetime) -> date:
    return moment.astimezone(INDIA).date()


def _parse_date(date_str: str) -> date:
    try:
        return date.fromisoformat(date_str)
    except ValueError as e:
        raise AppError(
            422, code="validation_error", message=f"Invalid date: {date_str}"
        ) from e


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _offer(
    session: Session,
    *,
    customer_id: UUID,
    branch_id: UUID,
    service_ids: list[UUID],
    stylist_id: UUID | None,
    reschedule_id: UUID | None,
) -> tuple[BranchInfo, list[ServiceInfo], list[StylistInfo]]:
    """What availability and available-dates share: the salon, the chosen services and the
    stylists to ask, in ascending id order. No stylists when the salon takes no bookings.
    """
    branch = repo.get_branch(session, branch_id)
    if branch is None:
        raise AppError(404)

    # A customer's transaction starts with no tenant (app/api/scope.py); without it the row
    # policies on claims match nothing and every time reads as free.
    set_scope(session, Scope(user_id=customer_id, tenant_id=branch.tenant_id))

    # Only the caller's own appointment may count as free.
    if reschedule_id is not None and (
        repo.get_appointment_for_reschedule(session, customer_id, reschedule_id) is None
    ):
        raise AppError(404, message="Appointment not found or not reschedule-eligible")

    if not branch.bookable:
        return branch, [], []

    svcs = repo.get_services(session, branch.tenant_id, service_ids)
    if len(svcs) != len(service_ids):
        raise AppError(404, message="One or more services not found")
    if any(not s.active for s in svcs):
        raise AppError(404, message="One or more services not active")

    stylists = repo.get_stylists_for_branch(session, branch.tenant_id, branch_id, stylist_id)
    if stylist_id is not None and not stylists:
        raise AppError(404, message="Stylist not found on this branch")
    return branch, svcs, sorted(stylists, key=lambda s: s.id)


def _kept_total(
    session: Session, customer_id: UUID, reschedule_id: UUID | None, service_ids: list[UUID]
) -> Decimal | None:
    """A reschedule that keeps the same services keeps the appointment's total (D-018 rule 2,
    G12): a set comparison, and no later price reaches it. None: price the booking afresh.
    """
    if reschedule_id is None:
        return None
    appt = repo.get_appointment_for_reschedule(session, customer_id, reschedule_id)
    if appt is None:
        return None
    original = repo.get_appointment_item_service_ids(session, appt[1], reschedule_id)
    return appt[5] if set(service_ids) == original else None


def _busy(
    session: Session, tenant_id: UUID, stylist_ids: list[UUID], first: date, last: date
) -> dict[UUID, list[Busy]]:
    """The claims that can matter to bookings from `first` to `last`, by stylist."""
    return repo.get_busy_for_stylists(
        session,
        tenant_id,
        stylist_ids,
        instant(first, 0),
        instant(last, 24 * 60) + MAX_BUFFER,
    )


def _by_day(busy: list[Busy]) -> dict[date, list[Busy]]:
    """Claims by each India date whose bookings they can touch, a buffer included."""
    found: dict[date, list[Busy]] = {}
    for claim in busy:
        day, last = _india_date(claim.start - MAX_BUFFER), _india_date(claim.end)
        while day <= last:
            found.setdefault(day, []).append(claim)
            day += timedelta(days=1)
    return found


def _free_starts(
    session: Session,
    *,
    tenant_id: UUID,
    stylists: list[StylistInfo],
    services: list[ServiceInfo],
    first: date,
    last: date,
    now: datetime,
    customer_id: UUID,
    reschedule_id: UUID | None,
) -> Callable[[date], Iterator[tuple[list[datetime], Quote]]]:
    """Reads `first` to `last` once; the answer gives, for a date in that range, each
    stylist's free start times with their quote, in the order of `stylists`. Availability and
    available-dates both use it, so a date is listed exactly when it has a time.
    """
    ids = [s.id for s in stylists]
    service_ids = [s.id for s in services]
    schedule = load_schedule(session, tenant_id, ids, first, last)
    claims = _busy(session, tenant_id, ids, first, last)
    busy = {stylist_id: _by_day(found) for stylist_id, found in claims.items()}
    quotes = {stylist_id: schedule.quote(stylist_id, services) for stylist_id in ids}

    def on(day: date) -> Iterator[tuple[list[datetime], Quote]]:
        for stylist_id in ids:
            offer = quotes[stylist_id]
            starts = schedule.day(stylist_id, day, service_ids=service_ids).starts(
                now,
                offer.duration_minutes,
                busy.get(stylist_id, {}).get(day, []),
                customer_id=customer_id,
                reschedule_id=reschedule_id,
                buffer_minutes=offer.buffer_minutes,
            )
            yield starts, offer

    return on


def availability(
    session: Session,
    *,
    customer_id: UUID,
    branch_id: UUID,
    service_ids: list[UUID],
    stylist_id: UUID | None,
    date_str: str,
    reschedule_id: UUID | None = None,
) -> list[SlotResponse]:
    """POST /api/v1/booking/availability — T3."""
    req_date = _parse_date(date_str)
    now = datetime.now(UTC)

    try:
        check_date(req_date, now)  # only a past date is an error here
    except PastDate as e:
        raise AppError(422, code="validation_error", message=str(e)) from e

    branch, services, stylists = _offer(
        session,
        customer_id=customer_id,
        branch_id=branch_id,
        service_ids=service_ids,
        stylist_id=stylist_id,
        reschedule_id=reschedule_id,
    )
    if not stylists:
        return []

    free = _free_starts(
        session,
        tenant_id=branch.tenant_id,
        stylists=stylists,
        services=services,
        first=req_date,
        last=req_date,
        now=now,
        customer_id=customer_id,
        reschedule_id=reschedule_id,
    )
    kept = _kept_total(session, customer_id, reschedule_id, service_ids)

    return [
        SlotResponse(
            id=make_slot_id(start),
            start=start,
            end=start + timedelta(minutes=offer.duration_minutes),
            total=offer.total if kept is None else kept,
        )
        for start, offer in first_free(free(req_date))
    ]


def available_dates(
    session: Session,
    *,
    customer_id: UUID,
    branch_id: UUID,
    service_ids: list[UUID],
    stylist_id: UUID | None,
    reschedule_id: UUID | None = None,
) -> AvailableDatesResponse:
    """POST /api/v1/booking/available-dates: the open dates that have a free time."""
    now = datetime.now(UTC)
    branch, services, stylists = _offer(
        session,
        customer_id=customer_id,
        branch_id=branch_id,
        service_ids=service_ids,
        stylist_id=stylist_id,
        reschedule_id=reschedule_id,
    )
    weeks = repo.get_advance_booking_weeks(session, branch.tenant_id)
    today, last = india_today(now), last_open_date(now, weeks)
    dates: list[date] = []
    if stylists:
        free = _free_starts(
            session,
            tenant_id=branch.tenant_id,
            stylists=stylists,
            services=services,
            first=today,
            last=last,
            now=now,
            customer_id=customer_id,
            reschedule_id=reschedule_id,
        )
        every = (today + timedelta(days=n) for n in range((last - today).days + 1))
        dates = [day for day in every if any(starts for starts, _ in free(day))]
    return AvailableDatesResponse(
        dates=dates, open_until=last, next_opening=next_opening(now, weeks)
    )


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

    req_date = _parse_date(date_str)

    try:
        check_date(req_date, now)
    except PastDate as e:
        raise AppError(422, code="validation_error", message=str(e)) from e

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

    # The booking.holds/hold_items/stylist_claims INSERT policies' WITH CHECK requires
    # tenant_id = app.current_tenant_id(), which a customer-scoped transaction never sets on
    # its own -- it's resolved here, from the branch, same as the appointments UPDATE below.
    set_scope(session, Scope(user_id=customer_id, tenant_id=branch.tenant_id))

    svcs = repo.get_services(session, branch.tenant_id, service_ids)
    if len(svcs) != len(service_ids):
        raise AppError(404, message="One or more services not found")
    if any(not s.active for s in svcs):
        raise AppError(409, code="slot_unavailable", message="A service is no longer active")

    # D-018 rule 4: at most 5 upcoming bookings per customer (not checked for reschedule)
    if reschedule_id is None:
        upcoming = repo.count_upcoming_confirmed(session, customer_id, now)
        if upcoming >= 5:
            raise AppError(
                409,
                code="slot_unavailable",
                message="Maximum 5 upcoming bookings per customer",
            )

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

    stylists = repo.get_stylists_for_branch(session, branch.tenant_id, branch_id, stylist_id)
    if not stylists:
        if stylist_id is not None:
            raise AppError(404, message="Stylist not found")
        raise AppError(409, code="slot_unavailable", message="No stylists available")

    picked = _pick_stylist(
        session, branch, stylists, svcs, slot_start, reschedule_id, customer_id, now
    )
    if picked is None:
        raise AppError(409, code="slot_unavailable", message="Slot is not available")
    chosen_stylist, offer = picked

    slot_end = slot_start + timedelta(minutes=offer.duration_minutes)
    kept = _kept_total(session, customer_id, reschedule_id, service_ids)
    total_price = offer.total if kept is None else kept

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
        buffer_minutes=offer.buffer_minutes,
        request_id=request_id,
        req_hash=req_hash,
        reschedule_id=reschedule_id,
    )
    repo.insert_hold_items(session, branch.tenant_id, hold_id, offer.items)

    hold_row = repo.get_hold_by_request(session, customer_id, request_id)
    expires_at = (
        _to_utc(hold_row[2]) if hold_row else datetime.now(UTC) + timedelta(seconds=120)
    )

    try:
        repo.insert_stylist_claim_for_hold(
            session,
            tenant_id=branch.tenant_id,
            stylist_id=chosen_stylist.id,
            hold_id=hold_id,
            starts_at=slot_start,
            ends_at=slot_end + timedelta(minutes=offer.buffer_minutes),
            expires_at=expires_at,
            # R1: a reschedule hold must be allowed to overlap the very appointment it is
            # replacing. The EXCLUDE constraint only allows that when booking_key matches the
            # appointment's own claim, so key on reschedule_id here instead of the hold's id.
            booking_key=reschedule_id,
        )
    except IntegrityError as error:
        # Another booking took the time between the check and the insert.
        if getattr(error.orig, "sqlstate", None) != "23P01":
            raise
        raise AppError(409, code="slot_unavailable", message="Slot is not available") from error

    return HoldResponse(id=hold_id, expires_at=expires_at, total=total_price)


def _pick_stylist(
    session: Session,
    branch: BranchInfo,
    stylists: list[StylistInfo],
    services: list[ServiceInfo],
    slot_start: datetime,
    reschedule_id: UUID | None,
    customer_id: UUID,
    now: datetime,
) -> tuple[StylistInfo, Quote] | None:
    """The first of these stylists, by id, who can take the slot, with their quote. The one
    named stylist of a hold is judged the same way.
    """
    slot_date = _india_date(slot_start)
    service_ids = [s.id for s in services]

    # Ascending id is the booking lock order (design 4.2).
    for stylist in sorted(stylists, key=lambda s: s.id):
        # Held to commit, so an owner's hours or leave write cannot slip past this check.
        advisory_lock(session, STYLIST_LOCK, stylist.id, shared=True)
        schedule = load_schedule(session, branch.tenant_id, [stylist.id], slot_date, slot_date)
        if stylist.id in schedule.limits:
            # One booker at a time, so the last place of a day is taken once.
            advisory_lock(session, CAPACITY_LOCK, stylist.id)
        busy = _busy(session, branch.tenant_id, [stylist.id], slot_date, slot_date)
        offer = schedule.quote(stylist.id, services)
        day = schedule.day(stylist.id, slot_date, service_ids=service_ids)
        if day.takes(
            slot_start,
            now,
            offer.duration_minutes,
            busy.get(stylist.id, []),
            customer_id=customer_id,
            reschedule_id=reschedule_id,
            buffer_minutes=offer.buffer_minutes,
        ):
            return stylist, offer
    return None


def confirm(
    session: Session,
    *,
    customer_id: UUID,
    hold_id: UUID,
    request_id: UUID,
) -> AppointmentResponse:
    """POST /api/v1/booking/confirm — T4."""
    # The stylist lock comes before the hold's row lock. The other order can deadlock: hold()
    # holds the lock and updates this row when it replaces an earlier hold, and a queued owner
    # write makes a new shared request wait. A hold's stylist and salon never change.
    found = repo.get_hold_stylist(session, customer_id, hold_id)
    if found is None:
        raise AppError(404)
    set_scope(session, Scope(user_id=customer_id, tenant_id=found.tenant_id))
    advisory_lock(session, STYLIST_LOCK, found.stylist_id, shared=True)
    if repo.has_daily_limit(session, found.tenant_id, found.stylist_id):
        # A booker counting this stylist's day must not see the hold expire and then lose
        # the place to it.
        advisory_lock(session, CAPACITY_LOCK, found.stylist_id)
    # Read after the locks, for the same reason.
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
        h_buffer_minutes,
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

    refusal = confirm_refusal(session, h_tenant_id, h_stylist_id, h_starts_at_utc, h_ends_at_utc)
    if refusal:
        raise AppError(409, code="slot_unavailable", message=refusal)

    previous_starts_at: datetime | None = None

    if h_reschedule_id is not None:
        # DB 4.5 / API design: a reschedule moves the EXISTING appointment and keeps its
        # id -- it must not create a second one and leave the original (and its claim)
        # live. See _confirm_reschedule's docstring for the locking and recheck rationale.
        appt_id, previous_starts_at = _confirm_reschedule(
            session,
            customer_id=customer_id,
            h_id=h_id,
            h_tenant_id=h_tenant_id,
            h_reschedule_id=h_reschedule_id,
            h_stylist_id=h_stylist_id,
            starts_at=h_starts_at_utc,
            ends_at=h_ends_at_utc,
            total=h_total,
            buffer_minutes=h_buffer_minutes,
        )
    else:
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
            buffer_minutes=h_buffer_minutes,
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
            ends_at=h_ends_at_utc + timedelta(minutes=h_buffer_minutes),
        )

    repo.confirm_hold(session, h_id, appt_id, request_id)

    kind = (
        EmailKind.BOOKING_CONFIRMED
        if h_reschedule_id is None
        else EmailKind.BOOKING_RESCHEDULED
    )
    # Snapshot must include starts_at, ends_at, services, total (email_outbox_snapshot check,
    # migrations/versions/0002_identity_audit_outbox.py); `previous_starts_at` is the one
    # extra key that constraint allows, for a reschedule, so the email can say what moved.
    service_names = repo.get_appointment_service_names(session, h_tenant_id, appt_id)
    snapshot = {
        "starts_at": h_starts_at_utc.isoformat(),
        "ends_at": h_ends_at_utc.isoformat(),
        "services": service_names,
        "total": str(h_total),
    }
    if previous_starts_at is not None:
        snapshot["previous_starts_at"] = previous_starts_at.isoformat()
    repo.enqueue_booking_email(
        session,
        tenant_id=h_tenant_id,
        customer_id=customer_id,
        appointment_id=appt_id,
        kind=kind,
        event_id=h_id,
        snapshot=snapshot,
    )

    return _build_appointment_response(session, h_tenant_id, appt_id, customer_id, now)


def _confirm_reschedule(
    session: Session,
    *,
    customer_id: UUID,
    h_id: UUID,
    h_tenant_id: UUID,
    h_reschedule_id: UUID,
    h_stylist_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    total: Decimal,
    buffer_minutes: int,
) -> tuple[UUID, datetime]:
    """DB 4.5: move the existing appointment in place instead of creating a new one.

    Locks the appointment row first via `get_appointment_for_reschedule_confirm`, the
    same way `get_appointment_for_cancel` does for cancel -- both operations lock the
    appointment row before touching the hold, so a race between cancel and a reschedule
    confirm (R8) is resolved by whichever transaction locks the row first; the loser sees
    the new state. The 2-hour cutoff itself is intentionally not rechecked here: G6's
    decision is that a reschedule hold made before the cutoff may still be confirmed.
    Only the appointment's current status is rechecked, to refuse a confirm when the
    appointment was cancelled, or already moved by a second reschedule (R9), after this
    hold was taken.

    Services may differ from the original appointment's (D-018 rule 3 allows changing
    service or stylist on a reschedule), so items are replaced rather than merged.
    """
    original = repo.get_appointment_for_reschedule_confirm(
        session, customer_id, h_reschedule_id
    )
    if original is None or original[4] != "confirmed":
        raise AppError(
            409,
            code="reschedule_conflict",
            message="Appointment is no longer confirmed; reschedule refused",
        )
    o_starts_at = original[3]

    repo.delete_stylist_claim_for_appointment(session, h_reschedule_id)
    # The hold also carries its own claim at the NEW time (hold_id=h_id). Since hold()'s R1
    # fix gives it the same booking_key as the appointment's own claim (h_reschedule_id), it
    # would not trip the EXCLUDE constraint against the new appointment-claim insert below --
    # but left alone it would survive as a duplicate "busy" row (hold_id-keyed, same stylist
    # and time) until its own 120s expiry, so it is deleted here same as the non-reschedule
    # confirm path already does for its hold's claim.
    repo.delete_hold_claim(session, h_id)
    repo.replace_appointment_items(session, h_tenant_id, h_reschedule_id, h_id)
    repo.update_appointment_for_reschedule(
        session,
        appointment_id=h_reschedule_id,
        tenant_id=h_tenant_id,
        stylist_id=h_stylist_id,
        starts_at=starts_at,
        ends_at=ends_at,
        total=total,
        buffer_minutes=buffer_minutes,
    )
    repo.insert_stylist_claim_for_appointment(
        session,
        tenant_id=h_tenant_id,
        stylist_id=h_stylist_id,
        appointment_id=h_reschedule_id,
        starts_at=starts_at,
        ends_at=ends_at + timedelta(minutes=buffer_minutes),
    )
    return h_reschedule_id, _to_utc(o_starts_at)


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

    _h_id, h_status, _h_appointment_id, h_tenant_id = hold_row

    # booking.holds' UPDATE WITH CHECK requires tenant_id = app.current_tenant_id(); see
    # hold()'s equivalent fix.
    set_scope(session, Scope(user_id=customer_id, tenant_id=h_tenant_id))

    if h_status == "confirmed":
        return ReleaseResponse(released=False)

    if h_status == "active":
        repo.release_hold(session, hold_id)

    return ReleaseResponse(released=True)


def cancel(
    session: Session,
    *,
    customer_id: UUID,
    appointment_id: UUID,
) -> AppointmentResponse:
    """POST /api/v1/booking/cancel — T5 (W1-W7).

    Idempotent: a repeat on an already-cancelled appointment returns its current state.
    """
    now = datetime.now(UTC)

    appt = repo.get_appointment_for_cancel(session, customer_id, appointment_id)
    if appt is None:
        raise AppError(404)

    a_id, a_tenant_id, _a_branch_id, a_starts_at, a_status, a_ends_at, a_total = appt

    # Idempotent replay (T6): return the current state without writing
    if a_status == "cancelled":
        return _build_appointment_response(session, a_tenant_id, a_id, customer_id, now)

    if a_status not in ("confirmed",):
        raise AppError(
            422,
            code="not_cancellable",
            message=f"Appointment with status '{a_status}' cannot be cancelled",
        )

    starts_at_utc = _to_utc(a_starts_at)
    ends_at_utc = _to_utc(a_ends_at)
    if not _can_cancel(starts_at_utc, now, a_status):
        raise AppError(
            422,
            code="cancel_window_closed",
            message="Cancellation window has closed (less than 2 hours before start)",
        )

    # The booking.appointments UPDATE WITH CHECK requires tenant_id = app.current_tenant_id().
    # Narrow the scope to the appointment's tenant so the RLS policy accepts the write.
    set_scope(session, Scope(user_id=customer_id, tenant_id=a_tenant_id))
    repo.cancel_appointment(session, a_id, a_tenant_id)
    repo.delete_stylist_claim_for_appointment(session, a_id)
    # W6: also release any active reschedule hold for this appointment
    repo.release_reschedule_hold_for_appointment(session, a_id)

    # Fetch service names before commit for the email snapshot.
    service_names = repo.get_appointment_service_names(session, a_tenant_id, a_id)
    # One BOOKING_CANCELLED row; idempotency key = appointment_id (M1, M5).
    # Snapshot must include starts_at, ends_at, services, total (email_outbox_snapshot check).
    repo.enqueue_booking_email(
        session,
        tenant_id=a_tenant_id,
        customer_id=customer_id,
        appointment_id=a_id,
        kind=EmailKind.BOOKING_CANCELLED,
        event_id=a_id,
        snapshot={
            "starts_at": starts_at_utc.isoformat(),
            "ends_at": ends_at_utc.isoformat(),
            "services": service_names,
            "total": str(a_total),
        },
    )

    return _build_appointment_response(session, a_tenant_id, a_id, customer_id, now)


def list_appointments(
    session: Session,
    *,
    customer_id: UUID,
) -> list[AppointmentResponse]:
    """GET /api/v1/customer/appointments — T5. Newest first, at most 200."""
    rows = repo.get_appointments_for_customer(session, customer_id)
    result = []
    for row in rows:
        (
            a_id,
            a_tenant_id,
            a_branch_id,
            branch_name,
            starts_at,
            status,
            total,
            stylist_name,
            ends_at,
            server_now,
        ) = row
        starts_at_utc = _to_utc(starts_at)
        server_now_utc = _to_utc(server_now)

        # Fetch service names for each appointment
        service_names = repo.get_appointment_service_names(session, a_tenant_id, a_id)
        branch = repo.get_branch(session, a_branch_id)
        bookable = branch is not None and branch.bookable

        result.append(
            AppointmentResponse(
                id=a_id,
                salon_id=a_branch_id,
                salon_name=branch_name,
                start=starts_at_utc,
                status=status,
                total=total,
                can_cancel=_can_cancel(starts_at_utc, server_now_utc, status),
                can_reschedule=_can_reschedule(starts_at_utc, server_now_utc, status, bookable),
                stylist_name=stylist_name,
                services=service_names,
            )
        )
    return result


def cancel_future_bookings_for_user(
    session: Session,
    *,
    customer_id: UUID,
) -> int:
    """D-018 rule 7: cancel all future confirmed appointments when a customer deletes their account.

    Returns the number of appointments cancelled. No emails are queued.
    """
    now = datetime.now(UTC)
    cancelled = repo.cancel_future_appointments_for_user(session, customer_id, now)
    return len(cancelled)


def release_holds_for_user(session: Session, *, customer_id: UUID) -> int:
    """Account deletion: no hold of the customer stays active. Returns how many were released."""
    return repo.release_holds_for_user(session, customer_id)


def notify_cancelled_by_salon(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    appointment_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    total: Decimal,
) -> None:
    """Account closure cancelled this booking: queue the usual cancellation email.

    Same row and idempotency key as a customer's own cancel (the appointment id), so a retry
    queues nothing twice. Needs a role that may insert into the outbox for this salon.
    """
    repo.enqueue_booking_email(
        session,
        tenant_id=tenant_id,
        customer_id=customer_id,
        appointment_id=appointment_id,
        kind=EmailKind.BOOKING_CANCELLED,
        event_id=appointment_id,
        snapshot={
            "starts_at": _to_utc(starts_at).isoformat(),
            "ends_at": _to_utc(ends_at).isoformat(),
            "services": repo.get_appointment_service_names(session, tenant_id, appointment_id),
            "total": str(total),
        },
    )

