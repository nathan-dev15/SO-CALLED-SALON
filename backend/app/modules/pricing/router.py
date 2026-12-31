"""`/api/v1/partner/stylist-pricing`: the owner's terms and daily limits of their stylists."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import FilteredList, ModuleData
from app.core.search import search_text
from app.modules.identity.actor import Actor
from app.modules.pricing import service
from app.modules.pricing.schemas import Capacity, CapacityList, LimitChange, TermsChange

router = APIRouter(prefix="/api/v1/partner/stylist-pricing")


def _owner(permission: str):
    return [
        Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.stylist-pricing.{permission}"))
    ]


@router.get("", dependencies=_owner("read"), response_model_exclude_none=True)
def terms(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    stylist_id: UUID | None = Query(None),
    sort: Literal["stylist", "service", "price", "duration", "buffer"] = Query("stylist"),
    desc: bool = Query(False),
) -> FilteredList:
    """One row for each active stylist and active service they perform."""
    return service.list_terms(actor, paging, search, stylist_id, sort, desc)


@router.get("/capacity", dependencies=_owner("read"))
def capacity(actor: Actor = Depends(get_actor)) -> CapacityList:
    return service.capacity(actor)


@router.put("/capacity/{stylist_id}", dependencies=_owner("write"))
def save_limit(
    stylist_id: UUID, body: LimitChange, actor: Actor = Depends(get_actor)
) -> Capacity:
    return service.save_limit(actor, stylist_id, body)


@router.put(
    "/{stylist_id}/{service_id}",
    dependencies=_owner("write"),
    response_model_exclude_none=True,
)
def save_terms(
    stylist_id: UUID, service_id: UUID, body: TermsChange, actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.save_terms(actor, stylist_id, service_id, body)


@router.delete(
    "/{stylist_id}/{service_id}",
    dependencies=_owner("write"),
    response_model_exclude_none=True,
)
def reset_terms(
    stylist_id: UUID,
    service_id: UUID,
    version: str = Query(max_length=64),
    actor: Actor = Depends(get_actor),
) -> ModuleData:
    return service.reset_terms(actor, stylist_id, service_id, version)
