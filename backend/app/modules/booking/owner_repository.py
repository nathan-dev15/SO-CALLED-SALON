"""SQL for owner and stylist appointment lists and calendar views (S5-T1).

Runs under salon_tenant (owner) or salon_stylist (stylist) database roles.
RLS policies in migration 0007/0008 scope the rows automatically via
app.current_tenant_id() and app.current_stylist_id().
"""

from dataclasses import dataclass
from datetime import date, datetime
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


# ---------------------------------------------------------------------------
# Owner calendar board. Row security keeps every query to the owner's salon.
# Dates are calendar dates in India (the only branch time zone), both inclusive.
# ---------------------------------------------------------------------------

# Half-open bounds on starts_at, so that the (tenant_id, starts_at) index is usable.
_STARTS_IN_RANGE = """
        a.status <> 'cancelled'
        AND a.starts_at >= CAST(:first AS date)::timestamp AT TIME ZONE 'Asia/Kolkata'
        AND a.starts_at < (CAST(:last AS date) + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'
"""

_BOARD_SALON_SQL = text("SELECT name FROM salon.tenants")

_BOARD_BRANCHES_SQL = text("""
    SELECT id, name
    FROM salon.branches
    WHERE active
    ORDER BY is_primary DESC, name, id
""")

# branch_ids lists active branches only, so each of them is in the branch list.
_BOARD_STYLISTS_SQL = text(f"""
    SELECT
        s.id,
        s.display_name AS name,
        s.specialty,
        ARRAY(
            SELECT sb.branch_id
            FROM salon.stylist_branches sb
            JOIN salon.branches b ON b.tenant_id = sb.tenant_id AND b.id = sb.branch_id
            WHERE sb.tenant_id = s.tenant_id AND sb.stylist_id = s.id AND b.active
            ORDER BY b.is_primary DESC, b.name, b.id
        ) AS branch_ids
    FROM salon.stylists s
    WHERE s.active OR EXISTS (
        SELECT 1 FROM booking.appointments a
        WHERE a.tenant_id = s.tenant_id AND a.stylist_id = s.id AND {_STARTS_IN_RANGE}
    )
    ORDER BY s.display_name, s.id
""")

_BOARD_BOOKINGS_SQL = text(f"""
    SELECT
        a.id,
        a.stylist_id,
        a.branch_id,
        u.name AS customer_name,
        ARRAY(
            SELECT ai.service_name
            FROM booking.appointment_items ai
            WHERE ai.tenant_id = a.tenant_id AND ai.appointment_id = a.id
            ORDER BY ai.created_at, ai.service_name
        ) AS services,
        a.starts_at,
        a.ends_at,
        a.total,
        a.status
    FROM booking.appointments a
    JOIN identity.users u ON u.id = a.customer_id
    WHERE {_STARTS_IN_RANGE}
    ORDER BY a.starts_at, a.id
""")

_BOARD_LEAVE_SQL = text("""
    SELECT stylist_id, on_date AS date
    FROM salon.stylist_days_off
    WHERE on_date BETWEEN :first AND :last
    ORDER BY on_date, stylist_id
""")

_BOARD_CLOSURES_SQL = text("""
    SELECT on_date AS date, name
    FROM salon.closures
    WHERE on_date BETWEEN :first AND :last
    ORDER BY on_date
""")

_BOARD_HOURS_SQL = text("""
    SELECT weekday, start_minute, end_minute
    FROM salon.working_hours
    ORDER BY weekday, start_minute
""")


# One row per stylist and branch, so the screen's filters can pick the next booking it can show.
_BOARD_LATER_SQL = text("""
    SELECT DISTINCT ON (a.stylist_id, a.branch_id)
        a.stylist_id, a.branch_id, (a.starts_at AT TIME ZONE 'Asia/Kolkata')::date AS date
    FROM booking.appointments a
    WHERE a.status <> 'cancelled'
        AND a.starts_at >= (CAST(:last AS date) + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'
    ORDER BY a.stylist_id, a.branch_id, a.starts_at
""")


def calendar_board(session: Session, first: date, last: date) -> dict[str, object]:
    """The parts of the owner calendar for `first` to `last`, named as in the answer."""
    dates = {"first": first, "last": last}

    def rows(statement, parameters=None) -> list[dict]:
        return [dict(row) for row in session.execute(statement, parameters).mappings()]

    stylists = rows(_BOARD_STYLISTS_SQL, dates)
    listed = {stylist["id"] for stylist in stylists}
    return {
        "salon_name": session.execute(_BOARD_SALON_SQL).scalar_one(),
        "branches": rows(_BOARD_BRANCHES_SQL),
        "stylists": stylists,
        "bookings": rows(_BOARD_BOOKINGS_SQL, dates),
        "later": sorted(rows(_BOARD_LATER_SQL, dates), key=lambda row: row["date"]),
        # A day off of a stylist who is not listed has nothing to be drawn on.
        "leave": [r for r in rows(_BOARD_LEAVE_SQL, dates) if r["stylist_id"] in listed],
        "closures": rows(_BOARD_CLOSURES_SQL, dates),
        "working_hours": rows(_BOARD_HOURS_SQL),
    }
