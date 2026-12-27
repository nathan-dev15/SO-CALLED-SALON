"""Review moderation: `/api/v1/admin/reviews`."""

from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import FilteredList, ModuleData, Update
from app.core.search import search_text
from app.db.models.commercial import ReviewStatus
from app.modules.identity.actor import Actor
from app.modules.reviews import service
from app.modules.reviews.repository import ReviewFilters
from app.modules.reviews.schemas import ReviewChanges

router = APIRouter(prefix="/api/v1/admin")


def _admin(verb: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.reviews.{verb}"))]


@router.get("/reviews", dependencies=_admin("read"), response_model_exclude_none=True)
def reviews(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: ReviewStatus | None = Query(None),
    rating: Literal["1", "2", "3", "4", "5"] | None = Query(None),
    salon: str | None = Query(None, max_length=120),
    sort: Literal["recent", "rating", "salon", "customer", "status"] = Query("recent"),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the review's words, the customer's or the salon's name."""
    filters = ReviewFilters(search, status, rating, salon)
    return service.list_reviews(actor, paging, filters, sort, desc)


@router.patch("/reviews", dependencies=_admin("write"), response_model_exclude_none=True)
def moderate_review(
    body: Update[ReviewChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    """`hidden` hides a review and `visible` restores it."""
    return service.change_status(actor, body.id, body.values.status)
