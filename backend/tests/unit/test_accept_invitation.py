"""`POST /auth/invitations/accept`, with fake tokens and repositories."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.services import Services
from app.modules.identity import invitations
from app.modules.identity.invitations import InvitationAcceptance
from tests.unit.fakes import Database, Limiter, Tokens

ACCEPT = "/api/v1/auth/invitations/accept"
PASSWORD = "a long enough passphrase"
USER, MEMBERSHIP, TENANT = uuid4(), uuid4(), uuid4()


@pytest.fixture
def world(monkeypatch):
    """What the service would write, in order."""
    state = SimpleNamespace(writes=[], events=[], admin=False)
    repository = invitations.repository
    for name in (
        "replace_password",
        "mark_email_verified",
        "activate_account",
        "revoke_all_sessions",
    ):
        monkeypatch.setattr(
            repository, name, lambda s, *a, name=name: state.writes.append((name, a[0]))
        )
    monkeypatch.setattr(repository, "membership_tenant", lambda s, m: TENANT)
    monkeypatch.setattr(invitations, "is_platform_admin", lambda s, user: state.admin)
    monkeypatch.setattr(
        invitations, "record_event", lambda s, **event: state.events.append(event)
    )
    return state


def make(app, *, accepted=(USER, MEMBERSHIP), limiter=None):
    database, tokens = Database(), Tokens(accepted=accepted)
    limiter = limiter or Limiter()
    app.state.services = Services(
        app.state.settings, acceptance=InvitationAcceptance(database, limiter, tokens)
    )
    return SimpleNamespace(
        client=TestClient(app), database=database, tokens=tokens, limiter=limiter
    )


def send(under_test, password=PASSWORD):
    return under_test.client.post(ACCEPT, json={"token": "raw", "password": password})


def test_a_good_link_activates_everything_in_one_transaction(app, world):
    under_test = make(app)

    response = send(under_test)

    assert (response.status_code, response.content) == (204, b"")
    assert world.writes == [
        ("replace_password", USER),
        ("mark_email_verified", USER),
        ("activate_account", USER),
        ("revoke_all_sessions", USER),
    ]
    [event] = world.events
    assert (event["action"], event["entity_id"]) == ("auth.invitation_accepted", MEMBERSHIP)
    assert (event["tenant_id"], event["actor_user_id"]) == (TENANT, USER)
    assert under_test.database.committed == 1 and len(under_test.database.opened) == 1


@pytest.mark.parametrize("case", ["bad link", "super admin"])
def test_a_refused_link_is_invalid_link_and_changes_nothing(app, world, case):
    world.admin = case == "super admin"
    under_test = make(app, accepted=None if case == "bad link" else (USER, MEMBERSHIP))

    response = send(under_test)

    assert (response.status_code, response.json()["error"]["code"]) == (422, "invalid_link")
    assert world.writes == [] and world.events == []
    assert under_test.database.rolled_back == 1  # which leaves the link unused


def test_active_at_another_business_is_409_and_rolls_back(app, world):
    original = Exception("exclusion violation")
    original.sqlstate = "23P01"
    under_test = make(app, accepted=IntegrityError("statement", {}, original))

    response = send(under_test)

    assert response.status_code == 409
    assert world.writes == [] and under_test.database.rolled_back == 1


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_a_bad_password_is_an_ordinary_422_and_does_not_touch_the_link(app, world, password):
    under_test = make(app)
    response = send(under_test, password)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert under_test.tokens.consumed_with == []


def test_a_full_limit_is_429_before_the_link_is_read(app, world):
    app.state.settings = SimpleNamespace(bff_key_web="k" * 40, bff_key_admin=None)
    under_test = make(app, limiter=Limiter(refuse="accept.ip"))

    response = under_test.client.post(
        ACCEPT,
        json={"token": "raw", "password": PASSWORD},
        headers={"X-BFF-Key": "k" * 40, "X-Client-IP": "203.0.113.9"},
    )

    assert response.status_code == 429
    assert under_test.tokens.consumed_with == [] and under_test.database.opened == []
