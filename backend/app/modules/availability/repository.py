"""SQL for weekly hours and closures.

`stylist_id` chooses the table: `None` is the opening hours of the business, an id is that
stylist's own hours.
"""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import Row, insert, select, update
from sqlalchemy.orm import Session

from app.db.models.salon import Closure, StylistHours, WorkingHours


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
