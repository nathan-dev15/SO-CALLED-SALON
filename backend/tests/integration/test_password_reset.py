"""Forgot and reset over real roles. Skipped until `app.db.tokens` is in the branch.

The worker sets a token's hash and expiry; the test does that step with the superuser.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.permissions import Role
from app.core.security import hash_token
from app.main import create_app

from .conftest import PASSWORD, bearer, log_in

tokens = pytest.importorskip("app.db.tokens")

FORGOT = "/api/v1/auth/password/forgot"
RESET = "/api/v1/auth/password/reset"
NEW_PASSWORD = "a replacement passphrase"


@pytest.fixture
def client(settings, clock, su):
    application = create_app(settings, clock=clock, tokens=tokens)
    yield TestClient(application)
    application.state.services.dispose()


def _send(su, user_id, raw: str) -> None:
    su.execute(
        "UPDATE identity.one_time_tokens SET token_hash = %s,"
        " expires_at = clock_timestamp() + interval '30 minutes'"
        " WHERE user_id = %s AND used_at IS NULL",
        (hash_token(raw), user_id),
    )


def test_reset_changes_the_password_ends_sessions_and_works_once(client, su, people):
    person = people.add()
    signed_in = log_in(client, person.email, Role.CUSTOMER).json()["access_token"]
    assert client.post(FORGOT, json={"email": person.email}).status_code == 202
    _send(su, person.id, "raw-token-1")
    body = {"token": "raw-token-1", "password": NEW_PASSWORD}

    assert client.post(RESET, json=body).status_code == 204

    assert client.get("/api/v1/session", headers=bearer(signed_in)).status_code == 401
    assert log_in(client, person.email, Role.CUSTOMER, password=PASSWORD).status_code == 401
    assert (
        log_in(client, person.email, Role.CUSTOMER, password=NEW_PASSWORD).status_code == 200
    )
    again = client.post(RESET, json=body)
    assert (again.status_code, again.json()["error"]["code"]) == (422, "invalid_link")


def test_a_newer_request_ends_the_older_link(client, su, people):
    person = people.add()
    client.post(FORGOT, json={"email": person.email})
    _send(su, person.id, "older")
    client.post(FORGOT, json={"email": person.email})

    response = client.post(RESET, json={"token": "older", "password": NEW_PASSWORD})

    assert response.status_code == 422


@pytest.mark.parametrize("status", ["invited", "disabled"])
def test_no_link_is_made_for_an_account_that_is_not_active(client, su, people, status):
    person = people.add(status=status)
    assert client.post(FORGOT, json={"email": person.email}).status_code == 202
    count = su.execute(
        "SELECT count(*) FROM identity.one_time_tokens WHERE user_id = %s", (person.id,)
    ).fetchone()[0]
    assert count == 0
