"""`/api/v1/partner/branches`. The owner manages every branch; a branch only reads itself."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.api.services import get_services
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.modules.branches import service
from app.modules.branches.schemas import BranchChanges, NewBranch
from app.modules.identity.actor import Actor
from app.modules.uploads.service import UploadService

router = APIRouter(prefix="/api/v1/partner")

_READ = [
    Depends(allow(Role.TENANT_ADMIN, Role.BRANCH, permission="tenant_admin.branches.read"))
]
_WRITE = [Depends(allow(Role.TENANT_ADMIN, permission="tenant_admin.branches.write"))]


def logo_storage(request: Request) -> UploadService | None:
    """Only to give a logo its address, so a server without storage still lists branches."""
    services = get_services(request)
    return services.uploads if services else None


@router.get("/branches", dependencies=_READ, response_model_exclude_none=True)
def branches(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    city: str | None = Query(None, max_length=500),
    status: Literal["active", "inactive"] | None = None,
    uploads: UploadService | None = Depends(logo_storage),
) -> FilteredList:
    return service.list_branches(
        actor, paging, uploads, search=search, city=city, status=status
    )


@router.get("/branches/{branch_id}", dependencies=_READ, response_model_exclude_none=True)
def branch(
    branch_id: UUID,
    actor: Actor = Depends(get_actor),
    uploads: UploadService | None = Depends(logo_storage),
) -> ModuleData:
    return service.get_branch(actor, branch_id, uploads)


@router.post(
    "/branches", status_code=201, dependencies=_WRITE, response_model_exclude_none=True
)
def create_branch(
    body: Create[NewBranch],
    actor: Actor = Depends(get_actor),
    uploads: UploadService | None = Depends(logo_storage),
) -> ModuleData:
    return service.create_branch(actor, body.values, uploads)


@router.patch("/branches", dependencies=_WRITE, response_model_exclude_none=True)
def update_branch(
    body: Update[BranchChanges],
    actor: Actor = Depends(get_actor),
    uploads: UploadService | None = Depends(logo_storage),
) -> ModuleData:
    return service.update_branch(actor, body.id, body.values, uploads)


@router.delete("/branches/{branch_id}", status_code=204, dependencies=_WRITE)
def delete_branch(branch_id: UUID, actor: Actor = Depends(get_actor)) -> Response:
    service.delete_branch(actor, branch_id)
    return Response(status_code=204)
