"""The `search` query parameter of the management lists (design 7.3).

One bounded, case-insensitive "contains" match. The LIKE wildcards are escaped, so a term
such as `100%` or `a_b` searches for those characters and not for "anything".
"""

from fastapi import Query
from sqlalchemy import ColumnElement, or_

MAX_SEARCH = 80

_ESCAPE = "\\"


def search_text(
    search: str | None = Query(None, max_length=MAX_SEARCH, description="Case-insensitive")
) -> str | None:
    """`None` when nothing was asked for, so the list stays whole."""
    term = (search or "").strip()
    return term or None


def _pattern(term: str) -> str:
    for character in (_ESCAPE, "%", "_"):
        term = term.replace(character, _ESCAPE + character)
    return f"%{term}%"


def contains(term: str, *columns: ColumnElement) -> ColumnElement:
    """True where any of `columns` contains `term`, ignoring case. A null column is no match."""
    pattern = _pattern(term)
    return or_(*[column.ilike(pattern, escape=_ESCAPE) for column in columns])
