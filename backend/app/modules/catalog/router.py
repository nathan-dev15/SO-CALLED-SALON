"""`/api/v1/partner/categories` and `/services` (design 7.4)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.access import allow
from app.api.actor import get_actor
from app.core.errors import AppError
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.modules.catalog import service
from app.modules.catalog.repository import ServiceFilters
from app.modules.catalog.schemas import (
    CustomerGroup,
    NewService,
    ServiceChanges,
    ServiceChoices,
)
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
def services(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: Literal["active", "inactive"] | None = Query(None),
    category: str | None = Query(None, max_length=120),
    customer_group: CustomerGroup | None = Query(None),
    sort: Literal[
        "name", "category", "price", "duration", "customer_group", "stylists", "status", "recent"
    ] = Query("name"),
    desc: bool = Query(False),
) -> FilteredList:
    """Active and deactivated alike; each row carries `active`. `search` matches the name or
    the category."""
    filters = ServiceFilters(search, status, category, customer_group)
    return service.list_services(actor, paging, filters, sort, desc)


@router.get("/services/choices", dependencies=_owner("services.read"))
def service_choices(actor: Actor = Depends(get_actor)) -> ServiceChoices:
    return service.choices(actor)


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
