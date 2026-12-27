"""A menu entry: which portal, what it says and where it goes."""

from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from app.core.schemas import Input

Portal = Literal["customer", "salon", "stylist", "admin"]
Label = Annotated[str, StringConstraints(min_length=1, max_length=60)]
# A path inside the portal, never an outside address or a script.
Route = Annotated[
    str, StringConstraints(max_length=120, pattern=r"^/([a-z0-9-]+(/[a-z0-9-]+)*)?$")
]
Position = Annotated[int, Field(strict=True, ge=0, le=999)]


class MenuValues(Input):
    portal: Portal
    label: Label
    route: Route
    position: Position = 0
    active: bool = True


class MenuPatch(Input):
    portal: Portal = None
    label: Label = None
    route: Route = None
    position: Position = None
    active: bool = None
