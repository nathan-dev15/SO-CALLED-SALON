"""List cursors: the row offset, base64url encoded."""

import base64

import pytest

from app.core.errors import AppError
from app.core.paging import page


@pytest.mark.parametrize("offset", [10, 20, 50, 100, 1000])
def test_a_cursor_is_read_with_or_without_its_padding(offset):
    """The web apps encode with Node's `base64url`, which leaves the `=` padding off."""
    padded = base64.urlsafe_b64encode(str(offset).encode()).decode()
    assert page(10, padded).offset == offset
    assert page(10, padded.rstrip("=")).offset == offset


@pytest.mark.parametrize("cursor", ["", "M", "not a cursor", "LTE"])
def test_anything_else_is_refused(cursor):
    with pytest.raises(AppError):
        page(10, cursor)
