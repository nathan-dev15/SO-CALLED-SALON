"""`/api/v1/partner/stylists` and `/api/v1/stylist/profile`."""

from fastapi import APIRouter, Depends, Request

from app.api.access import allow
from app.api.actor import get_actor
from app.api.services import get_services
from app.core.errors import AppError
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.identity.actor import Actor
from app.modules.staff import service
from app.modules.staff.schemas import NewStylist, ProfileChanges, StylistChanges

router = APIRouter(prefix="/api/v1")


def _owner(permission: str):
    return [Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.{permission}"))]


def _stylist(permission: str):
    return [Depends(allow(Role.STYLIST, permission=f"stylist.{permission}"))]


def get_stylists(request: Request) -> service.StylistService:
    services = get_services(request)
    if services is None or services.stylists is None:
        raise AppError(503)
    return services.stylists


@router.get(
    "/partner/stylists",
    dependencies=_owner("stylists.read"),
    response_model_exclude_none=True,
)
def stylists(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    team: service.StylistService = Depends(get_stylists),
) -> ModuleData:
    return team.list_stylists(actor, paging)


@router.post(
    "/partner/stylists",
    status_code=201,
    dependencies=_owner("stylists.write"),
    response_model_exclude_none=True,
)
def create_stylist(
    body: Create[NewStylist],
    actor: Actor = Depends(get_actor),
    team: service.StylistService = Depends(get_stylists),
) -> ModuleData:
    return team.create(actor, body.values)


@router.patch(
    "/partner/stylists",
    dependencies=_owner("stylists.write"),
    response_model_exclude_none=True,
)
def update_stylist(
    body: Update[StylistChanges],
    actor: Actor = Depends(get_actor),
    team: service.StylistService = Depends(get_stylists),
) -> ModuleData:
    return team.update(actor, body.id, body.values)


@router.get(
    "/stylist/profile",
    dependencies=_stylist("profile.read"),
    response_model_exclude_none=True,
)
def profile(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.get_profile(actor)


# A stylist has exactly one profile, so there is nothing to create.
@router.post("/stylist/profile", dependencies=_stylist("profile.write"))
def create_profile() -> None:
    raise AppError(409, message="The profile already exists")


@router.patch(
    "/stylist/profile",
    dependencies=_stylist("profile.write"),
    response_model_exclude_none=True,
)
def update_profile(
    body: Update[ProfileChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_profile(actor, body.id, body.values)
