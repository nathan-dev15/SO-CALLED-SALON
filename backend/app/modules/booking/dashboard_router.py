"""Owner dashboard, stylist dashboard, appointment status update, and customer list (S5-T2)."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.api.access import allow
from app.api.scope import CallerDatabase, caller_database
from app.core.permissions import Role
from app.modules.booking import dashboard_repository as repo
from app.modules.booking.dashboard_schemas import (
    AdminDashboard,
    CustomerRow,
    OwnerDashboard,
    StatusUpdate,
    StylistDashboard,
)
from app.modules.identity.principal import Principal

_ALLOWED_STATUSES = frozenset({"completed", "no_show"})

owner_dashboard_router = APIRouter(prefix="/api/v1/partner")
stylist_dashboard_router = APIRouter(prefix="/api/v1/stylist")
admin_dashboard_router = APIRouter(prefix="/api/v1/admin")

_owner = allow(Role.TENANT_ADMIN)
_stylist = allow(Role.STYLIST)
# The admin app checks `super_admin.dashboard.read` before it shows the screen; the route
# states the same permission, as every other admin route does.
_admin = allow(Role.SUPER_ADMIN, permission="super_admin.dashboard.read")


@owner_dashboard_router.get(
    "/dashboard",
    dependencies=[Depends(_owner)],
)
def get_owner_dashboard(
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_owner),
) -> OwnerDashboard:
    with db.transaction() as session:
        data = repo.owner_dashboard(session, principal.tenant_id)  # type: ignore[arg-type]
    return OwnerDashboard(**data)


@owner_dashboard_router.patch(
    "/appointments/{appointment_id}/status",
    dependencies=[Depends(_owner)],
)
def update_appointment_status(
    appointment_id: UUID,
    body: StatusUpdate,
    db: CallerDatabase = Depends(caller_database),
) -> dict[str, str]:
    if body.status not in _ALLOWED_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"status must be one of {sorted(_ALLOWED_STATUSES)}",
        )
    with db.transaction() as session:
        updated = repo.update_appointment_status(session, appointment_id, body.status)
    if not updated:
        raise HTTPException(
            status_code=409,
            detail="Appointment not found, not yet finished, or not in confirmed state",
        )
    return {"status": body.status}


@owner_dashboard_router.get(
    "/customers",
    dependencies=[Depends(_owner)],
)
def list_owner_customers(
    limit: int = 50,
    offset: int = 0,
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_owner),
) -> list[CustomerRow]:
    with db.transaction() as session:
        rows = repo.list_owner_customers(
            session,
            principal.tenant_id,  # type: ignore[arg-type]
            limit=max(1, min(limit, 200)),
            offset=max(0, offset),
        )
    return [CustomerRow(**r) for r in rows]


@stylist_dashboard_router.get(
    "/dashboard",
    dependencies=[Depends(_stylist)],
)
def get_stylist_dashboard(
    db: CallerDatabase = Depends(caller_database),
    principal: Principal = Depends(_stylist),
) -> StylistDashboard:
    with db.transaction() as session:
        data = repo.stylist_dashboard(session, principal.stylist_id)  # type: ignore[arg-type]
    return StylistDashboard(**data)


@admin_dashboard_router.get(
    "/dashboard",
    dependencies=[Depends(_admin)],
)
def get_admin_dashboard(
    db: CallerDatabase = Depends(caller_database),
) -> AdminDashboard:
    with db.transaction() as session:
        data = repo.admin_dashboard(session)
    return AdminDashboard(**data)
