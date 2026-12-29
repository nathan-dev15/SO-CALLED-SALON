"""GST service codes the Super Admin keeps: `/api/v1/admin/gst-codes`. Configuration only."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.gst import service
from app.modules.gst.schemas import GstCodePatch, GstCodeValues
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/admin")

_READ = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.gst_codes.read"))
_WRITE = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.gst_codes.write"))


@router.get("/gst-codes", dependencies=[_READ], response_model_exclude_none=True)
def gst_codes(
    actor: Actor = Depends(get_actor),
    used_for: Literal["salon_service", "platform_fee"] | None = Query(None),
    active: bool | None = Query(None),
) -> ModuleData:
    """Active and retired alike unless `active` is given; `used_for` keeps one kind."""
    return service.list_codes(actor, used_for=used_for, active=active)


@router.post("/gst-codes", status_code=201, dependencies=[_WRITE])
def create_code(body: Create[GstCodeValues], actor: Actor = Depends(get_actor)) -> dict:
    return service.create_code(actor, body.values)


@router.patch("/gst-codes", dependencies=[_WRITE], response_model_exclude_none=True)
def update_code(body: Update[GstCodePatch], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.update_code(actor, body.id, body.values)


@router.delete("/gst-codes/{code_id}", status_code=204, dependencies=[_WRITE])
def delete_code(code_id: UUID, actor: Actor = Depends(get_actor)) -> None:
    service.delete_code(actor, code_id)
