"""SQL for booking: availability data, holds, confirm and release.

All queries use the salon_customer role (row-level security) unless noted.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Row, delete, select, text, update
from sqlalchemy.orm import Session

from app.booking.slots import Busy
from app.db.models.booking import (
    Appointment,
    AppointmentItem,
    Hold,
    HoldStatus,
    StylistClaim,
)
from app.db.models.messaging import EmailKind
from app.db.models.salon import (
    Closure,
    Service,
    Stylist,
    StylistBranch,
    StylistHours,
    WorkingHours,
)
from app.db.outbox import enqueue_email

HOLD_SECONDS = 120


# ---------------------------------------------------------------------------
# Branch / salon
# ---------------------------------------------------------------------------


@dataclass
class BranchInfo:
    id: UUID
    tenant_id: UUID
    name: str
    active: bool
    bookable: bool  # active + tenant not suspended


def get_branch(session: Session, branch_id: UUID) -> BranchInfo | None:
    """Returns None when the branch doesn't exist or the tenant is not approved."""
    row = session.execute(
        text(
            """
            SELECT b.id, b.tenant_id, b.name, b.active,
                   b.active AND t.subscription_status <> 'suspended' AS bookable
            FROM salon.branches b
            JOIN salon.tenants t ON t.id = b.tenant_id
            WHERE b.id = :branch_id AND t.approved_at IS NOT NULL
            """
        ),
        {"branch_id": str(branch_id)},
    ).first()
    if row is None:
        return None
    return BranchInfo(
        id=row[0],
        tenant_id=row[1],
        name=row[2],
        active=bool(row[3]),
        bookable=bool(row[4]),
    )


# ---------------------------------------------------------------------------
# Services
# ---------------------------------------------------------------------------


@dataclass
class ServiceInfo:
    id: UUID
    name: str
    price: Decimal
    duration_minutes: int
    active: bool


def get_services(
    session: Session, tenant_id: UUID, service_ids: list[UUID]
) -> list[ServiceInfo]:
    rows = session.execute(
        select(
            Service.id, Service.name, Service.price, Service.duration_minutes, Service.active
        ).where(Service.tenant_id == tenant_id, Service.id.in_(service_ids))
    ).all()
    return [ServiceInfo(r[0], r[1], r[2], r[3], bool(r[4])) for r in rows]


# ---------------------------------------------------------------------------
# Stylists
# ---------------------------------------------------------------------------


@dataclass
class StylistInfo:
    id: UUID
    display_name: str
    active: bool


def get_stylists_for_branch(
    session: Session,
    tenant_id: UUID,
    branch_id: UUID,
    stylist_id: UUID | None = None,
) -> list[StylistInfo]:
    """Active stylists on a branch. Filtered to one stylist when `stylist_id` given."""
    q = (
        select(Stylist.id, Stylist.display_name, Stylist.active)
        .join(
            StylistBranch,
            (StylistBranch.stylist_id == Stylist.id)
            & (StylistBranch.tenant_id == Stylist.tenant_id),
        )
        .where(
            Stylist.tenant_id == tenant_id,
            StylistBranch.branch_id == branch_id,
            Stylist.active.is_(True),
        )
    )
    if stylist_id is not None:
        q = q.where(Stylist.id == stylist_id)
    return [StylistInfo(r[0], r[1], bool(r[2])) for r in session.execute(q).all()]


# ---------------------------------------------------------------------------
# Hours, closures
# ---------------------------------------------------------------------------


def get_working_hours(session: Session, tenant_id: UUID) -> list[Row]:
    """(weekday, start_minute, end_minute) rows for the branch opening hours."""
    return session.execute(
        select(WorkingHours.weekday, WorkingHours.start_minute, WorkingHours.end_minute)
        .where(WorkingHours.tenant_id == tenant_id)
        .order_by(WorkingHours.weekday)
    ).all()


def get_stylist_hours(session: Session, tenant_id: UUID, stylist_id: UUID) -> list[Row]:
    """(weekday, start_minute, end_minute) rows (may be empty = use branch hours)."""
    return session.execute(
        select(StylistHours.weekday, StylistHours.start_minute, StylistHours.end_minute)
        .where(
            StylistHours.tenant_id == tenant_id, StylistHours.stylist_id == stylist_id
        )
        .order_by(StylistHours.weekday)
    ).all()


def has_closure_on(session: Session, tenant_id: UUID, on_date: Any) -> bool:
    row = session.execute(
        select(Closure.id)
        .where(Closure.tenant_id == tenant_id, Closure.on_date == on_date)
        .limit(1)
    ).first()
    return row is not None


# ---------------------------------------------------------------------------
# Busy times (from stylist_claims)
# ---------------------------------------------------------------------------


def get_busy_for_stylist(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    day_start: datetime,
    day_end: datetime,
) -> list[Busy]:
    """Active claims for a stylist on a given day (UTC range covering the India day)."""
    rows = session.execute(
        text(
            """
            SELECT
                lower(sc.during) AS starts_at,
                upper(sc.during) AS ends_at,
                CASE WHEN sc.hold_id IS NOT NULL THEN h.customer_id ELSE NULL END AS cust,
                sc.appointment_id,
                sc.hold_id IS NOT NULL AS is_hold
            FROM booking.stylist_claims sc
            LEFT JOIN booking.holds h ON h.id = sc.hold_id
            WHERE sc.tenant_id = :tenant_id
              AND sc.stylist_id = :stylist_id
              AND lower(sc.during) < :day_end
              AND upper(sc.during) > :day_start
              AND (sc.expires_at IS NULL OR sc.expires_at > now())
            """
        ),
        {
            "tenant_id": str(tenant_id),
            "stylist_id": str(stylist_id),
            "day_start": day_start.isoformat(),
            "day_end": day_end.isoformat(),
        },
    ).all()

    def _utc(dt: Any) -> datetime:
        if dt is None:
            return datetime.now(UTC)
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

    return [
        Busy(
            start=_utc(r[0]),
            end=_utc(r[1]),
            customer_id=r[2],
            appointment_id=r[3],
            is_hold=bool(r[4]),
        )
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Hold management
# ---------------------------------------------------------------------------


def request_hash(
    salon_id: UUID,
    service_ids: list[UUID],
    stylist_id: UUID | None,
    slot_id: str,
    reschedule_id: UUID | None,
) -> str:
    """G8: covers salon, sorted service ids, stylist, slot_id, reschedule_id."""
    parts = [
        str(salon_id),
        ",".join(sorted(str(s) for s in service_ids)),
        str(stylist_id) if stylist_id else "",
        slot_id,
        str(reschedule_id) if reschedule_id else "",
    ]
    return "|".join(parts)


def get_hold_by_request(
    session: Session, customer_id: UUID, request_id: UUID
) -> Row | None:
    return session.execute(
        select(
            Hold.id,
            Hold.status,
            Hold.expires_at,
            Hold.total,
            Hold.request_hash,
            Hold.appointment_id,
        ).where(Hold.customer_id == customer_id, Hold.request_id == request_id)
    ).first()


def release_active_hold(session: Session, customer_id: UUID) -> None:
    """Mark the customer's current active hold as released (replaced by a new one)."""
    session.execute(
        update(Hold)
        .where(Hold.customer_id == customer_id, Hold.status == HoldStatus.ACTIVE)
        .values(status=HoldStatus.RELEASED, updated_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )


def insert_hold(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    branch_id: UUID,
    stylist_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    total: Decimal,
    request_id: UUID,
    req_hash: str,
    reschedule_id: UUID | None,
) -> UUID:
    hold_id = uuid4()
    expires_at = datetime.now(UTC) + timedelta(seconds=HOLD_SECONDS)
    session.execute(
        text(
            """
            INSERT INTO booking.holds
                (id, tenant_id, customer_id, branch_id, stylist_id,
                 starts_at, ends_at, expires_at, total,
                 request_id, request_hash, reschedule_id)
            VALUES
                (:id, :tenant_id, :customer_id, :branch_id, :stylist_id,
                 :starts_at, :ends_at, :expires_at, :total,
                 :request_id, :req_hash, :reschedule_id)
            """
        ),
        {
            "id": str(hold_id),
            "tenant_id": str(tenant_id),
            "customer_id": str(customer_id),
            "branch_id": str(branch_id),
            "stylist_id": str(stylist_id),
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
            "expires_at": expires_at.isoformat(),
            "total": str(total),
            "request_id": str(request_id),
            "req_hash": req_hash,
            "reschedule_id": str(reschedule_id) if reschedule_id else None,
        },
    )
    return hold_id


def insert_hold_items(
    session: Session,
    tenant_id: UUID,
    hold_id: UUID,
    services: list[ServiceInfo],
) -> None:
    for svc in services:
        session.execute(
            text(
                """
                INSERT INTO booking.hold_items
                    (tenant_id, hold_id, service_id, service_name, price, duration_minutes)
                VALUES
                    (:tenant_id, :hold_id, :service_id, :service_name, :price, :duration)
                """
            ),
            {
                "tenant_id": str(tenant_id),
                "hold_id": str(hold_id),
                "service_id": str(svc.id),
                "service_name": svc.name,
                "price": str(svc.price),
                "duration": svc.duration_minutes,
            },
        )


def insert_stylist_claim_for_hold(
    session: Session,
    *,
    tenant_id: UUID,
    stylist_id: UUID,
    hold_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    expires_at: datetime,
) -> None:
    claim_id = uuid4()
    session.execute(
        text(
            """
            INSERT INTO booking.stylist_claims
                (id, tenant_id, stylist_id, during, booking_key, hold_id, expires_at)
            VALUES
                (:id, :tenant_id, :stylist_id,
                 tstzrange(:starts_at::timestamptz, :ends_at::timestamptz, '[)'),
                 :booking_key, :hold_id, :expires_at)
            """
        ),
        {
            "id": str(claim_id),
            "tenant_id": str(tenant_id),
            "stylist_id": str(stylist_id),
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
            "booking_key": str(hold_id),
            "hold_id": str(hold_id),
            "expires_at": expires_at.isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# Confirm
# ---------------------------------------------------------------------------


def get_hold_for_confirm(
    session: Session, customer_id: UUID, hold_id: UUID
) -> Row | None:
    return session.execute(
        text(
            """
            SELECT h.id, h.tenant_id, h.customer_id, h.branch_id, h.stylist_id,
                   h.starts_at, h.ends_at, h.total, h.status, h.expires_at,
                   h.reschedule_id, h.appointment_id, h.confirm_request_id,
                   h.request_hash
            FROM booking.holds h
            WHERE h.id = :hold_id AND h.customer_id = :customer_id
            FOR UPDATE
            """
        ),
        {"hold_id": str(hold_id), "customer_id": str(customer_id)},
    ).first()


def insert_appointment(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    branch_id: UUID,
    stylist_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    total: Decimal,
) -> UUID:
    appt_id = uuid4()
    session.execute(
        text(
            """
            INSERT INTO booking.appointments
                (id, tenant_id, customer_id, branch_id, stylist_id,
                 starts_at, ends_at, total)
            VALUES
                (:id, :tenant_id, :customer_id, :branch_id, :stylist_id,
                 :starts_at, :ends_at, :total)
            """
        ),
        {
            "id": str(appt_id),
            "tenant_id": str(tenant_id),
            "customer_id": str(customer_id),
            "branch_id": str(branch_id),
            "stylist_id": str(stylist_id),
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
            "total": str(total),
        },
    )
    return appt_id


def insert_appointment_items(
    session: Session,
    tenant_id: UUID,
    appointment_id: UUID,
    hold_id: UUID,
) -> None:
    """Copy items from the hold into the appointment."""
    session.execute(
        text(
            """
            INSERT INTO booking.appointment_items
                (tenant_id, appointment_id, service_id,
                 service_name, price, duration_minutes)
            SELECT :tenant_id, :appt_id, service_id, service_name, price, duration_minutes
            FROM booking.hold_items
            WHERE tenant_id = :tenant_id AND hold_id = :hold_id
            """
        ),
        {
            "tenant_id": str(tenant_id),
            "appt_id": str(appointment_id),
            "hold_id": str(hold_id),
        },
    )


def confirm_hold(
    session: Session,
    hold_id: UUID,
    appointment_id: UUID,
    confirm_request_id: UUID,
) -> None:
    session.execute(
        update(Hold)
        .where(Hold.id == hold_id)
        .values(
            status=HoldStatus.CONFIRMED,
            appointment_id=appointment_id,
            confirm_request_id=confirm_request_id,
            updated_at=datetime.now(UTC),
        )
        .execution_options(synchronize_session=False)
    )


def insert_stylist_claim_for_appointment(
    session: Session,
    *,
    tenant_id: UUID,
    stylist_id: UUID,
    appointment_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    claim_id = uuid4()
    session.execute(
        text(
            """
            INSERT INTO booking.stylist_claims
                (id, tenant_id, stylist_id, during, booking_key, appointment_id)
            VALUES
                (:id, :tenant_id, :stylist_id,
                 tstzrange(:starts_at::timestamptz, :ends_at::timestamptz, '[)'),
                 :booking_key, :appointment_id)
            """
        ),
        {
            "id": str(claim_id),
            "tenant_id": str(tenant_id),
            "stylist_id": str(stylist_id),
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
            "booking_key": str(appointment_id),
            "appointment_id": str(appointment_id),
        },
    )


def delete_hold_claim(session: Session, hold_id: UUID) -> None:
    session.execute(delete(StylistClaim).where(StylistClaim.hold_id == hold_id))


def enqueue_booking_email(
    session: Session,
    *,
    tenant_id: UUID,
    customer_id: UUID,
    appointment_id: UUID,
    kind: EmailKind,
    event_id: UUID,
    snapshot: dict,
) -> None:
    """Insert an outbox row in the SAME transaction as the appointment (FK constraint).

    `event_id` must be stable so that retries and replays don't add extra rows.
    Use the hold_id for confirm/reschedule, and the appointment_id for cancel.
    """
    enqueue_email(
        session,
        kind=kind,
        event_id=event_id,
        user_id=customer_id,
        tenant_id=tenant_id,
        appointment_id=appointment_id,
        snapshot=snapshot,
    )


# ---------------------------------------------------------------------------
# Appointment read-back
# ---------------------------------------------------------------------------


def get_appointment(
    session: Session, tenant_id: UUID, appointment_id: UUID, customer_id: UUID
) -> Row | None:
    return session.execute(
        text(
            """
            SELECT a.id, a.branch_id, b.name AS branch_name,
                   a.starts_at, a.status, a.total,
                   s.display_name AS stylist_name,
                   a.ends_at,
                   now() AS server_now
            FROM booking.appointments a
            JOIN salon.branches b
                ON b.tenant_id = a.tenant_id AND b.id = a.branch_id
            JOIN salon.stylists s
                ON s.tenant_id = a.tenant_id AND s.id = a.stylist_id
            WHERE a.id = :appointment_id
              AND a.tenant_id = :tenant_id
              AND a.customer_id = :customer_id
            """
        ),
        {
            "appointment_id": str(appointment_id),
            "tenant_id": str(tenant_id),
            "customer_id": str(customer_id),
        },
    ).first()


def get_appointment_service_names(
    session: Session, tenant_id: UUID, appointment_id: UUID
) -> list[str]:
    rows = session.execute(
        select(AppointmentItem.service_name)
        .where(
            AppointmentItem.tenant_id == tenant_id,
            AppointmentItem.appointment_id == appointment_id,
        )
        .order_by(AppointmentItem.service_name)
    ).all()
    return [r[0] for r in rows]


# ---------------------------------------------------------------------------
# Release
# ---------------------------------------------------------------------------


def get_hold_for_release(
    session: Session, customer_id: UUID, hold_id: UUID
) -> Row | None:
    return session.execute(
        select(Hold.id, Hold.status, Hold.appointment_id)
        .where(Hold.id == hold_id, Hold.customer_id == customer_id)
        .with_for_update()
    ).first()


def release_hold(session: Session, hold_id: UUID) -> None:
    session.execute(
        update(Hold)
        .where(Hold.id == hold_id, Hold.status == HoldStatus.ACTIVE)
        .values(status=HoldStatus.RELEASED, updated_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )


# ---------------------------------------------------------------------------
# Reschedule helpers
# ---------------------------------------------------------------------------


def get_appointment_for_reschedule(
    session: Session, customer_id: UUID, appointment_id: UUID
) -> Row | None:
    """Check the appointment belongs to this customer and is reschedule-eligible."""
    return session.execute(
        select(
            Appointment.id,
            Appointment.tenant_id,
            Appointment.branch_id,
            Appointment.starts_at,
            Appointment.status,
        ).where(
            Appointment.id == appointment_id,
            Appointment.customer_id == customer_id,
            Appointment.status == "confirmed",
        )
    ).first()
