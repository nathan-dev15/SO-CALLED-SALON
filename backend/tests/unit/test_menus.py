"""Menu entry routes: validation, access guards and the audit trail."""

from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.menus import repository
from tests.unit.fakes import actor

MENUS = "/api/v1/admin/menus"
NEW = {"portal": "salon", "label": "Reports", "route": "/partner/reports"}


@pytest.fixture
def signed_in(app):
    def sign_in(role=Role.SUPER_ADMIN, **principal):
        who = actor(role, **principal)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        return TestClient(app)

    return sign_in


@pytest.fixture
def events(monkeypatch):
    seen: list = []
    monkeypatch.setattr(
        "app.modules.identity.actor.record_event", lambda session, **event: seen.append(event)
    )
    return seen


@pytest.fixture
def store(monkeypatch, events):
    items: dict = {}

    def add(session, **values):
        stored = Found(id=uuid4(), **values)
        items[stored.id] = stored
        return stored

    def change(session, stored, **values):
        vars(stored).update(values)
        return stored

    fakes = {
        "items": lambda session, **_: list(items.values()),
        "counts": lambda session, filters: (len(items), []),
        "item": lambda session, item_id: items.get(item_id),
        "add": add,
        "change": change,
        "remove": lambda session, item_id: items.pop(item_id, None),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(repository, name, fake)
    return items


def test_create_change_list_and_delete(signed_in, store, events):
    client = signed_in()
    created = client.post(MENUS, json={"values": NEW})
    assert created.status_code == 201
    item_id = created.json()["rows"][0]["id"]

    changed = client.patch(MENUS, json={"id": item_id, "values": {"active": False}})
    assert changed.json()["rows"][0]["values"] == {**NEW, "position": 0, "active": False}
    assert [row["id"] for row in client.get(MENUS).json()["rows"]] == [item_id]
    assert client.delete(f"{MENUS}/{item_id}").status_code == 204
    assert store == {}
    assert [event["action"] for event in events] == [
        "menu_item.created", "menu_item.updated", "menu_item.deleted",
    ]


@pytest.mark.parametrize(
    "values",
    [
        {**NEW, "route": "https://example.test/x"},
        {**NEW, "route": "javascript:alert(1)"},
        {**NEW, "route": "//example.test"},
        {**NEW, "portal": "nobody"},
        {**NEW, "label": "   "},
        {**NEW, "position": -1},
        {"portal": "salon", "label": "No route"},
    ],
)
def test_a_bad_entry_is_refused(signed_in, store, values):
    assert signed_in().post(MENUS, json={"values": values}).status_code == 422
    assert store == {}


def test_a_missing_entry_is_not_found(signed_in, store):
    client = signed_in()
    assert client.patch(MENUS, json={"id": str(uuid4()), "values": {}}).status_code == 404
    assert client.delete(f"{MENUS}/{uuid4()}").status_code == 404


def test_signed_out_is_refused(app, store):
    client = TestClient(app)
    assert client.get(MENUS).status_code == 401
    assert client.post(MENUS, json={"values": NEW}).status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
def test_other_roles_are_refused(signed_in, store, role):
    client = signed_in(role)
    assert client.get(MENUS).status_code == 403
    assert client.post(MENUS, json={"values": NEW}).status_code == 403
    assert client.delete(f"{MENUS}/{uuid4()}").status_code == 403
