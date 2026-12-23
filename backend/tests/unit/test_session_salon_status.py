"""`GET /api/v1/session` tells a stylist whether their salon is suspended (S6-T5 gap).

The portal needs this to show the same warning an owner gets. Nobody else is given it, and a
session whose salon cannot be read simply has no such field.
"""

from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.core.permissions import Role
from app.db.roles import DbRole
from app.modules.identity import repository
from app.modules.identity import router as identity_router
from app.modules.identity.principal import Principal

SALON, STYLIST_ID, USER = uuid4(), uuid4(), uuid4()


@pytest.fixture
def reads(app, monkeypatch):
    """A fake database: records each transaction and answers with `reads.status`."""
    seen = SimpleNamespace(transactions=[], queries=[], status="trial", services=True)

    class Database:
        @contextmanager
        def transaction(self, role=None, scope=None):
            seen.transactions.append((role, scope))
            yield object()

    def status(db, tenant_id):
        seen.queries.append(tenant_id)
        return seen.status

    monkeypatch.setattr(repository, "salon_subscription_status", status)
    monkeypatch.setattr(
        identity_router,
        "get_services",
        lambda request: SimpleNamespace(api=Database()) if seen.services else None,
    )
    return seen


def session_as(app, principal):
    app.dependency_overrides[current_principal] = lambda: principal
    return TestClient(app).get("/api/v1/session")


def stylist(**changes):
    values = {"tenant_id": SALON, "stylist_id": STYLIST_ID, "display_name": "Asha"}
    return Principal(USER, Role.STYLIST, **(values | changes))


@pytest.mark.parametrize(
    ("stored", "expected"),
    [("trial", "active"), ("active", "active"), ("suspended", "suspended")],
)
def test_a_stylist_is_told_whether_the_salon_is_suspended(app, reads, stored, expected):
    reads.status = stored
    body = session_as(app, stylist()).json()
    assert body["salon_status"] == expected
    assert body["role"] == "STYLIST"


def test_the_salon_is_read_under_the_stylist_role_and_their_own_scope(app, reads):
    session_as(app, stylist())
    [(role, scope)] = reads.transactions
    assert role is DbRole.STYLIST
    assert (scope.user_id, scope.tenant_id, scope.stylist_id) == (USER, SALON, STYLIST_ID)
    assert reads.queries == [SALON]


@pytest.mark.parametrize(
    "principal",
    [
        Principal(USER, Role.TENANT_ADMIN, tenant_id=SALON, display_name="Owner"),
        Principal(USER, Role.CUSTOMER),
        Principal(USER, Role.SUPER_ADMIN, mfa_verified=True),
    ],
    ids=["owner", "customer", "super admin"],
)
def test_nobody_but_a_stylist_is_given_it_and_nothing_is_read(app, reads, principal):
    response = session_as(app, principal)
    assert response.status_code == 200
    assert "salon_status" not in response.json()
    assert reads.transactions == []


def test_a_stylist_session_without_a_salon_has_no_field_and_reads_nothing(app, reads):
    response = session_as(app, stylist(tenant_id=None))
    assert response.status_code == 200
    assert "salon_status" not in response.json()
    assert reads.transactions == []


def test_a_salon_that_cannot_be_read_leaves_the_field_out(app, reads):
    reads.status = None
    response = session_as(app, stylist())
    assert response.status_code == 200
    assert "salon_status" not in response.json()


def test_without_a_database_the_session_still_answers(app, reads):
    reads.services = False
    response = session_as(app, stylist())
    assert response.status_code == 200
    assert "salon_status" not in response.json()


def test_the_rest_of_the_session_is_unchanged(app, reads):
    body = session_as(app, stylist()).json()
    assert set(body) == {"role", "permissions", "display_name", "salon_status"}
    assert body["display_name"] == "Asha"


def test_the_session_still_needs_a_sign_in(app, reads):
    assert TestClient(app).get("/api/v1/session").status_code == 401
    assert reads.transactions == []
