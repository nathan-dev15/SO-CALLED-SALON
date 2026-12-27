"""Request and response shapes of the platform fee routes."""

from decimal import Decimal
from typing import Annotated

from pydantic import Field, StrictBool

from app.core.schemas import Input, ModuleData

# Fits numeric(10,2); NaN and infinity pass the database CHECK (>= 0) and are refused here.
Amount = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]


class SlabValues(Input):
    from_amount: Amount
    fee: Amount


class SlabPatch(Input):
    from_amount: Amount | None = None
    fee: Amount | None = None


class WaiverValues(Input):
    launch_waiver: StrictBool


class FeePolicy(ModuleData):
    """The slabs, lowest first, and the launch waiver."""

    launch_waiver: bool
