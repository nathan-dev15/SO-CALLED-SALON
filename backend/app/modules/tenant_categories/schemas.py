"""A business type, such as "Spa", that the Super Admin picks for each tenant."""

from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, Field, StringConstraints

from app.core.schemas import Input

CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Position = Annotated[int, Field(strict=True, ge=0, le=9999)]


def _upload_id_or_clear(value: str) -> str:
    return value if value == "" else str(UUID(value))


# The id of an uploaded image; an empty string removes it.
ImageId = Annotated[str, AfterValidator(_upload_id_or_clear)]


class CategoryValues(Input):
    name: CategoryName
    position: Position = None  # left out: after the last one
    active: bool = True
    image_upload_id: ImageId = ""


class CategoryPatch(Input):
    name: CategoryName = None
    position: Position = None
    active: bool = None
    image_upload_id: ImageId = None
