"""Shared request and response shapes of the management routes (design 7.3).

Writes are `POST {values}` and `PATCH {id, values}`; every answer is `ModuleData`.
"""

from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Text = Annotated[str, StringConstraints(max_length=500)]
Phone = Annotated[str, StringConstraints(max_length=30)]
Email = Annotated[
    str,
    StringConstraints(to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]


class Input(BaseModel):
    """Unknown fields are refused, strings trimmed, and `null` is not a value.

    Fields with a `None` default are optional: leave them out to keep what is stored.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @model_validator(mode="after")
    def reject_null_and_nul(self) -> Self:
        for name in self.model_fields_set:
            value = getattr(self, name)
            if value is None:
                raise ValueError("null is not a value")
            if isinstance(value, str) and "\x00" in value:  # PostgreSQL text refuses it
                raise ValueError("a character is not allowed")
        return self

    def given(self) -> dict:
        """Only the fields the caller sent."""
        return self.model_dump(exclude_unset=True)


class Create[T](BaseModel):
    model_config = ConfigDict(extra="forbid")

    values: T


class Update[T](BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID
    values: T


class Row(BaseModel):
    id: str
    values: dict[str, str | int | float | bool]


class ModuleData(BaseModel):
    """`next_cursor` is left out when there is no further page, never `null`."""

    rows: list[Row] = Field(default_factory=list)
    next_cursor: str | None = None
    total: int | None = None
    """How many records match the filters, on lists that number their pages."""


class Choice(BaseModel):
    """One choice of a list filter, and how many records it would show."""

    value: str
    count: int


class FilteredList(ModuleData):
    all_total: int = 0
    """How many records exist, with nothing searched or filtered."""
    options: dict[str, list[Choice]] = Field(default_factory=dict)
