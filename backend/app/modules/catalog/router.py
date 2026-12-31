"""`/api/v1/partner/categories` and `/services` (design 7.4)."""

from typing import Literal

from fastapi import APIRouter, Depends, Query, UploadFile
from fastapi.responses import Response

from app.api.access import allow
from app.api.actor import get_actor
from app.core.errors import AppError
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.schemas import Create, FilteredList, ModuleData, Update
from app.core.search import search_text
from app.modules.catalog import importer, service
from app.modules.catalog.repository import ServiceFilters
from app.modules.catalog.schemas import (
    CustomerGroup,
    ImportCheck,
    ImportResult,
    NewService,
    ServiceChanges,
    ServiceChoices,
)
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/partner")

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


async def _uploaded(file: UploadFile) -> bytes:
    """The file's bytes, read with a hard cap so an enormous upload cannot fill memory."""
    data = await file.read(importer.MAX_IMPORT_BYTES + 1)
    await file.close()
    return data


def _owner(permission: str):
    return [Depends(allow(Role.TENANT_ADMIN, permission=f"tenant_admin.{permission}"))]


@router.get(
    "/categories", dependencies=_owner("categories.read"), response_model_exclude_none=True
)
def categories(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_categories(actor, paging)


# The global list belongs to the Super Admin (design 7.4).
@router.post("/categories", dependencies=[Depends(allow(Role.TENANT_ADMIN))])
@router.patch("/categories", dependencies=[Depends(allow(Role.TENANT_ADMIN))])
def categories_are_read_only() -> None:
    raise AppError(403)


@router.get("/services", dependencies=_owner("services.read"), response_model_exclude_none=True)
def services(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
    status: Literal["active", "inactive"] | None = Query(None),
    category: str | None = Query(None, max_length=120),
    customer_group: CustomerGroup | None = Query(None),
    sort: Literal[
        "name", "category", "price", "duration", "customer_group", "stylists", "status", "recent"
    ] = Query("name"),
    desc: bool = Query(False),
) -> FilteredList:
    """Active and deactivated alike; each row carries `active`. `search` matches the name or
    the category."""
    filters = ServiceFilters(search, status, category, customer_group)
    return service.list_services(actor, paging, filters, sort, desc)


@router.get("/services/choices", dependencies=_owner("services.read"))
def service_choices(actor: Actor = Depends(get_actor)) -> ServiceChoices:
    return service.choices(actor)


@router.get("/services/template", dependencies=_owner("services.write"))
def services_template(actor: Actor = Depends(get_actor)) -> Response:
    """The blank Excel sheet to fill in and upload."""
    data = service.import_template(actor)
    return Response(
        content=data,
        media_type=XLSX,
        headers={"Content-Disposition": 'attachment; filename="services-template.xlsx"'},
    )


@router.post("/services/import/preview", dependencies=_owner("services.write"))
async def services_import_preview(
    file: UploadFile, actor: Actor = Depends(get_actor)
) -> ImportCheck:
    """Check an uploaded sheet; add nothing. Problems are listed by spreadsheet row."""
    return service.check_import(actor, await _uploaded(file))


@router.post("/services/import", status_code=201, dependencies=_owner("services.write"))
async def services_import(file: UploadFile, actor: Actor = Depends(get_actor)) -> ImportResult:
    """Add every row of a clean sheet, or none. 422 `import_has_problems` if any row is bad."""
    return service.commit_import(actor, await _uploaded(file))


@router.post(
    "/services",
    status_code=201,
    dependencies=_owner("services.write"),
    response_model_exclude_none=True,
)
def create_service(body: Create[NewService], actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.create_service(actor, body.values)


@router.patch(
    "/services", dependencies=_owner("services.write"), response_model_exclude_none=True
)
def update_service(
    body: Update[ServiceChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.update_service(actor, body.id, body.values)
