"""Super Admin's growth and campaign drafts: access, validation, writes and the audit trail.

No database: the repository is replaced by an in-memory table.
"""

from datetime import UTC, datetime
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.campaigns import repository, service
from app.modules.identity import actor as actor_module
from tests.unit.fakes import actor, switching

URL = "/api/v1/admin/campaigns"
WHEN = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)

REFERRAL = {"referrer_points": 500, "friend_points": 500, "invite_limit": 50}
SPONSORED = {"placement_note": "Top of search", "starts_on": "2027-01-01", "ends_on": "2027-01-31"}
PACKAGE = {"services": "Haircut, spa", "visits": 5, "price": "1999.00"}
VALID = {
    "referral": {"kind": "referral", "config": REFERRAL},
    "sponsored": {"kind": "sponsored", "name": "New year", "config": SPONSORED},
    "package": {"kind": "package", "name": "Five visits", "config": PACKAGE},
}


def _row(kind="package", name="Five visits", config=None):
    return Found(
        id=uuid4(), kind=kind, name=name, config=dict(config or PACKAGE),
        created_at=WHEN, updated_at=WHEN,
    )


@pytest.fixture
def store(monkeypatch):
    rows: dict = {}

    def listed(session, *, limit, offset, **asked):
        rows.asked = asked
        return list(rows.values())[offset : offset + limit]

    class Store(dict):
        asked: dict

    rows = Store()

    def counts(session, filters):
        kinds = [r.kind for r in rows.values()]
        return len(rows), [(k, kinds.count(k)) for k in sorted(set(kinds))]

    def add(session, *, kind, name, config):
        row = _row(kind, name, config)
        rows[row.id] = row
        return row.id

    def change(session, draft_id, *, name, config):
        rows[draft_id].name, rows[draft_id].config = name, config
        return rows[draft_id]

    monkeypatch.setattr(repository, "drafts", listed)
    monkeypatch.setattr(repository, "draft_counts", counts)
    monkeypatch.setattr(repository, "draft", lambda session, draft_id: rows.get(draft_id))
    monkeypatch.setattr(
        repository, "has_referral",
        lambda session: any(r.kind == "referral" for r in rows.values()),
    )
    monkeypatch.setattr(repository, "add_draft", add)
    monkeypatch.setattr(repository, "update_draft", change)
    monkeypatch.setattr(repository, "delete_draft", lambda session, draft_id: rows.pop(draft_id))
    return rows


@pytest.fixture
def signed_in(app, monkeypatch, store):
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )
    switching(monkeypatch, service)

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.events, client.who = events, who
        return client

    return sign_in


def _calls(draft_id):
    return [
        ("GET", URL, None),
        ("POST", URL, {"values": VALID["package"]}),
        ("PATCH", URL, {"id": str(draft_id), "values": VALID["package"]}),
        ("DELETE", f"{URL}/{draft_id}", None),
    ]


@pytest.mark.parametrize("index", range(4))
def test_every_route_needs_a_session(app, index):
    method, url, body = _calls(uuid4())[index]
    assert TestClient(app).request(method, url, json=body).status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
@pytest.mark.parametrize("index", range(4))
def test_every_route_refuses_other_roles(signed_in, role, index):
    method, url, body = _calls(uuid4())[index]
    assert signed_in(role).request(method, url, json=body).status_code == 403


@pytest.mark.parametrize("index", [2, 3])
def test_an_unknown_draft_is_not_found(signed_in, index):
    method, url, body = _calls(uuid4())[index]
    client = signed_in()
    assert client.request(method, url, json=body).status_code == 404
    assert client.events == []


def test_the_list_gives_each_draft_with_its_configuration(signed_in, store):
    row = _row()
    store[row.id] = row
    answer = signed_in().get(f"{URL}?search=five&kind=package&sort=name&desc=true").json()
    [found] = answer["rows"]
    assert found["id"] == str(row.id)
    assert found["values"] == {
        "kind": "package", "name": "Five visits", "updated_at": WHEN.isoformat(), **PACKAGE
    }
    assert (answer["total"], answer["all_total"]) == (1, 1)
    assert answer["options"]["kind"] == [
        {"value": "referral", "count": 0},
        {"value": "sponsored", "count": 0},
        {"value": "package", "count": 1},
    ]
    assert store.asked["filters"] == repository.DraftFilters("five", "package")
    assert (store.asked["sort"], store.asked["desc"]) == ("name", True)


@pytest.mark.parametrize("kind", list(VALID))
def test_each_kind_is_created_and_audited(signed_in, store, kind):
    client = signed_in()
    answer = client.post(URL, json={"values": VALID[kind]})
    assert answer.status_code == 201, answer.text
    [row] = store.values()
    assert row.kind == kind
    assert row.name == VALID[kind].get("name", "Referral policy")
    assert row.config == VALID[kind]["config"]
    [event] = client.events
    assert (event["action"], event["entity_id"]) == ("campaign.created", row.id)


def test_there_is_only_one_referral_draft(signed_in, store):
    client = signed_in()
    assert client.post(URL, json={"values": VALID["referral"]}).status_code == 201
    assert client.post(URL, json={"values": VALID["referral"]}).status_code == 409
    assert len(store) == 1


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "lottery", "name": "x", "config": {}},
        {"kind": "referral", "config": {**REFERRAL, "invite_limit": 0}},
        {"kind": "referral", "config": {**REFERRAL, "friend_points": -1}},
        {"kind": "referral", "config": {**REFERRAL, "referrer_points": 1.5}},
        {"kind": "referral", "config": {**REFERRAL, "extra": 1}},
        {"kind": "sponsored", "config": SPONSORED},
        {"kind": "sponsored", "name": " ", "config": SPONSORED},
        {"kind": "sponsored", "name": "x", "config": {**SPONSORED, "ends_on": "2026-12-31"}},
        {"kind": "sponsored", "name": "x", "config": {**SPONSORED, "starts_on": "soon"}},
        {"kind": "package", "name": "x", "config": {**PACKAGE, "visits": 1}},
        {"kind": "package", "name": "x", "config": {**PACKAGE, "price": "0"}},
        {"kind": "package", "name": "x", "config": {**PACKAGE, "services": ""}},
        {"kind": "package", "name": "x", "config": {**PACKAGE, "services": "a\u0000"}},
        {"kind": "package", "name": "x", "config": REFERRAL},
    ],
)
def test_a_bad_draft_is_refused(signed_in, store, values):
    client = signed_in()
    assert client.post(URL, json={"values": values}).status_code == 422
    assert (dict(store), client.events) == ({}, [])


def test_a_draft_is_changed_and_audited(signed_in, store):
    row = _row()
    store[row.id] = row
    client = signed_in()
    values = {"kind": "package", "name": "Ten visits", "config": {**PACKAGE, "visits": 10}}
    answer = client.patch(URL, json={"id": str(row.id), "values": values})
    assert answer.status_code == 200
    assert answer.json()["rows"][0]["values"]["visits"] == 10
    assert (row.name, row.config["visits"]) == ("Ten visits", 10)
    assert [e["action"] for e in client.events] == ["campaign.updated"]


def test_the_kind_of_a_draft_never_changes(signed_in, store):
    row = _row()
    store[row.id] = row
    client = signed_in()
    answer = client.patch(URL, json={"id": str(row.id), "values": VALID["referral"]})
    assert answer.status_code == 422
    assert (row.kind, client.events) == ("package", [])


def test_a_draft_is_deleted_and_audited(signed_in, store):
    row = _row()
    store[row.id] = row
    client = signed_in()
    assert client.delete(f"{URL}/{row.id}").status_code == 204
    assert dict(store) == {}
    assert [(e["action"], e["entity_id"]) for e in client.events] == [("campaign.deleted", row.id)]
