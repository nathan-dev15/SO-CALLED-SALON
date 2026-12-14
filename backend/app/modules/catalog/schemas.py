from decimal import Decimal
from typing import Annotated

from pydantic import Field

from app.core.schemas import Input, Name

Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Minutes = Annotated[int, Field(ge=1, le=1440)]


class NewService(Input):
    name: Name
    price: Price
    duration_minutes: Minutes
    category: Name


class ServiceChanges(Input):
    name: Name = None
    price: Price = None
    duration_minutes: Minutes = None
    category: Name = None
