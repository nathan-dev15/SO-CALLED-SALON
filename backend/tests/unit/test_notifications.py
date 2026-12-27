"""The Super Admin inbox: what is listed, the filters, read marks and access."""

from datetime import UTC, datetime
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.notifications import repository
from tests.unit.fakes import actor

INBOX = "/api/v1/admin/notifications"
PENDING = f"salon_pending:{uuid4()}"
REVIEW = f"review:{uuid4()}"


@pytest.fixture
def signed_in(app):
    def sign_in(role=Role.SUPER_ADMIN, **principal):
        who = actor(role, **principal)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        return TestClient(app)

    return sign_in


@pytest.fixture
def marks(monkeypatch):
    at = datetime(2026, 12, 27, tzinfo=UTC)
    events = [
        Found(key=PENDING, category="salons", salon="Lime", at=at, rating=None),
        Found(key=REVIEW, category="reviews", salon="Lime", at=at, rating=4),
    ]
    read: set = set()
    monkeypatch.setattr(repository, "events", lambda session: events)
    monkeypatch.setattr(repository, "read_keys", lambda session, user: set(read))
    monkeypatch.setattr(repository, "mark_read", lambda session, user, keys: read.update(keys))
    return read


def test_the_inbox_lists_filters_and_counts(signed_in, marks):
    client = signed_in()
    body = client.get(INBOX).json()
    assert (body["total"], body["all_total"], body["unread"]) == (2, 2, 2)
    assert body["rows"][1]["values"]["body"] == "Lime was rated 4 out of 5."
    only = client.get(INBOX, params={"category": "reviews"}).json()
    assert [row["id"] for row in only["rows"]] == [REVIEW]
    assert client.get(INBOX, params={"state": "read"}).json()["rows"] == []


def test_one_then_all_are_marked_read(signed_in, marks):
    client = signed_in()
    assert client.post(f"{INBOX}/read", json={"values": {"key": REVIEW}}).status_code == 204
    assert marks == {REVIEW}
    assert client.get(INBOX).json()["unread"] == 1
    assert client.post(f"{INBOX}/read", json={"values": {"all": True}}).status_code == 204
    assert marks == {REVIEW, PENDING}


def test_an_unknown_key_is_not_found_and_a_bad_body_refused(signed_in, marks):
    client = signed_in()
    unknown = {"values": {"key": f"review:{uuid4()}"}}
    assert client.post(f"{INBOX}/read", json=unknown).status_code == 404
    for values in ({}, {"key": "x"}, {"key": REVIEW, "all": True}):
        assert client.post(f"{INBOX}/read", json={"values": values}).status_code == 422
    assert marks == set()


def test_signed_out_is_refused(app, marks):
    assert TestClient(app).get(INBOX).status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
def test_other_roles_are_refused(signed_in, marks, role):
    client = signed_in(role)
    assert client.get(INBOX).status_code == 403
    assert client.post(f"{INBOX}/read", json={"values": {"all": True}}).status_code == 403
