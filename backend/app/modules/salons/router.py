"""`/api/v1/partner/salon` and `/branches` (design 7.4)."""

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.core.errors import AppError
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.identity.actor import Actor
from app.modules.salons import service
from app.modules.salons.schemas import BranchChanges, NewBranch, SalonChanges

router = APIRouter(prefix="/api/v1/partner")


def _owner(permission: str):
    return [Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.{permission}"))]


@router.get("/salon", dependencies=_owner("salon.read"), response_model_exclude_none=True)
def salon(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.get_salon(actor)


@router.get(
    "/salon/categories", dependencies=_owner("salon.read"), response_model_exclude_none=True
)
def salon_categories(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.list_categories(actor)


# An owner has exactly one salon, so there is nothing to create.
@router.post("/salon", dependencies=_owner("salon.write"))
def create_salon() -> None:
    raise AppError(409, message="The salon already exists")


@router.patch("/salon", dependencies=_owner("salon.write"), response_model_exclude_none=True)
def update_salon(body: Update[SalonChanges], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.update_salon(actor, body.id, body.values)


@router.get("/branches", dependencies=_owner("branches.read"), response_model_exclude_none=True)
def branches(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_branches(actor, paging)


@router.post(
    "/branches",
    status_code=201,
    dependencies=_owner("branches.write"),
    response_model_exclude_none=True,
)
def create_branch(body: Create[NewBranch], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_branch(actor, body.values)


@router.patch(
    "/branches", dependencies=_owner("branches.write"), response_model_exclude_none=True
)
def update_branch(
    body: Update[BranchChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_branch(actor, body.id, body.values)
