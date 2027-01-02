"""Unit tests for the central exception handlers (app.core.errors)."""

import asyncio
import json
from types import SimpleNamespace

from sqlalchemy.exc import DataError

from app.core.errors import _handle_data_error


def _request():
    return SimpleNamespace(state=SimpleNamespace(request_id="req-1"))


def _call(error: DataError):
    response = asyncio.run(_handle_data_error(_request(), error))
    return response.status_code, json.loads(bytes(response.body))


def _data_error(sqlstate):
    orig = Exception("boom")
    orig.sqlstate = sqlstate
    return DataError("INSERT ...", {}, orig)


def test_nul_byte_data_error_without_sqlstate_is_422():
    """psycopg refuses a NUL byte client-side: the DataError has no sqlstate -> caller fault."""
    status, body = _call(_data_error(None))
    assert status == 422
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["request_id"] == "req-1"


def test_postgres_data_exception_class_22_is_422():
    """SQLSTATE class 22 (e.g. 22003 numeric out of range) is a bad caller value -> 422."""
    status, _ = _call(_data_error("22003"))
    assert status == 422


def test_unexpected_data_error_sqlstate_stays_500():
    status, _ = _call(_data_error("42501"))  # not a data exception -> surface as a server fault
    assert status == 500
