"""One schema per kind of campaign draft. `config` is stored as these fields, as JSON."""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, model_validator

from app.core.schemas import Input, Name

Note = Annotated[str, StringConstraints(min_length=1, max_length=500)]
Points = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]


class ReferralConfig(Input):
    referrer_points: Points
    friend_points: Points
    invite_limit: Annotated[int, Field(strict=True, ge=1, le=10_000)]


class SponsoredConfig(Input):
    placement_note: Note
    starts_on: date
    ends_on: date

    @model_validator(mode="after")
    def ends_after_it_starts(self) -> Self:
        if self.ends_on < self.starts_on:
            raise ValueError("the end date is before the start date")
        return self


class PackageConfig(Input):
    services: Note
    visits: Annotated[int, Field(strict=True, ge=2, le=1000)]
    price: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class Referral(Input):
    """The one referral draft has a fixed name."""

    kind: Literal["referral"]
    name: Name = "Referral policy"
    config: ReferralConfig


class Sponsored(Input):
    kind: Literal["sponsored"]
    name: Name
    config: SponsoredConfig


class Package(Input):
    kind: Literal["package"]
    name: Name
    config: PackageConfig


Draft = Annotated[Referral | Sponsored | Package, Field(discriminator="kind")]
