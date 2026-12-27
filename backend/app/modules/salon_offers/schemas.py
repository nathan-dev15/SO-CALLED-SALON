"""Request shapes of the salon offer moderation."""

from typing import Literal

from app.core.schemas import Input


class Moderation(Input):
    """The only thing Super Admin changes on a salon's offer."""

    moderation: Literal["approved", "blocked"]
