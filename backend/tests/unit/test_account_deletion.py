"""`DELETE /api/v1/account`: who may call it, what it needs, and what it does in which order."""

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.errors import AppError
from app.core.permissions import Role
from app.modules.account import repository
from app.modules.account import service as account_service
from app.modules.identity import actor as actor_module
from tests.unit.fakes import actor

URL = "/api/v1/account"
CONFIRM = {"confirm": True}


def delete(client, body=CONFIRM):
    return client.request("DELETE", URL, json=body)


@pytest.fixture
def steps(monkeypatch):
    """Replaces every database effect with a note in `steps.calls`; nothing real runs."""
    calls: list = []
    audit: list = []
    state = {"anonymised": True, "cancelled": 2, "released": 1}

    monkeypatch.setattr(actor_module, "record_event", lambda session, **event: audit.append(event))
    monkeypatch.setattr(
        account_service, "advisory_lock", lambda s, ns, key: calls.append(f"lock:{ns}")
    )
    monkeypatch.setattr(
        account_service, "set_scope", lambda s, scope: calls.append(f"scope:{scope.tenant_id}")
    )
    monkeypatch.setattr(
        account_service, "switch_role", lambda s, role: calls.append(f"role:{role.name}")
    )

    def cancel(session, *, customer_id):
        calls.append("cancel")
        return state["cancelled"]

    def release(session, *, customer_id):
        calls.append("release")
        return state["released"]

    def anonymise(session, user_id):
        calls.append("anonymise")
        return state["anonymised"]

    monkeypatch.setattr(account_service.booking, "cancel_future_bookings_for_user", cancel)
    monkeypatch.setattr(account_service.booking, "release_holds_for_user", release)
    monkeypatch.setattr(repository, "anonymise_user", anonymise)
    monkeypatch.setattr(
        repository, "delete_credentials", lambda s, user_id: calls.append("credentials")
    )
    monkeypatch.setattr(
        repository, "delete_one_time_tokens", lambda s, user_id: calls.append("tokens")
    )
    monkeypatch.setattr(
        account_service.identity, "revoke_all_sessions", lambda s, user_id: calls.append("sessions")
    )
    return type("Steps", (), {"calls": calls, "audit": audit, "state": state})


@pytest.fixture
def signed_in(app, steps):
    def sign_in(role=Role.CUSTOMER):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.who = who
        return client

    return sign_in


# -- access ---------------------------------------------------------------------------------


def test_it_needs_a_session(app, steps):
    assert delete(TestClient(app)).status_code == 401
    assert steps.calls == []


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST, Role.SUPER_ADMIN])
def test_only_a_customer_may_use_it(signed_in, steps, role):
    assert delete(signed_in(role)).status_code == 403
    assert steps.calls == []


def test_the_old_cancel_only_route_is_gone(signed_in):
    r = signed_in().request("DELETE", "/api/v1/customer/account", json=CONFIRM)
    assert r.status_code == 404


# -- confirmation ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [None, {}, {"confirm": False}, {"confirm": "yes"}, {"confirm": None},
     {"confirm": True, "user_id": "someone-else"}],
)
def test_without_an_explicit_confirmation_nothing_happens(signed_in, steps, body):
    client = signed_in()
    r = client.request("DELETE", URL) if body is None else delete(client, body)
    assert r.status_code == 422
    assert steps.calls == []
    assert steps.audit == []


# -- what it does ---------------------------------------------------------------------------


def test_it_cancels_and_releases_before_it_anonymises_and_signs_out_everywhere(
    signed_in, steps
):
    client = signed_in()
    r = delete(client)
    assert r.status_code == 204
    assert r.content == b""
    assert steps.calls == [
        "lock:account",
        "cancel",
        "release",
        "scope:None",
        "role:AUTH",
        "anonymise",
        "credentials",
        "tokens",
        "sessions",
    ]
    assert client.who.db.committed == 1


def test_the_audit_row_names_the_person_by_id_and_counts_only(signed_in, steps):
    client = signed_in()
    delete(client)
    [event] = steps.audit
    assert event["action"] == "account.deleted"
    assert event["entity_type"] == "user"
    assert event["entity_id"] == client.who.principal.user_id
    assert event["actor_user_id"] == client.who.principal.user_id
    assert event["tenant_id"] is None
    assert event["changes"] == {"cancelled_bookings": 2, "released_holds": 1}


def test_it_takes_the_account_from_the_session_and_never_from_the_request(signed_in, steps):
    # Only `confirm` is accepted, so there is no id to swap for another customer's.
    assert delete(signed_in(), {"confirm": True, "id": "x"}).status_code == 422
    assert steps.calls == []


# -- all or nothing -------------------------------------------------------------------------


def test_an_already_anonymised_account_is_a_404_and_rolls_everything_back(signed_in, steps):
    steps.state["anonymised"] = False
    client = signed_in()
    assert delete(client).status_code == 404
    assert client.who.db.committed == 0
    assert client.who.db.rolled_back == 1


def test_a_failure_while_cancelling_leaves_the_account_alone(signed_in, steps, monkeypatch):
    def broken(session, *, customer_id):
        raise AppError(409)

    monkeypatch.setattr(account_service.booking, "cancel_future_bookings_for_user", broken)
    client = signed_in()
    assert delete(client).status_code == 409
    assert "anonymise" not in steps.calls
    assert client.who.db.rolled_back == 1
