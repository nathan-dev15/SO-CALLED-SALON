"""Menu entries of the portals: `/api/v1/admin/menus`."""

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
from app.modules.menus import service
from app.modules.menus.repository import MenuFilters
from app.modules.menus.schemas import MenuPatch, MenuValues, Portal

router = APIRouter(prefix="/api/v1/admin")


def _admin(verb: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.menus.{verb}"))]


@router.get("/menus", dependencies=_admin("read"), response_model_exclude_none=True)
def menus(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    portal: Portal | None = Query(None),
    status: Literal["active", "hidden"] | None = Query(None),
    sort: Literal["order", "label", "portal", "route"] = Query("order"),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the label or the route, ignoring case."""
    filters = MenuFilters(search, portal, status)
    return service.list_items(actor, paging, filters, sort, desc)


@router.post(
    "/menus", status_code=201, dependencies=_admin("write"), response_model_exclude_none=True
)
def create_menu(body: Create[MenuValues], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_item(actor, body.values)


@router.patch("/menus", dependencies=_admin("write"), response_model_exclude_none=True)
def update_menu(body: Update[MenuPatch], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.patch_item(actor, body.id, body.values)


@router.delete("/menus/{item_id}", status_code=204, dependencies=_admin("write"))
def delete_menu(item_id: UUID, actor: Actor = Depends(get_actor)) -> Response:
    service.delete_item(actor, item_id)
    return Response(status_code=204)
