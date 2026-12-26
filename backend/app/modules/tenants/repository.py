"""SQL for the Super Admin's salon list, as `salon_platform` (cross-tenant on purpose, T9)."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import Row, and_, func, insert, select, update
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.catalogue import Plan
from app.db.models.identity import User
from app.db.models.salon import Branch, Membership, MembershipRole, MembershipStatus, Tenant


def _tenants():
    return (
        select(
            Tenant.id,
            Tenant.name,
            Tenant.address,
            Tenant.phone,
            Tenant.approved_at,
            Tenant.rejected_at,
            Tenant.closed_at,
            Tenant.created_at,
            Tenant.subscription_status,
            User.name.label("owner_name"),
            User.email.label("owner_email"),
            Membership.status.label("owner_status"),
            Branch.city,
            Branch.area,
            Branch.state,
            Branch.postal_code,
            Plan.name.label("plan_name"),
        )
        .outerjoin(Plan, Plan.id == Tenant.plan_id)
        .outerjoin(
            Membership,
            (Membership.tenant_id == Tenant.id)
            & (Membership.role == MembershipRole.OWNER)
            & (Membership.status != MembershipStatus.DISABLED),
        )
        .outerjoin(User, User.id == Membership.user_id)
        .outerjoin(Branch, (Branch.tenant_id == Tenant.id) & Branch.is_primary)
    )


def _status_clause(status: str):
    """SQL for one derived state, in the precedence `tenants.service._state` uses:
    closed, then rejected, then suspended, then approval. A row matches exactly one state, so
    filtering in SQL agrees with the `status` each row is shown under and keeps paging whole."""
    not_closed = Tenant.closed_at.is_(None)
    not_rejected = Tenant.rejected_at.is_(None)
    suspended = Tenant.subscription_status == "suspended"
    clauses = {
        "closed": Tenant.closed_at.isnot(None),
        "rejected": and_(not_closed, Tenant.rejected_at.isnot(None)),
        "suspended": and_(not_closed, not_rejected, suspended),
        "approved": and_(not_closed, not_rejected, ~suspended, Tenant.approved_at.isnot(None)),
        "pending": and_(not_closed, not_rejected, ~suspended, Tenant.approved_at.is_(None)),
    }
    return clauses[status]


def _matching(search: str | None, status: str | None):
    query = _tenants()
    if search:
        query = query.where(contains(search, Tenant.name, User.email))
    if status is not None:
        query = query.where(_status_clause(status))
    return query


def tenants(
    session: Session,
    *,
    limit: int,
    offset: int,
    search: str | None = None,
    status: str | None = None,
) -> Sequence[Row]:
    """Newest first. `search` matches the salon name or the owner's email, ignoring case;
    `status` is one derived state. Both are applied in SQL so paging covers the whole match."""
    query = _matching(search, status)
    return session.execute(
        query.order_by(Tenant.created_at.desc(), Tenant.id).limit(limit).offset(offset)
    ).all()


def count_tenants(session: Session, *, search: str | None = None, status: str | None = None) -> int:
    """How many salons `tenants` would list across all its pages."""
    matching = _matching(search, status).subquery()
    return session.execute(select(func.count()).select_from(matching)).scalar_one()


def tenant(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(_tenants().where(Tenant.id == tenant_id)).first()


def works_at_a_business(session: Session, user_id: UUID) -> bool:
    return (
        session.execute(
            select(Membership.id).where(
                Membership.user_id == user_id,
                Membership.status != MembershipStatus.DISABLED,
            )
        ).first()
        is not None
    )


def add_tenant(session: Session, *, name: str, address: str = "", phone: str = "") -> UUID:
    """Not approved and on trial, by the column defaults."""
    tenant_id = uuid4()
    session.execute(
        insert(Tenant.__table__)
        .values(id=tenant_id, name=name, address=address, phone=phone)
        .inline()
    )
    return tenant_id


def add_primary_branch(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        insert(Branch.__table__)
        .values(id=uuid4(), tenant_id=tenant_id, is_primary=True, **values)
        .inline()
    )


def add_owner_membership(session: Session, tenant_id: UUID, user_id: UUID, email: str) -> UUID:
    membership_id = uuid4()
    session.execute(
        insert(Membership.__table__)
        .values(
            id=membership_id,
            tenant_id=tenant_id,
            user_id=user_id,
            role=MembershipRole.OWNER,
            status=MembershipStatus.INVITED,
            invited_email=email,
        )
        .inline()
    )
    return membership_id


def owner_membership(session: Session, tenant_id: UUID) -> Row | None:
    """The owner that counts: one that is not disabled, else the newest."""
    return session.execute(
        select(Membership.id, Membership.user_id, Membership.status, Membership.accepted_at)
        .where(Membership.tenant_id == tenant_id, Membership.role == MembershipRole.OWNER)
        .order_by(
            Membership.status == MembershipStatus.DISABLED, Membership.created_at.desc()
        )
        .limit(1)
    ).first()


def owner_membership_of(session: Session, tenant_id: UUID, user_id: UUID) -> UUID | None:
    """An earlier owner membership of this account here, disabled since."""
    return session.execute(
        select(Membership.id).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
            Membership.role == MembershipRole.OWNER,
        )
    ).scalar_one_or_none()


def disable_owner(session: Session, membership_id: UUID) -> bool:
    """Return whether the unaccepted owner's membership was disabled."""
    changed = (
        session.execute(
            update(Membership)
            .where(
                Membership.id == membership_id,
                Membership.role == MembershipRole.OWNER,
                Membership.accepted_at.is_(None),
                Membership.status.in_((MembershipStatus.INVITED, MembershipStatus.DISABLED)),
            )
            .values(status=MembershipStatus.DISABLED)
            .returning(Membership.id)
            .execution_options(synchronize_session=False)
        )
        .scalar_one_or_none()
    )
    return changed is not None


def invite_owner_again(session: Session, membership_id: UUID) -> None:
    """The database allows this for an owner who never accepted."""
    session.execute(
        update(Membership)
        .where(Membership.id == membership_id)
        .values(status=MembershipStatus.INVITED)
        .execution_options(synchronize_session=False)
    )


def update_details(session: Session, tenant_id: UUID, **values) -> None:
    """The business's own name, address and phone."""
    _update_tenant(session, tenant_id, **values)


def set_approved(session: Session, tenant_id: UUID, approved: bool) -> None:
    """Approving again keeps the first approval time."""
    approved_at = func.coalesce(Tenant.approved_at, func.clock_timestamp()) if approved else None
    _update_tenant(session, tenant_id, approved_at=approved_at)


def _update_tenant(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        update(Tenant)
        .where(Tenant.id == tenant_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def has_primary_branch(session: Session, tenant_id: UUID) -> bool:
    query = select(Branch.id).where(Branch.tenant_id == tenant_id, Branch.is_primary)
    return session.execute(query).first() is not None


def update_primary_branch(session: Session, tenant_id: UUID, **values) -> None:
    session.execute(
        update(Branch)
        .where(Branch.tenant_id == tenant_id, Branch.is_primary)
        .values(**values)
        .execution_options(synchronize_session=False)
    )
