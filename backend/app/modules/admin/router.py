"""`/api/v1/admin` categories, users, audit, reports, settings and the platform lists.

Super Admin only: every route declares `allow(Role.SUPER_ADMIN, permission=...)`, and the
reads run as `salon_platform` under their own row-security policies.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.access import allow
from app.api.actor import get_actor
from app.api.services import get_limiter
from app.core.paging import Page, page
from app.core.permissions import Role
from app.core.rate_limit import ADMIN_REPORTS, RateLimiter
from app.core.schemas import Create, ModuleData, Update
from app.core.search import MAX_SEARCH, search_text
from app.modules.admin import service
from app.modules.admin.schemas import (
    AppointmentStatusFilter,
    CategoryChanges,
    DateRange,
    NewCategory,
    SettingsUpdate,
    StatusChange,
    StatusChanged,
    date_range,
)
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/admin")


def _admin(permission: str):
    return [Depends(allow(Role.SUPER_ADMIN, permission=f"super_admin.{permission}"))]


# ── Global categories ─────────────────────────────────────────────────────


@router.get(
    "/categories", dependencies=_admin("categories.read"), response_model_exclude_none=True
)
def categories(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    """Active and retired alike; each row carries `active`."""
    return service.list_categories(actor, paging)


@router.post(
    "/categories",
    status_code=201,
    dependencies=_admin("categories.write"),
    response_model_exclude_none=True,
)
def create_category(
    body: Create[NewCategory], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.create_category(actor, body.values)


@router.patch(
    "/categories", dependencies=_admin("categories.write"), response_model_exclude_none=True
)
def update_category(
    body: Update[CategoryChanges], actor: Actor = Depends(get_actor)
) -> ModuleData:
    """`active: false` retires a category. There is no delete: services point at it."""
    return service.update_category(actor, body.id, body.values)


# ── Accounts, audit and reports ───────────────────────────────────────────


@router.get("/users", dependencies=_admin("users.read"), response_model_exclude_none=True)
def users(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    search: str | None = Depends(search_text),
) -> ModuleData:
    """`search` matches the name or the email address, ignoring case."""
    return service.list_users(actor, paging, search)


@router.get("/audit", dependencies=_admin("audit.read"), response_model_exclude_none=True)
def audit(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    when: DateRange = Depends(date_range),
    action: str | None = Query(None, max_length=MAX_SEARCH),
    actor_name: str | None = Query(None, alias="actor", max_length=MAX_SEARCH),
    tenant_id: UUID | None = Query(None, alias="salon"),
) -> ModuleData:
    """`action` and `actor` are "contains" matches; `from` and `to` are India dates;
    `salon` keeps one salon's events."""
    return service.list_audit(
        actor, paging, action=action, who=actor_name, when=when, salon_id=tenant_id
    )


@router.get("/reports", dependencies=_admin("reports.read"), response_model_exclude_none=True)
def reports(
    actor: Actor = Depends(get_actor),
    limiter: RateLimiter = Depends(get_limiter),
    when: DateRange = Depends(date_range),
) -> ModuleData:
    """One row per India day. Without `from` and `to`, the 30 days ending today."""
    limiter.count([(ADMIN_REPORTS, str(actor.principal.user_id))])
    return service.report(actor, when)


@router.get("/reports/export", dependencies=_admin("reports.read"))
def export_reports(
    actor: Actor = Depends(get_actor),
    limiter: RateLimiter = Depends(get_limiter),
    when: DateRange = Depends(date_range),
) -> Response:
    """The same rows as `/reports`, as a CSV attachment."""
    limiter.count([(ADMIN_REPORTS, str(actor.principal.user_id))])
    body, filename = service.report_csv(actor, when)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/settings", dependencies=_admin("settings.read"), response_model_exclude_none=True)
def settings(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.read_settings(actor)


@router.patch(
    "/settings", dependencies=_admin("settings.write"), response_model_exclude_none=True
)
def update_settings(body: SettingsUpdate, actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.update_settings(actor, body.values.given())


@router.patch("/tenants/{tenant_id}/status", dependencies=_admin("tenants.write"))
def change_tenant_status(
    tenant_id: UUID, body: StatusChange, actor: Actor = Depends(get_actor)
) -> StatusChanged:
    return service.change_tenant_status(actor, tenant_id, body.status)


# ── Read-only platform lists ──────────────────────────────────────────────
#
# These four reuse the permissions of the screens whose data they are: salon-side data under
# `tenants.read`, account-side data under `users.read`. New permission names would have to be
# added to the admin app's config.ts first (tests/unit/test_permissions.py checks that every
# granted name exists there), and that file belongs to the frontend task.


@router.get("/stylists", dependencies=_admin("tenants.read"), response_model_exclude_none=True)
def stylists(actor: Actor = Depends(get_actor), paging: Page = Depends(page)) -> ModuleData:
    return service.list_stylists(actor, paging)


@router.get(
    "/appointments", dependencies=_admin("tenants.read"), response_model_exclude_none=True
)
def appointments(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    when: DateRange = Depends(date_range),
    salon_id: UUID | None = Query(None, alias="salon"),
    status: AppointmentStatusFilter | None = Query(None),
) -> ModuleData:
    """`from` and `to` are India dates; `salon` is a salon id; `status` one booking status."""
    return service.list_appointments(
        actor, paging, when=when, salon_id=salon_id, status=status
    )


@router.get("/files", dependencies=_admin("users.read"), response_model_exclude_none=True)
def files(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    user_id: UUID | None = Query(None, alias="user_id"),
) -> ModuleData:
    """Read only. Taking a file down also means deleting the S3 object; no route does that yet.

    `user_id` filters to one account's files; the list stays whole without it."""
    return service.list_files(actor, paging, user_id)


@router.get("/sessions", dependencies=_admin("users.read"), response_model_exclude_none=True)
def sessions(
    actor: Actor = Depends(get_actor),
    paging: Page = Depends(page),
    user_id: UUID | None = Query(None, alias="user_id"),
) -> ModuleData:
    """Never returns a token hash. `user_id` filters to one account's sessions."""
    return service.list_sessions(actor, paging, user_id)
