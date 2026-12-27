"""Salon service offer moderation: `/api/v1/admin/salon-offers`."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import FilteredList, ModuleData, Update
from app.core.search import search_text
from app.modules.identity.actor import Actor
from app.modules.salon_offers import service
from app.modules.salon_offers.repository import OfferFilters
from app.modules.salon_offers.schemas import Moderation

router = APIRouter(prefix="/api/v1/admin")


def _admin(verb: str):
    permission = f"super_admin.salon_offers.{verb}"
    return [Depends(allow(Role.SUPER_ADMIN, permission=permission))]


@router.get(
    "/salon-offers", dependencies=_admin("read"), response_model_exclude_none=True
)
def salon_offers(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: Literal["draft", "active", "paused", "blocked"] | None = Query(None),
    salon: str | None = Query(None, max_length=120),
    validity: Literal["running", "upcoming", "expired"] | None = Query(None),
    sort: Literal["recent", "name", "salon", "price", "validity", "status"] = Query("recent"),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the offer's or the salon's name, ignoring case."""
    filters = OfferFilters(search, status, salon, validity)
    return service.list_offers(actor, paging, filters, sort, desc)


@router.patch(
    "/salon-offers", dependencies=_admin("write"), response_model_exclude_none=True
)
def moderate_salon_offer(
    body: Update[Moderation], actor: Actor = Depends(get_actor)
) -> ModuleData:
    """Block or unblock. A salon's offer is never created, edited or deleted here."""
    return service.moderate(actor, body.id, body.values.moderation)
