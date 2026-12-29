"""Request shapes of the GST code routes. Nothing here is taxed or charged."""

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, StrictBool, StringConstraints

from app.core.schemas import Input, Name, Text

Code = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]
# numeric(5,2), a percent 0..100; NaN and infinity are refused.
Rate = Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2, allow_inf_nan=False)]
UsedFor = Literal["salon_service", "platform_fee"]


class GstCodeValues(Input):
    code: Code
    name: Name
    description: Text = ""
    rate: Rate
    itc_allowed: StrictBool
    used_for: UsedFor
    active: StrictBool = True


class GstCodePatch(Input):
    code: Code | None = None
    name: Name | None = None
    description: Text | None = None
    rate: Rate | None = None
    itc_allowed: StrictBool | None = None
    used_for: UsedFor | None = None
    active: StrictBool | None = None
