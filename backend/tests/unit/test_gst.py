"""GST code routes: validation, access guards, the in-use delete guard, and the audit trail."""

from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.gst import repository
from tests.unit.fakes import actor

CODES = "/api/v1/admin/gst-codes"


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
    """In-memory codes and an `in_use` set."""
    codes: dict = {}
    in_use_ids: set = set()

    def add(session, **values):
        code_id = uuid4()
        codes[code_id] = Found(id=code_id, **values)
        return code_id

    def update(session, code_id, **values):
        vars(codes[code_id]).update(values)
        return codes[code_id]

    fakes = {
        "list_codes": lambda session, used_for=None, active=None: sorted(
            (
                c
                for c in codes.values()
                if (used_for is None or c.used_for == used_for)
                and (active is None or c.active == active)
            ),
            key=lambda c: c.code,
        ),
        "get_code": lambda session, code_id: codes.get(code_id),
        "add_code": add,
        "update_code": update,
        "delete_code": lambda session, code_id: codes.pop(code_id, None) is not None,
        "in_use": lambda session, code_id: code_id in in_use_ids,
    }
    for name, fake in fakes.items():
        monkeypatch.setattr(repository, name, fake)
    hair = add(None, code="999721", name="Hair", description="", rate=Decimal("5.00"),
               itc_allowed=False, used_for="salon_service", active=True)
    saas = add(None, code="998314", name="SaaS", description="", rate=Decimal("18.00"),
               itc_allowed=True, used_for="platform_fee", active=True)
    return Found(codes=codes, in_use=in_use_ids, hair=hair, saas=saas, events=events)


# Success


def test_list_returns_rows_sorted_by_code(signed_in, store):
    r = signed_in().get(CODES)
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert [row["values"]["code"] for row in rows] == ["998314", "999721"]
    assert rows[1]["values"] == {
        "code": "999721", "name": "Hair", "description": "",
        "rate": "5.00", "itc_allowed": False, "used_for": "salon_service", "active": True,
    }


def test_list_filters_by_used_for_and_active(signed_in, store):
    r = signed_in().get(CODES, params={"used_for": "salon_service", "active": "true"})
    assert [row["values"]["code"] for row in r.json()["rows"]] == ["999721"]


def test_add_a_code(signed_in, store):
    client = signed_in()
    body = {"values": {"code": "999722", "name": "Mani", "rate": "5",
                       "itc_allowed": False, "used_for": "salon_service"}}
    r = client.post(CODES, json=body)
    assert r.status_code == 201
    added = store.codes[next(k for k in store.codes if str(k) == r.json()["id"])]
    assert (added.code, added.used_for) == ("999722", "salon_service")
    [event] = store.events
    assert event["action"] == "gst_code.created"
    assert event["entity_type"] == "gst_code"
    assert event["changes"]["code"] == "999722" and event["changes"]["rate"] == "5"


def test_edit_a_code(signed_in, store):
    r = signed_in().patch(CODES, json={"id": str(store.hair), "values": {"rate": "9.50"}})
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"]["rate"] == "9.50"
    [event] = store.events
    assert (event["action"], event["entity_id"]) == ("gst_code.updated", store.hair)
    assert event["changes"] == {"rate": "9.50"}


def test_an_empty_edit_changes_and_logs_nothing(signed_in, store):
    r = signed_in().patch(CODES, json={"id": str(store.hair), "values": {}})
    assert r.status_code == 200
    assert store.events == []


def test_delete_a_code(signed_in, store):
    r = signed_in().delete(f"{CODES}/{store.saas}")
    assert r.status_code == 204
    assert store.saas not in store.codes
    [event] = store.events
    assert (event["action"], event["entity_id"]) == ("gst_code.deleted", store.saas)


# Refusals


def test_a_code_in_use_cannot_be_deleted(signed_in, store):
    store.in_use.add(store.hair)
    r = signed_in().delete(f"{CODES}/{store.hair}")
    assert r.status_code == 409
    assert store.hair in store.codes
    assert store.events == []


@pytest.mark.parametrize(
    "values",
    [{"active": False}, {"used_for": "platform_fee"}, {"name": "New", "active": False}],
)
def test_a_code_in_use_cannot_be_retired_or_repurposed(signed_in, store, values):
    store.in_use.add(store.hair)
    r = signed_in().patch(CODES, json={"id": str(store.hair), "values": values})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "gst_code_in_use"
    kept = store.codes[store.hair]
    assert (kept.name, kept.active, kept.used_for) == ("Hair", True, "salon_service")
    assert store.events == []


def test_a_code_in_use_can_still_be_edited(signed_in, store):
    """The edit form always sends `used_for`, so an unchanged value is not a refusal."""
    store.in_use.add(store.hair)
    values = {"name": "Haircuts", "rate": "9.50", "used_for": "salon_service", "active": True}
    r = signed_in().patch(CODES, json={"id": str(store.hair), "values": values})
    assert r.status_code == 200
    assert store.codes[store.hair].name == "Haircuts"


def test_a_retired_code_still_in_use_can_be_edited_and_restored(signed_in, store):
    """Codes retired before the rule existed must not be stuck."""
    store.in_use.add(store.hair)
    store.codes[store.hair].active = False
    client = signed_in()
    for values in ({"name": "Old", "active": False}, {"active": True}):
        r = client.patch(CODES, json={"id": str(store.hair), "values": values})
        assert r.status_code == 200


def test_an_unused_code_can_be_retired_and_repurposed(signed_in, store):
    values = {"active": False, "used_for": "platform_fee"}
    r = signed_in().patch(CODES, json={"id": str(store.hair), "values": values})
    assert r.status_code == 200


def test_a_code_taken_by_a_category_during_the_delete_is_refused(signed_in, store, monkeypatch):
    """The category appears after the in-use check, so only the foreign key stops the delete."""
    def referenced(session, code_id):
        raise IntegrityError("delete", {}, Found(sqlstate="23503"))

    monkeypatch.setattr(repository, "delete_code", referenced)
    r = signed_in().delete(f"{CODES}/{store.hair}")
    assert r.status_code == 409
    assert "used by a category" in r.json()["error"]["message"]
    assert store.events == []


def test_another_constraint_failure_during_the_delete_is_not_hidden(
    signed_in, store, monkeypatch
):
    def broken(session, code_id):
        raise IntegrityError("delete", {}, Found(sqlstate="23502"))

    monkeypatch.setattr(repository, "delete_code", broken)
    assert signed_in().delete(f"{CODES}/{store.hair}").status_code == 500


def test_a_duplicate_code_is_refused(signed_in, store, monkeypatch):
    def clash(session, **values):
        raise IntegrityError("insert", {}, Found(sqlstate="23505"))

    monkeypatch.setattr(repository, "add_code", clash)
    body = {"values": {"code": "999721", "name": "Dup", "rate": "5",
                       "itc_allowed": False, "used_for": "salon_service"}}
    assert signed_in().post(CODES, json=body).status_code == 409


def test_an_unknown_code_is_not_found(signed_in, store):
    client = signed_in()
    unknown = str(uuid4())
    assert client.patch(CODES, json={"id": unknown, "values": {"rate": "5"}}).status_code == 404
    assert client.delete(f"{CODES}/{unknown}").status_code == 404
    assert store.events == []


GOOD = {"code": "999730", "name": "X", "rate": "5", "itc_allowed": False,
        "used_for": "salon_service"}


@pytest.mark.parametrize(
    "values",
    [
        {},
        {**GOOD, "code": "99972"},  # five digits
        {**GOOD, "code": "9997211"},  # seven digits
        {**GOOD, "code": "99972a"},  # a non-digit
        {**GOOD, "rate": "-1"},
        {**GOOD, "rate": "101"},
        {**GOOD, "rate": "5.001"},  # three decimals
        {**GOOD, "rate": "NaN"},
        {**GOOD, "itc_allowed": "maybe"},
        {**GOOD, "used_for": "other"},
        {**GOOD, "extra": 1},
    ],
)
def test_a_bad_code_is_refused(signed_in, store, values):
    assert signed_in().post(CODES, json={"values": values}).status_code == 422
    assert len(store.codes) == 2


# Access

ROUTES = [
    ("GET", CODES, None),
    ("POST", CODES, {"values": {"code": "999722", "name": "X", "rate": "5",
                                "itc_allowed": False, "used_for": "salon_service"}}),
    ("PATCH", CODES, {"id": str(uuid4()), "values": {"rate": "5"}}),
    ("DELETE", f"{CODES}/{uuid4()}", None),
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
    assert signed_in(mfa_verified=False).request(method, path, json=body).status_code == 403
