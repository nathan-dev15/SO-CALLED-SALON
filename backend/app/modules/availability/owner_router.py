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
    BlockAdded,
    Check,
    Conflicts,
    DateRange,
    Day,
    HoursSaved,
    NewBlock,
    NewLeave,
    Preview,
    PreviewAnswer,
    Removed,
    Saved,
    SaveDateHours,
    SaveHours,
    SaveRules,
    SaveSettings,
    SettingsSaved,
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
def save_hours(stylist_id: UUID, body: SaveHours, actor: Actor = Depends(get_actor)) -> HoursSaved:
    return service.save_hours(actor, stylist_id, body)


@router.put("/{stylist_id}/date-hours", dependencies=_owner("write"))
def save_date_hours(
    stylist_id: UUID, body: SaveDateHours, actor: Actor = Depends(get_actor)
) -> HoursSaved:
    return service.save_date_hours(actor, stylist_id, body)


@router.post("/{stylist_id}/blocks", dependencies=_owner("write"))
def add_block(stylist_id: UUID, body: NewBlock, actor: Actor = Depends(get_actor)) -> BlockAdded:
    return service.add_block(actor, stylist_id, body)


@router.delete("/{stylist_id}/blocks/{group_id}", dependencies=_owner("write"))
def remove_block(
    stylist_id: UUID, group_id: UUID, actor: Actor = Depends(get_actor)
) -> Removed:
    return service.remove_block(actor, stylist_id, group_id)


@router.put("/{stylist_id}/rules", dependencies=_owner("write"))
def save_rules(stylist_id: UUID, body: SaveRules, actor: Actor = Depends(get_actor)) -> Saved:
    return service.save_rules(actor, stylist_id, body)


@router.put("/settings", dependencies=_owner("write"))
def save_settings(body: SaveSettings, actor: Actor = Depends(get_actor)) -> SettingsSaved:
    return service.save_settings(actor, body)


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
