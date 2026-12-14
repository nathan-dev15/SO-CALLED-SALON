"""`/api/v1/partner/categories` and `/services` (design 7.4)."""

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.core.errors import AppError
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.catalog import service
from app.modules.catalog.schemas import NewService, ServiceChanges
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/partner")


def _owner(permission: str):
    return [Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.{permission}"))]


@router.get(
    "/categories", dependencies=_owner("categories.read"), response_model_exclude_none=True
)
def categories(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_categories(actor, paging)


# The global list belongs to the Super Admin (design 7.4).
@router.post("/categories", dependencies=[Depends(allow(Role.TENANT_ADMIN))])
@router.patch("/categories", dependencies=[Depends(allow(Role.TENANT_ADMIN))])
def categories_are_read_only() -> None:
    raise AppError(403)


@router.get("/services", dependencies=_owner("services.read"), response_model_exclude_none=True)
def services(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_services(actor, paging)


@router.post(
    "/services",
    status_code=201,
    dependencies=_owner("services.write"),
    response_model_exclude_none=True,
)
def create_service(body: Create[NewService], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_service(actor, body.values)


@router.patch(
    "/services", dependencies=_owner("services.write"), response_model_exclude_none=True
)
def update_service(
    body: Update[ServiceChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_service(actor, body.id, body.values)
