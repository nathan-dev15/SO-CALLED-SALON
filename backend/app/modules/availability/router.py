"""Owner `working-hours` and `holidays`, stylist `availability` (design 7.4 and 7.5)."""

from fastapi import APIRouter, Depends

from app.api.access import allow
from app.api.actor import get_actor
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.availability import service
from app.modules.availability.schemas import (
    HolidayChanges,
    HoursChanges,
    NewHoliday,
    NewHours,
)
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1")


def _owner(permission: str):
    return [Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.{permission}"))]


def _stylist(permission: str):
    return [Depends(allow(Role.STYLIST, permission=f"stylist.{permission}"))]


@router.get(
    "/partner/working-hours",
    dependencies=_owner("working-hours.read"),
    response_model_exclude_none=True,
)
def working_hours(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_hours(actor, paging)


@router.post(
    "/partner/working-hours",
    status_code=201,
    dependencies=_owner("working-hours.write"),
    response_model_exclude_none=True,
)
def create_working_hours(
    body: Create[NewHours], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.create_hours(actor, body.values)


@router.patch(
    "/partner/working-hours",
    dependencies=_owner("working-hours.write"),
    response_model_exclude_none=True,
)
def update_working_hours(
    body: Update[HoursChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_hours(actor, body.id, body.values)


@router.get(
    "/stylist/availability",
    dependencies=_stylist("availability.read"),
    response_model_exclude_none=True,
)
def availability(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_hours(actor, paging)


@router.post(
    "/stylist/availability",
    status_code=201,
    dependencies=_stylist("availability.write"),
    response_model_exclude_none=True,
)
def create_availability(
    body: Create[NewHours], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.create_hours(actor, body.values)


@router.patch(
    "/stylist/availability",
    dependencies=_stylist("availability.write"),
    response_model_exclude_none=True,
)
def update_availability(
    body: Update[HoursChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_hours(actor, body.id, body.values)


@router.get(
    "/partner/holidays",
    dependencies=_owner("holidays.read"),
    response_model_exclude_none=True,
)
def holidays(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_holidays(actor, paging)


@router.post(
    "/partner/holidays",
    status_code=201,
    dependencies=_owner("holidays.write"),
    response_model_exclude_none=True,
)
def create_holiday(body: Create[NewHoliday], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_holiday(actor, body.values)


@router.patch(
    "/partner/holidays",
    dependencies=_owner("holidays.write"),
    response_model_exclude_none=True,
)
def update_holiday(
    body: Update[HolidayChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_holiday(actor, body.id, body.values)
