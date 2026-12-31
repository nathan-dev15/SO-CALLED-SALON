"""SQL of a stylist's own days off. Runs as salon_stylist: row security keeps every query to
the signed-in stylist."""

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.orm import Session


def editing_allowed(session: Session) -> bool:
    """The owner's switch. Row security enforces it too, but would only match no rows."""
    return session.execute(text("SELECT stylists_can_edit FROM salon.tenants")).scalar_one()


def upcoming(session: Session, stylist_id: UUID, first: date, limit: int) -> Sequence[Row]:
    return session.execute(
        text(
            "SELECT id, on_date AS date, reason AS note FROM salon.stylist_days_off"
            " WHERE stylist_id = :stylist AND on_date >= :first ORDER BY on_date LIMIT :limit"
        ),
        {"stylist": stylist_id, "first": first, "limit": limit},
    ).all()


def bookings_on(session: Session, stylist_id: UUID, day: date, now: datetime) -> int:
    """Confirmed appointments that start on this India date and have not ended."""
    return session.execute(
        text(
            "SELECT count(*) FROM booking.appointments WHERE stylist_id = :stylist"
            " AND status = 'confirmed' AND ends_at > :now"
            " AND starts_at >= CAST(:day AS date)::timestamp AT TIME ZONE 'Asia/Kolkata'"
            " AND starts_at < (CAST(:day AS date) + 1)::timestamp AT TIME ZONE 'Asia/Kolkata'"
        ),
        {"stylist": stylist_id, "day": day, "now": now},
    ).scalar_one()


def add(session: Session, tenant_id: UUID, stylist_id: UUID, day: date, note: str) -> UUID | None:
    """The new row's id, or None when the date is already a day off."""
    return session.execute(
        text(
            "INSERT INTO salon.stylist_days_off (tenant_id, stylist_id, on_date, reason)"
            " VALUES (:tenant, :stylist, :day, :note)"
            " ON CONFLICT (tenant_id, stylist_id, on_date) DO NOTHING RETURNING id"
        ),
        {"tenant": tenant_id, "stylist": stylist_id, "day": day, "note": note},
    ).scalar_one_or_none()


def remove(session: Session, stylist_id: UUID, day_off_id: UUID, first: date) -> date | None:
    """The date removed, or None for an unknown or past day off."""
    return session.execute(
        text(
            "DELETE FROM salon.stylist_days_off"
            " WHERE id = :id AND stylist_id = :stylist AND on_date >= :first RETURNING on_date"
        ),
        {"id": day_off_id, "stylist": stylist_id, "first": first},
    ).scalar_one_or_none()
