"""SQL of the owner availability screen. Runs as salon_tenant: row security keeps every
query to the owner's salon.

The owner's role cannot read holds or stylist claims, so "booked" here means appointments.
"""

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.orm import Session

# Half-open bounds on starts_at, so that the (tenant_id, starts_at) index is usable.
_IN_RANGE = """
    a.starts_at >= CAST(:first AS date)::timestamp AT TIME ZONE 'Asia/Kolkata'
    AND a.starts_at < (CAST(:last AS date) + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'
"""


def _rows(session: Session, sql: str, **values) -> Sequence[Row]:
    return session.execute(text(sql), values).all()


def salon_name(session: Session) -> str:
    return session.execute(text("SELECT name FROM salon.tenants")).scalar_one()


def branches(session: Session) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT id, name FROM salon.branches WHERE active ORDER BY is_primary DESC, name, id",
    )


def services(session: Session) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT id, name, duration_minutes FROM salon.services WHERE active ORDER BY name, id",
    )


def service_minutes(session: Session, service_id: UUID) -> int | None:
    return session.execute(
        text("SELECT duration_minutes FROM salon.services WHERE id = :id AND active"),
        {"id": service_id},
    ).scalar_one_or_none()


def salon_hours(session: Session) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT weekday, start_minute, end_minute FROM salon.working_hours"
        " ORDER BY weekday, start_minute",
    )


def is_stylist(session: Session, stylist_id: UUID) -> bool:
    """An active stylist of the owner's salon."""
    return (
        session.execute(
            text("SELECT 1 FROM salon.stylists WHERE id = :id AND active"), {"id": stylist_id}
        ).first()
        is not None
    )


def stylists(session: Session) -> Sequence[Row]:
    return _rows(
        session,
        """
        SELECT s.id, s.display_name AS name, s.specialty,
            ARRAY(
                SELECT sb.branch_id
                FROM salon.stylist_branches sb
                JOIN salon.branches b ON b.tenant_id = sb.tenant_id AND b.id = sb.branch_id
                WHERE sb.tenant_id = s.tenant_id AND sb.stylist_id = s.id AND b.active
                ORDER BY b.is_primary DESC, b.name, b.id
            ) AS branch_ids
        FROM salon.stylists s
        WHERE s.active
        ORDER BY s.display_name, s.id
        """,
    )


def own_hours(session: Session, stylist_id: UUID | None = None) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT stylist_id, weekday, start_minute, end_minute FROM salon.stylist_hours"
        " WHERE CAST(:stylist AS uuid) IS NULL OR stylist_id = CAST(:stylist AS uuid)"
        " ORDER BY stylist_id, weekday, start_minute",
        stylist=stylist_id,
    )


def replace_hours(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    week: Sequence[tuple[int, int, int]],
) -> None:
    session.execute(
        text("DELETE FROM salon.stylist_hours WHERE stylist_id = :stylist"),
        {"stylist": stylist_id},
    )
    if week:
        session.execute(
            text(
                "INSERT INTO salon.stylist_hours"
                " (tenant_id, stylist_id, weekday, start_minute, end_minute)"
                " VALUES (:tenant, :stylist, :weekday, :start, :end)"
            ),
            [
                {
                    "tenant": tenant_id,
                    "stylist": stylist_id,
                    "weekday": weekday,
                    "start": start,
                    "end": end,
                }
                for weekday, start, end in week
            ],
        )


def closures(session: Session, first: date, last: date | None = None) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT on_date AS date, name FROM salon.closures WHERE on_date >= :first"
        " AND (CAST(:last AS date) IS NULL OR on_date <= CAST(:last AS date))"
        " ORDER BY on_date",
        first=first,
        last=last,
    )


def leave(session: Session, first: date, last: date) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT stylist_id, on_date AS date, reason FROM salon.stylist_days_off"
        " WHERE on_date BETWEEN :first AND :last ORDER BY on_date",
        first=first,
        last=last,
    )


def add_leave(
    session: Session, tenant_id: UUID, stylist_id: UUID, days: Sequence[date], reason: str
) -> None:
    session.execute(
        text(
            "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date, reason)"
            " VALUES (:tenant, :stylist, :day, :reason)"
            " ON CONFLICT (tenant_id, stylist_id, on_date) DO NOTHING"
        ),
        [
            {"tenant": tenant_id, "stylist": stylist_id, "day": day, "reason": reason}
            for day in days
        ],
    )


def remove_leave(session: Session, stylist_id: UUID, first: date, last: date) -> list[date]:
    return sorted(
        session.execute(
            text(
                "DELETE FROM salon.stylist_days_off WHERE stylist_id = :stylist"
                " AND on_date BETWEEN :first AND :last RETURNING on_date"
            ),
            {"stylist": stylist_id, "first": first, "last": last},
        ).scalars()
    )


def date_hours(session: Session, stylist_id: UUID | None = None) -> Sequence[Row]:
    """Every date with its own hours, past ones too: they are part of the stylist's version."""
    return _rows(
        session,
        "SELECT stylist_id, on_date AS date, start_minute, end_minute"
        " FROM salon.stylist_date_hours"
        " WHERE CAST(:stylist AS uuid) IS NULL OR stylist_id = CAST(:stylist AS uuid)"
        " ORDER BY stylist_id, on_date, start_minute",
        stylist=stylist_id,
    )


def replace_date_hours(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    days: Sequence[date],
    periods: Sequence[tuple[int, int]],
) -> None:
    session.execute(
        text(
            "DELETE FROM salon.stylist_date_hours"
            " WHERE stylist_id = :stylist AND on_date = ANY(:days)"
        ),
        {"stylist": stylist_id, "days": list(days)},
    )
    if periods:
        session.execute(
            text(
                "INSERT INTO salon.stylist_date_hours"
                " (tenant_id, stylist_id, on_date, start_minute, end_minute)"
                " VALUES (:tenant, :stylist, :day, :start, :end)"
            ),
            [
                {"tenant": tenant_id, "stylist": stylist_id, "day": day, "start": s, "end": e}
                for day in days
                for s, e in periods
            ],
        )


def blocks(
    session: Session, first: date, last: date, stylist_id: UUID | None = None
) -> Sequence[Row]:
    """Every day of each block that has a day from `first` to `last`."""
    return _rows(
        session,
        "SELECT stylist_id, group_id, on_date AS date, start_minute, end_minute, reason"
        " FROM salon.stylist_time_blocks WHERE group_id IN ("
        "   SELECT group_id FROM salon.stylist_time_blocks"
        "   WHERE on_date BETWEEN :first AND :last"
        "   AND (CAST(:stylist AS uuid) IS NULL OR stylist_id = CAST(:stylist AS uuid)))"
        " ORDER BY on_date, start_minute, group_id",
        first=first,
        last=last,
        stylist=stylist_id,
    )


def add_block(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    group_id: UUID,
    days: Sequence[date],
    start: int,
    end: int,
    reason: str,
) -> None:
    session.execute(
        text(
            "INSERT INTO salon.stylist_time_blocks"
            " (tenant_id, stylist_id, group_id, on_date, start_minute, end_minute, reason)"
            " VALUES (:tenant, :stylist, :group, :day, :start, :end, :reason)"
        ),
        [
            {
                "tenant": tenant_id,
                "stylist": stylist_id,
                "group": group_id,
                "day": day,
                "start": start,
                "end": end,
                "reason": reason,
            }
            for day in days
        ],
    )


def remove_block(session: Session, stylist_id: UUID, group_id: UUID) -> Sequence[Row]:
    return session.execute(
        text(
            "DELETE FROM salon.stylist_time_blocks"
            " WHERE stylist_id = :stylist AND group_id = :group"
            " RETURNING on_date AS date, start_minute, end_minute"
        ),
        {"stylist": stylist_id, "group": group_id},
    ).all()


def bookings(session: Session, first: date, last: date) -> Sequence[Row]:
    return _rows(
        session,
        f"""
        SELECT a.id, a.stylist_id, u.name AS customer_name, a.starts_at, a.ends_at, a.status
        FROM booking.appointments a
        JOIN identity.users u ON u.id = a.customer_id
        WHERE a.status <> 'cancelled' AND {_IN_RANGE}
        ORDER BY a.starts_at, a.id
        """,
        first=first,
        last=last,
    )


def future_confirmed(session: Session, stylist_id: UUID, now: datetime) -> Sequence[Row]:
    return _rows(
        session,
        """
        SELECT a.id, u.name AS customer_name, a.starts_at, a.ends_at
        FROM booking.appointments a
        JOIN identity.users u ON u.id = a.customer_id
        WHERE a.stylist_id = :stylist AND a.status = 'confirmed' AND a.starts_at > :now
        ORDER BY a.starts_at, a.id
        """,
        stylist=stylist_id,
        now=now,
    )


def occupied(session: Session, stylist_id: UUID, first: date, last: date) -> Sequence[Row]:
    """The times of the stylist's appointments that hold a claim: all but cancelled ones."""
    return _rows(
        session,
        "SELECT a.starts_at, a.ends_at FROM booking.appointments a"
        " WHERE a.stylist_id = :stylist AND a.status <> 'cancelled'"
        f" AND {_IN_RANGE}",
        stylist=stylist_id,
        first=first,
        last=last,
    )


def settings(session: Session) -> Row:
    return session.execute(
        text("SELECT stylists_can_edit, advance_booking_weeks FROM salon.tenants")
    ).one()


def save_settings(
    session: Session, tenant_id: UUID, stylists_can_edit: bool, advance_weeks: int | None
) -> None:
    session.execute(
        text(
            "UPDATE salon.tenants SET stylists_can_edit = :edit, advance_booking_weeks = :weeks"
            " WHERE id = :tenant"
        ),
        {"tenant": tenant_id, "edit": stylists_can_edit, "weeks": advance_weeks},
    )


def every_stylist_id(session: Session) -> Sequence[UUID]:
    """Inactive ones too, in the order booking takes stylist locks."""
    return session.execute(text("SELECT id FROM salon.stylists ORDER BY id")).scalars().all()


def rules(session: Session, stylist_id: UUID | None = None) -> Sequence[Row]:
    return _rows(
        session,
        "SELECT stylist_id, slot_interval_minutes, advance_notice_minutes, accepts_bookings"
        " FROM salon.stylist_booking_rules"
        " WHERE CAST(:stylist AS uuid) IS NULL OR stylist_id = CAST(:stylist AS uuid)",
        stylist=stylist_id,
    )


def exclusions(session: Session, stylist_id: UUID | None = None) -> Sequence[Row]:
    """Of active services only: those of inactive ones are kept out of sight."""
    return _rows(
        session,
        "SELECT x.stylist_id, x.service_id FROM salon.stylist_service_exclusions x"
        " JOIN salon.services s ON s.tenant_id = x.tenant_id AND s.id = x.service_id"
        " WHERE s.active"
        " AND (CAST(:stylist AS uuid) IS NULL OR x.stylist_id = CAST(:stylist AS uuid))"
        " ORDER BY x.stylist_id, x.service_id",
        stylist=stylist_id,
    )


def save_rules(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    interval: int,
    notice: int,
    accepts: bool,
) -> None:
    session.execute(
        text(
            "INSERT INTO salon.stylist_booking_rules (tenant_id, stylist_id,"
            " slot_interval_minutes, advance_notice_minutes, accepts_bookings)"
            " VALUES (:tenant, :stylist, :interval, :notice, :accepts)"
            " ON CONFLICT (tenant_id, stylist_id) DO UPDATE SET"
            " slot_interval_minutes = EXCLUDED.slot_interval_minutes,"
            " advance_notice_minutes = EXCLUDED.advance_notice_minutes,"
            " accepts_bookings = EXCLUDED.accepts_bookings"
        ),
        {
            "tenant": tenant_id,
            "stylist": stylist_id,
            "interval": interval,
            "notice": notice,
            "accepts": accepts,
        },
    )


def replace_exclusions(
    session: Session,
    tenant_id: UUID,
    stylist_id: UUID,
    removed: Sequence[UUID],
    added: Sequence[UUID],
) -> None:
    if removed:
        session.execute(
            text(
                "DELETE FROM salon.stylist_service_exclusions"
                " WHERE stylist_id = :stylist AND service_id = ANY(:services)"
            ),
            {"stylist": stylist_id, "services": list(removed)},
        )
    if added:
        session.execute(
            text(
                "INSERT INTO salon.stylist_service_exclusions (tenant_id, stylist_id, service_id)"
                " VALUES (:tenant, :stylist, :service)"
            ),
            [{"tenant": tenant_id, "stylist": stylist_id, "service": s} for s in added],
        )
