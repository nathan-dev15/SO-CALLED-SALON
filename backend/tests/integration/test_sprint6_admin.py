"""Sprint 6 Super Admin routes against a real database: status, rejection email, plans,
subscriptions, settings, reports, users and audit.

Every route is checked for no session (401), the wrong role (403), and, where an id is named,
an unknown or another salon's id. The wrong-role cases use a salon owner and stylist, a
customer, and the owner of a second salon.
"""

from uuid import UUID, uuid4

import pytest

from app.core.permissions import Role
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import People, bearer, caller_headers, token_for
from .test_dashboards_and_status import _add_credentials, _get_admin_token

ADMIN = "/api/v1/admin"


@pytest.fixture
def salon(su):
    found = make_salon(Data(su))
    _add_credentials(su, found.owner)
    _add_credentials(su, found.stylist_user)
    return found


@pytest.fixture
def pending_salon(su):
    found = make_salon(Data(su), approved=False)
    _add_credentials(su, found.owner)
    return found


@pytest.fixture
def other_salon(su):
    found = make_salon(Data(su))
    _add_credentials(su, found.owner)
    return found


@pytest.fixture
def admin(client, settings, operator):
    return bearer(_get_admin_token(client, settings, operator)) | caller_headers(settings, "admin")


@pytest.fixture
def owner(client, salon):
    return bearer(token_for(client, f"{salon.owner.hex}@example.test", Role.TENANT_ADMIN))


@pytest.fixture
def stylist(client, salon):
    return bearer(token_for(client, f"{salon.stylist_user.hex}@example.test", Role.STYLIST))


@pytest.fixture
def customer(client, su):
    person = People(su).add(name="Alice")
    return bearer(token_for(client, person.email, Role.CUSTOMER))


@pytest.fixture
def other_owner(client, other_salon):
    return bearer(token_for(client, f"{other_salon.owner.hex}@example.test", Role.TENANT_ADMIN))


# (method, path, body) for every route that needs no existing id
ROUTES = [
    ("GET", f"{ADMIN}/users", None),
    ("GET", f"{ADMIN}/audit", None),
    ("GET", f"{ADMIN}/reports", None),
    ("GET", f"{ADMIN}/settings", None),
    ("PATCH", f"{ADMIN}/settings", {"id": "platform", "values": {"max_sessions": 4}}),
    ("GET", f"{ADMIN}/plans", None),
    ("POST", f"{ADMIN}/plans", {"values": {"name": "Gold", "price": "10.00"}}),
    ("PATCH", f"{ADMIN}/plans", {"id": str(uuid4()), "values": {"name": "Gold"}}),
    ("GET", f"{ADMIN}/subscriptions", None),
    (
        "POST",
        f"{ADMIN}/subscriptions",
        {"values": {"tenant_id": str(uuid4()), "plan_id": str(uuid4())}},
    ),
    ("PATCH", f"{ADMIN}/tenants/{uuid4()}/status", {"status": "active"}),
]
IDS = [f"{method} {path.split('/admin')[1].split('/')[1]}" for method, path, _ in ROUTES]


@pytest.mark.parametrize(("method", "path", "body"), ROUTES, ids=IDS)
def test_every_admin_route_refuses_a_request_without_a_session(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize(("method", "path", "body"), ROUTES, ids=IDS)
@pytest.mark.parametrize("who", ["owner", "stylist", "customer", "other_owner"])
def test_every_admin_route_refuses_everyone_but_the_super_admin(
    client, request, who, method, path, body
):
    headers = request.getfixturevalue(who)
    assert client.request(method, path, json=body, headers=headers).status_code == 403


# -- salon status and the rejection email ---------------------------------------------------


def _status(client, admin, tenant, status):
    return client.patch(f"{ADMIN}/tenants/{tenant}/status", json={"status": status}, headers=admin)


def test_a_pending_salon_is_approved_and_one_email_is_queued_to_its_owner(
    client, admin, su, pending_salon
):
    r = _status(client, admin, pending_salon.tenant, "active")
    assert (r.status_code, r.json()) == (200, {"status": "active"})
    assert su.execute(
        "SELECT approved_at IS NOT NULL FROM salon.tenants WHERE id = %s", (pending_salon.tenant,)
    ).fetchone() == (True,)
    assert su.execute(
        "SELECT kind, user_id, status, attempts FROM messaging.email_outbox WHERE tenant_id = %s",
        (pending_salon.tenant,),
    ).fetchall() == [("salon_approved", pending_salon.owner, "pending", 0)]


def test_rejecting_a_salon_queues_one_email_to_its_owner_and_audits_it(
    client, admin, su, pending_salon
):
    assert _status(client, admin, pending_salon.tenant, "rejected").status_code == 200
    assert su.execute(
        "SELECT rejected_at IS NOT NULL FROM salon.tenants WHERE id = %s", (pending_salon.tenant,)
    ).fetchone() == (True,)
    assert su.execute(
        "SELECT kind, user_id, status, attempts FROM messaging.email_outbox WHERE tenant_id = %s",
        (pending_salon.tenant,),
    ).fetchall() == [("salon_rejected", pending_salon.owner, "pending", 0)]
    assert su.execute(
        "SELECT changes FROM audit.events"
        " WHERE entity_id = %s AND action = 'tenant.status_changed'",
        (pending_salon.tenant,),
    ).fetchone() == ({"from": "pending", "to": "rejected"},)


def test_a_rejected_salon_cannot_be_decided_again_so_no_second_email_is_queued(
    client, admin, su, pending_salon
):
    assert _status(client, admin, pending_salon.tenant, "rejected").status_code == 200
    for status in ("active", "rejected", "suspended"):
        assert _status(client, admin, pending_salon.tenant, status).status_code == 422
    assert su.execute(
        "SELECT count(*) FROM messaging.email_outbox WHERE tenant_id = %s", (pending_salon.tenant,)
    ).fetchone() == (1,)


def test_suspend_and_reinstate_an_active_salon(client, admin, su, salon):
    assert _status(client, admin, salon.tenant, "suspended").json() == {"status": "suspended"}
    assert su.execute(
        "SELECT subscription_status FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ).fetchone() == ("suspended",)
    assert _status(client, admin, salon.tenant, "active").status_code == 200
    assert su.execute(
        "SELECT subscription_status FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ).fetchone() == ("active",)  # it has a plan


@pytest.mark.parametrize("move", ["rejected", "active"])
def test_an_approved_salon_cannot_be_rejected_or_approved_again(client, admin, salon, move):
    assert _status(client, admin, salon.tenant, move).status_code == 422


def test_an_unknown_salon_is_404_and_an_unknown_status_is_422(client, admin, salon):
    assert _status(client, admin, uuid4(), "active").status_code == 404
    assert _status(client, admin, salon.tenant, "deleted").status_code == 422
    assert client.patch(
        f"{ADMIN}/tenants/not-a-uuid/status", json={"status": "active"}, headers=admin
    ).status_code == 422


def test_a_decision_on_one_salon_leaves_the_other_alone(
    client, admin, su, pending_salon, other_salon
):
    _status(client, admin, pending_salon.tenant, "rejected")
    assert su.execute(
        "SELECT rejected_at IS NULL, subscription_status FROM salon.tenants WHERE id = %s",
        (other_salon.tenant,),
    ).fetchone() == (True, "trial")


# -- plans and subscriptions ----------------------------------------------------------------


def _plan(client, admin, **values):
    body = {"values": {"name": f"Plan {uuid4().hex[:6]}", "price": "49.99"} | values}
    r = client.post(f"{ADMIN}/plans", json=body, headers=admin)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_a_plan_is_created_listed_and_changed(client, admin, su):
    plan_id = _plan(client, admin, billing_interval="yearly")
    rows = client.get(f"{ADMIN}/plans", headers=admin).json()["rows"]
    assert plan_id in [row["id"] for row in rows]
    r = client.patch(
        f"{ADMIN}/plans", json={"id": plan_id, "values": {"price": "59.00"}}, headers=admin
    )
    assert r.status_code == 200
    assert su.execute(
        "SELECT price, billing_interval FROM platform.plans WHERE id = %s", (plan_id,)
    ).fetchone() == (59, "yearly")


@pytest.mark.parametrize(
    "values",
    [{"price": "NaN"}, {"price": "-1"}, {"price": "123456789012"}, {"billing_interval": "weekly"}],
)
def test_a_plan_the_database_would_refuse_is_422_not_500(client, admin, values):
    body = {"values": {"name": "Bad", "price": "10"} | values}
    assert client.post(f"{ADMIN}/plans", json=body, headers=admin).status_code == 422


def test_changing_an_unknown_plan_is_404(client, admin):
    r = client.patch(
        f"{ADMIN}/plans", json={"id": str(uuid4()), "values": {"name": "X"}}, headers=admin
    )
    assert r.status_code == 404


def _assign(client, admin, tenant, plan):
    body = {"values": {"tenant_id": str(tenant), "plan_id": str(plan)}}
    return client.post(f"{ADMIN}/subscriptions", json=body, headers=admin)


def test_assigning_a_plan_to_a_trial_salon_makes_it_active(client, admin, su, salon):
    plan_id = _plan(client, admin)
    assert _assign(client, admin, salon.tenant, plan_id).status_code == 200
    assert su.execute(
        "SELECT plan_id, subscription_status FROM salon.tenants WHERE id = %s", (salon.tenant,)
    ).fetchone() == (UUID(plan_id), "active")
    rows = client.get(f"{ADMIN}/subscriptions", headers=admin).json()["rows"]
    assert any(row["values"]["subscription_status"] == "active" for row in rows)


@pytest.mark.parametrize("state", ["suspended", "rejected", "closed"])
def test_a_plan_cannot_be_assigned_to_a_salon_that_is_not_live(client, admin, su, salon, state):
    if state == "suspended":
        su.execute(
            "UPDATE salon.tenants SET subscription_status = 'suspended' WHERE id = %s",
            (salon.tenant,),
        )
    elif state == "rejected":
        su.execute("UPDATE salon.tenants SET rejected_at = now() WHERE id = %s", (salon.tenant,))
    else:
        su.execute(
            "UPDATE salon.tenants SET subscription_status = 'suspended', closed_at = now()"
            " WHERE id = %s",
            (salon.tenant,),
        )
    assert _assign(client, admin, salon.tenant, _plan(client, admin)).status_code == 409


def test_assigning_with_an_unknown_salon_or_plan_is_404(client, admin, salon):
    assert _assign(client, admin, uuid4(), _plan(client, admin)).status_code == 404
    assert _assign(client, admin, salon.tenant, uuid4()).status_code == 404


def test_malformed_ids_are_422_not_500(client, admin):
    for body in ({"tenant_id": "nope", "plan_id": str(uuid4())},
                 {"tenant_id": str(uuid4()), "plan_id": "nope"}):
        r = client.post(f"{ADMIN}/subscriptions", json={"values": body}, headers=admin)
        assert r.status_code == 422


def test_an_owner_reads_only_their_own_subscription(client, owner, other_owner, salon):
    mine = client.get("/api/v1/partner/subscriptions", headers=owner)
    theirs = client.get("/api/v1/partner/subscriptions", headers=other_owner)
    assert mine.status_code == theirs.status_code == 200
    assert str(salon.tenant) not in theirs.text
    assert client.get("/api/v1/partner/subscriptions").status_code == 401


def test_the_owner_sees_the_plan_assigned_to_their_salon_and_the_other_owner_does_not(
    client, admin, owner, other_owner, salon
):
    name = f"Visible plan {uuid4().hex[:8]}"
    assert _assign(client, admin, salon.tenant, _plan(client, admin, name=name)).status_code == 200
    assert name in client.get("/api/v1/partner/subscriptions", headers=owner).text
    assert name not in client.get("/api/v1/partner/subscriptions", headers=other_owner).text


@pytest.mark.parametrize("who", ["stylist", "customer", "admin"])
def test_only_a_salon_owner_may_read_a_salon_subscription(request, client, who):
    headers = request.getfixturevalue(who)
    assert client.get("/api/v1/partner/subscriptions", headers=headers).status_code == 403


# -- settings, reports, users and audit -----------------------------------------------------


def test_settings_are_read_and_changed(client, admin, su):
    before = client.get(f"{ADMIN}/settings", headers=admin).json()["rows"][0]
    assert before["id"] == "platform"
    r = client.patch(
        f"{ADMIN}/settings", json={"id": "platform", "values": {"max_sessions": 7}}, headers=admin
    )
    assert r.status_code == 200
    assert client.get(f"{ADMIN}/settings", headers=admin).json()["rows"][0]["values"][
        "max_sessions"
    ] == 7
    assert su.execute(
        "SELECT count(*) FROM audit.events WHERE action = 'settings.updated'"
    ).fetchone()[0] >= 1


@pytest.mark.parametrize(
    "body",
    [
        {"id": "platform", "values": {"max_sessions": 0}},
        {"id": "platform", "values": {"unknown": 1}},
        {"id": "other", "values": {"max_sessions": 3}},
    ],
)
def test_settings_refuse_bad_input(client, admin, body):
    assert client.patch(f"{ADMIN}/settings", json=body, headers=admin).status_code == 422


def test_the_report_has_one_row_per_day_and_is_rate_limited(
    client, admin, frozen_rate_limit_clock
):
    first = client.get(f"{ADMIN}/reports", headers=admin)
    assert first.status_code == 200
    rows = first.json()["rows"]
    assert len(rows) == 30
    assert {"period", "revenue", "bookings", "new_salons"} <= set(rows[0]["values"])
    codes = [client.get(f"{ADMIN}/reports", headers=admin).status_code for _ in range(6)]
    assert codes == [200, 200, 200, 200, 200, 429]  # 6 a minute per admin, one already used


def test_users_and_audit_pages_are_returned(client, admin, salon):
    users = client.get(f"{ADMIN}/users?limit=2", headers=admin)
    assert users.status_code == 200 and len(users.json()["rows"]) <= 2
    audit = client.get(f"{ADMIN}/audit", headers=admin)
    assert audit.status_code == 200
    assert "rows" in audit.json()
