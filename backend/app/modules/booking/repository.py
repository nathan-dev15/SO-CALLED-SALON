"""SQL for booking: availability data, holds, confirm and release.

All queries use the salon_customer role (row-level security) unless noted.
"""

import hashlib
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
    AppointmentStatus,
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
from app.db.session import Scope, set_scope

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
    """Returns None when the branch doesn't exist.

    The salon_customer column-level grant on salon.tenants only covers
    (id, name, address, phone, description), so this query reads only
    salon.branches columns. `bookable` is derived from branch.active alone;
    tenant suspension is not checked here (the hold route checks availability
    against active slots which enforces the same constraint end-to-end).
    """
    row = session.execute(
        text(
            """
            SELECT b.id, b.tenant_id, b.name, b.active,
                   b.active AS bookable
            FROM salon.branches b
            WHERE b.id = :branch_id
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


def get_advance_booking_weeks(session: Session, tenant_id: UUID) -> int | None:
    """How many weeks ahead the salon takes bookings; None is the rolling 60 days."""
    return session.execute(
        text("SELECT advance_booking_weeks FROM salon.tenants WHERE id = :tenant"),
        {"tenant": tenant_id},
    ).scalar_one_or_none()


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
    found = get_busy_for_stylists(session, tenant_id, [stylist_id], day_start, day_end)
    return found.get(stylist_id, [])


def get_busy_for_stylists(
    session: Session,
    tenant_id: UUID,
    stylist_ids: list[UUID],
    start: datetime,
    end: datetime,
) -> dict[UUID, list[Busy]]:
    """Active claims of these stylists that overlap [start, end), by stylist."""
    rows = session.execute(
        text(
            """
            SELECT
                lower(sc.during) AS starts_at,
                upper(sc.during) AS ends_at,
                CASE WHEN sc.hold_id IS NOT NULL THEN h.customer_id ELSE NULL END AS cust,
                sc.appointment_id,
                sc.hold_id IS NOT NULL AS is_hold,
                sc.stylist_id
            FROM booking.stylist_claims sc
            LEFT JOIN booking.holds h ON h.id = sc.hold_id
            WHERE sc.tenant_id = :tenant_id
              AND sc.stylist_id = ANY(:stylist_ids)
              AND lower(sc.during) < :end
              AND upper(sc.during) > :start
              AND (sc.expires_at IS NULL OR sc.expires_at > now())
            """
        ),
        {
            "tenant_id": str(tenant_id),
            "stylist_ids": list(stylist_ids),
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    ).all()

    def _utc(dt: Any) -> datetime:
        if dt is None:
            return datetime.now(UTC)
        return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)

    found: dict[UUID, list[Busy]] = {}
    for r in rows:
        found.setdefault(r[5], []).append(
            Busy(
                start=_utc(r[0]),
                end=_utc(r[1]),
                customer_id=r[2],
                appointment_id=r[3],
                is_hold=bool(r[4]),
            )
        )
    return found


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
    """G8: covers salon, sorted service ids, stylist, slot_id, reschedule_id.

    A real SHA-256 hex digest (64 chars) of that joined text, not the raw text itself: the
    column is `request_hash` with `holds_request_hash CHECK (length(request_hash) BETWEEN
    1 AND 128)` (migration 0007), sized for a fixed-length hash digest. The raw UUIDs alone
    (stylist_id and reschedule_id, plus even one service_id and salon_id) already exceed
    128 characters before slot_id is added, which 422'd a real booking.
    """
    parts = [
        str(salon_id),
        ",".join(sorted(str(s) for s in service_ids)),
        str(stylist_id) if stylist_id else "",
        slot_id,
        str(reschedule_id) if reschedule_id else "",
    ]
    return hashlib.sha256("|".join(parts).encode()).hexdigest()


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
    """Mark the customer's current active hold as released (replaced by a new one).

    Also deletes that hold's stylist claim (bug fix, see release_hold): without this the
    slot it held stays reported busy until the claim's original expires_at, even though the
    hold itself is already gone.

    `updated_at` excluded: handled by the set_updated_at trigger; not in salon_customer's
    column-level UPDATE grant on booking.holds (migrations/versions/0007_booking.py).
    """
    released_ids = (
        session.execute(
            update(Hold)
            .where(Hold.customer_id == customer_id, Hold.status == HoldStatus.ACTIVE)
            .values(status=HoldStatus.RELEASED)
            .returning(Hold.id)
            .execution_options(synchronize_session=False)
        )
        .scalars()
        .all()
    )
    if released_ids:
        session.execute(delete(StylistClaim).where(StylistClaim.hold_id.in_(released_ids)))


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
    buffer_minutes: int = 0,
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
                 starts_at, ends_at, expires_at, total, buffer_minutes,
                 request_id, request_hash, reschedule_id)
            VALUES
                (:id, :tenant_id, :customer_id, :branch_id, :stylist_id,
                 :starts_at, :ends_at, :expires_at, :total, :buffer_minutes,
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
            "buffer_minutes": buffer_minutes,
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
    booking_key: UUID | None = None,
) -> None:
    """DB 4.5 / DI-7 (tests/db/test_booking_integrity.py::...may_overlap_its_own_appointment):
    the `stylist_claims` EXCLUDE constraint allows overlapping ranges for the SAME stylist only
    when `booking_key` matches too. A plain hold's claim keys on its own hold id, same as always.
    A reschedule hold's claim must key on the ORIGINAL appointment's id instead, so it lines up
    with that appointment's own claim and may overlap it (R1) while still conflicting with
    anyone else's claim at that time. Pass the reschedule's appointment id as `booking_key` for
    that case; omit it (defaults to `hold_id`) for a plain hold.
    """
    claim_id = uuid4()
    key = booking_key if booking_key is not None else hold_id
    # CAST(...), not `:starts_at::timestamptz`: SQLAlchemy's text() bindparam regex does not
    # recognize a `:name` immediately followed by a `::` cast, so it leaves it unsubstituted
    # and Postgres sees a bare `:` -- a syntax error, not a silent wrong-type bug.
    session.execute(
        text(
            """
            INSERT INTO booking.stylist_claims
                (id, tenant_id, stylist_id, during, booking_key, hold_id, expires_at)
            VALUES
                (:id, :tenant_id, :stylist_id,
                 tstzrange(CAST(:starts_at AS timestamptz), CAST(:ends_at AS timestamptz), '[)'),
                 :booking_key, :hold_id, :expires_at)
            """
        ),
        {
            "id": str(claim_id),
            "tenant_id": str(tenant_id),
            "stylist_id": str(stylist_id),
            "starts_at": starts_at.isoformat(),
            "ends_at": ends_at.isoformat(),
            "booking_key": str(key),
            "hold_id": str(hold_id),
            "expires_at": expires_at.isoformat(),
        },
    )


# ---------------------------------------------------------------------------
# Confirm
# ---------------------------------------------------------------------------


def get_hold_stylist(session: Session, customer_id: UUID, hold_id: UUID) -> Row | None:
    """(stylist_id, tenant_id), read without a row lock so confirm() can lock the stylist first."""
    return session.execute(
        select(Hold.stylist_id, Hold.tenant_id).where(
            Hold.id == hold_id, Hold.customer_id == customer_id
        )
    ).first()


def has_daily_limit(session: Session, tenant_id: UUID, stylist_id: UUID) -> bool:
    return session.execute(
        text(
            "SELECT 1 FROM salon.stylist_daily_limits"
            " WHERE tenant_id = :tenant AND stylist_id = :stylist"
        ),
        {"tenant": tenant_id, "stylist": stylist_id},
    ).first() is not None


def get_hold_for_confirm(
    session: Session, customer_id: UUID, hold_id: UUID
) -> Row | None:
    return session.execute(
        text(
            """
            SELECT h.id, h.tenant_id, h.customer_id, h.branch_id, h.stylist_id,
                   h.starts_at, h.ends_at, h.total, h.status, h.expires_at,
                   h.reschedule_id, h.appointment_id, h.confirm_request_id,
                   h.request_hash, h.buffer_minutes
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
    buffer_minutes: int,
) -> UUID:
    appt_id = uuid4()
    session.execute(
        text(
            """
            INSERT INTO booking.appointments
                (id, tenant_id, customer_id, branch_id, stylist_id,
                 starts_at, ends_at, total, buffer_minutes)
            VALUES
                (:id, :tenant_id, :customer_id, :branch_id, :stylist_id,
                 :starts_at, :ends_at, :total, :buffer_minutes)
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
            "buffer_minutes": buffer_minutes,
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
    # `updated_at` excluded: handled by the set_updated_at trigger; not in salon_customer's
    # column-level UPDATE grant on booking.holds (migrations/versions/0007_booking.py).
    session.execute(
        update(Hold)
        .where(Hold.id == hold_id)
        .values(
            status=HoldStatus.CONFIRMED,
            appointment_id=appointment_id,
            confirm_request_id=confirm_request_id,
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
    # CAST(...): see insert_stylist_claim_for_hold's comment -- `:name::type` is not
    # recognized as a bindparam by SQLAlchemy's text() and reaches Postgres as a syntax error.
    session.execute(
        text(
            """
            INSERT INTO booking.stylist_claims
                (id, tenant_id, stylist_id, during, booking_key, appointment_id)
            VALUES
                (:id, :tenant_id, :stylist_id,
                 tstzrange(CAST(:starts_at AS timestamptz), CAST(:ends_at AS timestamptz), '[)'),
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
    # salon.stylists is not readable by salon_customer; stylist_name is NULL.
    return session.execute(
        text(
            """
            SELECT a.id, a.branch_id, b.name AS branch_name,
                   a.starts_at, a.status, a.total,
                   NULL::text AS stylist_name,
                   a.ends_at,
                   now() AS server_now
            FROM booking.appointments a
            JOIN salon.branches b
                ON b.tenant_id = a.tenant_id AND b.id = a.branch_id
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
        select(Hold.id, Hold.status, Hold.appointment_id, Hold.tenant_id)
        .where(Hold.id == hold_id, Hold.customer_id == customer_id)
        .with_for_update()
    ).first()


def release_hold(session: Session, hold_id: UUID) -> None:
    """Mark the hold released and delete its stylist claim in the same transaction.

    Bug fix: this previously only flipped `status`. The claim row in
    `booking.stylist_claims` (inserted by insert_stylist_claim_for_hold) was left behind
    with its original expires_at, so get_busy_for_stylist() -- which only looks at
    expires_at, not the hold's own status -- kept reporting the slot busy until that
    original hold TTL elapsed on its own, even though the hold was already released.
    Deleting the claim here frees the slot immediately.

    `updated_at` excluded: handled by the set_updated_at trigger; not in salon_customer's
    column-level UPDATE grant on booking.holds (migrations/versions/0007_booking.py).
    """
    released = (
        session.execute(
            update(Hold)
            .where(Hold.id == hold_id, Hold.status == HoldStatus.ACTIVE)
            .values(status=HoldStatus.RELEASED)
            .returning(Hold.id)
            .execution_options(synchronize_session=False)
        )
        .scalar_one_or_none()
    )
    if released is not None:
        delete_hold_claim(session, hold_id)


# ---------------------------------------------------------------------------
# Cancel (T5)
# ---------------------------------------------------------------------------


def get_appointment_for_cancel(
    session: Session, customer_id: UUID, appointment_id: UUID
) -> Row | None:
    """Lock the appointment row for update; None when not found or not owned.

    Returns (id, tenant_id, branch_id, starts_at, status, ends_at, total).
    """
    return session.execute(
        text(
            """
            SELECT a.id, a.tenant_id, a.branch_id, a.starts_at, a.status,
                   a.ends_at, a.total
            FROM booking.appointments a
            WHERE a.id = :appointment_id AND a.customer_id = :customer_id
            FOR UPDATE
            """
        ),
        {"appointment_id": str(appointment_id), "customer_id": str(customer_id)},
    ).first()


def cancel_appointment(session: Session, appointment_id: UUID, tenant_id: UUID) -> None:
    # `updated_at` is excluded: a BEFORE UPDATE trigger (set_updated_at) handles it.
    # The salon_customer column-level UPDATE grant omits updated_at, so setting it
    # explicitly would raise InsufficientPrivilege.
    session.execute(
        update(Appointment)
        .where(Appointment.id == appointment_id, Appointment.tenant_id == tenant_id)
        .values(
            status=AppointmentStatus.CANCELLED,
            cancelled_at=datetime.now(UTC),
        )
        .execution_options(synchronize_session=False)
    )


def delete_stylist_claim_for_appointment(session: Session, appointment_id: UUID) -> None:
    """Remove the stylist claim so the slot becomes available again."""
    session.execute(
        delete(StylistClaim).where(StylistClaim.appointment_id == appointment_id)
    )


def release_reschedule_hold_for_appointment(session: Session, appointment_id: UUID) -> None:
    """Release any active hold that is rescheduling this appointment (W6).

    Bug fix: this previously only flipped the hold's status and relied on the claim's
    own expires_at to lapse naturally -- the same gap as release_hold(), for the *new*
    slot the reschedule hold was sitting on. The claim is now deleted here too, so that
    slot frees immediately instead of staying busy until the original hold TTL elapses.
    """
    # `updated_at` excluded: handled by the set_updated_at trigger; not in salon_customer's
    # column-level UPDATE grant on booking.holds.
    released_ids = (
        session.execute(
            update(Hold)
            .where(Hold.reschedule_id == appointment_id, Hold.status == HoldStatus.ACTIVE)
            .values(status=HoldStatus.RELEASED)
            .returning(Hold.id)
            .execution_options(synchronize_session=False)
        )
        .scalars()
        .all()
    )
    if released_ids:
        session.execute(delete(StylistClaim).where(StylistClaim.hold_id.in_(released_ids)))


# ---------------------------------------------------------------------------
# Appointment list (T5)
# ---------------------------------------------------------------------------


def get_appointments_for_customer(session: Session, customer_id: UUID) -> list[Row]:
    """All appointments newest-first, at most 200, with branch name.

    salon.stylists is not readable by salon_customer so stylist_name is NULL.
    """
    return session.execute(
        text(
            """
            SELECT a.id, a.tenant_id, a.branch_id, b.name AS branch_name,
                   a.starts_at, a.status, a.total,
                   NULL::text AS stylist_name,
                   a.ends_at,
                   now() AS server_now
            FROM booking.appointments a
            JOIN salon.branches b
                ON b.tenant_id = a.tenant_id AND b.id = a.branch_id
            WHERE a.customer_id = :customer_id
            ORDER BY a.starts_at DESC
            LIMIT 200
            """
        ),
        {"customer_id": str(customer_id)},
    ).all()


# ---------------------------------------------------------------------------
# 5-upcoming limit (D-018 rule 4, T5)
# ---------------------------------------------------------------------------


def count_upcoming_confirmed(session: Session, customer_id: UUID, now: datetime) -> int:
    """Count confirmed appointments that start in the future (across all branches)."""
    row = session.execute(
        text(
            """
            SELECT COUNT(*)
            FROM booking.appointments
            WHERE customer_id = :customer_id
              AND status = 'confirmed'
              AND starts_at > :now
            """
        ),
        {"customer_id": str(customer_id), "now": now.isoformat()},
    ).scalar()
    return int(row or 0)


# ---------------------------------------------------------------------------
# Account deletion: cancel future bookings (D-018 rule 7, T5)
# ---------------------------------------------------------------------------


def cancel_future_appointments_for_user(
    session: Session, customer_id: UUID, now: datetime
) -> list[UUID]:
    """Cancel all future confirmed appointments; return their ids (for email or audit).

    Does NOT enqueue emails — the caller decides whether that is needed.
    Stylist claims are deleted; reschedule holds are released.
    """
    rows = session.execute(
        text(
            """
            SELECT id, tenant_id
            FROM booking.appointments
            WHERE customer_id = :customer_id
              AND status = 'confirmed'
              AND starts_at > :now
            FOR UPDATE
            """
        ),
        {"customer_id": str(customer_id), "now": now.isoformat()},
    ).all()

    ids = []
    for row in rows:
        appt_id = row[0]
        tenant_id = row[1]
        # Set the tenant scope so the booking.appointments UPDATE WITH CHECK is satisfied.
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))
        cancel_appointment(session, appt_id, tenant_id)
        delete_stylist_claim_for_appointment(session, appt_id)
        release_reschedule_hold_for_appointment(session, appt_id)
        ids.append(appt_id)
    return ids


# ---------------------------------------------------------------------------
# Reschedule helpers
# ---------------------------------------------------------------------------


def release_holds_for_user(session: Session, customer_id: UUID) -> int:
    """Release every active hold of a customer and free their claims; returns how many.

    Each hold is released under its own salon's scope: the holds and claims policies compare
    `tenant_id` with the session's, which a customer session does not otherwise carry.
    """
    held = session.execute(
        select(Hold.id, Hold.tenant_id)
        .where(Hold.customer_id == customer_id, Hold.status == HoldStatus.ACTIVE)
        .with_for_update()
    ).all()
    for hold_id, tenant_id in held:
        set_scope(session, Scope(user_id=customer_id, tenant_id=tenant_id))
        release_hold(session, hold_id)
    return len(held)


def get_appointment_for_reschedule(
    session: Session, customer_id: UUID, appointment_id: UUID
) -> Row | None:
    """Check the appointment belongs to this customer and is reschedule-eligible.

    `total` is included (D-018 rule 2 / G12) so hold() can carry over the appointment's
    own current total when the reschedule keeps the same services, instead of re-pricing
    from the catalog -- see `get_appointment_item_service_ids` alongside this.
    """
    return session.execute(
        select(
            Appointment.id,
            Appointment.tenant_id,
            Appointment.branch_id,
            Appointment.starts_at,
            Appointment.status,
            Appointment.total,
        ).where(
            Appointment.id == appointment_id,
            Appointment.customer_id == customer_id,
            Appointment.status == "confirmed",
        )
    ).first()


def get_appointment_item_service_ids(
    session: Session, tenant_id: UUID, appointment_id: UUID
) -> set[UUID]:
    """The set of service ids currently on an appointment (D-018 rule 2 / G12).

    `appointment_items` has no quantity column and its primary key is
    (tenant_id, appointment_id, service_id), so a service can appear at most once per
    appointment -- the "same services" comparison in hold() is a plain set comparison,
    order and request-list duplicates aside (duplicates in the request are already
    rejected earlier in hold() as "service not found", since `get_services` dedupes on
    `service_id`).
    """
    rows = session.execute(
        select(AppointmentItem.service_id).where(
            AppointmentItem.tenant_id == tenant_id,
            AppointmentItem.appointment_id == appointment_id,
        )
    ).all()
    return {r[0] for r in rows}


def get_appointment_for_reschedule_confirm(
    session: Session, customer_id: UUID, appointment_id: UUID
) -> Row | None:
    """Lock the appointment being moved, for the confirm side of a reschedule.

    Unlike `get_appointment_for_reschedule` (hold time, filtered to status='confirmed'),
    this returns the CURRENT status unfiltered and under FOR UPDATE, so confirm() can
    detect a race with cancel (R8, G6: "the appointment changed" -> 409) instead of
    silently moving an appointment that is no longer confirmed. Same lock shape as
    `get_appointment_for_cancel`: both take the appointment-row lock first (DB 4.5).
    """
    return session.execute(
        text(
            """
            SELECT a.id, a.tenant_id, a.branch_id, a.starts_at, a.status,
                   a.ends_at, a.total
            FROM booking.appointments a
            WHERE a.id = :appointment_id AND a.customer_id = :customer_id
            FOR UPDATE
            """
        ),
        {"appointment_id": str(appointment_id), "customer_id": str(customer_id)},
    ).first()


def update_appointment_for_reschedule(
    session: Session,
    *,
    appointment_id: UUID,
    tenant_id: UUID,
    stylist_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    total: Decimal,
    buffer_minutes: int,
) -> None:
    """DB 4.5: the appointment keeps its id; only its time, stylist, total and buffer move.

    `updated_at` is excluded for the same reason as `cancel_appointment`: the
    set_updated_at trigger handles it, and salon_customer has no column grant for it.
    """
    session.execute(
        update(Appointment)
        .where(Appointment.id == appointment_id, Appointment.tenant_id == tenant_id)
        .values(
            stylist_id=stylist_id,
            starts_at=starts_at,
            ends_at=ends_at,
            total=total,
            buffer_minutes=buffer_minutes,
        )
        .execution_options(synchronize_session=False)
    )


def replace_appointment_items(
    session: Session, tenant_id: UUID, appointment_id: UUID, hold_id: UUID
) -> None:
    """Reschedule: the hold's services may differ from the appointment's (D-018 rule 3
    allows changing service or stylist), so its items are replaced rather than kept.
    """
    session.execute(
        delete(AppointmentItem).where(
            AppointmentItem.tenant_id == tenant_id,
            AppointmentItem.appointment_id == appointment_id,
        )
    )
    insert_appointment_items(session, tenant_id, appointment_id, hold_id)
