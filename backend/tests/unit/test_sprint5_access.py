"""Who may call the Sprint 5 calendar, appointment and dashboard routes (QA defect D-4).

Every route: no session is 401, every other role is 403 and the data layer is never reached.
The signed-in role's own call works, and the owner customer list takes its salon from the
session, never from the request.
"""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.booking import dashboard_repository as dashboards
from app.modules.booking import owner_repository as owners
from tests.unit.fakes import actor

PARTNER, STYLIST, ADMIN = "/api/v1/partner", "/api/v1/stylist", "/api/v1/admin"
ROLES = (Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST, Role.SUPER_ADMIN)

# (method, path, the one role that may call it)
ROUTES = [
    ("GET", f"{PARTNER}/calendar", Role.TENANT_ADMIN),
    ("GET", f"{PARTNER}/stylist-calendar", Role.TENANT_ADMIN),
    ("GET", f"{PARTNER}/customers", Role.TENANT_ADMIN),
    ("GET", f"{PARTNER}/dashboard", Role.TENANT_ADMIN),
    ("PATCH", f"{PARTNER}/appointments/{uuid4()}/status", Role.TENANT_ADMIN),
    ("GET", f"{STYLIST}/calendar", Role.STYLIST),
    ("GET", f"{STYLIST}/appointments", Role.STYLIST),
    ("GET", f"{STYLIST}/dashboard", Role.STYLIST),
    ("GET", f"{ADMIN}/dashboard", Role.SUPER_ADMIN),
]
BODY = {"status": "completed"}


@pytest.fixture
def reached(monkeypatch):
    """Every data-layer function used by these routes, recording a call and returning nothing."""
    calls: list = []

    def spy(module, name, result):
        def fn(*args, **kwargs):
            calls.append((name, args, kwargs))
            return result

        monkeypatch.setattr(module, name, fn)

    for name in ("list_owner_calendar", "list_stylist_appointments", "list_stylist_calendar"):
        spy(owners, name, [])
    spy(owners, "list_owner_stylist_calendar", [])
    spy(dashboards, "list_owner_customers", [])
    for name in ("owner_dashboard", "stylist_dashboard", "admin_dashboard"):
        spy(dashboards, name, {})
    spy(dashboards, "update_appointment_status", False)
    return calls


@pytest.fixture
def signed_in(app, reached):
    def sign_in(role):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.who = who
        return client

    return sign_in


def call(client, method, path):
    return client.request(method, path, json=BODY if method == "PATCH" else None)


@pytest.mark.parametrize(("method", "path", "role"), ROUTES)
def test_no_session_is_401(app, reached, method, path, role):
    assert call(TestClient(app), method, path).status_code == 401
    assert reached == []


@pytest.mark.parametrize(("method", "path", "allowed"), ROUTES)
def test_every_other_role_is_403_and_reads_nothing(signed_in, reached, method, path, allowed):
    for role in ROLES:
        if role is not allowed:
            assert call(signed_in(role), method, path).status_code == 403, role
    assert reached == []


@pytest.mark.parametrize(
    ("path", "allowed"),
    [
        (f"{PARTNER}/calendar", Role.TENANT_ADMIN),
        (f"{PARTNER}/stylist-calendar", Role.TENANT_ADMIN),
        (f"{PARTNER}/customers", Role.TENANT_ADMIN),
        (f"{STYLIST}/calendar", Role.STYLIST),
        (f"{STYLIST}/appointments", Role.STYLIST),
    ],
)
def test_the_permitted_role_gets_its_list(signed_in, reached, path, allowed):
    r = call(signed_in(allowed), "GET", path)
    assert r.status_code == 200
    assert r.json() == []
    assert len(reached) == 1


def test_the_owner_customer_list_uses_the_sessions_salon_not_the_request(signed_in, reached):
    client = signed_in(Role.TENANT_ADMIN)
    other_salon = uuid4()
    r = client.get(f"{PARTNER}/customers", params={"tenant_id": str(other_salon)})
    assert r.status_code == 200
    [(_, args, _)] = reached
    assert args[1] == client.who.principal.tenant_id
    assert args[1] != other_salon
