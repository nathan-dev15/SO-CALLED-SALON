"""Business types of tenants: `/api/v1/admin/tenant-categories`."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.modules.identity.actor import Actor
from app.modules.tenant_categories import service
from app.modules.tenant_categories.repository import CategoryFilters
from app.modules.tenant_categories.schemas import CategoryPatch, CategoryValues

router = APIRouter(prefix="/api/v1/admin")
_PATH = "/tenant-categories"


def _admin(verb: str):
    permission = f"super_admin.tenant_categories.{verb}"
    return [Depends(allow(Role.SUPER_ADMIN, permission=permission))]


@router.get(_PATH, dependencies=_admin("read"), response_model_exclude_none=True)
def categories(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: Literal["active", "inactive"] | None = Query(None),
    sort: Literal["order", "name", "tenants", "status"] = Query("order"),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the name, ignoring case."""
    filters = CategoryFilters(search, status)
    return service.list_categories(actor, paging, filters, sort, desc)


@router.post(
    _PATH, status_code=201, dependencies=_admin("write"), response_model_exclude_none=True
)
def create_category(
    body: Create[CategoryValues], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.create_category(actor, body.values)


@router.patch(_PATH, dependencies=_admin("write"), response_model_exclude_none=True)
def update_category(
    body: Update[CategoryPatch], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.patch_category(actor, body.id, body.values)


@router.delete(f"{_PATH}/{{category_id}}", status_code=204, dependencies=_admin("write"))
def delete_category(category_id: UUID, actor: Actor = Depends(get_actor)) -> Response:
    service.delete_category(actor, category_id)
    return Response(status_code=204)
