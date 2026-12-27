"""Tenant category routes: validation, access guards, deletion rule and the audit trail."""

from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.db.roles import DbRole
from app.modules.tenant_categories import repository
from app.modules.tenant_categories.public import TopCategories, get_top_categories
from tests.unit.fakes import Database, actor

PATH = "/api/v1/admin/tenant-categories"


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
        stored = Found(id=uuid4(), **{"image_upload_id": None} | values)
        items[stored.id] = stored
        return stored

    def change(session, stored, **values):
        vars(stored).update(values)
        return stored

    def name_taken(session, name, except_id=None):
        return any(
            i.name.lower() == name.lower() and i.id != except_id for i in items.values()
        )

    fakes = {
        "categories": lambda session, **_: [(i, 0) for i in items.values()],
        "counts": lambda session, filters: (len(items), []),
        "category": lambda session, item_id: items.get(item_id),
        "tenants_in": lambda session, item_id: getattr(items[item_id], "used", 0),
        "next_position": lambda session: 10 * (len(items) + 1),
        "name_taken": name_taken,
        "add": add,
        "change": change,
        "remove": lambda session, item_id: items.pop(item_id, None),
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(repository, name, fake)
    return items


def test_create_change_list_and_delete(signed_in, store, events):
    client = signed_in()
    created = client.post(PATH, json={"values": {"name": "Spa"}})
    assert created.status_code == 201
    row = created.json()["rows"][0]
    assert row["values"] == {"name": "Spa", "position": 10, "active": True, "tenants": 0,
                             "image_upload_id": ""}

    changed = client.patch(PATH, json={"id": row["id"], "values": {"active": False}})
    assert changed.json()["rows"][0]["values"]["active"] is False
    assert [r["id"] for r in client.get(PATH).json()["rows"]] == [row["id"]]
    assert client.delete(f"{PATH}/{row['id']}").status_code == 204
    assert store == {}
    assert [event["action"] for event in events] == [
        "tenant_category.created", "tenant_category.updated", "tenant_category.deleted",
    ]


def test_a_name_is_taken_whatever_its_capitals(signed_in, store):
    client = signed_in()
    client.post(PATH, json={"values": {"name": "Spa"}})
    assert client.post(PATH, json={"values": {"name": "SPA"}}).status_code == 409
    assert len(store) == 1


def test_a_used_category_is_not_deleted(signed_in, store, events):
    client = signed_in()
    item_id = client.post(PATH, json={"values": {"name": "Spa"}}).json()["rows"][0]["id"]
    next(iter(store.values())).used = 2
    refused = client.delete(f"{PATH}/{item_id}")
    assert refused.status_code == 409 and len(store) == 1
    assert [event["action"] for event in events] == ["tenant_category.created"]


@pytest.mark.parametrize(
    "values", [{}, {"name": "  "}, {"name": "x" * 61}, {"name": "Spa", "position": -1},
               {"name": "Spa", "position": 10000}, {"name": "Spa", "extra": 1}]
)
def test_bad_values_are_refused(signed_in, store, values):
    assert signed_in().post(PATH, json={"values": values}).status_code == 422
    assert store == {}


def test_unknown_category_is_404(signed_in, store):
    client = signed_in()
    assert client.delete(f"{PATH}/{uuid4()}").status_code == 404
    body = {"id": str(uuid4()), "values": {"active": False}}
    assert client.patch(PATH, json=body).status_code == 404


def test_only_a_super_admin(signed_in, client, store):
    assert client.get(PATH).status_code == 401
    assert signed_in(Role.TENANT_ADMIN).get(PATH).status_code == 403


def test_an_image_is_set_and_cleared(signed_in, store):
    client = signed_in()
    picture = str(uuid4())
    created = client.post(PATH, json={"values": {"name": "Spa", "image_upload_id": picture}})
    row = created.json()["rows"][0]
    assert row["values"]["image_upload_id"] == picture
    cleared = client.patch(PATH, json={"id": row["id"], "values": {"image_upload_id": ""}})
    assert cleared.json()["rows"][0]["values"]["image_upload_id"] == ""
    bad = {"id": row["id"], "values": {"image_upload_id": "not-an-id"}}
    assert client.patch(PATH, json=bad).status_code == 422


def test_the_home_page_gets_five_with_a_working_image(app, monkeypatch):
    found = [Found(id=uuid4(), name=f"C{i}", image_upload_id=uuid4()) for i in range(8)]
    monkeypatch.setattr(repository, "with_images", lambda session: found)
    uploads = Found(
        public_image_url=lambda u: None if u == found[1].image_upload_id else f"https://x/{u}"
    )
    app.dependency_overrides[get_top_categories] = lambda: TopCategories(
        Database(DbRole.PUBLIC), uploads
    )
    response = TestClient(app).get("/public/tenant-categories")
    assert response.status_code == 200
    assert [i["name"] for i in response.json()["items"]] == ["C0", "C2", "C3", "C4", "C5"]
    assert response.headers["cache-control"] == "public, max-age=60"
