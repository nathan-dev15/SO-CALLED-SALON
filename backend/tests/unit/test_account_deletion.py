"""`DELETE /api/v1/account`: who may call it, what it needs, and what it does in which order."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.api.services import get_limiter
from app.core.errors import AppError
from app.core.permissions import Role
from app.modules.account import repository
from app.modules.account import service as account_service
from app.modules.identity import actor as actor_module
from tests.unit.fakes import actor

URL = "/api/v1/account"
PASSWORD = "correct horse battery"
CONFIRM = {"confirm": True, "password": PASSWORD}
# What every deletion does first: count the attempt, check the password, give the attempt back.
PRE = ["limit:count", "role:AUTH", "password_hash", "verify", "limit:give_back"]


def delete(client, body=CONFIRM):
    return client.request("DELETE", URL, json=body)


# What a person who is staff and also booked elsewhere as a customer has ended (L-7).
OWN_BOOKINGS = ["role:CUSTOMER", "cancel", "release", "scope:None"]


def _switch(session, role, calls):
    session.role = role
    calls.append(f"role:{role.name}")


def _booking(**values):
    defaults = {
        "appointment_id": uuid4(), "customer_id": uuid4(), "total": Decimal("450.00"),
        "starts_at": datetime(2027, 1, 5, 10, 0, tzinfo=UTC),
        "ends_at": datetime(2027, 1, 5, 10, 30, tzinfo=UTC),
    }
    return repository.Cancelled(**defaults | values)


@pytest.fixture
def steps(monkeypatch):
    """Replaces every database effect with a note in `steps.calls`; nothing real runs."""
    calls: list = []
    audit: list = []
    notices: list = []
    state = {"anonymised": True, "cancelled": 2, "released": 1, "closed": [], "staff": False}

    class Limiter:
        def count(self, checks):
            calls.append("limit:count")
            limiter.checks.extend(checks)
            return ["counted"]

        def give_back(self, counted):
            calls.append("limit:give_back")

    limiter = Limiter()
    limiter.checks = []
    monkeypatch.setattr(
        repository, "password_hash", lambda s, user_id: calls.append("password_hash") or "stored"
    )
    monkeypatch.setattr(
        account_service,
        "verify_password",
        lambda password, stored: calls.append("verify") or password == PASSWORD,
    )
    monkeypatch.setattr(
        repository,
        "has_active_membership",
        lambda s, user_id: calls.append("membership_check") or state["staff"],
    )

    monkeypatch.setattr(actor_module, "record_event", lambda session, **event: audit.append(event))
    monkeypatch.setattr(
        account_service, "advisory_lock", lambda s, ns, key: calls.append(f"lock:{ns}")
    )
    monkeypatch.setattr(
        account_service, "set_scope", lambda s, scope: calls.append(f"scope:{scope.tenant_id}")
    )
    monkeypatch.setattr(
        account_service, "switch_role", lambda s, role: _switch(s, role, calls)
    )

    def cancel(session, *, customer_id):
        calls.append("cancel")
        return state["cancelled"]

    def release(session, *, customer_id):
        calls.append("release")
        return state["released"]

    def anonymise(session, user_id):
        calls.append("anonymise")
        return state["anonymised"]

    monkeypatch.setattr(account_service.booking, "cancel_future_bookings_for_user", cancel)
    monkeypatch.setattr(account_service.booking, "release_holds_for_user", release)
    def closing(name):
        def run(session):
            calls.append(name)
            return state["closed"]

        return run

    def notify(session, **notice):
        calls.append(f"notify:{session.role.name}")
        notices.append(notice)

    monkeypatch.setattr(repository, "close_own_salon", closing("close_salon"))
    monkeypatch.setattr(repository, "leave_as_stylist", closing("leave"))
    monkeypatch.setattr(account_service.booking, "notify_cancelled_by_salon", notify)
    monkeypatch.setattr(repository, "anonymise_user", anonymise)
    monkeypatch.setattr(
        repository, "delete_credentials", lambda s, user_id: calls.append("credentials")
    )
    monkeypatch.setattr(
        repository, "delete_one_time_tokens", lambda s, user_id: calls.append("tokens")
    )
    monkeypatch.setattr(
        account_service.identity, "revoke_all_sessions", lambda s, user_id: calls.append("sessions")
    )
    return type(
        "Steps",
        (),
        {"calls": calls, "audit": audit, "state": state, "notices": notices, "limiter": limiter},
    )


@pytest.fixture
def signed_in(app, steps):
    def sign_in(role=Role.CUSTOMER):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        app.dependency_overrides[get_limiter] = lambda: steps.limiter
        client = TestClient(app)
        client.who = who
        return client

    return sign_in


# -- access ---------------------------------------------------------------------------------


def test_it_needs_a_session(app, steps):
    assert delete(TestClient(app)).status_code == 401
    assert steps.calls == []


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST, Role.SUPER_ADMIN])
def test_only_a_customer_may_use_it(signed_in, steps, role):
    assert delete(signed_in(role)).status_code == 403
    assert steps.calls == []


def test_the_old_cancel_only_route_is_gone(signed_in):
    r = signed_in().request("DELETE", "/api/v1/customer/account", json=CONFIRM)
    assert r.status_code == 404


# -- confirmation ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [None, {}, {"confirm": False}, {"confirm": "yes"}, {"confirm": None},
     {"confirm": True, "user_id": "someone-else"}, {"confirm": True},
     {"confirm": True, "password": ""}],
)
def test_without_an_explicit_confirmation_nothing_happens(signed_in, steps, body):
    client = signed_in()
    r = client.request("DELETE", URL) if body is None else delete(client, body)
    assert r.status_code == 422
    assert steps.calls == []
    assert steps.audit == []


# -- what it does ---------------------------------------------------------------------------


def test_it_cancels_and_releases_before_it_anonymises_and_signs_out_everywhere(
    signed_in, steps
):
    client = signed_in()
    r = delete(client)
    assert r.status_code == 204
    assert r.content == b""
    assert steps.calls == [
        *PRE,
        "lock:account",
        "role:AUTH",
        "membership_check",
        "role:CUSTOMER",
        "cancel",
        "release",
        "scope:None",
        "role:AUTH",
        "anonymise",
        "credentials",
        "tokens",
        "sessions",
    ]
    assert client.who.db.committed == 2  # the password read, then the deletion


def test_the_audit_row_names_the_person_by_id_and_counts_only(signed_in, steps):
    client = signed_in()
    delete(client)
    [event] = steps.audit
    assert event["action"] == "account.deleted"
    assert event["entity_type"] == "user"
    assert event["entity_id"] == client.who.principal.user_id
    assert event["actor_user_id"] == client.who.principal.user_id
    assert event["tenant_id"] is None
    assert event["changes"] == {"cancelled_bookings": 2, "released_holds": 1}


def test_it_takes_the_account_from_the_session_and_never_from_the_request(signed_in, steps):
    # Only `confirm` is accepted, so there is no id to swap for another customer's.
    assert delete(signed_in(), CONFIRM | {"id": "x"}).status_code == 422
    assert steps.calls == []


# -- all or nothing -------------------------------------------------------------------------


def test_an_already_anonymised_account_is_a_404_and_rolls_everything_back(signed_in, steps):
    steps.state["anonymised"] = False
    client = signed_in()
    assert delete(client).status_code == 404
    assert client.who.db.committed == 1  # only the password read
    assert client.who.db.rolled_back == 1


def test_a_failure_while_cancelling_leaves_the_account_alone(signed_in, steps, monkeypatch):
    def broken(session, *, customer_id):
        raise AppError(409)

    monkeypatch.setattr(account_service.booking, "cancel_future_bookings_for_user", broken)
    client = signed_in()
    assert delete(client).status_code == 409
    assert "anonymise" not in steps.calls
    assert client.who.db.rolled_back == 1


# -- owners and stylists --------------------------------------------------------------------

OWNER_URL = "/api/v1/partner/account"
STYLIST_URL = "/api/v1/stylist/account"
STAFF = [(OWNER_URL, Role.TENANT_ADMIN), (STYLIST_URL, Role.STYLIST)]


@pytest.mark.parametrize("url", [OWNER_URL, STYLIST_URL])
def test_staff_routes_need_a_session(app, steps, url):
    assert TestClient(app).request("DELETE", url, json=CONFIRM).status_code == 401
    assert steps.calls == []


@pytest.mark.parametrize(
    ("url", "refused"),
    [
        (OWNER_URL, [Role.CUSTOMER, Role.STYLIST, Role.SUPER_ADMIN]),
        (STYLIST_URL, [Role.CUSTOMER, Role.TENANT_ADMIN, Role.SUPER_ADMIN]),
    ],
)
def test_each_staff_route_belongs_to_one_role(signed_in, steps, url, refused):
    for role in refused:
        r = signed_in(role).request("DELETE", url, json=CONFIRM)
        assert r.status_code == 403, role
    assert steps.calls == []


@pytest.mark.parametrize("url", [OWNER_URL, STYLIST_URL])
@pytest.mark.parametrize("body", [{}, {"confirm": False}, {"confirm": True, "tenant_id": "x"}])
def test_staff_deletion_needs_the_explicit_confirmation(signed_in, steps, url, body):
    role = Role.TENANT_ADMIN if url == OWNER_URL else Role.STYLIST
    assert signed_in(role).request("DELETE", url, json=body).status_code == 422
    assert steps.calls == []


def test_closing_a_salon_empties_it_then_tells_customers_then_anonymises(signed_in, steps):
    steps.state["closed"] = [_booking(), _booking()]
    client = signed_in(Role.TENANT_ADMIN)
    r = client.request("DELETE", OWNER_URL, json=CONFIRM)
    assert r.status_code == 204
    assert steps.calls == [
        *PRE,
        "lock:account",
        "lock:catalog",
        "close_salon",
        "notify:TENANT",
        "notify:TENANT",
        *OWN_BOOKINGS,
        "role:AUTH",  # the audit row of those bookings
        "role:AUTH",
        "anonymise",
        "credentials",
        "tokens",
        "sessions",
    ]
    assert client.who.db.committed == 2  # the password read, then the deletion


def test_closing_a_salon_is_audited_for_the_salon_and_the_person(signed_in, steps):
    steps.state["closed"] = [_booking()]
    steps.state["cancelled"] = steps.state["released"] = 0  # no bookings of their own
    client = signed_in(Role.TENANT_ADMIN)
    client.request("DELETE", OWNER_URL, json=CONFIRM)
    salon = client.who.principal.tenant_id
    user = client.who.principal.user_id
    assert [(e["action"], e["entity_type"], e["entity_id"], e["tenant_id"], e["changes"])
            for e in steps.audit] == [
        ("tenant.closed", "tenant", salon, salon, {"cancelled_bookings": 1}),
        ("account.deleted", "user", user, salon, {"cancelled_bookings": 1}),
    ]


def test_every_cancelled_customer_is_told_with_the_booking_details(signed_in, steps):
    first, second = _booking(), _booking(total=Decimal("900.00"))
    steps.state["closed"] = [first, second]
    client = signed_in(Role.TENANT_ADMIN)
    client.request("DELETE", OWNER_URL, json=CONFIRM)
    assert steps.notices == [
        {
            "tenant_id": client.who.principal.tenant_id,
            "customer_id": row.customer_id,
            "appointment_id": row.appointment_id,
            "starts_at": row.starts_at,
            "ends_at": row.ends_at,
            "total": row.total,
        }
        for row in (first, second)
    ]


def test_a_stylist_leaving_switches_to_the_salon_role_only_to_write_the_notices(
    signed_in, steps
):
    steps.state["closed"] = [_booking()]
    client = signed_in(Role.STYLIST)
    r = client.request("DELETE", STYLIST_URL, json=CONFIRM)
    assert r.status_code == 204
    assert steps.calls == [
        *PRE,
        "lock:account",
        "lock:catalog",
        "leave",
        "role:AUTH",  # a stylist who still holds another membership is refused here
        "membership_check",
        "role:TENANT",
        "notify:TENANT",
        *OWN_BOOKINGS,
        "role:AUTH",  # the audit row of those bookings
        "role:AUTH",
        "anonymise",
        "credentials",
        "tokens",
        "sessions",
    ]
    event = steps.audit[0]
    assert (event["action"], event["actor_role"]) == ("account.deleted", "STYLIST")
    assert event["changes"] == {"cancelled_bookings": 1}


@pytest.mark.parametrize(("url", "role"), STAFF)
def test_staff_deletion_with_nothing_booked_queues_no_email(signed_in, steps, url, role):
    assert signed_in(role).request("DELETE", url, json=CONFIRM).status_code == 204
    assert steps.notices == []


@pytest.mark.parametrize(("url", "role"), STAFF)
def test_staff_deletion_is_all_or_nothing(signed_in, steps, url, role):
    steps.state["anonymised"] = False
    client = signed_in(role)
    assert client.request("DELETE", url, json=CONFIRM).status_code == 404
    assert client.who.db.committed == 1  # only the password read
    assert client.who.db.rolled_back == 1


def test_a_database_refusal_to_close_the_salon_changes_nothing(signed_in, steps, monkeypatch):
    def refused(session):
        raise AppError(403)

    monkeypatch.setattr(repository, "close_own_salon", refused)
    client = signed_in(Role.TENANT_ADMIN)
    assert client.request("DELETE", OWNER_URL, json=CONFIRM).status_code == 403
    assert "anonymise" not in steps.calls
    assert steps.audit == []
    assert client.who.db.rolled_back == 1


# -- the password, and people who still work at a salon -------------------------------------


@pytest.mark.parametrize(
    ("url", "role"),
    [(URL, Role.CUSTOMER), (OWNER_URL, Role.TENANT_ADMIN), (STYLIST_URL, Role.STYLIST)],
)
def test_a_wrong_password_changes_nothing_and_keeps_the_attempt_counted(
    signed_in, steps, url, role
):
    client = signed_in(role)
    r = client.request("DELETE", url, json={"confirm": True, "password": "not it"})
    assert r.status_code == 403
    assert steps.calls == ["limit:count", "role:AUTH", "password_hash", "verify"]
    assert steps.audit == []
    assert client.who.db.committed == 1  # only the read of the stored hash


@pytest.mark.parametrize(
    ("url", "role"),
    [(URL, Role.CUSTOMER), (OWNER_URL, Role.TENANT_ADMIN), (STYLIST_URL, Role.STYLIST)],
)
def test_guesses_are_limited_per_account_before_the_password_is_checked(
    signed_in, steps, monkeypatch, url, role
):
    def full(checks):
        steps.calls.append("limit:count")
        raise AppError(429)

    monkeypatch.setattr(steps.limiter, "count", full)
    client = signed_in(role)
    assert client.request("DELETE", url, json=CONFIRM).status_code == 429
    assert steps.calls == ["limit:count"]


def test_the_limit_is_keyed_by_the_signed_in_person_only(signed_in, steps):
    client = signed_in()
    delete(client)
    [(limit, key)] = steps.limiter.checks
    assert limit.name == "account.closure"
    assert key == str(client.who.principal.user_id)


def test_someone_who_still_staffs_a_salon_cannot_delete_through_the_customer_route(
    signed_in, steps
):
    steps.state["staff"] = True
    client = signed_in()
    r = delete(client)
    assert r.status_code == 409
    assert "close your salon" in r.json()["error"]["message"].lower()
    assert "cancel" not in steps.calls and "anonymise" not in steps.calls
    assert steps.audit == []
    assert client.who.db.rolled_back == 1


def test_an_owner_who_is_also_a_stylist_cannot_delete_through_the_stylist_route(
    signed_in, steps
):
    steps.state["staff"] = True  # the owner membership is still active after leaving as a stylist
    steps.state["closed"] = [_booking()]
    client = signed_in(Role.STYLIST)
    r = client.request("DELETE", STYLIST_URL, json=CONFIRM)
    assert r.status_code == 409
    assert "close your salon" in r.json()["error"]["message"].lower()
    # It stops before anyone is told, anything is anonymised or any session is revoked.
    assert steps.calls[-3:] == ["leave", "role:AUTH", "membership_check"]
    assert steps.notices == []
    assert not {"anonymise", "credentials", "tokens", "sessions"} & set(steps.calls)
    # One transaction: the password read committed, the leaving and its audit row rolled back.
    assert client.who.db.committed == 1
    assert client.who.db.rolled_back == 1


@pytest.mark.parametrize(
    ("role", "url"), [(Role.TENANT_ADMIN, OWNER_URL), (Role.STYLIST, STYLIST_URL)]
)
def test_staff_own_customer_bookings_are_cancelled_and_audited(signed_in, steps, role, url):
    steps.state.update(closed=[], cancelled=3, released=1)
    client = signed_in(role)
    assert client.request("DELETE", url, json=CONFIRM).status_code == 204
    assert steps.calls.index("cancel") < steps.calls.index("anonymise")
    own = [e for e in steps.audit if e["action"] == "account.own_bookings_cancelled"]
    assert [e["changes"] for e in own] == [{"cancelled_bookings": 3, "released_holds": 1}]
    # The password read, the audit row, the anonymising; a stylist's membership check as well.
    assert steps.calls.count("role:AUTH") == (4 if role is Role.STYLIST else 3)


@pytest.mark.parametrize(
    ("role", "url"), [(Role.TENANT_ADMIN, OWNER_URL), (Role.STYLIST, STYLIST_URL)]
)
def test_staff_without_bookings_of_their_own_get_no_extra_audit_row(signed_in, steps, role, url):
    steps.state.update(closed=[], cancelled=0, released=0)
    signed_in(role).request("DELETE", url, json=CONFIRM)
    assert [e["action"] for e in steps.audit if "own_bookings" in e["action"]] == []
