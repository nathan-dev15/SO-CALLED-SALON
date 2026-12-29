"""SQL for `platform.tenant_categories`, run as `salon_platform` unless a function says so."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import case, delete, func, select
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.platform_pages import TenantCategory
from app.db.models.salon import Tenant


@dataclass(frozen=True)
class CategoryFilters:
    search: str | None = None
    status: str | None = None  # "active" or "inactive"


_STATUS = case((TenantCategory.active, "active"), else_="inactive")
_TENANTS = (
    select(func.count())
    .where(Tenant.category_id == TenantCategory.id)
    .correlate(TenantCategory)
    .scalar_subquery()
)


def _searched(query, filters: CategoryFilters):
    if filters.search:
        query = query.where(contains(filters.search, TenantCategory.name))
    return query


def categories(
    session: Session,
    *,
    limit: int,
    offset: int,
    filters: CategoryFilters,
    sort: str,
    desc: bool,
) -> Sequence[tuple[TenantCategory, int]]:
    """Each with the number of businesses filed under it."""
    query = _searched(select(TenantCategory, _TENANTS), filters)
    if filters.status:
        query = query.where(TenantCategory.active.is_(filters.status == "active"))
    column = {
        "order": TenantCategory.position,
        "name": func.lower(TenantCategory.name),
        "tenants": _TENANTS,
        "status": _STATUS,
    }[sort]
    query = query.order_by(
        column.desc() if desc else column.asc(),
        func.lower(TenantCategory.name),
        TenantCategory.id,
    )
    return [tuple(row) for row in session.execute(query.limit(limit).offset(offset)).all()]


def counts(session: Session, filters: CategoryFilters) -> tuple[int, list[tuple]]:
    """How many categories exist, and `(status, count)` for those matching the search."""
    total = session.scalar(select(func.count()).select_from(TenantCategory))
    grouped = _searched(select(_STATUS, func.count()).group_by(_STATUS), filters)
    return total, [tuple(row) for row in session.execute(grouped).all()]


def category(session: Session, category_id: UUID) -> TenantCategory | None:
    return session.get(TenantCategory, category_id)


def tenants_in(session: Session, category_id: UUID) -> int:
    return session.scalar(
        select(func.count()).select_from(Tenant).where(Tenant.category_id == category_id)
    )


def next_position(session: Session) -> int:
    last = session.scalar(select(func.max(TenantCategory.position)))
    return min((last or 0) + 10, 9999)


def name_taken(session: Session, name: str, except_id: UUID | None = None) -> bool:
    query = select(TenantCategory.id).where(func.lower(TenantCategory.name) == func.lower(name))
    if except_id is not None:
        query = query.where(TenantCategory.id != except_id)
    return session.scalar(query.limit(1)) is not None


def add(session: Session, **values) -> TenantCategory:
    stored = TenantCategory(**values)
    session.add(stored)
    session.flush()
    return stored


def change(session: Session, stored: TenantCategory, **values) -> TenantCategory:
    for name, value in values.items():
        setattr(stored, name, value)
    session.flush()
    return stored


def remove(session: Session, category_id: UUID) -> None:
    session.execute(delete(TenantCategory).where(TenantCategory.id == category_id))


def active(session: Session) -> Sequence:
    """As `salon_tenant`: what an owner may choose. Only granted columns are read."""
    return session.execute(
        select(TenantCategory.id, TenantCategory.name)
        .where(TenantCategory.active)
        .order_by(TenantCategory.position, func.lower(TenantCategory.name))
    ).all()


def with_images(session: Session) -> Sequence:
    """As `salon_public`: active categories that have a picture, in the Super Admin's order."""
    return session.execute(
        select(TenantCategory.id, TenantCategory.name, TenantCategory.image_upload_id)
        .where(TenantCategory.active, TenantCategory.image_upload_id.is_not(None))
        .order_by(TenantCategory.position, func.lower(TenantCategory.name))
    ).all()
