"""The slot filter for a stylist's single days off (D-018 rule 6).

Dates are calendar dates in the branch's time zone (India), the same dates the slot code
uses for weekday and closure selection. Call these inside a transaction with a role that may
read `salon.stylist_days_off`: a customer (bookable salons and active stylists only), the
owner or the stylist.
"""

from collections.abc import Collection
from datetime import date
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session


def days_off(
    session: Session, stylist_ids: Collection[UUID], first: date, last: date
) -> set[tuple[UUID, date]]:
    """`(stylist_id, date)` pairs with no slots, for `first` to `last`, both inclusive."""
    if not stylist_ids:
        return set()
    rows = session.execute(
        text(
            "SELECT stylist_id, on_date FROM salon.stylist_days_off"
            " WHERE stylist_id = ANY(:stylists) AND on_date BETWEEN :first AND :last"
        ),
        {"stylists": list(stylist_ids), "first": first, "last": last},
    )
    return {(row.stylist_id, row.on_date) for row in rows}


def is_day_off(session: Session, stylist_id: UUID, on_date: date) -> bool:
    """For hold and confirm, which recheck the day (D-018 rule 6; design 4.3 step 2)."""
    return bool(days_off(session, [stylist_id], on_date, on_date))


def appointments_on_day(session: Session, stylist_id: UUID, on_date: date) -> int:
    """Booked appointments of the stylist on that date. Needs the owner or stylist role.

    Lets the API refuse a day off over appointments with 409, under the exclusive tenant lock.
    """
    return session.execute(
        text(
            "SELECT count(*) FROM booking.appointments a"
            " JOIN salon.branches b ON b.tenant_id = a.tenant_id AND b.id = a.branch_id"
            " WHERE a.stylist_id = :stylist AND a.status = 'confirmed'"
            " AND (a.starts_at AT TIME ZONE b.timezone)::date = :on_date"
        ),
        {"stylist": stylist_id, "on_date": on_date},
    ).scalar_one()
