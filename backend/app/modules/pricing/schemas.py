from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Minutes = Annotated[int, Field(ge=1, le=1440)]
Buffer = Annotated[int, Field(ge=0, le=120)]
DailyLimit = Annotated[int, Field(ge=1, le=100)]
Version = Annotated[str, Field(max_length=64)]


class TermsChange(BaseModel):
    """The whole form. `null` follows the service's own price or duration."""

    model_config = ConfigDict(extra="forbid")

    version: Version
    price: Price | None
    duration_minutes: Minutes | None
    buffer_minutes: Buffer


class LimitChange(BaseModel):
    """`null` is unlimited. `previous` is the limit the form was opened with."""

    model_config = ConfigDict(extra="forbid")

    daily_limit: DailyLimit | None
    previous: DailyLimit | None


class Capacity(BaseModel):
    id: UUID
    name: str
    daily_limit: int | None


class CapacityList(BaseModel):
    stylists: list[Capacity]
