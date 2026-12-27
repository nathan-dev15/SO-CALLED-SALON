"""Salon offers as Super Admin sees them: list, block and unblock. The repository is replaced."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.identity import actor as actor_module
from app.modules.salon_offers import repository, service
from tests.unit.fakes import actor

URL = "/api/v1/admin/salon-offers"
TODAY = date(2026, 12, 27)


def _offer(**values):
    defaults = {
        "id": uuid4(), "tenant_id": uuid4(), "name": "Fresh Cut Special",
        "salon_name": "Lotus", "services": "Haircut", "discount_type": "fixed_price",
        "amount_off": None, "percent_off": None, "fixed_price": Decimal("160.00"),
        "status": "active", "moderation": "approved", "starts_on": date(2026, 12, 26),
        "ends_on": date(2027, 1, 25),
    }
    return Found(**defaults | values)


@pytest.fixture
def store(monkeypatch):
    rows: dict = {}
    asked: list = []

    def listed(session, *, limit, offset, **kwargs):
        asked.append(kwargs)
        return list(rows.values())[offset : offset + limit]

    def change(session, offer_id, moderation):
        rows[offer_id].moderation = moderation

    monkeypatch.setattr(repository, "offers", listed)
    monkeypatch.setattr(
        repository,
        "offer_counts",
        lambda s, filters, today: (2, [("active", "Lotus", "running", 1),
                                       ("blocked", "Anna", "expired", 1)]),
    )
    monkeypatch.setattr(repository, "offer", lambda s, offer_id, lock=False: rows.get(offer_id))
    monkeypatch.setattr(repository, "set_moderation", change)
    monkeypatch.setattr(service, "india_today", lambda: TODAY)
    return Found(rows=rows, asked=asked)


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


def _block(offer_id, moderation="blocked"):
    return {"id": str(offer_id), "values": {"moderation": moderation}}


@pytest.mark.parametrize("method", ["get", "patch"])
def test_every_route_needs_a_session(app, method):
    body = _block(uuid4()) if method == "patch" else None
    assert TestClient(app).request(method, URL, json=body).status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
@pytest.mark.parametrize("method", ["get", "patch"])
def test_every_route_refuses_other_roles(signed_in, store, role, method):
    body = _block(uuid4()) if method == "patch" else None
    assert signed_in(role).request(method, URL, json=body).status_code == 403


@pytest.mark.parametrize("method", ["post", "delete"])
def test_super_admin_never_creates_or_removes_a_salon_offer(signed_in, store, method):
    assert signed_in().request(method, URL).status_code == 405


def test_the_list_answers_rows_and_filter_counts(signed_in, store):
    row = _offer()
    store.rows[row.id] = row
    body = signed_in().get(URL).json()
    assert body["rows"][0]["values"] == {
        "name": "Fresh Cut Special", "salon_name": "Lotus", "services": "Haircut",
        "discount_type": "fixed_price", "value": "160.00", "starts_on": "2026-12-26",
        "ends_on": "2027-01-25", "status": "active", "moderation": "approved",
    }
    assert (body["total"], body["all_total"]) == (2, 2)
    assert body["options"]["salon"] == [
        {"value": "Anna", "count": 1}, {"value": "Lotus", "count": 1}
    ]
    assert [c["value"] for c in body["options"]["status"]] == [
        "draft", "active", "paused", "blocked"
    ]
    assert body["options"]["validity"] == [
        {"value": "running", "count": 1},
        {"value": "upcoming", "count": 0},
        {"value": "expired", "count": 1},
    ]


def test_the_list_passes_its_filters_and_todays_india_date_on(signed_in, store):
    signed_in().get(f"{URL}?search=cut&status=blocked&salon=Lotus&validity=upcoming")
    [asked] = store.asked
    filters = asked["filters"]
    assert (filters.search, filters.status, filters.salon, filters.validity) == (
        "cut", "blocked", "Lotus", "upcoming"
    )
    assert asked["today"] == TODAY


@pytest.mark.parametrize("query", ["status=approved", "validity=soon", "sort=id"])
def test_the_list_refuses_unknown_filters(signed_in, store, query):
    assert signed_in().get(f"{URL}?{query}").status_code == 422


def test_block_then_unblock_each_audited_against_the_salon(signed_in, store):
    row = _offer()
    store.rows[row.id] = row
    client = signed_in()
    answer = client.patch(URL, json=_block(row.id))
    assert answer.status_code == 200 and row.moderation == "blocked"
    assert answer.json()["rows"][0]["values"]["moderation"] == "blocked"
    assert client.patch(URL, json=_block(row.id, "approved")).status_code == 200
    assert row.moderation == "approved"
    assert [(e["action"], e["entity_id"], e["tenant_id"]) for e in client.events] == [
        ("salon_offer.blocked", row.id, row.tenant_id),
        ("salon_offer.unblocked", row.id, row.tenant_id),
    ]


def test_blocking_twice_changes_and_records_nothing_more(signed_in, store):
    row = _offer(moderation="blocked")
    store.rows[row.id] = row
    client = signed_in()
    assert client.patch(URL, json=_block(row.id)).status_code == 200
    assert not client.events


def test_an_unknown_offer_is_not_found(signed_in, store):
    assert signed_in().patch(URL, json=_block(uuid4())).status_code == 404


@pytest.mark.parametrize(
    "values", [{"moderation": "rejected"}, {"moderation": "blocked", "name": "x"}, {}]
)
def test_only_the_moderation_can_be_changed(signed_in, store, values):
    row = _offer()
    store.rows[row.id] = row
    assert signed_in().patch(URL, json={"id": str(row.id), "values": values}).status_code == 422
