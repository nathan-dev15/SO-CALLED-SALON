"""`POST /api/v1/auth/password/forgot` and `/reset` (design 4.4 and 8, EM-04)."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.services import Services
from app.core.security import hash_token, verify_password
from app.db.models.identity import TokenKind
from app.db.models.messaging import EmailKind
from app.db.roles import DbRole
from app.modules.identity import password_reset
from app.modules.identity.password_reset import PasswordReset
from app.modules.identity.repository import Account
from tests.unit.fakes import Database, Limiter, Tokens

FORGOT = "/api/v1/auth/password/forgot"
RESET = "/api/v1/auth/password/reset"
PASSWORD = "a new long password"
USER = uuid4()


@pytest.fixture
def world(monkeypatch):
    """What the service would read and write, in memory."""
    state = SimpleNamespace(
        account=Account(USER, "active", True, "hash"),
        admin=False,
        status="active",
        emails=[],
        passwords=[],
        verified=[],
        revoked=[],
        events=[],
    )
    repository = password_reset.repository
    monkeypatch.setattr(repository, "find_account", lambda session, email: state.account)
    monkeypatch.setattr(repository, "find_user_status", lambda session, user: state.status)
    monkeypatch.setattr(
        repository, "replace_password", lambda s, user, hashed: state.passwords.append(hashed)
    )
    monkeypatch.setattr(
        repository, "mark_email_verified", lambda s, user: state.verified.append(user)
    )
    monkeypatch.setattr(
        repository, "revoke_all_sessions", lambda s, user: state.revoked.append(user)
    )
    monkeypatch.setattr(password_reset, "is_platform_admin", lambda s, user: state.admin)
    monkeypatch.setattr(
        password_reset, "enqueue_email", lambda session, **mail: state.emails.append(mail)
    )
    monkeypatch.setattr(
        password_reset, "record_event", lambda session, **event: state.events.append(event)
    )
    return state


def make(app, *, tokens=None, limiter=None, wired=True):
    database = Database()
    tokens = tokens or Tokens(SimpleNamespace(user_id=USER, membership_id=None))
    limiter = limiter or Limiter()
    service = PasswordReset(database, limiter, tokens if wired else None)
    app.state.services = Services(app.state.settings, password_reset=service)
    return SimpleNamespace(
        client=TestClient(app), database=database, tokens=tokens, limiter=limiter
    )


def test_an_active_account_gets_one_email_for_the_new_token(app, world):
    under_test = make(app)

    response = under_test.client.post(FORGOT, json={"email": " Asha@Example.Test "})

    assert response.status_code == 202
    assert response.json() == {"accepted": True}
    [token] = under_test.tokens.issued
    assert (token["user_id"], token["kind"]) == (USER, TokenKind.PASSWORD_RESET)
    assert token["db_role"] is DbRole.AUTH
    assert world.emails == [
        {
            "kind": EmailKind.PASSWORD_RESET,
            "event_id": token["id"],
            "user_id": USER,
            "token_id": token["id"],
        }
    ]
    assert under_test.limiter.counted == [("forgot.email", "asha@example.test")]


@pytest.mark.parametrize(
    "case", ["unknown", "invited", "disabled", "anonymised", "super admin"]
)
def test_every_other_address_gets_the_same_answer_and_no_email(app, world, case):
    if case == "unknown":
        world.account = None
    elif case == "super admin":
        world.admin = True
    else:
        world.account = Account(USER, case, True, "hash")
    under_test = make(app)

    response = under_test.client.post(FORGOT, json={"email": "someone@example.test"})

    assert (response.status_code, response.json()) == (202, {"accepted": True})
    assert under_test.tokens.issued == [] and world.emails == []


def test_a_full_limit_stops_before_the_account_is_read(app, world):
    under_test = make(app, limiter=Limiter(refuse="forgot.email"))
    response = under_test.client.post(FORGOT, json={"email": "a@example.test"})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert under_test.database.opened == []


def test_the_per_ip_limit_needs_the_bff_key(app, world):
    app.state.settings = SimpleNamespace(bff_key_web="k" * 40, bff_key_admin=None)
    under_test = make(app)
    under_test.client.post(
        FORGOT,
        json={"email": "a@example.test"},
        headers={"X-BFF-Key": "k" * 40, "X-Client-IP": "203.0.113.7"},
    )
    assert under_test.limiter.counted[0] == ("forgot.ip", "203.0.113.7")


@pytest.mark.parametrize("body", [{}, {"email": "not-an-address"}, {"email": "a@b.co", "x": 1}])
def test_forgot_validates_the_body(app, world, body):
    assert make(app).client.post(FORGOT, json=body).status_code == 422


def test_a_good_link_sets_the_password_verifies_and_revokes(app, world):
    under_test = make(app)

    response = under_test.client.post(RESET, json={"token": "raw-token", "password": PASSWORD})

    assert response.status_code == 204 and response.content == b""
    assert under_test.tokens.consumed_with == [
        {"token_hash": hash_token("raw-token"), "kind": TokenKind.PASSWORD_RESET}
    ]
    [stored] = world.passwords
    assert verify_password(PASSWORD, stored)
    assert world.verified == [USER] and world.revoked == [USER]
    assert [e["action"] for e in world.events] == ["auth.password_reset"]
    assert under_test.database.committed == 1


@pytest.mark.parametrize("case", ["bad link", "disabled", "anonymised", "super admin"])
def test_a_refused_link_changes_nothing_and_stays_unused(app, world, case):
    tokens = None
    if case == "bad link":
        tokens = Tokens(consumed=None)
    elif case == "super admin":
        world.admin = True
    else:
        world.status = case
    under_test = make(app, tokens=tokens)

    response = under_test.client.post(RESET, json={"token": "t", "password": PASSWORD})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_link"
    assert world.passwords == [] and world.revoked == []
    assert under_test.database.rolled_back == 1  # which undoes the consumption


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_a_bad_password_is_an_ordinary_422_and_does_not_touch_the_link(app, world, password):
    under_test = make(app)
    response = under_test.client.post(RESET, json={"token": "t", "password": password})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert password not in response.text
    assert under_test.tokens.consumed_with == []


@pytest.mark.parametrize(
    ("path", "body"),
    [(FORGOT, {"email": "a@example.test"}), (RESET, {"token": "t", "password": PASSWORD})],
)
def test_until_token_storage_is_wired_both_routes_are_unavailable(app, world, path, body):
    under_test = make(app, wired=False)
    assert under_test.client.post(path, json=body).status_code == 503
    assert under_test.database.opened == []
