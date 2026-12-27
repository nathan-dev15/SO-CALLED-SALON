"""Reward policy and membership plan routes: drafts, one active version, access and audit."""

from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.identity import actor as actor_module
from app.modules.rewards import versions
from tests.unit.fakes import actor

REWARD = {
    "joining_points": 250, "max_redemption": 10, "point_value": "1.00", "validity_days": 90,
}
PLAN = {"price": "399.00", "credit_value": "500.00", "duration_months": 12}

KINDS = {
    "rewards": ("reward_policy", REWARD, {"joining_points": 300}),
    "memberships": ("membership_plan", PLAN, {"price": "449.00"}),
}


@pytest.fixture(params=sorted(KINDS))
def kind(request):
    return request.param


@pytest.fixture
def store(monkeypatch):
    """In-memory versions by id; `.locks` lists the locks taken."""

    class Store(dict):
        locks: list

    rows = Store()
    rows.locks = []

    def _add(session, model, values):
        row = model(id=uuid4(), status="draft", **values)
        rows[row.id] = row
        return row

    def _list(session, model):
        return [r for r in rows.values() if isinstance(r, model)]

    def _get(session, model, version_id):
        row = rows.get(version_id)
        return row if isinstance(row, model) else None

    def _retire(session, model):
        retired = [r for r in _list(session, model) if r.status == "active"]
        for row in retired:
            row.status = "retired"
        return [r.id for r in retired]

    monkeypatch.setattr(versions, "add", _add)
    monkeypatch.setattr(versions, "list_all", _list)
    monkeypatch.setattr(versions, "get", _get)
    monkeypatch.setattr(versions, "retire_active", _retire)
    monkeypatch.setattr(versions, "delete", lambda session, row: rows.pop(row.id))
    monkeypatch.setattr(versions, "save", lambda session: None)
    monkeypatch.setattr(versions, "lock", lambda session, model: rows.locks.append(model))
    return rows


@pytest.fixture
def signed_in(app, monkeypatch):
    events: list[str] = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event["action"])
    )

    def sign_in(role=Role.SUPER_ADMIN, **principal):
        who = actor(role, **principal)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.who = who
        client.events = events
        return client

    return sign_in


def url(kind, suffix=""):
    return f"/api/v1/admin/{kind}{suffix}"


def create(client, kind, **changes):
    response = client.post(url(kind), json={"values": KINDS[kind][1] | changes})
    assert response.status_code == 201, response.text
    return response.json()["rows"][0]["id"]


def statuses(client, kind):
    return {r["id"]: r["values"]["status"] for r in client.get(url(kind)).json()["rows"]}


def actions(client):
    return client.events


def test_create_saves_a_draft_and_audits_it(signed_in, store, kind):
    client = signed_in()
    response = client.post(url(kind), json={"values": KINDS[kind][1]})
    assert response.status_code == 201
    [row] = response.json()["rows"]
    assert row["values"] == KINDS[kind][1] | {"status": "draft"}
    assert actions(client) == [f"{KINDS[kind][0]}.created"]


def test_the_list_puts_the_active_version_first(signed_in, store, kind):
    client = signed_in()
    first, second = create(client, kind), create(client, kind)
    client.post(url(kind, f"/{second}/activate"))
    rows = client.get(url(kind)).json()["rows"]
    assert [r["id"] for r in rows] == [second, first]


def test_patch_changes_a_draft_only_where_given(signed_in, store, kind):
    client = signed_in()
    draft = create(client, kind)
    change = KINDS[kind][2]
    response = client.patch(url(kind), json={"id": draft, "values": change})
    assert response.status_code == 200
    assert response.json()["rows"][0]["values"] == KINDS[kind][1] | change | {"status": "draft"}
    assert actions(client)[-1] == f"{KINDS[kind][0]}.updated"


def test_activating_retires_the_previous_one_in_one_transaction(signed_in, store, kind):
    client = signed_in()
    first, second = create(client, kind), create(client, kind)
    assert client.post(url(kind, f"/{first}/activate")).status_code == 200
    opened = client.who.db.committed
    client.events.clear()
    response = client.post(url(kind, f"/{second}/activate"))
    assert response.status_code == 200
    assert client.who.db.committed == opened + 1
    assert statuses(client, kind) == {second: "active", first: "retired"}
    assert actions(client) == [f"{KINDS[kind][0]}.retired", f"{KINDS[kind][0]}.activated"]


def test_delete_removes_a_draft(signed_in, store, kind):
    client = signed_in()
    draft = create(client, kind)
    assert client.delete(url(kind, f"/{draft}")).status_code == 204
    assert statuses(client, kind) == {}
    assert actions(client)[-1] == f"{KINDS[kind][0]}.deleted"


def test_writes_take_the_lock(signed_in, store, kind):
    client = signed_in()
    draft = create(client, kind)
    client.patch(url(kind), json={"id": draft, "values": KINDS[kind][2]})
    client.post(url(kind, f"/{draft}/activate"))
    client.delete(url(kind, f"/{draft}"))
    assert len(store.locks) == 3


@pytest.mark.parametrize("state", ["active", "retired"])
def test_only_a_draft_is_edited_activated_or_deleted(signed_in, store, kind, state):
    client = signed_in()
    version = create(client, kind)
    store[next(iter(store))].status = state
    client.events.clear()
    body = {"id": version, "values": KINDS[kind][2]}
    assert client.patch(url(kind), json=body).status_code == 409
    assert client.post(url(kind, f"/{version}/activate")).status_code == 409
    assert client.delete(url(kind, f"/{version}")).status_code == 409
    assert statuses(client, kind) == {version: state}
    assert actions(client) == []


def test_an_unknown_id_is_404(signed_in, store, kind):
    client = signed_in()
    unknown = str(uuid4())
    body = {"id": unknown, "values": KINDS[kind][2]}
    assert client.patch(url(kind), json=body).status_code == 404
    assert client.post(url(kind, f"/{unknown}/activate")).status_code == 404
    assert client.delete(url(kind, f"/{unknown}")).status_code == 404


def calls(client, kind):
    one = url(kind, f"/{uuid4()}")
    return [
        client.get(url(kind)),
        client.post(url(kind), json={"values": KINDS[kind][1]}),
        client.patch(url(kind), json={"id": str(uuid4()), "values": {}}),
        client.post(f"{one}/activate"),
        client.delete(one),
    ]


def test_no_session_is_401(client, kind):
    assert [r.status_code for r in calls(client, kind)] == [401] * 5


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
def test_other_roles_are_403(signed_in, store, kind, role):
    assert [r.status_code for r in calls(signed_in(role), kind)] == [403] * 5


def test_an_admin_without_mfa_is_403(signed_in, store, kind):
    client = signed_in(mfa_verified=False)
    assert [r.status_code for r in calls(client, kind)] == [403] * 5


BAD = {
    "rewards": [
        {"joining_points": -1}, {"max_redemption": -1}, {"point_value": "0"},
        {"point_value": "1.005"}, {"point_value": "NaN"}, {"validity_days": 0},
        {"joining_points": 2.5}, {"joining_points": 10**10}, {"status": "active"},
    ],
    "memberships": [
        {"price": "-1"}, {"credit_value": "-1"}, {"price": "1.005"}, {"price": "Infinity"},
        {"duration_months": 0}, {"duration_months": 121}, {"price": None}, {"status": "active"},
    ],
}


def test_bad_values_are_422(signed_in, store, kind):
    client = signed_in()
    draft = create(client, kind)
    for bad in BAD[kind]:
        values = KINDS[kind][1] | bad
        assert client.post(url(kind), json={"values": values}).status_code == 422, bad
        assert client.patch(url(kind), json={"id": draft, "values": bad}).status_code == 422, bad


def test_money_is_stored_as_decimal(signed_in, store):
    client = signed_in()
    create(client, "memberships")
    assert next(iter(store.values())).price == Decimal("399.00")
