"""Request body shapes for billing routes."""

from decimal import Decimal

from app.core.schemas import Input, Name


class PlanValues(Input):
    name: Name
    price: Decimal
    billing_interval: str = "monthly"


class PlanPatch(Input):
    name: Name | None = None
    price: Decimal | None = None
    billing_interval: str | None = None


class SubscriptionAssign(Input):
    tenant_id: str
    plan_id: str
