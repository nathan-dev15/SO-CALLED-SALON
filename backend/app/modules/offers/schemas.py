"""Request shapes of the platform offer routes."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.core.schemas import Input, Name

Eligibility = Annotated[str, StringConstraints(max_length=255)]
DiscountType = Literal["amount", "percent", "fixed_price"]
# numeric(10,2); the limits that depend on the type are checked by the service.
Value = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]


class NewOffer(Input):
    name: Name
    eligibility: Eligibility = ""
    discount_type: DiscountType
    value: Value
    starts_on: date
    ends_on: date
    status: Literal["draft", "active"] = "draft"


class OfferChanges(Input):
    """Only the fields sent are changed."""

    name: Name | None = None
    eligibility: Eligibility | None = None
    discount_type: DiscountType | None = None
    value: Value | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    status: Literal["draft", "active", "paused"] | None = None
