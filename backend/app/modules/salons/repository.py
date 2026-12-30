"""SQL for the owner's business and branches. Callers open the transaction as the owner."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import Row, func, insert, select, update
from sqlalchemy.orm import Session

from app.db.models.platform_pages import TenantCategory
from app.db.models.salon import Branch, Tenant

_BRANCH = (
    Branch.id,
    Branch.name,
    Branch.address,
    Branch.phone,
    Branch.city,
    Branch.area,
    Branch.state,
    Branch.postal_code,
    Branch.description,
)


def tenant(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(
        select(
            Tenant.id,
            Tenant.name,
            Tenant.address,
            Tenant.phone,
            Tenant.description,
            Tenant.chairs,
            Tenant.category_id,
            TenantCategory.name.label("category_name"),
            Tenant.logo_upload_id,
            Tenant.banner_upload_id,
        )
        .outerjoin(TenantCategory, TenantCategory.id == Tenant.category_id)
        .where(Tenant.id == tenant_id)
    ).first()


def update_tenant(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def _branches(tenant_id: UUID):
    return select(*_BRANCH).where(Branch.tenant_id == tenant_id, Branch.active)


# Primary first, then oldest.
_ORDER = (Branch.is_primary.desc(), Branch.created_at, Branch.id)


def branches(session: Session, tenant_id: UUID, *, limit: int, offset: int) -> Sequence[Row]:
    return session.execute(
        _branches(tenant_id).order_by(*_ORDER).limit(limit).offset(offset)
    ).all()


def primary_branch(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(_branches(tenant_id).order_by(*_ORDER).limit(1)).first()


def branch(session: Session, tenant_id: UUID, branch_id: UUID) -> Row | None:
    return session.execute(_branches(tenant_id).where(Branch.id == branch_id)).first()


def branch_named(session: Session, tenant_id: UUID, name: str) -> Row | None:
    return session.execute(
        _branches(tenant_id).where(func.lower(Branch.name) == name.lower()).order_by(*_ORDER)
    ).first()


def add_branch(session: Session, tenant_id: UUID, *, is_primary: bool, **values) -> UUID:
    branch_id = uuid4()
    session.execute(
        insert(Branch.__table__)
        .values(id=branch_id, tenant_id=tenant_id, is_primary=is_primary, **values)
        .inline()
    )
    return branch_id


def update_branch(session: Session, tenant_id: UUID, branch_id: UUID, **values) -> None:
    session.execute(
        update(Branch)
        .where(Branch.tenant_id == tenant_id, Branch.id == branch_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
