"""SQL for weekly hours and closures.

`stylist_id` chooses the table: `None` is the opening hours of the business, an id is that
stylist's own hours.
"""

from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Row, insert, select, text, update
from sqlalchemy.orm import Session

from app.db.models.salon import Closure, Stylist, StylistHours, WorkingHours


def _hours_table(tenant_id: UUID, stylist_id: UUID | None):
    model = WorkingHours if stylist_id is None else StylistHours
    conditions = [model.tenant_id == tenant_id]
    if stylist_id is not None:
        conditions.append(model.stylist_id == stylist_id)
    return model, conditions


def _select_hours(model, conditions):
    return select(model.id, model.weekday, model.start_minute, model.end_minute).where(
        *conditions
    )


def hours(
    session: Session, tenant_id: UUID, stylist_id: UUID | None, *, limit: int, offset: int
) -> Sequence[Row]:
    model, conditions = _hours_table(tenant_id, stylist_id)
    return session.execute(
        _select_hours(model, conditions)
        .order_by(model.weekday, model.start_minute, model.id)
        .limit(limit)
        .offset(offset)
    ).all()


def period(
    session: Session, tenant_id: UUID, stylist_id: UUID | None, period_id: UUID
) -> Row | None:
    model, conditions = _hours_table(tenant_id, stylist_id)
    return session.execute(
        _select_hours(model, conditions).where(model.id == period_id)
    ).first()


def add_period(session: Session, tenant_id: UUID, stylist_id: UUID | None, **values) -> UUID:
    model, _ = _hours_table(tenant_id, stylist_id)
    if stylist_id is not None:
        values["stylist_id"] = stylist_id
    period_id = uuid4()
    session.execute(
        insert(model.__table__).values(id=period_id, tenant_id=tenant_id, **values).inline()
    )
    return period_id


def update_period(
    session: Session, tenant_id: UUID, stylist_id: UUID | None, period_id: UUID, **values
) -> None:
    model, conditions = _hours_table(tenant_id, stylist_id)
    session.execute(
        update(model)
        .where(*conditions, model.id == period_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def _closures(tenant_id: UUID):
    return select(Closure.id, Closure.name, Closure.on_date).where(
        Closure.tenant_id == tenant_id
    )


def closures(session: Session, tenant_id: UUID, *, limit: int, offset: int) -> Sequence[Row]:
    return session.execute(
        _closures(tenant_id).order_by(Closure.on_date, Closure.id).limit(limit).offset(offset)
    ).all()


def closure(session: Session, tenant_id: UUID, closure_id: UUID) -> Row | None:
    return session.execute(_closures(tenant_id).where(Closure.id == closure_id)).first()


def add_closure(session: Session, tenant_id: UUID, **values) -> UUID:
    closure_id = uuid4()
    session.execute(
        insert(Closure.__table__).values(id=closure_id, tenant_id=tenant_id, **values).inline()
    )
    return closure_id


def update_closure(session: Session, tenant_id: UUID, closure_id: UUID, **values) -> None:
    session.execute(
        update(Closure)
        .where(Closure.tenant_id == tenant_id, Closure.id == closure_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def same_period(
    session: Session, tenant_id: UUID, weekday: int, start_minute: int, end_minute: int
) -> UUID | None:
    """The opening period with exactly these values."""
    return session.execute(
        select(WorkingHours.id).where(
            WorkingHours.tenant_id == tenant_id,
            WorkingHours.weekday == weekday,
            WorkingHours.start_minute == start_minute,
            WorkingHours.end_minute == end_minute,
        )
    ).scalar_one_or_none()


def same_closure(session: Session, tenant_id: UUID, name: str, on_date: date) -> UUID | None:
    """The holiday with exactly these values."""
    return session.execute(
        select(Closure.id).where(
            Closure.tenant_id == tenant_id, Closure.name == name, Closure.on_date == on_date
        )
    ).scalar_one_or_none()


def stylist_ids(session: Session, tenant_id: UUID) -> Sequence[UUID]:
    """Every stylist of the business, ascending: the order their locks are taken in."""
    return session.scalars(
        select(Stylist.id).where(Stylist.tenant_id == tenant_id).order_by(Stylist.id)
    ).all()


def upcoming_confirmed(session: Session, tenant_id: UUID, now: datetime) -> Sequence[Row]:
    return session.execute(
        text(
            "SELECT a.id, a.stylist_id, u.name AS customer_name,"
            " s.display_name AS stylist_name, a.starts_at, a.ends_at"
            " FROM booking.appointments a"
            " JOIN identity.users u ON u.id = a.customer_id"
            " JOIN salon.stylists s ON s.tenant_id = a.tenant_id AND s.id = a.stylist_id"
            " WHERE a.tenant_id = :tenant AND a.status = 'confirmed' AND a.starts_at > :now"
            " ORDER BY a.starts_at, a.id"
        ),
        {"tenant": tenant_id, "now": now},
    ).all()
