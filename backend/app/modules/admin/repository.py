"""SQL for the Super Admin's users, audit trail, reports, settings and salon status.

Runs as `salon_platform`, which reads across tenants on purpose (T9).
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Row, case, exists, func, select, text, update
from sqlalchemy.orm import Session

from app.db.models.audit import AuditEvent
from app.db.models.catalogue import Settings
from app.db.models.identity import PlatformAdmin, User
from app.db.models.salon import Membership, MembershipRole, MembershipStatus, Tenant


def _works_as(role: MembershipRole):
    return exists().where(
        Membership.user_id == User.id,
        Membership.role == role,
        Membership.status != MembershipStatus.DISABLED,
    )


def users(session: Session, *, limit: int, offset: int) -> Sequence[Row]:
    """Newest first. An account is a Super Admin, an owner, a stylist or else a customer."""
    role = case(
        (exists().where(PlatformAdmin.user_id == User.id), "SUPER_ADMIN"),
        (_works_as(MembershipRole.OWNER), "TENANT_ADMIN"),
        (_works_as(MembershipRole.STYLIST), "STYLIST"),
        else_="CUSTOMER",
    )
    return session.execute(
        select(
            User.id, User.name, User.email, User.status, User.created_at, role.label("role")
        )
        .order_by(User.created_at.desc(), User.id)
        .limit(limit)
        .offset(offset)
    ).all()


def audit_events(session: Session, *, limit: int, offset: int) -> Sequence[Row]:
    """Newest first, with the actor's name where the account still exists."""
    return session.execute(
        select(
            AuditEvent.id,
            AuditEvent.occurred_at,
            AuditEvent.action,
            AuditEvent.entity_type,
            AuditEvent.entity_id,
            AuditEvent.actor_role,
            User.name.label("actor_name"),
        )
        .outerjoin(User, User.id == AuditEvent.actor_user_id)
        .order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()


# The last 30 UTC days, one row each, empty days included. Revenue is completed
# appointments; bookings are the appointments of that day that were not cancelled.
_REPORT = text(
    """
    WITH bounds AS (
        SELECT (now() AT TIME ZONE 'UTC')::date AS today
    ),
    days AS (
        SELECT d::date AS day
        FROM bounds, generate_series(
            (bounds.today - 29)::timestamp, bounds.today::timestamp, interval '1 day') AS d
    ),
    appointments AS (
        SELECT (a.starts_at AT TIME ZONE 'UTC')::date AS day,
               count(*) FILTER (WHERE a.status <> 'cancelled') AS bookings,
               coalesce(sum(a.total) FILTER (WHERE a.status = 'completed'), 0) AS revenue
        FROM booking.appointments a, bounds
        WHERE (a.starts_at AT TIME ZONE 'UTC')::date BETWEEN bounds.today - 29 AND bounds.today
        GROUP BY 1
    ),
    salons AS (
        SELECT (t.created_at AT TIME ZONE 'UTC')::date AS day, count(*) AS new_salons
        FROM salon.tenants t, bounds
        WHERE (t.created_at AT TIME ZONE 'UTC')::date BETWEEN bounds.today - 29 AND bounds.today
        GROUP BY 1
    )
    SELECT days.day AS period,
           coalesce(appointments.revenue, 0) AS revenue,
           coalesce(appointments.bookings, 0) AS bookings,
           coalesce(salons.new_salons, 0) AS new_salons
    FROM days
    LEFT JOIN appointments USING (day)
    LEFT JOIN salons USING (day)
    ORDER BY days.day DESC
    """
)


def daily_report(session: Session) -> Sequence[Row]:
    return session.execute(_REPORT).all()


def settings(session: Session) -> Settings | None:
    return session.get(Settings, "platform")


def change_settings(session: Session, **values) -> Settings | None:
    stored = session.get(Settings, "platform")
    if stored is None:
        return None
    for name, value in values.items():
        setattr(stored, name, value)
    session.flush()
    return stored


def tenant_state(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(
        select(
            Tenant.approved_at, Tenant.rejected_at, Tenant.closed_at, Tenant.subscription_status,
            Tenant.plan_id
        ).where(Tenant.id == tenant_id)
    ).first()


def owner_user_ids(session: Session, tenant_id: UUID) -> list[UUID]:
    """Whoever owns the salon: at most one active owner, and an invited one before that."""
    return list(
        session.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == tenant_id,
                Membership.role == MembershipRole.OWNER,
                Membership.status != MembershipStatus.DISABLED,
            )
        )
    )


def approve_tenant(session: Session, tenant_id: UUID) -> None:
    session.execute(update(Tenant).where(Tenant.id == tenant_id).values(approved_at=func.now()))


def reject_tenant(session: Session, tenant_id: UUID) -> None:
    session.execute(update(Tenant).where(Tenant.id == tenant_id).values(rejected_at=func.now()))


def set_subscription_status(session: Session, tenant_id: UUID, status: str) -> None:
    session.execute(
        update(Tenant).where(Tenant.id == tenant_id).values(subscription_status=status)
    )
