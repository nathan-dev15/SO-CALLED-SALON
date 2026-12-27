"""Request body shapes for membership plans."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

from app.core.schemas import Input

# Rupees; fits numeric(10,2).
Amount = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
Months = Annotated[int, Field(ge=1, le=120)]


class MembershipPlanValues(Input):
    price: Amount
    credit_value: Amount
    duration_months: Months


class MembershipPlanPatch(Input):
    price: Amount | None = None
    credit_value: Amount | None = None
    duration_months: Months | None = None
