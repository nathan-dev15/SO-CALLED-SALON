"""`/api/v1/admin` users, audit, reports, settings and salon status. Super Admin only."""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.api.services import get_limiter
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.rate_limit import ADMIN_REPORTS, RateLimiter
from app.core.schemas import ModuleData
from app.modules.admin import service
from app.modules.admin.schemas import SettingsUpdate, StatusChange, StatusChanged
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/admin")


def _admin(permission: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.{permission}"))]


@router.get("/users", dependencies=_admin("users.read"), response_model_exclude_none=True)
def users(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_users(actor, paging)


@router.get("/audit", dependencies=_admin("audit.read"), response_model_exclude_none=True)
def audit(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_audit(actor, paging)


@router.get("/reports", dependencies=_admin("reports.read"), response_model_exclude_none=True)
def reports(
    actor: Actor = Depends(get_actor), limiter: RateLimiter = Depends(get_limiter)
) -> ModuleData:
    limiter.count([(ADMIN_REPORTS, str(actor.principal.user_id))])
    return service.report(actor)


@router.get("/settings", dependencies=_admin("settings.read"), response_model_exclude_none=True)
def settings(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.read_settings(actor)


@router.patch(
    "/settings", dependencies=_admin("settings.write"), response_model_exclude_none=True
)
def update_settings(body: SettingsUpdate, actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.update_settings(actor, body.values.given())


@router.patch("/tenants/{tenant_id}/status", dependencies=_admin("tenants.write"))
def change_tenant_status(
    tenant_id: UUID, body: StatusChange, actor: Actor = Depends(get_actor)
) -> StatusChanged:
    return service.change_tenant_status(actor, tenant_id, body.status)
