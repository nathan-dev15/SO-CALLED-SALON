"""Customer membership plans: `/api/v1/admin/memberships`."""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.identity.actor import Actor
from app.modules.memberships.schemas import MembershipPlanPatch, MembershipPlanValues
from app.modules.memberships.service import MEMBERSHIP_PLAN
from app.modules.rewards import service

router = APIRouter(prefix="/api/v1/admin")

_READ = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.memberships.read"))
_WRITE = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.memberships.write"))


@router.get("/memberships", dependencies=[_READ], response_model_exclude_none=True)
def list_plans(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.list_versions(actor, MEMBERSHIP_PLAN)


@router.post(
    "/memberships", status_code=201, dependencies=[_WRITE], response_model_exclude_none=True
)
def create_plan(
    body: Create[MembershipPlanValues], actor: Actor = Depends(get_actor)
) -> ModuleData:
    """Always saved as a draft."""
    return service.create(actor, MEMBERSHIP_PLAN, body.values.model_dump())


@router.patch("/memberships", dependencies=[_WRITE], response_model_exclude_none=True)
def update_plan(body: Update[MembershipPlanPatch], actor: Actor = Depends(get_actor)) -> ModuleData:
    """Drafts only."""
    return service.update(actor, MEMBERSHIP_PLAN, body.id, body.values.given())


@router.post(
    "/memberships/{version_id}/activate", dependencies=[_WRITE], response_model_exclude_none=True
)
def activate_plan(version_id: UUID, actor: Actor = Depends(get_actor)) -> ModuleData:
    """Retires the previously active one in the same transaction."""
    return service.activate(actor, MEMBERSHIP_PLAN, version_id)


@router.delete("/memberships/{version_id}", status_code=204, dependencies=[_WRITE])
def delete_plan(version_id: UUID, actor: Actor = Depends(get_actor)) -> None:
    """Drafts only."""
    service.delete(actor, MEMBERSHIP_PLAN, version_id)
