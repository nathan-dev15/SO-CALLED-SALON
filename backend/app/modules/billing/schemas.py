"""Request body shapes for billing routes."""

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field

from app.core.schemas import Input, Name, Text

# Fits numeric(10,2); NaN and infinity pass the database CHECK (price >= 0) and are refused here.
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
BillingInterval = Literal["monthly", "quarterly", "half_yearly", "yearly"]


class PlanValues(Input):
    name: Name
    price: Price
    billing_interval: BillingInterval = "monthly"
    description: Text = ""


class PlanPatch(Input):
    name: Name | None = None
    price: Price | None = None
    billing_interval: BillingInterval | None = None
    description: Text | None = None
    # `false` retires a mispriced plan. There is no delete: salons point at it.
    active: bool | None = None


class SubscriptionAssign(Input):
    tenant_id: UUID
    plan_id: UUID
