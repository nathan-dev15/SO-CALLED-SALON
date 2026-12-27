"""`limit` and an opaque `cursor` for management lists (design 7.3)."""

import base64
import binascii
from collections.abc import Sequence
from dataclasses import dataclass

from fastapi import Query

from app.core.errors import AppError

DEFAULT_LIMIT = 50


@dataclass(frozen=True)
class Page:
    limit: int = DEFAULT_LIMIT
    offset: int = 0

    def next_cursor(self, fetched: Sequence) -> str | None:
        """For a query that asked for `limit + 1` rows."""
        if len(fetched) <= self.limit:
            return None
        return base64.urlsafe_b64encode(str(self.offset + self.limit).encode()).decode()


def page(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=100),
    cursor: str | None = Query(None, max_length=500),
) -> Page:
    if cursor is None:
        return Page(limit)
    try:
        # Padding is optional: the web apps encode without it.
        padded = cursor + "=" * (-len(cursor) % 4)
        text = base64.urlsafe_b64decode(padded.encode()).decode("ascii")
    except (binascii.Error, ValueError):
        text = ""
    if not (text.isdigit() and len(text) <= 9):
        raise AppError(422)
    return Page(limit, int(text))


def optional_page(
    limit: int | None = Query(None, ge=1, le=100),
    cursor: str | None = Query(None, max_length=500),
) -> Page | None:
    """The same rules, for a list that answered in full before paging existed.

    `None` means the caller asked for no paging, so that list must stay whole: a client that
    reads neither `limit` nor the next-page header must never be given a part of the answer.
    Sending either parameter opts in, and the limit then defaults as everywhere else.
    """
    if limit is None and cursor is None:
        return None
    return page(DEFAULT_LIMIT if limit is None else limit, cursor)
