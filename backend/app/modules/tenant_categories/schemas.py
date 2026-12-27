"""A business type, such as "Spa", that the Super Admin picks for each tenant."""

from typing import Annotated

from pydantic import Field, StringConstraints

from app.core.schemas import Input

CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Position = Annotated[int, Field(strict=True, ge=0, le=9999)]


class CategoryValues(Input):
    name: CategoryName
    position: Position = None  # left out: after the last one
    active: bool = True


class CategoryPatch(Input):
    name: CategoryName = None
    position: Position = None
    active: bool = None
