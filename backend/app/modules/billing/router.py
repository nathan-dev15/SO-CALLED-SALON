"""`/api/v1/admin/plans`, `/api/v1/admin/subscriptions`, `/api/v1/partner/subscriptions`."""

from fastapi import APIRouter, Depends, Query

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.core.schemas import Create, ModuleData, Update
from app.modules.billing import service
from app.modules.billing.schemas import PlanPatch, PlanValues, SubscriptionAssign
from app.modules.identity.actor import Actor

admin_router = APIRouter(prefix="/api/v1/admin")
partner_router = APIRouter(prefix="/api/v1/partner")

_ADMIN_READ = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.plans.read"))
_ADMIN_WRITE = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.plans.write"))
_SUB_READ = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.subscriptions.read"))
_SUB_WRITE = Depends(allow(Role.SUPER_ADMIN, permission="super_admin.subscriptions.write"))
_OWNER_READ = Depends(allow(Role.TENANT_ADMIN, permission="tenant_admin.subscriptions.read"))


# ── Plans (admin) ──────────────────────────────────────────────────────────


@admin_router.get("/plans", dependencies=[_ADMIN_READ], response_model_exclude_none=True)
def list_plans(
    actor: Actor = Depends(get_actor),
    include_inactive: bool = Query(False),
) -> ModuleData:
    """Active plans only unless `include_inactive=true`, which also shows retired ones."""
    return service.list_plans(actor, include_inactive=include_inactive)


@admin_router.post("/plans", status_code=201, dependencies=[_ADMIN_WRITE])
def create_plan(
    body: Create[PlanValues], actor: Actor = Depends(get_actor)
) -> dict:
    return service.create_plan(
        actor,
        name=body.values.name,
        price=body.values.price,
        billing_interval=body.values.billing_interval,
        description=body.values.description,
    )


@admin_router.patch("/plans", dependencies=[_ADMIN_WRITE], response_model_exclude_none=True)
def patch_plan(
    body: Update[PlanPatch], actor: Actor = Depends(get_actor)
) -> ModuleData:
    given = body.values.given()
    if not given:
        return service.list_plans(actor)
    return service.patch_plan(actor, body.id, given)


# ── Subscriptions (admin) ──────────────────────────────────────────────────


@admin_router.get(
    "/subscriptions", dependencies=[_SUB_READ], response_model_exclude_none=True
)
def list_subscriptions(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.list_subscriptions(actor)


@admin_router.post(
    "/subscriptions", dependencies=[_SUB_WRITE], response_model_exclude_none=True
)
def assign_subscription(
    body: Create[SubscriptionAssign], actor: Actor = Depends(get_actor)
) -> ModuleData:
    return service.assign_subscription(
        actor,
        tenant_id=body.values.tenant_id,
        plan_id=body.values.plan_id,
    )


# ── Subscriptions (partner / owner) ───────────────────────────────────────


@partner_router.get(
    "/subscriptions", dependencies=[_OWNER_READ], response_model_exclude_none=True
)
def owner_subscription(actor: Actor = Depends(get_actor)) -> ModuleData:
    return service.owner_subscription(actor)
