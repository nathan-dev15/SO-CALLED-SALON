"""SQL for owner and stylist appointment lists and calendar views (S5-T1).

Runs under salon_tenant (owner) or salon_stylist (stylist) database roles.
RLS policies in migration 0007/0008 scope the rows automatically via
app.current_tenant_id() and app.current_stylist_id().
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass
class OwnerAppointmentRecord:
    id: UUID
    starts_at: datetime
    ends_at: datetime
    status: str
    total: Decimal
    stylist_id: UUID
    stylist_name: str
    customer_name: str
    customer_email: str | None
    services: list[str]


@dataclass
class StylistAppointmentRecord:
    id: UUID
    starts_at: datetime
    ends_at: datetime
    status: str
    customer_name: str  # first name only (D-020)
    services: list[str]


_OWNER_APPOINTMENTS_SQL = text("""
    SELECT
        a.id,
        a.starts_at,
        a.ends_at,
        a.status,
        a.total,
        a.stylist_id,
        s.display_name  AS stylist_name,
        u.name          AS customer_name,
        u.email         AS customer_email,
        array_agg(ai.service_name ORDER BY ai.created_at) AS services
    FROM booking.appointments a
    JOIN salon.stylists s
        ON s.id = a.stylist_id AND s.tenant_id = a.tenant_id
    JOIN identity.users u
        ON u.id = a.customer_id
    JOIN booking.appointment_items ai
        ON ai.appointment_id = a.id AND ai.tenant_id = a.tenant_id
    GROUP BY a.id, a.starts_at, a.ends_at, a.status, a.total,
             a.stylist_id, s.display_name, u.name, u.email
    ORDER BY a.starts_at DESC
""")

_OWNER_STYLIST_CALENDAR_SQL = text("""
    SELECT
        a.id,
        a.starts_at,
        a.ends_at,
        a.status,
        a.stylist_id,
        s.display_name  AS stylist_name,
        u.name          AS customer_name,
        array_agg(ai.service_name ORDER BY ai.created_at) AS services
    FROM booking.appointments a
    JOIN salon.stylists s
        ON s.id = a.stylist_id AND s.tenant_id = a.tenant_id
    JOIN identity.users u
        ON u.id = a.customer_id
    JOIN booking.appointment_items ai
        ON ai.appointment_id = a.id AND ai.tenant_id = a.tenant_id
    WHERE (CAST(:stylist_id AS uuid) IS NULL OR a.stylist_id = CAST(:stylist_id AS uuid))
    GROUP BY a.id, a.starts_at, a.ends_at, a.status,
             a.stylist_id, s.display_name, u.name
    ORDER BY a.starts_at
""")

_STYLIST_APPOINTMENTS_SQL = text("""
    SELECT
        a.id,
        a.starts_at,
        a.ends_at,
        a.status,
        u.name          AS customer_name,
        array_agg(ai.service_name ORDER BY ai.created_at) AS services
    FROM booking.appointments a
    JOIN identity.users u
        ON u.id = a.customer_id
    JOIN booking.appointment_items ai
        ON ai.appointment_id = a.id AND ai.tenant_id = a.tenant_id
    GROUP BY a.id, a.starts_at, a.ends_at, a.status, u.name
    ORDER BY a.starts_at DESC
""")


def _first_name(full_name: str) -> str:
    return full_name.split()[0] if full_name else full_name


def list_owner_appointments(session: Session) -> list[OwnerAppointmentRecord]:
    rows = session.execute(_OWNER_APPOINTMENTS_SQL).fetchall()
    return [
        OwnerAppointmentRecord(
            id=r.id,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
            total=r.total,
            stylist_id=r.stylist_id,
            stylist_name=r.stylist_name,
            customer_name=r.customer_name,
            customer_email=r.customer_email,
            services=list(r.services),
        )
        for r in rows
    ]


def list_owner_calendar(session: Session) -> list[OwnerAppointmentRecord]:
    """Same data as list_owner_appointments; caller decides the response shape."""
    return list_owner_appointments(session)


def list_owner_stylist_calendar(
    session: Session, stylist_id: UUID | None
) -> list[OwnerAppointmentRecord]:
    rows = session.execute(
        _OWNER_STYLIST_CALENDAR_SQL, {"stylist_id": str(stylist_id) if stylist_id else None}
    ).fetchall()
    return [
        OwnerAppointmentRecord(
            id=r.id,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
            total=Decimal(0),  # not needed for calendar view
            stylist_id=r.stylist_id,
            stylist_name=r.stylist_name,
            customer_name=r.customer_name,
            customer_email=None,
            services=list(r.services),
        )
        for r in rows
    ]


def list_stylist_appointments(session: Session) -> list[StylistAppointmentRecord]:
    rows = session.execute(_STYLIST_APPOINTMENTS_SQL).fetchall()
    return [
        StylistAppointmentRecord(
            id=r.id,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
            customer_name=_first_name(r.customer_name),
            services=list(r.services),
        )
        for r in rows
    ]


def list_stylist_calendar(session: Session) -> list[StylistAppointmentRecord]:
    return list_stylist_appointments(session)
