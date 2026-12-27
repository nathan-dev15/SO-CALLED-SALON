"""Request body shapes for the reward policy."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field

from app.core.schemas import Input

Points = Annotated[int, Field(ge=0, le=1_000_000)]
# Rupees per point; fits numeric(10,2).
PointValue = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
Days = Annotated[int, Field(ge=1, le=36_500)]


class RewardPolicyValues(Input):
    joining_points: Points
    max_redemption: Points
    point_value: PointValue
    validity_days: Days


class RewardPolicyPatch(Input):
    joining_points: Points | None = None
    max_redemption: Points | None = None
    point_value: PointValue | None = None
    validity_days: Days | None = None
