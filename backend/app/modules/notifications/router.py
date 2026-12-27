"""Super Admin's inbox: `/api/v1/admin/notifications`."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create
from app.modules.identity.actor import Actor
from app.modules.notifications import service
from app.modules.notifications.schemas import Inbox, ReadMark

router = APIRouter(prefix="/api/v1/admin")


def _admin(verb: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.notifications.{verb}"))]


@router.get("/notifications", dependencies=_admin("read"), response_model_exclude_none=True)
def notifications(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    state: Literal["unread", "read"] | None = Query(None),
    category: Literal["salons", "reviews"] | None = Query(None),
) -> Inbox:
    return service.inbox(actor, paging, state, category)


@router.post("/notifications/read", status_code=204, dependencies=_admin("write"))
def read_notifications(body: Create[ReadMark], actor: Actor = Depends(get_actor)) -> Response:
    service.mark_read(actor, body.values)
    return Response(status_code=204)
