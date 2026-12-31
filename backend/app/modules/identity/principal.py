from dataclasses import dataclass
from uuid import UUID

from app.core.permissions import Role


@dataclass(frozen=True)
class Principal:
    """The caller, built from the session record and never from the request."""

    user_id: UUID
    role: Role
    tenant_id: UUID | None = None
    mfa_verified: bool = False
    membership_id: UUID | None = None
    stylist_id: UUID | None = None
    branch_id: UUID | None = None
    display_name: str = ""
    must_change_password: bool = False  # a temporary password is still in place
