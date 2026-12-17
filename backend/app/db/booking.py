"""Hold, confirm, release and cancel (design 4.2-4.5). No reschedule yet (design 4.5).

Every function takes a session already in a transaction with the right role and locks
(`app.db.session.advisory_lock`) in the fixed order: customer, tenant, then stylists by
ascending id. The caller opens the transaction (`Database.transaction` / `Database.run`,
which retries once on a deadlock) and is responsible for the role and scope.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.db.audit import record_event
from app.db.models.booking import (
    Appointment,
    AppointmentItem,
    AppointmentStatus,
    Hold,
    HoldItem,
    HoldStatus,
    StylistClaim,
)
from app.db.models.messaging import EmailKind
from app.db.models.salon import Branch, Service, Tenant
from app.db.outbox import enqueue_email
from app.db.session import advisory_lock

CANCEL_CUTOFF_SQL = "interval '2 hours'"
HOLD_LIFETIME_SQL = "interval '120 seconds'"


class BookingError(Exception):
    """Base for every refusal these functions raise. A service layer maps it to a response."""


class SlotUnavailable(BookingError):
    """The salon, branch, services or (every candidate) stylist cannot take this booking."""


class RequestMismatch(BookingError):
    """`(customer_id, request_id)` was already used with a different `request_hash`."""


class RequestNoLongerLive(BookingError):
    """The same `request_id`'s hold exists but is no longer active and live."""


class HoldNotFound(BookingError):
    """No such hold for this customer."""


class HoldNotLive(BookingError):
    """The hold is not `active`, or has expired."""


class ConfirmRequestReused(BookingError):
    """`confirm_request_id` was already used to confirm a different hold."""


class AppointmentNotFound(BookingError):
    """No such appointment for this customer."""


class AppointmentNotCancellable(BookingError):
    """Not `confirmed`, or inside the 2-hour cutoff."""


@dataclass(frozen=True)
class _ServiceSnapshot:
    id: UUID
    name: str
    price: Decimal
    duration_minutes: int


# Local wall-clock expressions (design 5): always cast through the branch's IANA timezone,
# never a fixed offset. Weekday is ISO (1 = Monday); minute is minutes since local midnight.
_LOCAL_WEEKDAY = "EXTRACT(ISODOW FROM ((:starts_at) AT TIME ZONE :tz))::int"
_LOCAL_START_MINUTE = (
    "(EXTRACT(EPOCH FROM (((:starts_at) AT TIME ZONE :tz)"
    " - date_trunc('day', (:starts_at) AT TIME ZONE :tz)))::int / 60)"
)
_LOCAL_END_MINUTE = (
    "(EXTRACT(EPOCH FROM (((:ends_at) AT TIME ZONE :tz)"
    " - date_trunc('day', (:starts_at) AT TIME ZONE :tz)))::int / 60)"
)


def _load_services(
    session: Session, *, tenant_id: UUID, service_ids: Sequence[UUID]
) -> list[_ServiceSnapshot]:
    if not service_ids:
        raise SlotUnavailable
    rows = session.execute(
        select(Service.id, Service.name, Service.price, Service.duration_minutes).where(
            Service.tenant_id == tenant_id,
            Service.id.in_(service_ids),
            Service.active.is_(True),
        )
    ).all()
    found = {row.id: row for row in rows}
    if len(found) != len(set(service_ids)):
        raise SlotUnavailable  # unknown, inactive, or another tenant's service
    return [
        _ServiceSnapshot(found[sid].id, found[sid].name, found[sid].price, found[sid].duration_minutes)
        for sid in service_ids
    ]


def _branch_timezone(session: Session, *, tenant_id: UUID, branch_id: UUID) -> str:
    """Raises `SlotUnavailable` unless the salon and this branch are bookable.

    `salon_customer` may not read `tenants.approved_at` or `.subscription_status` (0003's
    grants): a plain existence check is enough, since the `LISTED_TENANT` row policy already
    hides an unapproved or suspended tenant's row from this role.
    """
    if session.execute(select(Tenant.id).where(Tenant.id == tenant_id)).first() is None:
        raise SlotUnavailable
    branch = session.execute(
        select(Branch.active, Branch.timezone).where(
            Branch.tenant_id == tenant_id, Branch.id == branch_id
        )
    ).first()
    if branch is None or not branch.active:
        raise SlotUnavailable
    return branch.timezone


def _eligible_stylists(
    session: Session,
    *,
    tenant_id: UUID,
    branch_id: UUID,
    tz: str,
    starts_at: datetime,
    ends_at: datetime,
    stylist_id: UUID | None,
) -> list[UUID]:
    """Active stylists assigned to the branch, in hours, not on a closure day, in the future.

    Ascending id order, for "any available" fairness (design 4.2, 4.3). `stylist_id` narrows
    to that one stylist (an empty result then means that stylist is not eligible).
    """
    stylist_filter = "AND st.id = :stylist_id" if stylist_id is not None else ""
    rows = session.execute(
        text(
            f"""
            SELECT st.id
            FROM salon.stylists st
            JOIN salon.stylist_branches sb
              ON sb.tenant_id = st.tenant_id AND sb.stylist_id = st.id
            WHERE st.tenant_id = :tenant_id
              AND st.active
              AND sb.branch_id = :branch_id
              {stylist_filter}
              AND clock_timestamp() < (:starts_at)
              AND NOT EXISTS (
                SELECT 1 FROM salon.closures c
                WHERE c.tenant_id = :tenant_id
                  AND c.on_date = ((:starts_at) AT TIME ZONE :tz)::date
              )
              AND (
                EXISTS (
                  SELECT 1 FROM salon.stylist_hours sh
                  WHERE sh.tenant_id = :tenant_id AND sh.stylist_id = st.id
                    AND sh.weekday = {_LOCAL_WEEKDAY}
                    AND sh.start_minute <= {_LOCAL_START_MINUTE}
                    AND sh.end_minute >= {_LOCAL_END_MINUTE}
                )
                OR (
                  NOT EXISTS (
                    SELECT 1 FROM salon.stylist_hours sh2
                    WHERE sh2.tenant_id = :tenant_id AND sh2.stylist_id = st.id
                  )
                  AND EXISTS (
                    SELECT 1 FROM salon.working_hours wh
                    WHERE wh.tenant_id = :tenant_id
                      AND wh.weekday = {_LOCAL_WEEKDAY}
                      AND wh.start_minute <= {_LOCAL_START_MINUTE}
                      AND wh.end_minute >= {_LOCAL_END_MINUTE}
                  )
                )
              )
            ORDER BY st.id
            """
        ),
        {
            "tenant_id": tenant_id,
            "branch_id": branch_id,
            "tz": tz,
            "starts_at": starts_at,
            "ends_at": ends_at,
            **({"stylist_id": stylist_id} if stylist_id is not None else {}),
        },
    ).all()
    return [row.id for row in rows]


def get_appointment(session: Session, tenant_id: UUID, appointment_id: UUID) -> Appointment | None:
    return session.execute(
        select(Appointment).where(
            Appointment.tenant_id == tenant_id, Appointment.id == appointment_id
        )
    ).scalar_one_or_none()


def get_active_hold(session: Session, tenant_id: UUID, customer_id: UUID) -> Hold | None:
    """The customer's current hold, if any and still live. Design 4.3: at most one at a time."""
    return session.execute(
        select(Hold).where(
            Hold.tenant_id == tenant_id,
            Hold.customer_id == customer_id,
            Hold.status == HoldStatus.ACTIVE,
            Hold.expires_at > text("clock_timestamp()"),
        )
    ).scalar_one_or_none()


def _release_active_hold(session: Session, *, tenant_id: UUID, customer_id: UUID) -> None:
    active_id = session.execute(
        select(Hold.id).where(
            Hold.tenant_id == tenant_id,
            Hold.customer_id == customer_id,
            Hold.status == HoldStatus.ACTIVE,
        )
    ).scalar_one_or_none()
    if active_id is None:
        return
    session.execute(
        update(Hold)
        .where(Hold.id == active_id, Hold.status == HoldStatus.ACTIVE)
        .values(status=HoldStatus.RELEASED)
        .execution_options(synchronize_session=False)
    )
    session.execute(
        delete(StylistClaim)
        .where(StylistClaim.tenant_id == tenant_id, StylistClaim.hold_id == active_id)
        .execution_options(synchronize_session=False)
    )


def create_hold(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    branch_id: UUID,
    stylist_id: UUID | None,
    service_ids: Sequence[UUID],
    starts_at: datetime,
    request_id: UUID,
    request_hash: str,
) -> Hold:
    """Design 4.3. `stylist_id` is `None` for "any available"; candidates are tried in id order.

    A repeat with the same `(customer_id, request_id)` and the same `request_hash` returns the
    live hold it made; the same key with a different hash is `RequestMismatch`; the same key
    once no longer live is `RequestNoLongerLive`.
    """
    advisory_lock(session, "customer", customer_id)

    existing = session.execute(
        select(Hold).where(
            Hold.tenant_id == tenant_id,
            Hold.customer_id == customer_id,
            Hold.request_id == request_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.request_hash != request_hash:
            raise RequestMismatch
        live = session.execute(
            select(Hold).where(
                Hold.id == existing.id,
                Hold.status == HoldStatus.ACTIVE,
                Hold.expires_at > text("clock_timestamp()"),
            )
        ).scalar_one_or_none()
        if live is None:
            raise RequestNoLongerLive
        return live

    advisory_lock(session, "tenant", tenant_id, shared=True)
    _release_active_hold(session, tenant_id=tenant_id, customer_id=customer_id)

    items = _load_services(session, tenant_id=tenant_id, service_ids=service_ids)
    tz = _branch_timezone(session, tenant_id=tenant_id, branch_id=branch_id)
    total = sum((item.price for item in items), Decimal(0))
    ends_at = starts_at + timedelta(minutes=sum(item.duration_minutes for item in items))

    candidates = _eligible_stylists(
        session,
        tenant_id=tenant_id,
        branch_id=branch_id,
        tz=tz,
        starts_at=starts_at,
        ends_at=ends_at,
        stylist_id=stylist_id,
    )
    if not candidates:
        raise SlotUnavailable

    expires_at = session.execute(
        select(text(f"clock_timestamp() + {HOLD_LIFETIME_SQL}"))
    ).scalar()

    for candidate in candidates:
        advisory_lock(session, "stylist", candidate)
        hold_id = uuid4()
        try:
            with session.begin_nested():
                session.execute(
                    delete(StylistClaim).where(
                        StylistClaim.tenant_id == tenant_id,
                        StylistClaim.stylist_id == candidate,
                        StylistClaim.expires_at.is_not(None),
                        StylistClaim.expires_at <= text("clock_timestamp()"),
                        StylistClaim.during.op("&&")(func.tstzrange(starts_at, ends_at, "[)")),
                    )
                )
                session.execute(
                    insert(Hold)
                    .values(
                        id=hold_id,
                        tenant_id=tenant_id,
                        customer_id=customer_id,
                        branch_id=branch_id,
                        stylist_id=candidate,
                        starts_at=starts_at,
                        ends_at=ends_at,
                        expires_at=expires_at,
                        total=total,
                        request_id=request_id,
                        request_hash=request_hash,
                    )
                    .inline()
                )
                for item in items:
                    session.execute(
                        insert(HoldItem)
                        .values(
                            tenant_id=tenant_id,
                            hold_id=hold_id,
                            service_id=item.id,
                            service_name=item.name,
                            price=item.price,
                            duration_minutes=item.duration_minutes,
                        )
                        .inline()
                    )
                session.execute(
                    insert(StylistClaim).values(
                        id=uuid4(),
                        tenant_id=tenant_id,
                        stylist_id=candidate,
                        during=func.tstzrange(starts_at, ends_at, "[)"),
                        booking_key=hold_id,
                        hold_id=hold_id,
                        expires_at=expires_at,
                    )
                )
        except IntegrityError:
            continue
        result = session.get(Hold, hold_id)
        assert result is not None
        return result
    raise SlotUnavailable


def confirm_hold(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    hold_id: UUID,
    confirm_request_id: UUID,
    request_id: str | None = None,
    source_ip: str | None = None,
) -> Appointment:
    """Design 4.4. Idempotent: confirming an already-confirmed hold returns its appointment."""
    advisory_lock(session, "customer", customer_id)

    hold = session.execute(
        select(Hold).where(
            Hold.tenant_id == tenant_id, Hold.customer_id == customer_id, Hold.id == hold_id
        )
    ).scalar_one_or_none()
    if hold is None:
        raise HoldNotFound
    if hold.status == HoldStatus.CONFIRMED:
        assert hold.appointment_id is not None  # the confirm below always sets it
        appointment = get_appointment(session, tenant_id, hold.appointment_id)
        assert appointment is not None
        return appointment

    advisory_lock(session, "tenant", tenant_id, shared=True)
    advisory_lock(session, "stylist", hold.stylist_id)

    tz = _branch_timezone(session, tenant_id=tenant_id, branch_id=hold.branch_id)
    eligible = _eligible_stylists(
        session,
        tenant_id=tenant_id,
        branch_id=hold.branch_id,
        tz=tz,
        starts_at=hold.starts_at,
        ends_at=hold.ends_at,
        stylist_id=hold.stylist_id,
    )
    if not eligible:
        raise SlotUnavailable

    try:
        confirmed = session.execute(
            update(Hold)
            .where(
                Hold.id == hold_id,
                Hold.customer_id == customer_id,
                Hold.tenant_id == tenant_id,
                Hold.status == HoldStatus.ACTIVE,
                Hold.expires_at > text("clock_timestamp()"),
            )
            .values(status=HoldStatus.CONFIRMED, confirm_request_id=confirm_request_id)
            .execution_options(synchronize_session=False)
        ).rowcount
    except IntegrityError as error:
        raise ConfirmRequestReused from error
    if confirmed == 0:
        raise HoldNotLive

    appointment_id = uuid4()
    session.execute(
        insert(Appointment)
        .values(
            id=appointment_id,
            tenant_id=tenant_id,
            customer_id=customer_id,
            branch_id=hold.branch_id,
            stylist_id=hold.stylist_id,
            starts_at=hold.starts_at,
            ends_at=hold.ends_at,
            total=hold.total,
        )
        .inline()
    )
    hold_items = session.execute(
        select(HoldItem).where(HoldItem.tenant_id == tenant_id, HoldItem.hold_id == hold_id)
    ).scalars().all()
    for item in hold_items:
        session.execute(
            insert(AppointmentItem)
            .values(
                tenant_id=tenant_id,
                appointment_id=appointment_id,
                service_id=item.service_id,
                service_name=item.service_name,
                price=item.price,
                duration_minutes=item.duration_minutes,
            )
            .inline()
        )
    converted = session.execute(
        update(StylistClaim)
        .where(StylistClaim.tenant_id == tenant_id, StylistClaim.hold_id == hold_id)
        .values(booking_key=appointment_id, appointment_id=appointment_id, hold_id=None, expires_at=None)
        .execution_options(synchronize_session=False)
    ).rowcount
    assert converted == 1  # the migration's constraints guarantee exactly one claim per hold
    session.execute(
        update(Hold)
        .where(Hold.id == hold_id)
        .values(appointment_id=appointment_id)
        .execution_options(synchronize_session=False)
    )

    record_event(
        session,
        action="booking.confirmed",
        entity_type="appointment",
        entity_id=appointment_id,
        tenant_id=tenant_id,
        actor_user_id=customer_id,
        actor_role=Role.CUSTOMER,
        request_id=request_id,
        source_ip=source_ip,
    )
    enqueue_email(
        session,
        kind=EmailKind.BOOKING_CONFIRMED,
        event_id=hold_id,
        user_id=customer_id,
        tenant_id=tenant_id,
        appointment_id=appointment_id,
        snapshot={
            "starts_at": hold.starts_at.isoformat(),
            "ends_at": hold.ends_at.isoformat(),
            "services": [item.service_name for item in hold_items],
            "total": f"{hold.total:.2f}",
        },
    )

    appointment = session.get(Appointment, appointment_id)
    assert appointment is not None
    return appointment


def release_hold(session: Session, *, tenant_id: UUID, customer_id: UUID, hold_id: UUID) -> None:
    """Design 4.3. Repeating this, or releasing a hold that is no longer active, is harmless."""
    advisory_lock(session, "customer", customer_id)
    hold = session.execute(
        select(Hold.status).where(
            Hold.tenant_id == tenant_id, Hold.customer_id == customer_id, Hold.id == hold_id
        )
    ).first()
    if hold is None:
        raise HoldNotFound
    if hold.status != HoldStatus.ACTIVE:
        return
    session.execute(
        update(Hold)
        .where(Hold.id == hold_id, Hold.status == HoldStatus.ACTIVE)
        .values(status=HoldStatus.RELEASED)
        .execution_options(synchronize_session=False)
    )
    session.execute(
        delete(StylistClaim)
        .where(StylistClaim.tenant_id == tenant_id, StylistClaim.hold_id == hold_id)
        .execution_options(synchronize_session=False)
    )


def cancel_appointment(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    appointment_id: UUID,
    request_id: str | None = None,
    source_ip: str | None = None,
) -> Appointment:
    """Design 4.5. Idempotent while already cancelled; refused past the 2-hour cutoff."""
    advisory_lock(session, "customer", customer_id)
    appointment = session.execute(
        select(Appointment).where(
            Appointment.tenant_id == tenant_id,
            Appointment.customer_id == customer_id,
            Appointment.id == appointment_id,
        )
    ).scalar_one_or_none()
    if appointment is None:
        raise AppointmentNotFound
    if appointment.status == AppointmentStatus.CANCELLED:
        return appointment
    if appointment.status != AppointmentStatus.CONFIRMED:
        raise AppointmentNotCancellable

    cancelled = session.execute(
        update(Appointment)
        .where(
            Appointment.id == appointment_id,
            Appointment.tenant_id == tenant_id,
            Appointment.status == AppointmentStatus.CONFIRMED,
            text(f"clock_timestamp() <= starts_at - {CANCEL_CUTOFF_SQL}"),
        )
        .values(status=AppointmentStatus.CANCELLED, cancelled_at=text("clock_timestamp()"))
        .execution_options(synchronize_session=False)
    ).rowcount
    if cancelled == 0:
        raise AppointmentNotCancellable
    session.expire(appointment)  # the Core UPDATE above bypassed the identity map

    session.execute(
        delete(StylistClaim)
        .where(StylistClaim.tenant_id == tenant_id, StylistClaim.appointment_id == appointment_id)
        .execution_options(synchronize_session=False)
    )
    item_names = session.execute(
        select(AppointmentItem.service_name).where(
            AppointmentItem.tenant_id == tenant_id,
            AppointmentItem.appointment_id == appointment_id,
        )
    ).scalars().all()
    record_event(
        session,
        action="booking.cancelled",
        entity_type="appointment",
        entity_id=appointment_id,
        tenant_id=tenant_id,
        actor_user_id=customer_id,
        actor_role=Role.CUSTOMER,
        request_id=request_id,
        source_ip=source_ip,
    )
    enqueue_email(
        session,
        kind=EmailKind.BOOKING_CANCELLED,
        event_id=appointment_id,
        user_id=customer_id,
        tenant_id=tenant_id,
        appointment_id=appointment_id,
        snapshot={
            "starts_at": appointment.starts_at.isoformat(),
            "ends_at": appointment.ends_at.isoformat(),
            "services": item_names,
            "total": f"{appointment.total:.2f}",
        },
    )

    result = get_appointment(session, tenant_id, appointment_id)
    assert result is not None
    return result
