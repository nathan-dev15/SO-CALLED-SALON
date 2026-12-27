"""Platform fee routes: validation, access guards, the zero slab, and the audit trail."""

from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.fees import repository
from tests.unit.fakes import actor

FEES = "/api/v1/admin/fees"
WAIVER = f"{FEES}/waiver"


@pytest.fixture
def signed_in(app):
    def sign_in(role=Role.SUPER_ADMIN, **principal):
        who = actor(role, **principal)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.who = who
        return client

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
    """In-memory slabs and the waiver."""
    slabs: dict = {}
    settings = Found(launch_waiver=True)

    def add(session, *, from_amount, fee):
        slab_id = uuid4()
        slabs[slab_id] = Found(id=slab_id, from_amount=from_amount, fee=fee)
        return slab_id

    def update(session, slab_id, **values):
        vars(slabs[slab_id]).update(values)
        return slabs[slab_id]

    def set_waiver(session, on):
        settings.launch_waiver = on
        return True

    fakes = {
        "list_slabs": lambda session: sorted(slabs.values(), key=lambda s: s.from_amount),
        "get_slab": lambda session, slab_id: slabs.get(slab_id),
        "add_slab": add,
        "update_slab": update,
        "delete_slab": lambda session, slab_id: slabs.pop(slab_id, None) is not None,
        "launch_waiver": lambda session: settings.launch_waiver,
        "set_launch_waiver": set_waiver,
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(repository, name, fake)
    zero = add(None, from_amount=Decimal("0.00"), fee=Decimal("30.00"))
    two = add(None, from_amount=Decimal("200.00"), fee=Decimal("40.00"))
    return Found(slabs=slabs, settings=settings, zero=zero, two=two, events=events)


# Success


def test_the_policy_is_the_slabs_in_order_and_the_waiver(signed_in, store):
    r = signed_in().get(FEES)
    assert r.status_code == 200
    assert r.json() == {
        "rows": [
            {"id": str(store.zero), "values": {"from_amount": "0.00", "fee": "30.00"}},
            {"id": str(store.two), "values": {"from_amount": "200.00", "fee": "40.00"}},
        ],
        "launch_waiver": True,
    }


def test_add_a_slab(signed_in, store):
    client = signed_in()
    r = client.post(FEES, json={"values": {"from_amount": "500", "fee": "50"}})
    assert r.status_code == 201
    added = store.slabs[next(k for k in store.slabs if str(k) == r.json()["id"])]
    assert (added.from_amount, added.fee) == (Decimal("500"), Decimal("50"))
    [event] = store.events
    assert event["action"] == "fee_slab.created"
    assert event["entity_type"] == "fee_slab"
    assert event["changes"] == {"from_amount": "500", "fee": "50"}
    assert event["actor_user_id"] == client.who.principal.user_id


def test_edit_a_fee(signed_in, store):
    r = signed_in().patch(FEES, json={"id": str(store.two), "values": {"fee": "45.50"}})
    assert r.status_code == 200
    assert r.json()["rows"] == [
        {"id": str(store.two), "values": {"from_amount": "200.00", "fee": "45.50"}}
    ]
    [event] = store.events
    assert (event["action"], event["entity_id"]) == ("fee_slab.updated", store.two)
    assert event["changes"] == {"fee": "45.50"}


def test_the_zero_slab_keeps_its_start_but_its_fee_can_change(signed_in, store):
    body = {"id": str(store.zero), "values": {"from_amount": "0", "fee": "35"}}
    assert signed_in().patch(FEES, json=body).status_code == 200
    assert store.slabs[store.zero].fee == Decimal("35")


def test_an_empty_edit_changes_and_logs_nothing(signed_in, store):
    r = signed_in().patch(FEES, json={"id": str(store.two), "values": {}})
    assert r.status_code == 200
    assert store.events == []


def test_delete_a_slab(signed_in, store):
    r = signed_in().delete(f"{FEES}/{store.two}")
    assert r.status_code == 204
    assert list(store.slabs) == [store.zero]
    [event] = store.events
    assert (event["action"], event["entity_id"]) == ("fee_slab.deleted", store.two)
    assert event["changes"] == {"from_amount": "200.00", "fee": "40.00"}


@pytest.mark.parametrize("on", [False, True])
def test_switch_the_waiver(signed_in, store, on):
    r = signed_in().patch(WAIVER, json={"values": {"launch_waiver": on}})
    assert r.status_code == 204
    assert store.settings.launch_waiver is on
    [event] = store.events
    assert event["action"] == "fee_waiver.updated"
    assert event["entity_type"] == "fee_settings"
    assert event["changes"] == {"launch_waiver": on}


# Refusals


def test_the_zero_slab_cannot_be_moved(signed_in, store):
    r = signed_in().patch(FEES, json={"id": str(store.zero), "values": {"from_amount": "10"}})
    assert r.status_code == 409
    assert store.slabs[store.zero].from_amount == 0
    assert store.events == []


def test_the_zero_slab_cannot_be_deleted(signed_in, store):
    assert signed_in().delete(f"{FEES}/{store.zero}").status_code == 409
    assert store.zero in store.slabs
    assert store.events == []


def test_an_unknown_slab_is_not_found(signed_in, store):
    client = signed_in()
    unknown = str(uuid4())
    assert client.patch(FEES, json={"id": unknown, "values": {"fee": "1"}}).status_code == 404
    assert client.patch(FEES, json={"id": unknown, "values": {}}).status_code == 404
    assert client.delete(f"{FEES}/{unknown}").status_code == 404
    assert store.events == []


def test_a_missing_settings_row_is_not_found(signed_in, store, monkeypatch):
    monkeypatch.setattr(repository, "set_launch_waiver", lambda session, on: False)
    monkeypatch.setattr(repository, "launch_waiver", lambda session: None)
    client = signed_in()
    assert client.patch(WAIVER, json={"values": {"launch_waiver": True}}).status_code == 404
    assert client.get(FEES).status_code == 404
    assert store.events == []


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"from_amount": "100"},
        {"fee": "10"},
        {"from_amount": "-1", "fee": "10"},
        {"from_amount": "100", "fee": "-1"},
        {"from_amount": "100", "fee": "1.001"},
        {"from_amount": "100000000", "fee": "1"},
        {"from_amount": "NaN", "fee": "1"},
        {"from_amount": "100", "fee": None},
        {"from_amount": "100", "fee": "1", "extra": 1},
    ],
)
def test_a_bad_new_slab_is_refused(signed_in, store, values):
    assert signed_in().post(FEES, json={"values": values}).status_code == 422
    assert len(store.slabs) == 2


@pytest.mark.parametrize("values", [{"fee": "-1"}, {"from_amount": None}, {"other": 1}])
def test_a_bad_edit_is_refused(signed_in, store, values):
    r = signed_in().patch(FEES, json={"id": str(store.two), "values": values})
    assert r.status_code == 422


@pytest.mark.parametrize("values", [{}, {"launch_waiver": "maybe"}, {"launch_waiver": 0}])
def test_a_bad_waiver_is_refused(signed_in, store, values):
    assert signed_in().patch(WAIVER, json={"values": values}).status_code == 422
    assert store.settings.launch_waiver is True


# Access

ROUTES = [
    ("GET", FEES, None),
    ("POST", FEES, {"values": {"from_amount": "1", "fee": "1"}}),
    ("PATCH", FEES, {"id": str(uuid4()), "values": {"fee": "1"}}),
    ("DELETE", f"{FEES}/{uuid4()}", None),
    ("PATCH", WAIVER, {"values": {"launch_waiver": False}}),
]


@pytest.mark.parametrize("method, path, body", ROUTES)
def test_no_session_is_401(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST, Role.CUSTOMER])
@pytest.mark.parametrize("method, path, body", ROUTES)
def test_other_roles_are_403(signed_in, store, role, method, path, body):
    assert signed_in(role).request(method, path, json=body).status_code == 403
    assert store.events == []


@pytest.mark.parametrize("method, path, body", ROUTES)
def test_an_admin_without_mfa_is_403(signed_in, store, method, path, body):
    client = signed_in(mfa_verified=False)
    assert client.request(method, path, json=body).status_code == 403
