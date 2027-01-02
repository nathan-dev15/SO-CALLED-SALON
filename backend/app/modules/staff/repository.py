"""SQL for stylists. Callers open the transaction as the owner or as the stylist."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from sqlalchemy import Row, delete, exists, func, insert, select, update
from sqlalchemy.orm import Session

from app.db.models.identity import User
from app.db.models.salon import (
    Branch,
    Membership,
    MembershipRole,
    MembershipStatus,
    Stylist,
    StylistBranch,
)


def _stylists(tenant_id: UUID):
    return (
        select(
            Stylist.id,
            Stylist.membership_id,
            Stylist.display_name,
            Stylist.phone,
            Stylist.specialty,
            Stylist.bio,
            Stylist.active,
            Membership.status,
        )
        .join(
            Membership,
            (Membership.tenant_id == Stylist.tenant_id)
            & (Membership.id == Stylist.membership_id),
        )
        .where(Stylist.tenant_id == tenant_id)
    )


def stylists(
    session: Session,
    tenant_id: UUID,
    *,
    limit: int,
    offset: int,
    branch_id: UUID | None = None,
) -> Sequence[Row]:
    query = _stylists(tenant_id)
    if branch_id:
        query = query.where(
            exists().where(
                StylistBranch.tenant_id == Stylist.tenant_id,
                StylistBranch.stylist_id == Stylist.id,
                StylistBranch.branch_id == branch_id,
            )
        )
    return session.execute(
        query
        .order_by(Stylist.display_name, Stylist.id)
        .limit(limit)
        .offset(offset)
    ).all()


def stylist(session: Session, tenant_id: UUID, stylist_id: UUID) -> Row | None:
    return session.execute(_stylists(tenant_id).where(Stylist.id == stylist_id)).first()


def profile(session: Session, tenant_id: UUID, stylist_id: UUID) -> Row | None:
    """For the stylist's own transaction: `salon_stylist` cannot read memberships."""
    return session.execute(
        select(Stylist.id, Stylist.display_name, Stylist.phone).where(
            Stylist.tenant_id == tenant_id, Stylist.id == stylist_id
        )
    ).first()


def branch_names(
    session: Session, tenant_id: UUID, stylist_ids: Sequence[UUID]
) -> dict[UUID, str]:
    """One branch name per stylist, the primary branch first."""
    rows = session.execute(
        select(StylistBranch.stylist_id, Branch.name)
        .join(
            Branch,
            (Branch.tenant_id == StylistBranch.tenant_id)
            & (Branch.id == StylistBranch.branch_id),
        )
        .where(
            StylistBranch.tenant_id == tenant_id,
            StylistBranch.stylist_id.in_(stylist_ids),
        )
        .order_by(Branch.is_primary, Branch.name.desc())  # the last one wins
    ).all()
    return {row.stylist_id: row.name for row in rows}


def stylist_membership(session: Session, tenant_id: UUID, user_id: UUID) -> Row | None:
    """`id` and `status` of the person's stylist membership here, whatever its status."""
    return session.execute(
        select(Membership.id, Membership.status).where(
            Membership.tenant_id == tenant_id,
            Membership.user_id == user_id,
            Membership.role == MembershipRole.STYLIST,
        )
    ).first()


def stylist_of_membership(
    session: Session, tenant_id: UUID, membership_id: UUID
) -> UUID | None:
    return session.execute(
        select(Stylist.id).where(
            Stylist.tenant_id == tenant_id, Stylist.membership_id == membership_id
        )
    ).scalar_one_or_none()


def membership(session: Session, tenant_id: UUID, membership_id: UUID) -> Row:
    return session.execute(
        select(Membership.user_id, Membership.status).where(
            Membership.tenant_id == tenant_id, Membership.id == membership_id
        )
    ).first()


def add_invited_membership(
    session: Session, tenant_id: UUID, user_id: UUID, email: str
) -> UUID:
    """`email` is what the owner typed; the database lets it be written here only."""
    membership_id = uuid4()
    session.execute(
        insert(Membership.__table__)
        .values(
            id=membership_id,
            tenant_id=tenant_id,
            user_id=user_id,
            role=MembershipRole.STYLIST,
            status=MembershipStatus.INVITED,
            invited_email=email,
        )
        .inline()
    )
    return membership_id


def invite_again(session: Session, tenant_id: UUID, membership_id: UUID) -> None:
    """A disabled membership goes back to `invited`, to be accepted with a new link."""
    session.execute(
        update(Membership)
        .where(Membership.tenant_id == tenant_id, Membership.id == membership_id)
        .values(status=MembershipStatus.INVITED)
        .execution_options(synchronize_session=False)
    )


def activate_membership(session: Session, tenant_id: UUID, membership_id: UUID) -> None:
    """The database lets an owner do this for their own account only."""
    session.execute(
        update(Membership)
        .where(Membership.tenant_id == tenant_id, Membership.id == membership_id)
        .values(status=MembershipStatus.ACTIVE)
        .execution_options(synchronize_session=False)
    )


def add_stylist(session: Session, tenant_id: UUID, **values) -> UUID:
    stylist_id = uuid4()
    session.execute(
        insert(Stylist.__table__).values(id=stylist_id, tenant_id=tenant_id, **values).inline()
    )
    return stylist_id


def update_stylist(session: Session, tenant_id: UUID, stylist_id: UUID, **values) -> None:
    session.execute(
        update(Stylist)
        .where(Stylist.tenant_id == tenant_id, Stylist.id == stylist_id)
        .values(**values)
        .execution_options(synchronize_session=False)
    )


def branch_of(session: Session, tenant_id: UUID, stylist_id: UUID) -> UUID | None:
    return session.execute(
        select(StylistBranch.branch_id).where(
            StylistBranch.tenant_id == tenant_id, StylistBranch.stylist_id == stylist_id
        )
    ).scalar_one_or_none()


def set_branch(session: Session, tenant_id: UUID, stylist_id: UUID, branch_id: UUID) -> None:
    """A stylist has one branch. A branch login never gets as far as moving one."""
    current = branch_of(session, tenant_id, stylist_id)
    if current == branch_id:
        return
    if current is not None:
        session.execute(
            delete(StylistBranch)
            .where(
                StylistBranch.tenant_id == tenant_id, StylistBranch.stylist_id == stylist_id
            )
            .execution_options(synchronize_session=False)
        )
    session.execute(
        insert(StylistBranch.__table__)
        .values(tenant_id=tenant_id, stylist_id=stylist_id, branch_id=branch_id)
        .inline()
    )


def emails(session: Session, membership_ids: Sequence[UUID]) -> dict[UUID, str]:
    """What the owner typed, else the account's address. An account is visible to the owner
    only after acceptance, so the join must keep memberships without one.
    """
    rows = session.execute(
        select(
            Membership.id,
            func.coalesce(Membership.invited_email, User.email).label("email"),
        )
        .outerjoin(User, User.id == Membership.user_id)
        .where(Membership.id.in_(membership_ids))
    ).all()
    return {row.id: row.email or "" for row in rows}
