"""`/api/v1/partner/availability`: the owner sets a stylist's weekly hours and leave."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.access import allow, reads_only
from app.api.actor import get_actor
from app.core.errors import AppError
from app.core.permissions import Role
from app.modules.availability import owner_service as service
from app.modules.availability.owner_schemas import (
    LEAVE_DAYS,
    Added,
    Availability,
    Check,
    Conflicts,
    DateRange,
    Day,
    NewLeave,
    Preview,
    PreviewAnswer,
    Removed,
    Saved,
    SaveHours,
)
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/partner/availability")


def _owner(permission: str):
    return [
        Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.working-hours.{permission}"))
    ]


@router.get("", dependencies=_owner("read"))
def availability(
    first: Annotated[Day, Query(alias="from")],
    last: Annotated[Day, Query(alias="to")],
    actor: Actor = Depends(get_actor),
) -> Availability:
    if last < first:
        raise AppError(422, message="`from` must not be after `to`")
    if (last - first).days >= LEAVE_DAYS:
        raise AppError(422, message=f"A range covers at most {LEAVE_DAYS} days")
    return service.overview(actor, first, last)


@router.put("/{stylist_id}/hours", dependencies=_owner("write"))
def save_hours(stylist_id: UUID, body: SaveHours, actor: Actor = Depends(get_actor)) -> Saved:
    return service.save_hours(actor, stylist_id, body)


@router.post("/{stylist_id}/leave", dependencies=_owner("write"))
def add_leave(stylist_id: UUID, body: NewLeave, actor: Actor = Depends(get_actor)) -> Added:
    return service.add_leave(actor, stylist_id, body)


@router.delete("/{stylist_id}/leave", dependencies=_owner("write"))
def remove_leave(
    stylist_id: UUID,
    first: Annotated[Day, Query(alias="from")],
    last: Annotated[Day, Query(alias="to")],
    actor: Actor = Depends(get_actor),
) -> Removed:
    period = DateRange.model_validate({"from": first, "to": last})
    return service.remove_leave(actor, stylist_id, period)


@router.post("/{stylist_id}/check", dependencies=_owner("read"))
@reads_only
def check(stylist_id: UUID, body: Check, actor: Actor = Depends(get_actor)) -> Conflicts:
    return service.check(actor, stylist_id, body)


@router.post("/{stylist_id}/preview", dependencies=_owner("read"))
@reads_only
def preview(
    stylist_id: UUID, body: Preview, actor: Actor = Depends(get_actor)
) -> PreviewAnswer:
    return service.preview(actor, stylist_id, body)
