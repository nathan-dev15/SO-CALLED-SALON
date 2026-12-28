"""Regression: a NUL byte (U+0000) in a registration field must not be a 500.

A JSON string may contain `\u0000`, which survives Pydantic, but a PostgreSQL text column
cannot store a NUL byte: psycopg refuses it client-side with a `DataError` that (before this
fix) escaped as a 500. This is the input Schemathesis found for POST /api/v1/customer/register
(`test_booking_routes_no_server_error`). The caller's own value is at fault, so the register
schema now refuses it with a 422.
"""

import pytest

REGISTER = "/api/v1/customer/register"


@pytest.mark.parametrize(
    "field,value",
    [
        ("email", "a\x00b@example.test"),
        ("name", "Al\x00ice"),
        ("phone", "12\x0034"),
    ],
)
def test_register_nul_byte_is_a_422_not_a_server_error(client, su, field, value):
    body = {
        "email": "nul-ok@example.test",
        "name": "Alice",
        "phone": "",
        "password": "a very long passphrase",
    }
    body[field] = value
    response = client.post(REGISTER, json=body)
    assert response.status_code == 422, (field, response.status_code, response.text)
    # Nothing was written for the rejected request.
    assert su.execute("SELECT count(*) FROM identity.users").fetchone()[0] == 0
