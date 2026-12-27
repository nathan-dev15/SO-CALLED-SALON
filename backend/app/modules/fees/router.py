"""Platform fee slabs and the launch waiver: `/api/v1/admin/fees`."""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.fees import service
from app.modules.fees.schemas import FeePolicy, SlabPatch, SlabValues, WaiverValues
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/admin")

_READ = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.fees.read"))
_WRITE = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.fees.write"))


@router.get("/fees", dependencies=[_READ], response_model_exclude_none=True)
def fee_policy(actor: Actor = Depends(get_actor)) -> FeePolicy:
    return service.policy(actor)


@router.post("/fees", status_code=201, dependencies=[_WRITE])
def create_slab(body: Create[SlabValues], actor: Actor = Depends(get_actor)) -> dict:
    return service.create_slab(actor, body.values)


@router.patch("/fees", dependencies=[_WRITE], response_model_exclude_none=True)
def patch_slab(body: Update[SlabPatch], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.patch_slab(actor, body.id, body.values)


@router.patch("/fees/waiver", status_code=204, dependencies=[_WRITE])
def set_waiver(body: Create[WaiverValues], actor: Actor = Depends(get_actor)) -> None:
    service.set_waiver(actor, body.values.launch_waiver)


@router.delete("/fees/{slab_id}", status_code=204, dependencies=[_WRITE])
def delete_slab(slab_id: UUID, actor: Actor = Depends(get_actor)) -> None:
    service.delete_slab(actor, slab_id)
