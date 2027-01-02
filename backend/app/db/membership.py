"""A user's active membership, for owner and stylist sign-in and for every staff request.

`salon_auth` reads active memberships only, and of `salon.stylists` only the three id columns.
"""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.db.models.salon import Membership, MembershipRole, MembershipStatus, Stylist

MEMBERSHIP_ROLES = {
    Role.TENANT_ADMIN: MembershipRole.OWNER,
    Role.STYLIST: MembershipRole.STYLIST,
    Role.BRANCH: MembershipRole.BRANCH,
}


@dataclass(frozen=True)
class ActiveMembership:
    membership_id: UUID
    tenant_id: UUID
    stylist_id: UUID | None  # set for a stylist who has a stylist record, otherwise None
    branch_id: UUID | None = None  # set for a branch login


def find_active_membership(
    session: Session, user_id: UUID, role: Role, membership_id: UUID | None = None
) -> ActiveMembership | None:
    """Callable in a `salon_auth` transaction. Neither role nor context is changed.

    `membership_id` narrows the answer to that membership, for the check on each request.
    A person has at most one active membership per role (and one active business).
    """
    wanted = MEMBERSHIP_ROLES.get(role)
    if wanted is None:
        return None
    query = select(Membership.id, Membership.tenant_id, Membership.branch_id).where(
        Membership.user_id == user_id,
        Membership.role == wanted,
        Membership.status == MembershipStatus.ACTIVE,
    )
    if membership_id is not None:
        query = query.where(Membership.id == membership_id)
    if wanted == MembershipRole.STYLIST:
        query = query.add_columns(Stylist.id.label("stylist_id")).outerjoin(
            Stylist,
            and_(Stylist.tenant_id == Membership.tenant_id, Stylist.membership_id == Membership.id),
        )
    row = session.execute(query).first()
    if row is None:
        return None
    return ActiveMembership(
        row.id, row.tenant_id, row._mapping.get("stylist_id"), row.branch_id
    )
