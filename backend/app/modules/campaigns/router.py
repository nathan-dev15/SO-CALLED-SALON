"""Growth and campaign drafts: `/api/v1/admin/campaigns`."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.db.models.commercial import CampaignKind
from app.modules.campaigns import service
from app.modules.campaigns.repository import DraftFilters
from app.modules.campaigns.schemas import Draft
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/admin")


def _admin(verb: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.campaigns.{verb}"))]


@router.get("/campaigns", dependencies=_admin("read"), response_model_exclude_none=True)
def campaigns(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    kind: CampaignKind | None = Query(None),
    sort: Literal["recent", "name", "kind"] = Query("recent"),
    desc: bool = Query(False),
) -> FilteredList:
    """`search` matches the draft's name, ignoring case."""
    return service.list_drafts(actor, paging, DraftFilters(search, kind), sort, desc)


@router.post(
    "/campaigns",
    status_code=201,
    dependencies=_admin("write"),
    response_model_exclude_none=True,
)
def create_campaign(body: Create[Draft], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_draft(actor, body.values)


@router.patch("/campaigns", dependencies=_admin("write"), response_model_exclude_none=True)
def update_campaign(body: Update[Draft], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.update_draft(actor, body.id, body.values)


@router.delete("/campaigns/{draft_id}", status_code=204, dependencies=_admin("write"))
def delete_campaign(draft_id: UUID, actor: Actor = Depends(get_actor)) -> Response:
    service.delete_draft(actor, draft_id)
    return Response(status_code=204)
