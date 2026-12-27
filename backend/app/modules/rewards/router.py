"""Reward policy: `/api/v1/admin/rewards`."""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.identity.actor import Actor
from app.modules.rewards import service
from app.modules.rewards.schemas import RewardPolicyPatch, RewardPolicyValues

router = APIRouter(prefix="/api/v1/admin")

_READ = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.rewards.read"))
_WRITE = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.rewards.write"))


@router.get("/rewards", dependencies=[_READ], response_model_exclude_none=True)
def list_policies(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.list_versions(actor, service.REWARD_POLICY)


@router.post(
    "/rewards", status_code=201, dependencies=[_WRITE], response_model_exclude_none=True
)
def create_policy(
    body: Create[RewardPolicyValues], actor: Actor = Depends(get_actor)
) -> ModuleData:
    """Always saved as a draft."""
    return service.create(actor, service.REWARD_POLICY, body.values.model_dump())


@router.patch("/rewards", dependencies=[_WRITE], response_model_exclude_none=True)
def update_policy(body: Update[RewardPolicyPatch], actor: Actor = Depends(get_actor)) -> ModuleData:
    """Drafts only."""
    return service.update(actor, service.REWARD_POLICY, body.id, body.values.given())


@router.post(
    "/rewards/{version_id}/activate", dependencies=[_WRITE], response_model_exclude_none=True
)
def activate_policy(version_id: UUID, actor: Actor = Depends(get_actor)) -> ModuleData:
    """Retires the previously active one in the same transaction."""
    return service.activate(actor, service.REWARD_POLICY, version_id)


@router.delete("/rewards/{version_id}", status_code=204, dependencies=[_WRITE])
def delete_policy(version_id: UUID, actor: Actor = Depends(get_actor)) -> None:
    """Drafts only."""
    service.delete(actor, service.REWARD_POLICY, version_id)
