"""Business logic for plans and subscriptions."""

from decimal import Decimal
from uuid import UUID

from app.core.errors import AppError
from app.core.schemas import ModuleData, Row
from app.db.session import advisory_lock
from app.modules.billing import repository
from app.modules.identity.actor import Actor


def _plan_row(p) -> Row:
    return Row(
        id=str(p.id),
        values={
            "name": p.name,
            "price": str(p.price),
            "billing_interval": p.billing_interval,
            "description": p.description,
            "active": bool(p.active),
            # How many salons are on this plan: a retired plan with salons still on it needs
            # those salons moved before the retirement means anything.
            "salons": int(getattr(p, "salons", 0) or 0),
        },
    )


def _sub_row(s) -> Row:
    return Row(
        id=str(s.id),
        values={
            "tenant_name": s.tenant_name or "",
            "plan_name": s.plan_name or "",
            "subscription_status": s.subscription_status or "trial",
            "plan_id": str(s.plan_id) if s.plan_id else "",
        },
    )


# ── Plans ──────────────────────────────────────────────────────────────────


def list_plans(actor: Actor, *, include_inactive: bool = False) -> ModuleData:
    with actor.db.transaction() as session:
        rows = repository.list_plans(session, include_inactive=include_inactive)
    return ModuleData(rows=[_plan_row(p) for p in rows])


def create_plan(
    actor: Actor, name: str, price: Decimal, billing_interval: str, description: str = ""
) -> dict:
    with actor.db.transaction() as session:
        plan_id = repository.add_plan(
            session, name=name, price=price, billing_interval=billing_interval,
            description=description,
        )
        actor.audit(session, "plan.created", "plan", plan_id)
    return {"id": str(plan_id)}


def patch_plan(actor: Actor, plan_id: UUID, values: dict) -> ModuleData:
    """`active: false` retires a plan: it leaves the list the owner screens offer, while the
    salons already on it keep it. There is no delete."""
    with actor.db.transaction() as session:
        plan = repository.update_plan(session, plan_id, **values)
        if plan is None:
            raise AppError(404)
        actor.audit(session, "plan.updated", "plan", plan_id, changes=values)
        # Re-read, so the answer carries the salon count the list sends as well.
        return ModuleData(rows=[_plan_row(repository.plan_row(session, plan_id) or plan)])


# ── Subscriptions ──────────────────────────────────────────────────────────


def list_subscriptions(actor: Actor) -> ModuleData:
    with actor.db.transaction() as session:
        rows = repository.list_subscriptions(session)
    return ModuleData(rows=[_sub_row(s) for s in rows])


def assign_subscription(actor: Actor, tenant_id: UUID, plan_id: UUID) -> ModuleData:
    with actor.db.transaction() as session:
        plan = repository.get_plan(session, plan_id)
        if plan is None:
            raise AppError(404, message="Plan not found")
        # The same lock as a status change, so the two cannot interleave.
        advisory_lock(session, "catalog", tenant_id)
        row = repository.assign_plan(session, tenant_id, plan_id)
        if row is None:
            if not repository.tenant_exists(session, tenant_id):
                raise AppError(404, message="Tenant not found")
            raise AppError(
                409, message="A suspended, closed or rejected salon cannot be given a plan"
            )
        actor.audit(
            session,
            "subscription.assigned",
            "tenant",
            tenant_id,
            changes={"plan_id": str(plan_id)},
        )
    return ModuleData(rows=[_sub_row(row)])


def owner_subscription(actor: Actor) -> ModuleData:
    tenant_id = actor.principal.tenant_id
    if tenant_id is None:
        raise AppError(403)
    with actor.db.transaction() as session:
        row = repository.tenant_subscription(session, tenant_id)
    if row is None:
        raise AppError(404)
    return ModuleData(
        rows=[
            Row(
                id=str(row.id),
                values={
                    "plan_name": row.plan_name or "",
                    "billing_interval": row.billing_interval or "",
                    "price": str(row.price) if row.price else "0",
                    "subscription_status": row.subscription_status or "trial",
                },
            )
        ]
    )
