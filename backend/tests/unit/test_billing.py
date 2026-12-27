"""Plans and subscriptions routes — validation, access guards, and response shapes."""

from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.billing import repository as billing_repo
from app.modules.billing import service as billing_service
from app.modules.identity import actor as actor_module
from tests.unit.fakes import actor, switching

ADMIN = "/api/v1/admin"
PARTNER = "/api/v1/partner"


@pytest.fixture
def signed_in(app, monkeypatch):
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: None
    )

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.who = who
        return client

    return sign_in


def plan(**values) -> Found:
    """A plan row as the repository sends it: `active` and the salon count included."""
    return Found(**{"active": True, "salons": 0, "description": ""} | values)


@pytest.fixture
def plans(monkeypatch):
    """In-memory plan store."""
    store: dict = {}

    def _list(session, *, include_inactive=False):
        rows = list(store.values())
        return rows if include_inactive else [p for p in rows if p.active]

    def _add(session, *, name, price, billing_interval, description=""):
        pid = uuid4()
        store[pid] = plan(
            id=pid, name=name, price=price, billing_interval=billing_interval,
            description=description,
        )
        return pid

    def _get(session, plan_id):
        return store.get(plan_id)

    def _update(session, plan_id, **values):
        p = store.get(plan_id)
        if p is None:
            return None
        vars(p).update(values)
        return p

    monkeypatch.setattr(billing_repo, "list_plans", _list)
    monkeypatch.setattr(billing_repo, "plan_row", _get)
    monkeypatch.setattr(billing_repo, "add_plan", _add)
    monkeypatch.setattr(billing_repo, "get_plan", _get)
    monkeypatch.setattr(billing_repo, "update_plan", _update)
    return store


@pytest.fixture
def subscriptions(monkeypatch, plans):
    """In-memory tenant-subscription store; `.locks` lists the advisory locks taken."""

    class Store(dict):
        locks: list

    tenants = Store()

    def _list(session):
        return list(tenants.values())

    def _assign(session, tenant_id, plan_id):
        t = tenants.get(tenant_id)
        if t is None or t.subscription_status == "suspended" or getattr(t, "rejected", False):
            return None  # the real query refuses a salon that cannot trade
        plan = plans.get(plan_id)
        t.plan_id = plan_id
        if t.subscription_status == "trial":
            t.subscription_status = "active"
        t.plan_name = plan.name if plan else ""
        return t

    def _owner_sub(session, tenant_id):
        return tenants.get(tenant_id)

    monkeypatch.setattr(billing_repo, "list_subscriptions", _list)
    monkeypatch.setattr(billing_repo, "assign_plan", _assign)
    monkeypatch.setattr(
        billing_repo, "tenant_exists", lambda session, tenant_id: tenant_id in tenants
    )
    locks = switching(monkeypatch, billing_service)
    monkeypatch.setattr(billing_repo, "tenant_subscription", _owner_sub)

    # seed a tenant that the owner role test can use
    tid = uuid4()
    tenants[tid] = Found(
        id=tid,
        tenant_name="Happy Cuts",
        plan_name="",
        plan_id=None,
        subscription_status="trial",
        billing_interval="monthly",
        price=Decimal("0"),
    )
    tenants.locks = locks
    return tenants, tid


# ── GET /admin/plans ───────────────────────────────────────────────────────


def test_list_plans_empty(signed_in, plans):
    client = signed_in()
    r = client.get(f"{ADMIN}/plans")
    assert r.status_code == 200
    assert r.json() == {"rows": []}


def test_list_plans_returns_rows(signed_in, plans):
    plans[uuid4()] = plan(
        id=uuid4(), name="Starter", price=Decimal("29.99"), billing_interval="monthly"
    )
    client = signed_in()
    r = client.get(f"{ADMIN}/plans")
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert len(rows) == 1
    assert rows[0]["values"]["name"] == "Starter"
    assert rows[0]["values"]["billing_interval"] == "monthly"


def test_list_plans_requires_auth(app):
    r = TestClient(app).get(f"{ADMIN}/plans")
    assert r.status_code == 401


def test_list_plans_forbids_owner(signed_in, plans):
    client = signed_in(Role.TENANT_ADMIN)
    r = client.get(f"{ADMIN}/plans")
    assert r.status_code == 403


# ── POST /admin/plans ──────────────────────────────────────────────────────


def test_create_plan(signed_in, plans):
    client = signed_in()
    r = client.post(
        f"{ADMIN}/plans",
        json={"values": {"name": "Pro", "price": "49.99", "billing_interval": "monthly"}},
    )
    assert r.status_code == 201
    assert "id" in r.json()
    assert len(plans) == 1


def test_create_plan_missing_name(signed_in, plans):
    client = signed_in()
    r = client.post(
        f"{ADMIN}/plans", json={"values": {"price": "10.00", "billing_interval": "monthly"}}
    )
    assert r.status_code == 422


@pytest.mark.parametrize(
    "values",
    [
        {"name": "Pro", "price": "NaN"},
        {"name": "Pro", "price": "Infinity"},
        {"name": "Pro", "price": "-1"},
        {"name": "Pro", "price": "123456789012"},
        {"name": "Pro", "price": "10.001"},
        {"name": "Pro", "price": "10", "billing_interval": "weekly"},
    ],
)
def test_create_plan_refuses_values_the_database_would_reject(signed_in, plans, values):
    r = signed_in().post(f"{ADMIN}/plans", json={"values": values})
    assert r.status_code == 422
    assert not plans


def test_patch_plan_refuses_a_bad_interval(signed_in, plans):
    r = signed_in().patch(
        f"{ADMIN}/plans", json={"id": str(uuid4()), "values": {"billing_interval": "weekly"}}
    )
    assert r.status_code == 422


@pytest.mark.parametrize("body", [
    {"tenant_id": "nope", "plan_id": str(uuid4())},
    {"tenant_id": str(uuid4()), "plan_id": "nope"},
])
def test_assign_subscription_refuses_malformed_ids_with_422_not_500(signed_in, subscriptions, body):
    r = signed_in().post(f"{ADMIN}/subscriptions", json={"values": body})
    assert r.status_code == 422


def test_create_plan_requires_auth(app):
    r = TestClient(app).post(
        f"{ADMIN}/plans",
        json={"values": {"name": "X", "price": "9.99", "billing_interval": "monthly"}},
    )
    assert r.status_code == 401


def test_create_plan_forbids_stylist(signed_in, plans):
    client = signed_in(Role.STYLIST)
    r = client.post(
        f"{ADMIN}/plans",
        json={"values": {"name": "X", "price": "9.99", "billing_interval": "monthly"}},
    )
    assert r.status_code == 403


# ── PATCH /admin/plans ─────────────────────────────────────────────────────


def test_patch_plan_name(signed_in, plans):
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Old", price=Decimal("5"), billing_interval="monthly")
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/plans", json={"id": str(pid), "values": {"name": "New"}}
    )
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"]["name"] == "New"


def test_patch_plan_not_found(signed_in, plans):
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/plans",
        json={"id": str(uuid4()), "values": {"name": "X"}},
    )
    assert r.status_code == 404


def test_patch_plan_requires_auth(app):
    r = TestClient(app).patch(
        f"{ADMIN}/plans", json={"id": str(uuid4()), "values": {"name": "Y"}}
    )
    assert r.status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST, Role.CUSTOMER])
def test_only_the_super_admin_may_change_a_plan(signed_in, plans, role):
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Old", price=Decimal("5"), billing_interval="monthly")
    r = signed_in(role).patch(f"{ADMIN}/plans", json={"id": str(pid), "values": {"name": "New"}})
    assert r.status_code == 403
    assert plans[pid].name == "Old"


@pytest.mark.parametrize("interval", ["monthly", "quarterly", "half_yearly", "yearly"])
def test_a_plan_keeps_its_term_and_description(signed_in, plans, interval):
    client = signed_in()
    values = {
        "name": "Pro", "price": "1499", "billing_interval": interval,
        "description": " All core features ",
    }
    assert client.post(f"{ADMIN}/plans", json={"values": values}).status_code == 201
    stored = next(iter(plans.values()))
    assert (stored.billing_interval, stored.description) == (interval, "All core features")


def test_a_description_can_be_emptied(signed_in, plans):
    pid = uuid4()
    plans[pid] = plan(
        id=pid, name="Old", price=Decimal("5"), billing_interval="monthly", description="Was here"
    )
    r = signed_in().patch(f"{ADMIN}/plans", json={"id": str(pid), "values": {"description": ""}})
    assert r.status_code == 200
    assert plans[pid].description == ""


# ── GET /admin/subscriptions ───────────────────────────────────────────────


def test_list_subscriptions_empty(signed_in, subscriptions):
    tenants, _ = subscriptions
    tenants.clear()
    client = signed_in()
    r = client.get(f"{ADMIN}/subscriptions")
    assert r.status_code == 200
    assert r.json()["rows"] == []


def test_list_subscriptions_returns_rows(signed_in, subscriptions):
    client = signed_in()
    r = client.get(f"{ADMIN}/subscriptions")
    assert r.status_code == 200
    rows = r.json()["rows"]
    assert len(rows) == 1
    assert rows[0]["values"]["tenant_name"] == "Happy Cuts"


def test_list_subscriptions_requires_auth(app):
    r = TestClient(app).get(f"{ADMIN}/subscriptions")
    assert r.status_code == 401


def test_list_subscriptions_forbids_stylist(signed_in, subscriptions):
    client = signed_in(Role.STYLIST)
    r = client.get(f"{ADMIN}/subscriptions")
    assert r.status_code == 403


# ── POST /admin/subscriptions ──────────────────────────────────────────────


def test_assign_subscription(signed_in, subscriptions, plans):
    tenants, tid = subscriptions
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Starter", price=Decimal("29"), billing_interval="monthly")
    client = signed_in()
    r = client.post(
        f"{ADMIN}/subscriptions",
        json={"values": {"tenant_id": str(tid), "plan_id": str(pid)}},
    )
    assert r.status_code == 200
    row = r.json()["rows"][0]
    assert row["values"]["subscription_status"] == "active"
    assert row["values"]["plan_name"] == "Starter"


def _assign_to(client, tid, pid):
    return client.post(
        f"{ADMIN}/subscriptions", json={"values": {"tenant_id": str(tid), "plan_id": str(pid)}}
    )


def test_assigning_a_plan_locks_the_salon_like_a_status_change(signed_in, subscriptions, plans):
    tenants, tid = subscriptions
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Starter", price=Decimal("29"), billing_interval="monthly")
    assert _assign_to(signed_in(), tid, pid).status_code == 200
    assert tenants.locks == [("catalog", tid)]


@pytest.mark.parametrize("blocked", [{"subscription_status": "suspended"}, {"rejected": True}])
def test_a_suspended_closed_or_rejected_salon_is_not_given_a_plan(
    signed_in, subscriptions, plans, blocked
):
    tenants, tid = subscriptions
    vars(tenants[tid]).update(blocked)
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Starter", price=Decimal("29"), billing_interval="monthly")
    r = _assign_to(signed_in(), tid, pid)
    assert r.status_code == 409
    assert tenants[tid].plan_id is None


def test_changing_the_plan_of_an_active_salon_keeps_it_active(signed_in, subscriptions, plans):
    tenants, tid = subscriptions
    tenants[tid].subscription_status = "active"
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Pro", price=Decimal("59"), billing_interval="monthly")
    r = _assign_to(signed_in(), tid, pid)
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"]["subscription_status"] == "active"


def test_assign_subscription_plan_not_found(signed_in, subscriptions):
    _, tid = subscriptions
    client = signed_in()
    r = client.post(
        f"{ADMIN}/subscriptions",
        json={"values": {"tenant_id": str(tid), "plan_id": str(uuid4())}},
    )
    assert r.status_code == 404


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST, Role.CUSTOMER])
def test_only_the_super_admin_may_assign_a_plan(signed_in, subscriptions, plans, role):
    tenants, tid = subscriptions
    pid = uuid4()
    plans[pid] = plan(id=pid, name="Starter", price=Decimal("29"), billing_interval="monthly")
    r = _assign_to(signed_in(role), tid, pid)
    assert r.status_code == 403
    assert tenants[tid].plan_id is None


def test_assign_subscription_requires_auth(app):
    r = TestClient(app).post(
        f"{ADMIN}/subscriptions",
        json={"values": {"tenant_id": str(uuid4()), "plan_id": str(uuid4())}},
    )
    assert r.status_code == 401


# ── GET /partner/subscriptions ─────────────────────────────────────────────


def test_owner_subscription_trial(app, monkeypatch, subscriptions):
    tenants, tid = subscriptions
    monkeypatch.setattr(actor_module, "record_event", lambda session, **event: None)

    who = actor(Role.TENANT_ADMIN)
    object.__setattr__(who.principal, "tenant_id", tid)
    app.dependency_overrides[current_principal] = lambda: who.principal
    app.dependency_overrides[caller_database] = lambda: who.db
    client = TestClient(app)

    r = client.get(f"{PARTNER}/subscriptions")
    assert r.status_code == 200
    row = r.json()["rows"][0]
    assert row["values"]["subscription_status"] == "trial"


def test_owner_subscription_requires_auth(app):
    r = TestClient(app).get(f"{PARTNER}/subscriptions")
    assert r.status_code == 401


def test_owner_subscription_forbids_admin(signed_in, subscriptions):
    client = signed_in(Role.SUPER_ADMIN)
    r = client.get(f"{PARTNER}/subscriptions")
    assert r.status_code == 403
