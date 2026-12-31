"""SQL for branches. Callers open the transaction as the owner or as the branch itself."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import Row, Select, func, insert, select, update
from sqlalchemy.orm import Session

from app.core.search import contains
from app.db.models.booking import Appointment
from app.db.models.identity import User
from app.db.models.salon import (
    Branch,
    Membership,
    MembershipRole,
    MembershipStatus,
    Stylist,
    StylistBranch,
)

_FIELDS = (
    Branch.id,
    Branch.name,
    Branch.address,
    Branch.phone,
    Branch.city,
    Branch.area,
    Branch.state,
    Branch.postal_code,
    Branch.description,
    Branch.active,
    Branch.is_primary,
    Branch.logo_upload_id,
    Branch.created_at,
)


def _matching(tenant_id: UUID, search: str | None, city: str | None, status: str | None) -> Select:
    """Branches that are not deleted, each with its User ID where the caller may see it."""
    query = (
        select(*_FIELDS, User.login_id)
        .outerjoin(
            Membership,
            (Membership.tenant_id == Branch.tenant_id)
            & (Membership.branch_id == Branch.id)
            & (Membership.role == MembershipRole.BRANCH),
        )
        .outerjoin(User, User.id == Membership.user_id)
        .where(Branch.tenant_id == tenant_id, Branch.deleted_at.is_(None))
    )
    if search:
        query = query.where(contains(search, Branch.name, User.login_id))
    if city:
        query = query.where(func.lower(Branch.city) == city.lower())
    if status:
        query = query.where(Branch.active == (status == "active"))
    return query


def branches(
    session: Session,
    tenant_id: UUID,
    *,
    limit: int,
    offset: int,
    search: str | None = None,
    city: str | None = None,
    status: str | None = None,
) -> Sequence[Row]:
    """Main branch first, then oldest."""
    return session.execute(
        _matching(tenant_id, search, city, status)
        .order_by(Branch.is_primary.desc(), Branch.created_at, Branch.id)
        .limit(limit)
        .offset(offset)
    ).all()


def count(
    session: Session,
    tenant_id: UUID,
    *,
    search: str | None = None,
    city: str | None = None,
    status: str | None = None,
) -> int:
    matching = _matching(tenant_id, search, city, status).subquery()
    return session.scalar(select(func.count()).select_from(matching)) or 0


def cities(session: Session, tenant_id: UUID) -> list[tuple[str, int]]:
    """Every city in use, with how many branches it holds."""
    query = (
        select(Branch.city, func.count())
        .where(Branch.tenant_id == tenant_id, Branch.deleted_at.is_(None), Branch.city != "")
        .group_by(Branch.city)
        .order_by(func.lower(Branch.city))
    )
    return [tuple(row) for row in session.execute(query).all()]


def branch(session: Session, tenant_id: UUID, branch_id: UUID) -> Row | None:
    return session.execute(
        _matching(tenant_id, None, None, None).where(Branch.id == branch_id)
    ).first()


def own_login_id(session: Session, user_id: UUID) -> str | None:
    """For a branch, which may not read its membership row."""
    return session.scalar(select(User.login_id).where(User.id == user_id))


def stylist_counts(
    session: Session, tenant_id: UUID, branch_ids: Sequence[UUID]
) -> dict[UUID, int]:
    """Active and invited stylists of each branch. A deactivated one does not count."""
    query = (
        select(StylistBranch.branch_id, func.count())
        .join(
            Stylist,
            (Stylist.tenant_id == StylistBranch.tenant_id)
            & (Stylist.id == StylistBranch.stylist_id),
        )
        .where(
            StylistBranch.tenant_id == tenant_id,
            StylistBranch.branch_id.in_(branch_ids),
            Stylist.active,
        )
        .group_by(StylistBranch.branch_id)
    )
    return {row[0]: row[1] for row in session.execute(query).all()}


def upcoming_bookings(session: Session, tenant_id: UUID, branch_id: UUID) -> int:
    return session.scalar(
        select(func.count())
        .select_from(Appointment)
        .where(
            Appointment.tenant_id == tenant_id,
            Appointment.branch_id == branch_id,
            Appointment.status == "confirmed",
            Appointment.ends_at > func.clock_timestamp(),
        )
    )


def add_branch(session: Session, tenant_id: UUID, **values) -> UUID:
    branch_id = uuid4()
    session.execute(
        insert(Branch.__table__).values(id=branch_id, tenant_id=tenant_id, **values).inline()
    )
    return branch_id


def update_branch(session: Session, tenant_id: UUID, branch_id: UUID, **values) -> None:
    session.execute(
        update(Branch)
        .where(Branch.tenant_id == tenant_id, Branch.id == branch_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def login(session: Session, tenant_id: UUID, branch_id: UUID) -> Row | None:
    """The branch's account: `id` (membership), `user_id` and `status`. Owner only."""
    return session.execute(
        select(Membership.id, Membership.user_id, Membership.status).where(
            Membership.tenant_id == tenant_id,
            Membership.branch_id == branch_id,
            Membership.role == MembershipRole.BRANCH,
        )
    ).first()


def add_login(
    session: Session, tenant_id: UUID, branch_id: UUID, user_id: UUID, *, active: bool
) -> None:
    session.execute(
        insert(Membership.__table__)
        .values(
            id=uuid4(),
            tenant_id=tenant_id,
            user_id=user_id,
            branch_id=branch_id,
            role=MembershipRole.BRANCH,
            status=MembershipStatus.ACTIVE if active else MembershipStatus.DISABLED,
            accepted_at=func.clock_timestamp(),
        )
        .inline()
    )


def set_login_status(session: Session, tenant_id: UUID, membership_id: UUID, *, active: bool):
    session.execute(
        update(Membership)
        .where(Membership.tenant_id == tenant_id, Membership.id == membership_id)
        .values(status=MembershipStatus.ACTIVE if active else MembershipStatus.DISABLED)
        .execution_options(synchronize_session=False)
    )
