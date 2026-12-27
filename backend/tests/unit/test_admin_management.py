"""Super Admin users, audit, reports, settings and salon status: access, shapes and rules."""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.api.services import get_limiter
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.rate_limit import ADMIN_REPORTS
from app.db.models.messaging import EmailKind
from app.modules.admin import repository
from app.modules.admin import service as admin_service
from app.modules.identity import actor as actor_module
from tests.unit.fakes import actor, switching

ADMIN = "/api/v1/admin"
WHEN = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)


@pytest.fixture
def signed_in(app, monkeypatch):
    """A client as the given role, with a fake database, the audit events and the locks taken."""
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )
    locks = switching(monkeypatch, admin_service)
    monkeypatch.setattr(repository, "user_counts", lambda session, filters: (0, []))
    monkeypatch.setattr(repository, "audit_count", lambda session, **filters: 1)
    counted: list = []

    class Limiter:
        def count(self, checks):
            counted.extend(checks)
            return []

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        app.dependency_overrides[get_limiter] = lambda: Limiter()
        client = TestClient(app)
        client.events, client.locks, client.counted = events, locks, counted
        client.who = who
        return client

    return sign_in


def _audited(client):
    return [
        (e["action"], e["entity_id"], e["tenant_id"], e["changes"]) for e in client.events
    ]


def _user(name="Asha", **values):
    defaults = {
        "id": uuid4(), "name": name, "email": f"{name.lower()}@example.com",
        "status": "active", "created_at": WHEN, "role": "CUSTOMER",
    }
    return Found(**defaults | values)


def _event(**values):
    defaults = {
        "id": 1, "occurred_at": WHEN, "action": "tenant.created", "entity_type": "tenant",
        "entity_id": uuid4(), "actor_role": "SUPER_ADMIN", "actor_name": "Root", "changes": {},
    }
    return Found(**defaults | values)


# -- access: every route is Super Admin only ------------------------------------------------

READS = ("users", "audit", "reports", "settings")


@pytest.mark.parametrize("path", READS)
def test_reads_need_a_session(app, path):
    assert TestClient(app).get(f"{ADMIN}/{path}").status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
@pytest.mark.parametrize("path", READS)
def test_reads_refuse_other_roles(signed_in, role, path):
    assert signed_in(role).get(f"{ADMIN}/{path}").status_code == 403


def test_settings_change_needs_a_session(app):
    body = {"id": "platform", "values": {"max_sessions": 3}}
    assert TestClient(app).patch(f"{ADMIN}/settings", json=body).status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
def test_settings_change_refuses_other_roles(signed_in, role):
    body = {"id": "platform", "values": {"max_sessions": 3}}
    assert signed_in(role).patch(f"{ADMIN}/settings", json=body).status_code == 403


def test_status_change_needs_a_session(app):
    url = f"{ADMIN}/tenants/{uuid4()}/status"
    assert TestClient(app).patch(url, json={"status": "active"}).status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
def test_status_change_refuses_other_roles(signed_in, role):
    url = f"{ADMIN}/tenants/{uuid4()}/status"
    assert signed_in(role).patch(url, json={"status": "active"}).status_code == 403


# -- users and audit ------------------------------------------------------------------------


def test_users_are_listed_with_their_role(signed_in, monkeypatch):
    monkeypatch.setattr(repository, "users", lambda s, **page: [_user(role="STYLIST")])
    r = signed_in().get(f"{ADMIN}/users")
    assert r.status_code == 200
    body = r.json()
    assert "next_cursor" not in body
    assert body["rows"][0]["values"] == {
        "name": "Asha", "email": "asha@example.com", "role": "STYLIST", "status": "active",
        "created_at": WHEN.isoformat(),
    }


def test_an_anonymised_user_has_no_email(signed_in, monkeypatch):
    monkeypatch.setattr(
        repository, "users", lambda s, **page: [_user(email=None, status="anonymised")]
    )
    values = signed_in().get(f"{ADMIN}/users").json()["rows"][0]["values"]
    assert values["email"] == ""


def test_users_are_paged(signed_in, monkeypatch):
    asked = []

    def fetch(session, *, limit, offset, **asked_for):
        asked.append((limit, offset))
        return [_user("A"), _user("B"), _user("C")][:limit]

    monkeypatch.setattr(repository, "users", fetch)
    client = signed_in()
    first = client.get(f"{ADMIN}/users?limit=2").json()
    assert asked == [(3, 0)]
    assert [row["values"]["name"] for row in first["rows"]] == ["A", "B"]
    assert first["next_cursor"]
    client.get(f"{ADMIN}/users?limit=2&cursor={first['next_cursor']}")
    assert asked[1] == (3, 2)


def test_a_bad_cursor_is_refused(signed_in):
    assert signed_in().get(f"{ADMIN}/users?cursor=not-a-cursor").status_code == 422


def test_audit_rows_name_who_did_what(signed_in, monkeypatch):
    entity = uuid4()
    monkeypatch.setattr(
        repository, "audit_events", lambda s, **page: [_event(id=7, entity_id=entity)]
    )
    row = signed_in().get(f"{ADMIN}/audit").json()["rows"][0]
    assert row["id"] == "7"
    assert row["values"] == {
        "actor": "Root", "action": "tenant.created", "target": f"tenant {entity}",
        "created_at": WHEN.isoformat(), "changes": "",
    }


@pytest.mark.parametrize(
    ("event", "actor_label"),
    [
        (_event(actor_name=None), "SUPER_ADMIN"),
        (_event(actor_name=None, actor_role=None), "system"),
    ],
)
def test_audit_actor_falls_back_to_the_role_then_system(signed_in, monkeypatch, event, actor_label):
    monkeypatch.setattr(repository, "audit_events", lambda s, **page: [event])
    row = signed_in().get(f"{ADMIN}/audit").json()["rows"][0]
    assert row["values"]["actor"] == actor_label


def test_audit_target_without_an_entity_id_is_the_type(signed_in, monkeypatch):
    event = _event(entity_id=None, entity_type="settings")
    monkeypatch.setattr(repository, "audit_events", lambda s, **page: [event])
    row = signed_in().get(f"{ADMIN}/audit").json()["rows"][0]
    assert row["values"]["target"] == "settings"


# -- reports --------------------------------------------------------------------------------


def test_report_has_one_row_per_day(signed_in, monkeypatch):
    days = [
        Found(period=date(2026, 12, 20), revenue=Decimal("1250.5"), bookings=4, new_salons=1),
        Found(period=date(2026, 12, 19), revenue=Decimal("0"), bookings=0, new_salons=0),
    ]
    monkeypatch.setattr(repository, "daily_report", lambda s, **span: days)
    rows = signed_in().get(f"{ADMIN}/reports").json()["rows"]
    assert rows[0] == {
        "id": "2026-12-20",
        "values": {"period": "2026-12-20", "revenue": "1250.50", "bookings": 4, "new_salons": 1},
    }
    assert rows[1]["values"]["revenue"] == "0.00"


def test_report_is_rate_limited_per_admin(signed_in, monkeypatch):
    monkeypatch.setattr(repository, "daily_report", lambda s, **span: [])
    client = signed_in()
    assert client.get(f"{ADMIN}/reports").status_code == 200
    assert client.counted == [(ADMIN_REPORTS, str(client.who.principal.user_id))]


def test_report_answers_429_when_the_limit_is_full(app, signed_in, monkeypatch):
    monkeypatch.setattr(repository, "daily_report", lambda s, **span: [])

    class Full:
        def count(self, checks):
            raise AppError(429, headers={"Retry-After": "30"})

    client = signed_in()
    app.dependency_overrides[get_limiter] = lambda: Full()
    response = client.get(f"{ADMIN}/reports")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "30"


# -- settings -------------------------------------------------------------------------------


@pytest.fixture
def stored(monkeypatch):
    row = Found(
        hold_minutes=15, max_sessions=5, home_snow_enabled=True,
        home_theme_accent="#d9f76e", home_hero_style="light",
        home_promo_banner_upload_id=None, updated_at=WHEN,
    )
    monkeypatch.setattr(repository, "settings", lambda s: row)

    def change(session, **values):
        vars(row).update(values)
        return row

    monkeypatch.setattr(repository, "change_settings", change)
    return row


def test_settings_are_read_with_the_screen_names(signed_in, stored):
    r = signed_in().get(f"{ADMIN}/settings")
    assert r.status_code == 200
    assert r.json()["rows"] == [
        {
            "id": "platform",
            "values": {
                "booking_hold_minutes": 15,
                "max_sessions": 5,
                "home_snow_enabled": True,
                "home_theme_accent": "#d9f76e",
                "home_hero_style": "light",
                "home_promo_banner_upload_id": "",
                "updated_at": WHEN.isoformat(),
            },
        }
    ]


def test_missing_settings_row_is_a_404(signed_in, monkeypatch):
    monkeypatch.setattr(repository, "settings", lambda s: None)
    assert signed_in().get(f"{ADMIN}/settings").status_code == 404


def test_settings_change_is_stored_and_audited(signed_in, stored):
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/settings",
        json={"id": "platform", "values": {"booking_hold_minutes": 20}},
    )
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"] == {
        "booking_hold_minutes": 20, "max_sessions": 5, "home_snow_enabled": True,
        "home_theme_accent": "#d9f76e", "home_hero_style": "light",
        "home_promo_banner_upload_id": "", "updated_at": WHEN.isoformat(),
    }
    assert stored.hold_minutes == 20
    assert _audited(client) == [("settings.updated", None, None, {"booking_hold_minutes": 20})]


def test_an_empty_settings_change_changes_nothing(signed_in, stored):
    client = signed_in()
    r = client.patch(f"{ADMIN}/settings", json={"id": "platform", "values": {}})
    assert r.status_code == 200
    assert client.events == []


def test_the_snow_toggle_is_stored_and_audited(signed_in, stored):
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/settings",
        json={"id": "platform", "values": {"home_snow_enabled": False}},
    )
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"]["home_snow_enabled"] is False
    assert stored.home_snow_enabled is False
    assert _audited(client) == [
        ("settings.updated", None, None, {"home_snow_enabled": False})
    ]


def test_theme_and_promo_banner_are_stored(signed_in, stored, monkeypatch):
    monkeypatch.setattr(repository, "is_platform_image", lambda s, upload_id: True)
    client = signed_in()
    banner = str(uuid4())
    r = client.patch(
        f"{ADMIN}/settings",
        json={
            "id": "platform",
            "values": {
                "home_theme_accent": "#abc",
                "home_hero_style": "dark",
                "home_promo_banner_upload_id": banner,
            },
        },
    )
    assert r.status_code == 200
    values = r.json()["rows"][0]["values"]
    assert values["home_theme_accent"] == "#abc"
    assert values["home_hero_style"] == "dark"
    assert values["home_promo_banner_upload_id"] == banner
    # stored as a real UUID, not the string the screen sent.
    assert stored.home_promo_banner_upload_id == UUID(banner)


def test_a_banner_that_is_not_a_super_admins_image_is_refused(signed_in, stored, monkeypatch):
    monkeypatch.setattr(repository, "is_platform_image", lambda s, upload_id: False)
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/settings",
        json={"id": "platform", "values": {"home_promo_banner_upload_id": str(uuid4())}},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_banner"
    assert stored.home_promo_banner_upload_id is None
    assert client.events == []


def test_the_promo_banner_can_be_cleared(signed_in, stored):
    stored.home_promo_banner_upload_id = uuid4()
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/settings",
        json={"id": "platform", "values": {"home_promo_banner_upload_id": ""}},
    )
    assert r.status_code == 200
    assert stored.home_promo_banner_upload_id is None
    assert r.json()["rows"][0]["values"]["home_promo_banner_upload_id"] == ""


@pytest.mark.parametrize(
    "body",
    [
        {"id": "platform", "values": {"booking_hold_minutes": 0}},
        {"id": "platform", "values": {"booking_hold_minutes": 61}},
        {"id": "platform", "values": {"max_sessions": 0}},
        {"id": "platform", "values": {"max_sessions": 21}},
        {"id": "platform", "values": {"max_sessions": None}},
        {"id": "platform", "values": {"home_snow_enabled": None}},
        {"id": "platform", "values": {"home_snow_enabled": "maybe"}},
        {"id": "platform", "values": {"home_snow_enabled": 5}},
        {"id": "platform", "values": {"home_theme_accent": "d9f76e"}},  # no leading #
        {"id": "platform", "values": {"home_theme_accent": "#ggg"}},  # not hex
        {"id": "platform", "values": {"home_theme_accent": "#12345"}},  # neither 3 nor 6
        {"id": "platform", "values": {"home_theme_accent": "red"}},
        {"id": "platform", "values": {"home_hero_style": "blue"}},  # not in the enum
        {"id": "platform", "values": {"home_hero_style": "LIGHT"}},  # exact case only
        {"id": "platform", "values": {"home_promo_banner_upload_id": "not-a-uuid"}},
        {"id": "platform", "values": {"unknown": 1}},
        {"id": "other", "values": {"max_sessions": 3}},
        {"id": str(uuid4()), "values": {"max_sessions": 3}},
    ],
)
def test_settings_change_refuses_bad_input(signed_in, stored, body):
    assert signed_in().patch(f"{ADMIN}/settings", json=body).status_code == 422
    assert (stored.hold_minutes, stored.max_sessions) == (15, 5)


# -- salon status (D-021) -------------------------------------------------------------------


@pytest.fixture
def salon(monkeypatch):
    """One salon and a log of what was written to it."""
    state = Found(
        id=uuid4(), approved_at=None, rejected_at=None, subscription_status="trial",
        plan_id=None, calls=[], owners=[uuid4()], queued=[],
    )
    monkeypatch.setattr(repository, "owner_user_ids", lambda s, tenant_id: state.owners)
    monkeypatch.setattr(
        admin_service, "enqueue_email", lambda session, **mail: state.queued.append(mail)
    )
    monkeypatch.setattr(
        repository, "tenant_state", lambda s, tenant_id: state if tenant_id == state.id else None
    )
    monkeypatch.setattr(
        repository, "approve_tenant", lambda s, tenant_id: state.calls.append("approve")
    )
    monkeypatch.setattr(
        repository, "reject_tenant", lambda s, tenant_id: state.calls.append("reject")
    )
    monkeypatch.setattr(
        repository,
        "set_subscription_status",
        lambda s, tenant_id, status: state.calls.append(f"subscription:{status}"),
    )
    return state


def _put(client, salon, status):
    return client.patch(f"{ADMIN}/tenants/{salon.id}/status", json={"status": status})


def test_a_pending_salon_is_approved(signed_in, salon):
    client = signed_in()
    r = _put(client, salon, "active")
    assert r.status_code == 200
    assert r.json() == {"status": "active"}
    assert salon.calls == ["approve"]
    assert _audited(client) == [
        ("tenant.status_changed", salon.id, salon.id, {"from": "pending", "to": "active"})
    ]


def test_a_pending_salon_is_rejected(signed_in, salon):
    assert _put(signed_in(), salon, "rejected").status_code == 200
    assert salon.calls == ["reject"]


def test_rejecting_a_salon_queues_one_email_to_its_owner(signed_in, salon):
    _put(signed_in(), salon, "rejected")
    assert salon.queued == [
        {
            "kind": EmailKind.SALON_REJECTED,
            "event_id": salon.id,  # a repeat adds nothing: (kind, event_id) is unique
            "user_id": salon.owners[0],
            "tenant_id": salon.id,
        }
    ]


def test_a_salon_without_an_owner_is_still_rejected(signed_in, salon):
    salon.owners = []
    assert _put(signed_in(), salon, "rejected").status_code == 200
    assert salon.queued == []


def test_approving_a_salon_queues_one_email_to_its_owner(signed_in, salon):
    assert _put(signed_in(), salon, "active").status_code == 200
    assert salon.queued == [
        {
            "kind": EmailKind.SALON_APPROVED,
            "event_id": salon.id,  # a repeat adds nothing: (kind, event_id) is unique
            "user_id": salon.owners[0],
            "tenant_id": salon.id,
        }
    ]


def test_a_salon_without_an_owner_is_still_approved(signed_in, salon):
    salon.owners = []
    assert _put(signed_in(), salon, "active").status_code == 200
    assert salon.queued == []


def test_reinstating_a_suspended_salon_sends_no_approval(signed_in, salon):
    salon.approved_at, salon.subscription_status = WHEN, "suspended"
    assert _put(signed_in(), salon, "active").status_code == 200
    assert salon.queued == []


def test_no_email_is_queued_when_a_salon_is_suspended(signed_in, salon):
    salon.approved_at = WHEN
    assert _put(signed_in(), salon, "suspended").status_code == 200
    assert salon.queued == []


def test_an_active_salon_is_suspended(signed_in, salon):
    salon.approved_at = WHEN
    assert _put(signed_in(), salon, "suspended").status_code == 200
    assert salon.calls == ["subscription:suspended"]


@pytest.mark.parametrize(("plan_id", "restored"), [(None, "trial"), (uuid4(), "active")])
def test_a_suspended_salon_is_reinstated_to_what_it_was(signed_in, salon, plan_id, restored):
    salon.approved_at, salon.subscription_status, salon.plan_id = WHEN, "suspended", plan_id
    assert _put(signed_in(), salon, "active").status_code == 200
    assert salon.calls == [f"subscription:{restored}"]


@pytest.mark.parametrize(
    ("stored_state", "wanted"),
    [
        ({}, "suspended"),  # pending
        ({"approved_at": WHEN}, "active"),
        ({"approved_at": WHEN}, "rejected"),
        ({"approved_at": WHEN, "subscription_status": "suspended"}, "rejected"),
        ({"approved_at": WHEN, "subscription_status": "suspended"}, "suspended"),
        ({"rejected_at": WHEN}, "active"),
        ({"rejected_at": WHEN}, "suspended"),
        ({"rejected_at": WHEN}, "rejected"),
    ],
)
def test_every_other_move_is_refused_and_writes_nothing(signed_in, salon, stored_state, wanted):
    vars(salon).update(stored_state)
    client = signed_in()
    assert _put(client, salon, wanted).status_code == 422
    assert salon.calls == []
    assert client.events == []


def test_an_unknown_salon_is_a_404(signed_in, salon):
    r = signed_in().patch(f"{ADMIN}/tenants/{uuid4()}/status", json={"status": "active"})
    assert r.status_code == 404
    assert salon.calls == []


@pytest.mark.parametrize("status", ["pending", "trial", "approved", "", None])
def test_an_unknown_status_is_refused(signed_in, salon, status):
    assert _put(signed_in(), salon, status).status_code == 422
    assert salon.calls == []


def test_the_salon_is_locked_while_its_status_changes(signed_in, salon):
    client = signed_in()
    _put(client, salon, "active")
    assert client.locks == [("catalog", salon.id)]
