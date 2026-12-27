"""Platform offers: access, validation, the draft-only delete and the audit trail.

No database: the repository is replaced.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.identity import actor as actor_module
from app.modules.offers import repository
from tests.unit.fakes import actor

URL = "/api/v1/admin/offers"
NEW = {
    "name": "Pongal offer",
    "eligibility": "Chennai",
    "discount_type": "amount",
    "value": "10",
    "starts_on": "2026-12-26",
    "ends_on": "2027-01-25",
    "status": "draft",
}


def _offer(**values):
    defaults = {
        "id": uuid4(), "name": "Pongal offer", "eligibility": "Chennai",
        "discount_type": "amount", "amount_off": Decimal("10.00"), "percent_off": None,
        "fixed_price": None, "status": "draft", "starts_on": date(2026, 12, 26),
        "ends_on": date(2027, 1, 25), "created_at": datetime(2026, 12, 20, tzinfo=UTC),
    }
    return Found(**defaults | values)


@pytest.fixture
def store(monkeypatch):
    """An in-memory set of platform campaigns."""
    rows: dict = {}

    def listed(session, *, limit, offset, **asked):
        return list(rows.values())[offset : offset + limit]

    def add(session, **values):
        row = _offer(**{"amount_off": None, **values})
        rows[row.id] = row
        return row.id

    def change(session, offer_id, **values):
        vars(rows[offer_id]).update(values)

    def remove(session, offer_id):
        return rows.pop(offer_id, None) is not None

    monkeypatch.setattr(repository, "offers", listed)
    monkeypatch.setattr(repository, "offer_counts", lambda s, f: (len(rows), [("draft", 1)]))
    monkeypatch.setattr(repository, "offer", lambda s, offer_id, lock=False: rows.get(offer_id))
    monkeypatch.setattr(repository, "add_offer", add)
    monkeypatch.setattr(repository, "update_offer", change)
    monkeypatch.setattr(repository, "delete_draft", remove)
    return rows


@pytest.fixture
def signed_in(app, monkeypatch):
    events: list = []
    monkeypatch.setattr(actor_module, "record_event", lambda s, **event: events.append(event))

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.events = events
        return client

    return sign_in


def _calls(offer_id):
    return [
        ("get", URL, None),
        ("post", URL, {"values": NEW}),
        ("patch", URL, {"id": str(offer_id), "values": {"name": "x"}}),
        ("delete", f"{URL}/{offer_id}", None),
    ]


@pytest.mark.parametrize("call", range(4))
def test_every_route_needs_a_session(app, call):
    method, url, body = _calls(uuid4())[call]
    answer = TestClient(app).request(method, url, json=body)
    assert answer.status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
@pytest.mark.parametrize("call", range(4))
def test_every_route_refuses_other_roles(signed_in, store, role, call):
    method, url, body = _calls(uuid4())[call]
    assert signed_in(role).request(method, url, json=body).status_code == 403


def test_the_list_answers_rows_totals_and_status_counts(signed_in, store):
    store_row = _offer()
    store[store_row.id] = store_row
    body = signed_in().get(URL).json()
    assert body["rows"][0]["values"] == {
        "name": "Pongal offer", "eligibility": "Chennai", "discount_type": "amount",
        "value": "10.00", "starts_on": "2026-12-26", "ends_on": "2027-01-25",
        "status": "draft",
    }
    assert (body["total"], body["all_total"]) == (1, 1)
    assert body["options"]["status"] == [
        {"value": "draft", "count": 1},
        {"value": "active", "count": 0},
        {"value": "paused", "count": 0},
    ]


@pytest.mark.parametrize("query", ["status=blocked", "sort=moderation"])
def test_the_list_refuses_unknown_filters(signed_in, store, query):
    assert signed_in().get(f"{URL}?{query}").status_code == 422


@pytest.mark.parametrize(
    ("kind", "value", "column"),
    [("amount", "10", "amount_off"), ("percent", "100", "percent_off"),
     ("fixed_price", "0", "fixed_price")],
)
def test_creating_sets_only_the_column_of_the_type_and_is_audited(
    signed_in, store, kind, value, column
):
    client = signed_in()
    answer = client.post(URL, json={"values": NEW | {"discount_type": kind, "value": value}})
    assert answer.status_code == 201
    [row] = store.values()
    values = {name: getattr(row, name) for name in ("amount_off", "percent_off", "fixed_price")}
    assert values[column] == Decimal(value)
    assert [v for n, v in values.items() if n != column] == [None, None]
    [event] = client.events
    assert (event["action"], event["entity_id"], event["tenant_id"]) == (
        "offer.created", row.id, None
    )


@pytest.mark.parametrize(
    "wrong",
    [
        {"name": " "},
        {"eligibility": "x" * 256},
        {"discount_type": "percent", "value": "101"},
        {"discount_type": "amount", "value": "0"},
        {"discount_type": "fixed_price", "value": "-1"},
        {"value": "1.005"},
        {"value": "100000000"},
        {"ends_on": "2026-12-25"},
        {"status": "paused"},
        {"tenant_id": str(uuid4())},
    ],
)
def test_creating_refuses_bad_values(signed_in, store, wrong):
    assert signed_in().post(URL, json={"values": NEW | wrong}).status_code == 422
    assert not store


def test_editing_changes_the_given_fields_and_is_audited(signed_in, store):
    row = _offer(status="active")
    store[row.id] = row
    client = signed_in()
    answer = client.patch(
        URL, json={"id": str(row.id), "values": {"status": "paused", "value": "20"}}
    )
    assert answer.status_code == 200
    assert (row.status, row.amount_off) == ("paused", Decimal("20"))
    assert answer.json()["rows"][0]["values"]["status"] == "paused"
    assert [event["action"] for event in client.events] == ["offer.updated"]


def test_editing_an_unknown_offer_is_not_found(signed_in, store):
    body = {"id": str(uuid4()), "values": {"name": "x"}}
    assert signed_in().patch(URL, json=body).status_code == 404


@pytest.mark.parametrize(
    ("status", "values"),
    [
        ("active", {"status": "draft"}),
        ("paused", {"status": "draft"}),
        ("draft", {"status": "paused"}),
        ("draft", {"discount_type": "percent"}),
        ("draft", {"starts_on": "2027-02-01"}),
        ("draft", {"discount_type": "percent", "value": "150"}),
    ],
)
def test_editing_refuses_what_would_break_the_record(signed_in, store, status, values):
    row = _offer(status=status)
    store[row.id] = row
    client = signed_in()
    answer = client.patch(URL, json={"id": str(row.id), "values": values})
    assert answer.status_code == 422
    assert not client.events


def test_a_draft_is_deleted_and_audited(signed_in, store):
    row = _offer()
    store[row.id] = row
    client = signed_in()
    assert client.delete(f"{URL}/{row.id}").status_code == 204
    assert not store
    assert [event["action"] for event in client.events] == ["offer.deleted"]


@pytest.mark.parametrize("status", ["active", "paused"])
def test_only_a_draft_can_be_deleted(signed_in, store, status):
    row = _offer(status=status)
    store[row.id] = row
    client = signed_in()
    assert client.delete(f"{URL}/{row.id}").status_code == 409
    assert row.id in store and not client.events


def test_deleting_an_unknown_offer_is_not_found(signed_in, store):
    assert signed_in().delete(f"{URL}/{uuid4()}").status_code == 404
