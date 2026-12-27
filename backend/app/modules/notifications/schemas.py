"""Marking notifications as read: one by its key, or all of them."""

from typing import Annotated, Self

from pydantic import StringConstraints, model_validator

from app.core.schemas import FilteredList, Input

Key = Annotated[
    str,
    StringConstraints(pattern=r"^(salon_pending|salon_approved|review):[0-9a-f-]{36}$"),
]


class ReadMark(Input):
    key: Key = None
    all: bool = False

    @model_validator(mode="after")
    def one_or_all(self) -> Self:
        if (self.key is None) != self.all:
            raise ValueError("send a key, or all")
        return self


class Inbox(FilteredList):
    unread: int = 0
    """How many are unread, whatever is filtered."""
