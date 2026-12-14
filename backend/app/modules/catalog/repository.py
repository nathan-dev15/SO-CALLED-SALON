"""SQL for services and categories. Callers open the transaction as the owner."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import Row, func, insert, select, update
from sqlalchemy.orm import Session

from app.db.models.catalogue import Category
from app.db.models.salon import Service


def categories(session: Session, *, limit: int, offset: int) -> Sequence[Row]:
    return session.execute(
        select(Category.id, Category.name, Category.description)
        .where(Category.active)
        .order_by(Category.name, Category.id)
        .limit(limit)
        .offset(offset)
    ).all()


def category(session: Session, name: str) -> Row | None:
    """The active category of that name, ignoring case."""
    return session.execute(
        select(Category.id, Category.name).where(
            Category.active, func.lower(Category.name) == name.lower()
        )
    ).first()


def _services(tenant_id: UUID):
    return (
        select(
            Service.id,
            Service.name,
            Service.price,
            Service.duration_minutes,
            Category.name.label("category"),
        )
        .outerjoin(Category, Category.id == Service.category_id)
        .where(Service.tenant_id == tenant_id)
    )


def services(session: Session, tenant_id: UUID, *, limit: int, offset: int) -> Sequence[Row]:
    return session.execute(
        _services(tenant_id)
        .where(Service.active)
        .order_by(Service.name, Service.id)
        .limit(limit)
        .offset(offset)
    ).all()


def service(session: Session, tenant_id: UUID, service_id: UUID) -> Row | None:
    return session.execute(_services(tenant_id).where(Service.id == service_id)).first()


def name_taken(
    session: Session, tenant_id: UUID, name: str, *, except_id: UUID | None = None
) -> bool:
    query = select(Service.id).where(
        Service.tenant_id == tenant_id,
        Service.active,
        func.lower(Service.name) == name.lower(),
    )
    if except_id is not None:
        query = query.where(Service.id != except_id)
    return session.execute(query).first() is not None


def add_service(session: Session, tenant_id: UUID, **values) -> UUID:
    service_id = uuid4()
    session.execute(
        insert(Service.__table__).values(id=service_id, tenant_id=tenant_id, **values).inline()
    )
    return service_id


def update_service(session: Session, tenant_id: UUID, service_id: UUID, **values) -> None:
    session.execute(
        update(Service)
        .where(Service.tenant_id == tenant_id, Service.id == service_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
