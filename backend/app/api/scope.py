"""Tenant and stylist context for the caller's database work (design 6, T1 and T4).

    @router.get("/salon")
    def salon(
        principal: Principal = Depends(allow(Role.TENANT_ADMIN, permission=...)),
        db: CallerDatabase = Depends(caller_database),
    ):
        with db.transaction() as session:  # role and context already set
            ...

The database role and the scope come from the session record only.
"""

from contextlib import AbstractContextManager
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.api.access import current_principal
from app.api.services import get_services
from app.core.errors import AppError
from app.core.permissions import Role
from app.db.roles import DbRole
from app.db.session import Database, Scope
from app.modules.identity.principal import Principal

DATABASE_ROLES = {
    Role.CUSTOMER: DbRole.CUSTOMER,
    Role.TENANT_ADMIN: DbRole.TENANT,
    Role.STYLIST: DbRole.STYLIST,
    Role.BRANCH: DbRole.BRANCH,
    Role.SUPER_ADMIN: DbRole.PLATFORM,
}


def scope_of(principal: Principal) -> Scope:
    """403 rather than a partial scope when a staff session lacks its tenant, stylist or branch."""
    staff = principal.role in (Role.TENANT_ADMIN, Role.STYLIST, Role.BRANCH)
    stylist = principal.role is Role.STYLIST
    branch = principal.role is Role.BRANCH
    if (
        (staff and principal.tenant_id is None)
        or (stylist and principal.stylist_id is None)
        or (branch and principal.branch_id is None)
    ):
        raise AppError(403)
    return Scope(
        user_id=principal.user_id,
        tenant_id=principal.tenant_id if staff else None,
        stylist_id=principal.stylist_id if stylist else None,
        branch_id=principal.branch_id if branch else None,
    )


@dataclass(frozen=True)
class CallerDatabase:
    database: Database
    role: DbRole
    scope: Scope

    def transaction(self) -> AbstractContextManager[Session]:
        return self.database.transaction(self.role, self.scope)


def caller_database(
    request: Request, principal: Principal = Depends(current_principal)
) -> CallerDatabase:
    scope = scope_of(principal)
    services = get_services(request)
    database = None
    if services:
        database = services.admin if principal.role is Role.SUPER_ADMIN else services.api
    if database is None:
        raise AppError(503)
    return CallerDatabase(database, DATABASE_ROLES[principal.role], scope)
