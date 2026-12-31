from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, BaseModel, Field

from app.core.schemas import Input, Name

CustomerGroup = Literal["everyone", "men", "women", "kids"]
Price = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
Minutes = Annotated[int, Field(ge=1, le=1440)]


def _no_repeats(ids: list[UUID]) -> list[UUID]:
    if len(set(ids)) != len(ids):
        raise ValueError("a stylist is listed twice")
    return ids


StylistIds = Annotated[list[UUID], Field(max_length=500), AfterValidator(_no_repeats)]


class NewService(Input):
    """`stylist_ids` left out means every stylist; an empty list means nobody yet."""

    name: Name
    price: Price
    duration_minutes: Minutes
    category: Name
    customer_group: CustomerGroup = "everyone"
    stylist_ids: StylistIds = None


class ServiceChanges(Input):
    """A service is deactivated with `active: false`; there is no delete."""

    name: Name = None
    price: Price = None
    duration_minutes: Minutes = None
    category: Name = None
    customer_group: CustomerGroup = None
    stylist_ids: StylistIds = None
    active: bool = None


class StylistChoice(BaseModel):
    id: UUID
    name: str


class ServiceChoices(BaseModel):
    """What the add and edit form offers."""

    categories: list[str]
    stylists: list[StylistChoice]


class ImportPreview(BaseModel):
    """A row that would be added, as it will be stored. `stylists` empty means every stylist."""

    row: int
    name: str
    price: float
    duration_minutes: int
    category: str
    customer_group: CustomerGroup
    stylists: str


class ImportProblem(BaseModel):
    """Everything wrong with one row, by its 1-based spreadsheet row number."""

    row: int
    messages: list[str]


class ImportCheck(BaseModel):
    """The result of checking an uploaded sheet without adding anything."""

    total: int
    valid: int
    invalid: int
    adding: list[ImportPreview]
    problems: list[ImportProblem]


class ImportResult(BaseModel):
    added: int
