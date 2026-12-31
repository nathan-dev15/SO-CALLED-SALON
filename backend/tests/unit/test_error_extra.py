"""`AppError.extra` adds fields to `error` for one refusal and changes no other answer."""

import json

from app.core.errors import AppError, error_response


def _body(**options) -> dict:
    return json.loads(error_response("r1", 409, **options).body)["error"]


def test_no_extra_leaves_the_three_fields():
    assert set(_body()) == {"code", "message", "request_id"}
    assert AppError(409).extra is None


def test_extra_fields_sit_beside_the_three_and_never_replace_them():
    body = _body(code="booking_conflict", extra={"total": 2, "code": "x", "request_id": "x"})
    assert body == {
        "total": 2,
        "code": "booking_conflict",
        "message": "Conflict with the current state",
        "request_id": "r1",
    }
