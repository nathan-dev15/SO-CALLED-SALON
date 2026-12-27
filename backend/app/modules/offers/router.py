"""Platform offers and promotions: `/api/v1/admin/offers`."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.db.models.marketing import OfferStatus
from app.modules.identity.actor import Actor
from app.modules.offers import service
from app.modules.offers.repository import OfferFilters
from app.modules.offers.schemas import NewOffer, OfferChanges

router = APIRouter(prefix="/api/v1/admin")

_read = [Depends(allow(Role.SUPER_ADMIN, permission="super_admin.offers.read"))]
_write = [Depends(allow(Role.SUPER_ADMIN, permission="super_admin.offers.write"))]


@router.get("/offers", dependencies=_read, response_model_exclude_none=True)
def offers(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: OfferStatus | None = Query(None),
    sort: Literal["recent", "name", "eligibility", "benefit", "status"] = Query("recent"),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the name or the eligibility, ignoring case."""
    return service.list_offers(actor, paging, OfferFilters(search, status), sort, desc)


@router.post(
    "/offers", status_code=201, dependencies=_write, response_model_exclude_none=True
)
def create_offer(body: Create[NewOffer], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_offer(actor, body.values)


@router.patch("/offers", dependencies=_write, response_model_exclude_none=True)
def update_offer(
    body: Update[OfferChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_offer(actor, body.id, body.values)


@router.delete("/offers/{offer_id}", status_code=204, dependencies=_write)
def delete_offer(offer_id: UUID, actor: Actor = Depends(get_actor)) -> Response:
    """Drafts only; anything that has been active stays on record."""
    service.delete_offer(actor, offer_id)
    return Response(status_code=204)
