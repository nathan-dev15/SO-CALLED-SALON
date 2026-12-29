"""S09-02: the Super Admin's categories, filters, report range and four platform lists.

Access, response shapes and the filter rules. No database: the repository is replaced.
"""

from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.api.services import get_limiter
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.core.search import contains
from app.db.models.identity import User
from app.modules.admin import repository
from app.modules.admin import service as admin_service
from app.modules.identity import actor as actor_module
from tests.unit.fakes import actor, switching

ADMIN = "/api/v1/admin"
WHEN = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)


@pytest.fixture
def signed_in(app, monkeypatch):
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )
    switching(monkeypatch, admin_service)

    class Limiter:
        def count(self, checks):
            return []

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        app.dependency_overrides[get_limiter] = lambda: Limiter()
        client = TestClient(app)
        client.events, client.who = events, who
        return client

    return sign_in


# -- access ---------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def list_counts(monkeypatch):
    for name in ("category_counts", "user_counts", "stylist_counts"):
        monkeypatch.setattr(repository, name, lambda session, filters: (0, []))


NEW_ROUTES = ("categories", "stylists", "appointments", "files", "sessions")


@pytest.mark.parametrize("path", NEW_ROUTES)
def test_the_new_lists_need_a_session(app, path):
    assert TestClient(app).get(f"{ADMIN}/{path}").status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
@pytest.mark.parametrize("path", NEW_ROUTES)
def test_the_new_lists_refuse_other_roles(signed_in, role, path):
    assert signed_in(role).get(f"{ADMIN}/{path}").status_code == 403


@pytest.mark.parametrize("method", ["post", "patch"])
def test_writing_a_category_needs_a_super_admin(app, method):
    body = {"id": str(uuid4()), "values": {"name": "Hair"}}
    answer = getattr(TestClient(app), method)(f"{ADMIN}/categories", json=body)
    assert answer.status_code == 401


def test_the_admin_dashboard_now_states_its_permission(app):
    """It used to declare the role only, unlike every other admin route."""
    from app.api.access import access_rules

    [rules] = [
        declared for method, path, declared in access_rules(app)
        if (method, path) == ("GET", f"{ADMIN}/dashboard")
    ]
    [rule] = rules
    assert rule.roles == frozenset({Role.SUPER_ADMIN})
    # `allow` refuses a permission the role is not granted, so building it proves the grant.
    assert "super_admin.dashboard.read" in ROLE_PERMISSIONS[Role.SUPER_ADMIN]


def test_the_new_lists_add_no_permission_names():
    """They reuse `tenants.read` and `users.read`; new names would need the frontend config."""
    assert ROLE_PERMISSIONS[Role.SUPER_ADMIN] == frozenset(
        f"super_admin.{screen}.{verb}"
        for screen, verbs in {
            "tenants": "rw", "plans": "rw", "subscriptions": "rw", "categories": "rw",
            "settings": "rw", "dashboard": "r", "users": "r", "audit": "r", "reports": "r",
            # The commercial and moderation screens (migrations 0029 to 0034).
            "fees": "rw", "gst_codes": "rw", "rewards": "rw", "memberships": "rw",
            "offers": "rw", "salon_offers": "rw", "campaigns": "rw", "reviews": "rw",
            # The Platform screens (migrations 0035 and 0036).
            "menus": "rw", "notifications": "rw",
                # Business categories (migration 0038).
                "tenant_categories": "rw",
        }.items()
        for verb in {"r": ["read"], "rw": ["read", "write"]}[verbs]
    )


# -- categories -----------------------------------------------------------------------------


def _category(name="Hair", **values):
    defaults = {
        "id": uuid4(), "name": name, "description": "Cuts", "active": True,
        "created_at": WHEN, "services": 0, "gst_code": "", "gst_code_id": None,
    }
    return Found(**defaults | values)


def _gst(code="999721", used_for="salon_service", active=True):
    """A GST code the category validator may be offered, as `gst.get_code` returns it."""
    return Found(id=uuid4(), code=code, name="GST", used_for=used_for, active=active)


@pytest.fixture
def gst_codes_store(monkeypatch):
    """An in-memory `platform.gst_codes`, keyed by id, behind `gst.get_code`."""
    from app.modules.gst import repository as gst_repo

    store: dict = {}
    monkeypatch.setattr(gst_repo, "get_code", lambda session, code_id: store.get(code_id))
    return store


@pytest.fixture
def categories(monkeypatch, gst_codes_store):
    """An in-memory `platform.categories`. A category's `gst_code` resolves through the
    GST store, the way the repository's join does."""
    store: dict = {}

    def code_of(gst_code_id):
        return gst_codes_store[gst_code_id].code if gst_code_id else ""

    def listed(session, *, limit, offset, **asked):
        return sorted(store.values(), key=lambda c: c.name)[offset : offset + limit]

    def one(session, category_id):
        return store.get(category_id)

    def taken(session, name, *, except_id=None):
        return any(
            c.name.lower() == name.lower() and c.id != except_id for c in store.values()
        )

    def add(session, *, name, description, gst_code_id=None):
        row = _category(
            name, description=description,
            gst_code=code_of(gst_code_id), gst_code_id=gst_code_id or None,
        )
        store[row.id] = row
        return row.id

    def change(session, category_id, **values):
        row = store.get(category_id)
        if row is None:
            return None
        if "gst_code_id" in values:
            row.gst_code = code_of(values["gst_code_id"])
        vars(row).update(values)
        return row

    monkeypatch.setattr(repository, "categories", listed)
    monkeypatch.setattr(repository, "category", one)
    monkeypatch.setattr(repository, "category_name_taken", taken)
    monkeypatch.setattr(repository, "add_category", add)
    monkeypatch.setattr(repository, "update_category", change)
    return store


def test_a_retired_category_is_still_listed_with_its_flag(signed_in, categories):
    retired = _category("Spa", active=False)
    categories[retired.id] = retired
    [row] = signed_in().get(f"{ADMIN}/categories").json()["rows"]
    assert row["values"] == {
        "name": "Spa", "description": "Cuts", "active": False,
        "created_at": WHEN.isoformat(), "services": 0, "gst_code": "",
    }


def test_create_with_a_gst_code(signed_in, categories, gst_codes_store):
    code = _gst("999721")
    gst_codes_store[code.id] = code
    r = signed_in().post(
        f"{ADMIN}/categories",
        json={"values": {"name": "Hair", "gst_code_id": str(code.id)}},
    )
    assert r.status_code == 201
    assert r.json()["rows"][0]["values"]["gst_code"] == "999721"


@pytest.mark.parametrize("code", [_gst(used_for="platform_fee"), _gst(active=False)])
def test_a_platform_fee_or_retired_code_is_refused_on_a_category(
    signed_in, categories, gst_codes_store, code
):
    gst_codes_store[code.id] = code
    r = signed_in().post(
        f"{ADMIN}/categories",
        json={"values": {"name": "Hair", "gst_code_id": str(code.id)}},
    )
    assert r.status_code == 422


def test_an_unknown_gst_code_is_refused(signed_in, categories, gst_codes_store):
    r = signed_in().post(
        f"{ADMIN}/categories",
        json={"values": {"name": "Hair", "gst_code_id": str(uuid4())}},
    )
    assert r.status_code == 422


def test_clearing_a_categorys_gst_code(signed_in, categories, gst_codes_store):
    code = _gst("999721")
    gst_codes_store[code.id] = code
    row = _category("Hair", gst_code="999721", gst_code_id=code.id)
    categories[row.id] = row
    r = signed_in().patch(
        f"{ADMIN}/categories", json={"id": str(row.id), "values": {"gst_code_id": ""}}
    )
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"]["gst_code"] == ""
    assert row.gst_code_id is None


def test_the_search_filters_and_sort_reach_the_query(signed_in, monkeypatch):
    asked: list = []
    monkeypatch.setattr(repository, "categories", lambda s, **f: asked.append(f) or [])
    # (status, usage, how many) among the categories the search matches.
    groups = [("active", "used", 2), ("active", "unused", 1), ("retired", "used", 4)]
    monkeypatch.setattr(repository, "category_counts", lambda s, f: (9, groups))
    body = signed_in().get(
        f"{ADMIN}/categories?search=hair&status=active&usage=used&sort=services&desc=true"
    ).json()
    assert asked[0]["filters"] == repository.CategoryFilters("hair", "active", "used")
    assert (asked[0]["sort"], asked[0]["desc"]) == ("services", True)
    assert (body["total"], body["all_total"]) == (2, 9)
    assert body["options"] == {
        "status": [{"value": "active", "count": 2}, {"value": "retired", "count": 4}],
        "usage": [{"value": "used", "count": 2}, {"value": "unused", "count": 1}],
    }


@pytest.mark.parametrize("query", ["status=gone", "usage=some", "sort=price", "desc=maybe"])
def test_an_unknown_category_choice_is_422(signed_in, categories, query):
    assert signed_in().get(f"{ADMIN}/categories?{query}").status_code == 422


def test_a_category_is_created_and_audited(signed_in, categories):
    client = signed_in()
    r = client.post(f"{ADMIN}/categories", json={"values": {"name": "Beards"}})
    assert r.status_code == 201
    assert r.json()["rows"][0]["values"]["name"] == "Beards"
    assert r.json()["rows"][0]["values"]["description"] == ""
    assert [e["action"] for e in client.events] == ["category.created"]


def test_a_duplicate_category_name_is_409_whatever_the_case(signed_in, categories):
    row = _category("Hair")
    categories[row.id] = row
    client = signed_in()
    r = client.post(f"{ADMIN}/categories", json={"values": {"name": "hair"}})
    assert r.status_code == 409
    assert client.events == []


def test_a_category_is_retired_with_active_false(signed_in, categories):
    row = _category("Spa")
    categories[row.id] = row
    client = signed_in()
    r = client.patch(
        f"{ADMIN}/categories", json={"id": str(row.id), "values": {"active": False}}
    )
    assert r.status_code == 200
    assert r.json()["rows"][0]["values"]["active"] is False
    assert row.active is False
    assert [(e["action"], e["changes"]) for e in client.events] == [
        ("category.updated", {"active": False})
    ]


def test_renaming_a_category_onto_another_name_is_409(signed_in, categories):
    hair, spa = _category("Hair"), _category("Spa")
    categories.update({hair.id: hair, spa.id: spa})
    r = signed_in().patch(
        f"{ADMIN}/categories", json={"id": str(spa.id), "values": {"name": "Hair"}}
    )
    assert r.status_code == 409
    assert spa.name == "Spa"


def test_renaming_a_category_to_its_own_name_is_allowed(signed_in, categories):
    row = _category("Hair")
    categories[row.id] = row
    r = signed_in().patch(
        f"{ADMIN}/categories", json={"id": str(row.id), "values": {"name": "Hair"}}
    )
    assert r.status_code == 200


def test_an_unknown_category_is_404(signed_in, categories):
    r = signed_in().patch(
        f"{ADMIN}/categories", json={"id": str(uuid4()), "values": {"name": "X"}}
    )
    assert r.status_code == 404


def test_an_empty_category_change_writes_nothing(signed_in, categories):
    row = _category("Hair")
    categories[row.id] = row
    client = signed_in()
    r = client.patch(f"{ADMIN}/categories", json={"id": str(row.id), "values": {}})
    assert r.status_code == 200
    assert client.events == []


@pytest.mark.parametrize(
    "values",
    [
        {"name": ""},
        {"name": "x" * 121},
        {"name": None},
        {"description": "d" * 501},
        {"unknown": "x"},
    ],
)
def test_bad_category_input_is_422(signed_in, categories, values):
    assert signed_in().post(f"{ADMIN}/categories", json={"values": values}).status_code == 422


def test_there_is_no_way_to_delete_a_category(signed_in, categories):
    row = _category("Hair")
    categories[row.id] = row
    assert signed_in().delete(f"{ADMIN}/categories").status_code == 405


# -- search ---------------------------------------------------------------------------------


def test_search_is_passed_through_to_the_user_query(signed_in, monkeypatch):
    asked: list = []

    def fetch(session, *, limit, offset, filters, sort, desc):
        asked.append(filters.search)
        return []

    monkeypatch.setattr(repository, "users", fetch)
    client = signed_in()
    client.get(f"{ADMIN}/users?search=%20asha%20")
    client.get(f"{ADMIN}/users?search=")
    client.get(f"{ADMIN}/users")
    assert asked == ["asha", None, None]  # trimmed; blank means "no search"


def test_an_over_long_search_is_refused(signed_in, monkeypatch):
    monkeypatch.setattr(repository, "users", lambda s, **page: [])
    assert signed_in().get(f"{ADMIN}/users?search={'x' * 81}").status_code == 422


@pytest.mark.parametrize(
    ("term", "expected"),
    [("100%", "%100\\%%"), ("a_b", "%a\\_b%"), ("c\\d", "%c\\\\d%"), ("plain", "%plain%")],
)
def test_like_wildcards_in_a_search_term_are_literal(term, expected):
    compiled = contains(term, User.name).compile(compile_kwargs={"literal_binds": True})
    assert expected in str(compiled)
    assert "lower(" in str(compiled)  # ILIKE compiles to a case-folded comparison


# -- audit ----------------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def audit_total(monkeypatch):
    """Records the filters each audit count was asked with."""
    asked: list = []
    monkeypatch.setattr(repository, "audit_count", lambda s, **f: asked.append(f) or 137)
    return asked


def _event(**values):
    defaults = {
        "id": 1, "occurred_at": WHEN, "action": "tenant.created", "entity_type": "tenant",
        "entity_id": None, "actor_role": "SUPER_ADMIN", "actor_name": "Root", "changes": {},
    }
    return Found(**defaults | values)


def test_the_audit_row_carries_the_changes_payload_as_json_text(signed_in, monkeypatch):
    event = _event(changes={"to": "active", "from": "pending"})
    monkeypatch.setattr(repository, "audit_events", lambda s, **f: [event])
    row = signed_in().get(f"{ADMIN}/audit").json()["rows"][0]
    assert row["values"]["changes"] == '{"from":"pending","to":"active"}'


@pytest.mark.parametrize("payload", [{}, None])
def test_an_audit_row_without_changes_sends_an_empty_string(signed_in, monkeypatch, payload):
    monkeypatch.setattr(repository, "audit_events", lambda s, **f: [_event(changes=payload)])
    row = signed_in().get(f"{ADMIN}/audit").json()["rows"][0]
    assert row["values"]["changes"] == ""


def test_the_audit_filters_reach_the_query(signed_in, monkeypatch):
    asked: list = []

    def fetch(session, **filters):
        asked.append(filters)
        return []

    monkeypatch.setattr(repository, "audit_events", fetch)
    signed_in().get(f"{ADMIN}/audit?action=tenant.&actor=Root&from=2026-12-01&to=2026-12-20")
    assert asked == [
        {
            "limit": 51, "offset": 0, "action": "tenant.", "actor": "Root",
            "since": date(2026, 12, 1), "until": date(2026, 12, 20), "salon_id": None,
        }
    ]


def test_the_audit_says_how_many_events_match_the_filters(signed_in, monkeypatch, audit_total):
    monkeypatch.setattr(repository, "audit_events", lambda s, **f: [_event()])
    body = signed_in().get(f"{ADMIN}/audit?action=tenant.").json()
    assert body["total"] == 137
    assert audit_total == [
        {"action": "tenant.", "actor": None, "since": None, "until": None, "salon_id": None}
    ]


def test_the_audit_can_be_narrowed_to_one_salon(signed_in, monkeypatch):
    asked: list = []
    fetch = lambda s, **f: asked.append(f["salon_id"]) or []  # noqa: E731
    monkeypatch.setattr(repository, "audit_events", fetch)
    salon = uuid4()
    assert signed_in().get(f"{ADMIN}/audit?salon={salon}").status_code == 200
    assert signed_in().get(f"{ADMIN}/audit?salon=nope").status_code == 422
    assert asked == [salon]


def test_a_reversed_audit_range_is_422(signed_in, monkeypatch):
    monkeypatch.setattr(repository, "audit_events", lambda s, **f: [])
    url = f"{ADMIN}/audit?from=2026-12-20&to=2026-12-01"
    assert signed_in().get(url).status_code == 422


# -- reports --------------------------------------------------------------------------------

DAYS = [
    Found(period=date(2026, 12, 20), revenue=Decimal("1250.5"), bookings=4, new_salons=1),
    Found(period=date(2026, 12, 19), revenue=Decimal("0"), bookings=0, new_salons=0),
]


@pytest.fixture
def report(monkeypatch):
    """Records the span asked for and answers two days."""
    asked: list = []

    def fetch(session, *, from_day, to_day):
        asked.append((from_day, to_day))
        return DAYS

    monkeypatch.setattr(repository, "daily_report", fetch)
    monkeypatch.setattr(admin_service, "india_today", lambda: date(2026, 12, 20))
    return asked


def test_the_report_defaults_to_the_thirty_india_days_ending_today(signed_in, report):
    assert signed_in().get(f"{ADMIN}/reports").status_code == 200
    assert report == [(date(2026, 11, 21), date(2026, 12, 20))]


def test_the_report_takes_a_range(signed_in, report):
    signed_in().get(f"{ADMIN}/reports?from=2026-12-01&to=2026-12-10")
    assert report == [(date(2026, 12, 1), date(2026, 12, 10))]


def test_only_a_from_counts_back_nothing_and_only_a_to_counts_back_thirty(signed_in, report):
    client = signed_in()
    client.get(f"{ADMIN}/reports?to=2026-06-30")
    client.get(f"{ADMIN}/reports?from=2026-12-15")
    assert report == [
        (date(2026, 6, 1), date(2026, 6, 30)),
        (date(2026, 12, 15), date(2026, 12, 20)),
    ]


def test_a_reversed_report_range_is_422(signed_in, report):
    url = f"{ADMIN}/reports?from=2026-12-20&to=2026-12-01"
    assert signed_in().get(url).status_code == 422
    assert report == []


def test_a_range_over_a_year_is_refused_rather_than_cut(signed_in, report):
    url = f"{ADMIN}/reports?from=2025-01-01&to=2026-12-20"
    answer = signed_in().get(url)
    assert answer.status_code == 422
    assert report == []


def test_the_csv_export_sends_the_same_rows_as_an_attachment(signed_in, report):
    answer = signed_in().get(f"{ADMIN}/reports/export?from=2026-12-19&to=2026-12-20")
    assert answer.status_code == 200
    assert answer.headers["content-type"].startswith("text/csv")
    assert answer.headers["content-disposition"] == (
        'attachment; filename="reports-2026-12-19-to-2026-12-20.csv"'
    )
    assert answer.text == (
        "period,revenue,bookings,new_salons\r\n"
        "2026-12-20,1250.50,4,1\r\n"
        "2026-12-19,0.00,0,0\r\n"
    )


def test_the_csv_export_needs_a_super_admin(app, signed_in):
    assert TestClient(app).get(f"{ADMIN}/reports/export").status_code == 401
    assert signed_in(Role.STYLIST).get(f"{ADMIN}/reports/export").status_code == 403


# -- the four read-only lists ----------------------------------------------------------------


def test_stylists_are_listed_with_their_salon_and_branch_count(signed_in, monkeypatch):
    row = Found(
        id=uuid4(), display_name="Asha", salon_name="Studio", branch_count=2,
        active=True, created_at=WHEN,
    )
    monkeypatch.setattr(repository, "stylists", lambda s, **page: [row])
    [listed] = signed_in().get(f"{ADMIN}/stylists").json()["rows"]
    assert listed["values"] == {
        "name": "Asha", "salon_name": "Studio", "branch_count": 2, "active": True,
        "created_at": WHEN.isoformat(),
    }


def test_the_user_and_stylist_filters_reach_the_query(signed_in, monkeypatch):
    asked: list = []
    monkeypatch.setattr(repository, "users", lambda s, **f: asked.append(f) or [])
    monkeypatch.setattr(repository, "stylists", lambda s, **f: asked.append(f) or [])
    groups = [("CUSTOMER", "active", 3), ("STYLIST", "active", 1), ("STYLIST", "disabled", 2)]
    monkeypatch.setattr(repository, "user_counts", lambda s, f: (6, groups))
    stylists = [("active", "Lime", 2), ("inactive", "Ivory", 1)]
    monkeypatch.setattr(repository, "stylist_counts", lambda s, f: (3, stylists))
    client = signed_in()

    users = client.get(f"{ADMIN}/users?role=STYLIST&status=active&sort=name").json()
    assert asked[0]["filters"] == repository.UserFilters(None, "STYLIST", "active")
    assert (users["total"], users["all_total"]) == (1, 6)
    roles = {c["value"]: c["count"] for c in users["options"]["role"]}
    assert roles == {"CUSTOMER": 3, "TENANT_ADMIN": 0, "STYLIST": 1, "SUPER_ADMIN": 0}

    found = client.get(f"{ADMIN}/stylists?salon=Lime&sort=branches&desc=true").json()
    assert asked[1]["filters"] == repository.StylistFilters(None, None, "Lime")
    assert (asked[1]["sort"], asked[1]["desc"]) == ("branches", True)
    assert found["total"] == 2
    assert [c["value"] for c in found["options"]["salon"]] == ["Ivory", "Lime"]


@pytest.mark.parametrize(
    "query", ["users?role=ROOT", "users?status=gone", "users?sort=price", "stylists?status=x"]
)
def test_an_unknown_list_choice_is_422(signed_in, query):
    assert signed_in().get(f"{ADMIN}/{query}").status_code == 422


def test_appointments_are_listed_in_india_time(signed_in, monkeypatch):
    row = Found(
        id=uuid4(), starts_at=WHEN, total=Decimal("500"), status="confirmed",
        salon_name="Studio", stylist_name="Asha", customer_name="Priya",
        services="Cut, Shave",
    )
    monkeypatch.setattr(repository, "appointments", lambda s, **f: [row])
    [listed] = signed_in().get(f"{ADMIN}/appointments").json()["rows"]
    assert listed["values"] == {
        "starts_at": "2026-12-20T15:00:00+05:30",  # 09:30 UTC
        "salon_name": "Studio", "stylist_name": "Asha", "customer_name": "Priya",
        "services": "Cut, Shave", "total": "500.00", "status": "confirmed",
    }


def test_the_appointment_filters_reach_the_query(signed_in, monkeypatch):
    asked: list = []
    salon = uuid4()

    def fetch(session, **filters):
        asked.append(filters)
        return []

    monkeypatch.setattr(repository, "appointments", fetch)
    signed_in().get(
        f"{ADMIN}/appointments?from=2026-12-01&to=2026-12-20&salon={salon}&status=completed"
    )
    assert asked == [
        {
            "limit": 51, "offset": 0, "since": date(2026, 12, 1), "until": date(2026, 12, 20),
            "salon_id": salon, "status": "completed",
        }
    ]


@pytest.mark.parametrize("status", ["done", "", "CONFIRMED"])
def test_an_unknown_appointment_status_filter_is_422(signed_in, monkeypatch, status):
    monkeypatch.setattr(repository, "appointments", lambda s, **f: [])
    url = f"{ADMIN}/appointments?status={status}"
    assert signed_in().get(url).status_code == 422


def test_files_are_listed_with_their_key_and_owner(signed_in, monkeypatch):
    row = Found(
        id=uuid4(), original_name="menu.pdf", size=2048, status="ready", created_at=WHEN,
        s3_key="SCPRO/2026/menu.pdf", owner_name="Priya", owner_email="p@example.test",
    )
    monkeypatch.setattr(repository, "uploads", lambda s, **page: [row])
    [listed] = signed_in().get(f"{ADMIN}/files").json()["rows"]
    assert listed["values"] == {
        "owner_name": "Priya", "owner_email": "p@example.test", "original_name": "menu.pdf",
        "size": 2048, "status": "ready", "created_at": WHEN.isoformat(),
        "key": "SCPRO/2026/menu.pdf",
    }


def test_the_file_list_is_read_only(signed_in, monkeypatch):
    monkeypatch.setattr(repository, "uploads", lambda s, **page: [])
    client = signed_in()
    for method in ("post", "patch", "delete"):
        assert getattr(client, method)(f"{ADMIN}/files").status_code == 405


def test_sessions_are_listed_without_any_token_hash(signed_in, monkeypatch):
    row = Found(
        id=uuid4(), role="CUSTOMER", audience="app", created_at=WHEN,
        expires_at=WHEN, revoked_at=None, account_name="Priya",
        account_email="p@example.test",
    )
    monkeypatch.setattr(repository, "login_sessions", lambda s, **page: [row])
    answer = signed_in().get(f"{ADMIN}/sessions")
    [listed] = answer.json()["rows"]
    assert listed["values"] == {
        "account_name": "Priya", "account_email": "p@example.test", "role": "CUSTOMER",
        "audience": "app", "started_at": WHEN.isoformat(), "expires_at": WHEN.isoformat(),
        "revoked": False,
    }
    assert "token" not in answer.text.lower()


# (screen, repository function, a row that screen can render)
LISTS = (
    ("categories", "categories", lambda: _category()),
    (
        "stylists",
        "stylists",
        lambda: Found(
            id=uuid4(), display_name="Asha", salon_name="Studio", branch_count=0,
            active=True, created_at=WHEN,
        ),
    ),
    (
        "appointments",
        "appointments",
        lambda: Found(
            id=uuid4(), starts_at=WHEN, total=Decimal("1"), status="confirmed",
            salon_name="S", stylist_name="A", customer_name="P", services="Cut",
        ),
    ),
    (
        "files",
        "uploads",
        lambda: Found(
            id=uuid4(), original_name="a.pdf", size=1, status="ready", created_at=WHEN,
            s3_key="SCPRO/a.pdf", owner_name="P", owner_email="p@example.test",
        ),
    ),
    (
        "sessions",
        "login_sessions",
        lambda: Found(
            id=uuid4(), role="CUSTOMER", audience="app", created_at=WHEN, expires_at=WHEN,
            revoked_at=None, account_name="P", account_email="p@example.test",
        ),
    ),
)


@pytest.mark.parametrize(("path", "fetch", "make"), LISTS)
def test_every_new_list_is_paged_like_the_users_list(signed_in, monkeypatch, path, fetch, make):
    asked: list = []

    def fetch_page(session, *, limit, offset, **rest):
        asked.append((limit, offset))
        return [make() for _ in range(limit)]

    monkeypatch.setattr(repository, fetch, fetch_page)
    # Three rows come back for a limit of two: the answer keeps two and offers a cursor.
    answer = signed_in().get(f"{ADMIN}/{path}?limit=2")
    assert asked == [(3, 0)]
    assert answer.status_code == 200
    body = answer.json()
    assert len(body["rows"]) == 2
    assert body["next_cursor"]


@pytest.mark.parametrize("path", NEW_ROUTES)
def test_a_bad_cursor_is_refused_on_every_new_list(signed_in, monkeypatch, path):
    for name in ("stylists", "appointments", "uploads", "login_sessions", "categories"):
        monkeypatch.setattr(repository, name, lambda s, **page: [])
    assert signed_in().get(f"{ADMIN}/{path}?cursor=not-a-cursor").status_code == 422


# -- the user_id filter on files and sessions (S09 review fix) -------------------------------
#
# Both lists capped at 50 and were filtered in the browser, so rows past the first page of one
# account were invisible. The filter now runs in SQL, keyed on each record's own `user_id`.

_USER_FILTERED = (("files", "uploads"), ("sessions", "login_sessions"))


@pytest.mark.parametrize(("path", "fetch"), _USER_FILTERED)
def test_the_user_id_filter_reaches_the_query(signed_in, monkeypatch, path, fetch):
    asked: list = []
    who = uuid4()

    def record(session, **filters):
        asked.append(filters)
        return []

    monkeypatch.setattr(repository, fetch, record)
    assert signed_in().get(f"{ADMIN}/{path}?user_id={who}").status_code == 200
    assert asked == [{"limit": 51, "offset": 0, "user_id": who}]


@pytest.mark.parametrize(("path", "fetch"), _USER_FILTERED)
def test_without_user_id_the_whole_list_is_read(signed_in, monkeypatch, path, fetch):
    asked: list = []
    monkeypatch.setattr(repository, fetch, lambda s, **f: asked.append(f) or [])
    signed_in().get(f"{ADMIN}/{path}")
    assert asked == [{"limit": 51, "offset": 0, "user_id": None}]


@pytest.mark.parametrize(("path", "fetch"), _USER_FILTERED)
def test_a_user_id_that_is_not_a_uuid_is_422(signed_in, monkeypatch, path, fetch):
    monkeypatch.setattr(repository, fetch, lambda s, **f: [])
    assert signed_in().get(f"{ADMIN}/{path}?user_id=not-a-uuid").status_code == 422
