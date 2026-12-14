"""`limit` and an opaque `cursor` for management lists (design 7.3)."""

import base64
import binascii
from collections.abc import Sequence
from dataclasses import dataclass

from fastapi import Query

from app.core.errors import AppError


@dataclass(frozen=True)
class Page:
    limit: int = 50
    offset: int = 0

    def next_cursor(self, fetched: Sequence) -> str | None:
        """For a query that asked for `limit + 1` rows."""
        if len(fetched) <= self.limit:
            return None
        return base64.urlsafe_b64encode(str(self.offset + self.limit).encode()).decode()


def page(
    limit: int = Query(50, ge=1, le=100),
    cursor: str | None = Query(None, max_length=500),
) -> Page:
    if cursor is None:
        return Page(limit)
    try:
        text = base64.urlsafe_b64decode(cursor.encode()).decode("ascii")
    except (binascii.Error, ValueError):
        text = ""
    if not (text.isdigit() and len(text) <= 9):
        raise AppError(422)
    return Page(limit, int(text))
