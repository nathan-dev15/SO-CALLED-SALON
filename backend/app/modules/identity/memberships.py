"""Where owner and stylist scope comes from."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.permissions import Role
from app.db.membership import find_active_membership

STAFF_ROLES = frozenset({Role.TENANT_ADMIN, Role.STYLIST, Role.BRANCH})


@dataclass(frozen=True)
class Membership:
    membership_id: UUID
    tenant_id: UUID
    stylist_id: UUID | None = None  # required for a stylist
    branch_id: UUID | None = None  # required for a branch login


class MembershipDirectory(Protocol):
    def find_active(
        self,
        session: Session,
        user_id: UUID,
        role: Role,
        membership_id: UUID | None = None,
    ) -> Membership | None:
        """The user's active membership with that role, or the given one if still active.

        `session` is a transaction running as `salon_auth`.
        """


class DatabaseMemberships:
    """Reads `salon.memberships`, with the stylist record id for a stylist."""

    def find_active(
        self,
        session: Session,
        user_id: UUID,
        role: Role,
        membership_id: UUID | None = None,
    ) -> Membership | None:
        found = find_active_membership(session, user_id, role, membership_id)
        return found and Membership(
            found.membership_id, found.tenant_id, found.stylist_id, found.branch_id
        )
