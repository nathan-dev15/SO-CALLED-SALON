"""SQL for plans and subscriptions (salon_platform role)."""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Row, case, func, select, update
from sqlalchemy.orm import Session

from app.db.models.catalogue import Plan
from app.db.models.salon import Tenant

# ── Plans ──────────────────────────────────────────────────────────────────


def _plans():
    """Each plan with the number of salons on it, so a plan is never retired blindly."""
    salons = (
        select(func.count())
        .select_from(Tenant)
        .where(Tenant.plan_id == Plan.id)
        .scalar_subquery()
    )
    return select(
        Plan.id,
        Plan.name,
        Plan.price,
        Plan.billing_interval,
        Plan.description,
        Plan.active,
        salons.label("salons"),
    )


def list_plans(session: Session, *, include_inactive: bool = False) -> Sequence[Row]:
    query = _plans()
    if not include_inactive:
        query = query.where(Plan.active.is_(True))
    return session.execute(query.order_by(Plan.name)).all()


def plan_row(session: Session, plan_id: UUID) -> Row | None:
    """One plan in the same shape as the list, the salon count included."""
    return session.execute(_plans().where(Plan.id == plan_id)).first()


def add_plan(
    session: Session, *, name: str, price: Decimal, billing_interval: str, description: str = ""
) -> UUID:
    plan = Plan(
        name=name, price=price, billing_interval=billing_interval, description=description
    )
    session.add(plan)
    session.flush()
    return plan.id


def get_plan(session: Session, plan_id: UUID) -> Plan | None:
    return session.get(Plan, plan_id)


def update_plan(session: Session, plan_id: UUID, **values) -> Plan | None:
    plan = session.get(Plan, plan_id)
    if plan is None:
        return None
    for k, v in values.items():
        setattr(plan, k, v)
    session.flush()
    return plan


# ── Subscriptions ──────────────────────────────────────────────────────────


def list_subscriptions(session: Session) -> Sequence[Row]:
    return session.execute(
        select(
            Tenant.id,
            Tenant.name.label("tenant_name"),
            Plan.name.label("plan_name"),
            Tenant.subscription_status,
            Tenant.plan_id,
        )
        .outerjoin(Plan, Plan.id == Tenant.plan_id)
        .order_by(Tenant.name)
    ).all()


def assign_plan(
    session: Session, tenant_id: UUID, plan_id: UUID
) -> Row | None:
    """Only for a salon that can trade: not rejected, not suspended (which includes closed).

    A trial becomes active; an active salon keeps its status and just changes plan.

    The answer names the plan, so its name is read by a subquery: PostgreSQL refuses a RETURNING
    column of a table the statement does not read ("missing FROM-clause entry for table").
    """
    plan_name = select(Plan.name).where(Plan.id == plan_id).scalar_subquery()
    result = session.execute(
        update(Tenant)
        .where(
            Tenant.id == tenant_id,
            Tenant.rejected_at.is_(None),
            Tenant.subscription_status != "suspended",
        )
        .values(
            plan_id=plan_id,
            subscription_status=case(
                (Tenant.subscription_status == "trial", "active"),
                else_=Tenant.subscription_status,
            ),
        )
        .returning(
            Tenant.id,
            Tenant.name.label("tenant_name"),
            plan_name.label("plan_name"),
            Tenant.subscription_status,
            Tenant.plan_id,
        )
        # Rows are read from the answer, not from objects held by the session.
        .execution_options(synchronize_session=False)
    ).first()
    return result


def tenant_exists(session: Session, tenant_id: UUID) -> bool:
    return session.execute(select(Tenant.id).where(Tenant.id == tenant_id)).first() is not None


def tenant_subscription(session: Session, tenant_id: UUID) -> Row | None:
    return session.execute(
        select(
            Tenant.id,
            Plan.name.label("plan_name"),
            Plan.billing_interval,
            Plan.price,
            Tenant.subscription_status,
        )
        .outerjoin(Plan, Plan.id == Tenant.plan_id)
        .where(Tenant.id == tenant_id)
    ).first()
