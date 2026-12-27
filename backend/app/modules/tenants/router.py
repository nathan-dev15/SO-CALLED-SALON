"""`/api/v1/admin/tenants` (design 7.6 and 8). Admin audience only, checked by the session."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.api.services import get_services
from app.core.errors import AppError
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.modules.identity.actor import Actor
from app.modules.identity.email_codes import EmailCodes
from app.modules.identity.schemas import Accepted
from app.modules.tenants import service
from app.modules.tenants.repository import TenantFilters
from app.modules.tenants.schemas import (
    Created,
    EmailCodeCheck,
    EmailCodeRequest,
    NewTenant,
    OwnerInvite,
    PinCode,
    TenantAccess,
    TenantChanges,
    TenantSort,
    TenantStatus,
)

router = APIRouter(prefix="/api/v1/admin")


def _admin(permission: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.{permission}"))]


def get_onboarding(request: Request) -> service.Onboarding:
    services = get_services(request)
    if services is None or services.onboarding is None:
        raise AppError(503)
    return services.onboarding


def get_email_codes(request: Request) -> EmailCodes:
    services = get_services(request)
    if services is None or services.email_codes is None:
        raise AppError(503)
    return services.email_codes


@router.post("/tenants/email-code", status_code=201, dependencies=_admin("tenants.write"))
def send_email_code(
    body: Create[EmailCodeRequest],
    actor: Actor = Depends(get_actor),
    codes: EmailCodes = Depends(get_email_codes),
) -> Created:
    """Emails a code to a business owner. 409 when the address already works at a business."""
    code_id = codes.request(
        actor.principal.user_id, email=body.values.owner_email, name=body.values.owner_name
    )
    return Created(id=str(code_id))


@router.post(
    "/tenants/email-code/{code_id}/verify",
    status_code=204,
    dependencies=_admin("tenants.write"),
)
def verify_email_code(
    code_id: UUID,
    body: Create[EmailCodeCheck],
    actor: Actor = Depends(get_actor),
    codes: EmailCodes = Depends(get_email_codes),
) -> Response:
    codes.verify(actor.principal.user_id, code_id, body.values.code)
    return Response(status_code=204)


@router.get("/tenants", dependencies=_admin("tenants.read"), response_model_exclude_none=True)
def tenants(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: list[TenantStatus] = Query([]),
    city: list[str] = Query([], max_length=100),
    plan: str | None = Query(None, max_length=120),
    invite: OwnerInvite | None = Query(None),
    pin: PinCode | None = Query(None),
    sort: TenantSort = Query(TenantSort.RECENT),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the salon name, owner email, area, city or the start of the salon id.
    `status` and `city` may repeat; `plan` is a plan name, empty for salons with no plan.
    Everything is applied in SQL, so paging stays correct."""
    filters = TenantFilters(search, tuple(status), tuple(city), plan, invite, pin)
    return service.list_tenants(actor, paging, filters, sort, desc)


@router.post("/tenants", status_code=201, dependencies=_admin("tenants.write"))
def create_tenant(
    body: Create[NewTenant],
    response: Response,
    actor: Actor = Depends(get_actor),
    onboarding: service.Onboarding = Depends(get_onboarding),
) -> TenantAccess:
    """The answer holds the owner's temporary password, so nothing may keep a copy."""
    response.headers["Cache-Control"] = "no-store"
    return onboarding.create_tenant(actor, body.values)


@router.post("/tenants/{tenant_id}/temporary-password", dependencies=_admin("tenants.write"))
def new_temporary_password(
    tenant_id: UUID,
    response: Response,
    actor: Actor = Depends(get_actor),
    onboarding: service.Onboarding = Depends(get_onboarding),
) -> TenantAccess:
    response.headers["Cache-Control"] = "no-store"
    return onboarding.new_temporary_password(actor, tenant_id)


@router.post(
    "/tenants/{tenant_id}/invite", status_code=202, dependencies=_admin("tenants.write")
)
def resend_invitation(
    tenant_id: UUID,
    actor: Actor = Depends(get_actor),
    onboarding: service.Onboarding = Depends(get_onboarding),
) -> Accepted:
    onboarding.resend_invitation(actor, tenant_id)
    return Accepted()


@router.patch(
    "/tenants", dependencies=_admin("tenants.write"), response_model_exclude_none=True
)
def update_tenant(
    body: Update[TenantChanges],
    actor: Actor = Depends(get_actor),
    onboarding: service.Onboarding = Depends(get_onboarding),
) -> ModuleData:
    return onboarding.update_tenant(actor, body.id, body.values)
