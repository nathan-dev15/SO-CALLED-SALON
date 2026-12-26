"""The admin salon list `?status` filter (S09 review fix).

The list capped at 50 rows and the browser filtered by status, so salons past the first page
were hidden. The filter now runs in SQL, keyed on the same columns `service._state` derives
each salon's shown status from, so paging covers the whole of one status. No database here:
the repository is replaced, and the clause builder is checked by the SQL it compiles to.
"""

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.tenants import repository
from tests.unit.fakes import actor

ADMIN = "/api/v1/admin"


@pytest.fixture
def signed_in(app, monkeypatch):
    monkeypatch.setattr(repository, "count_tenants", lambda s, *f: 0)
    monkeypatch.setattr(repository, "facets", lambda s, f: {})

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        return TestClient(app)

    return sign_in


# -- access -----------------------------------------------------------------------------------


def test_the_list_needs_a_session(app):
    assert TestClient(app).get(f"{ADMIN}/tenants").status_code == 401


@pytest.mark.parametrize("role", [Role.TENANT_ADMIN, Role.STYLIST])
def test_the_list_refuses_other_roles(signed_in, role):
    assert signed_in(role).get(f"{ADMIN}/tenants?status=pending").status_code == 403


# -- the filter reaches the query, paging intact ---------------------------------------------


def test_the_status_filter_reaches_the_query(signed_in, monkeypatch):
    asked: list = []

    def fetch(session, *, limit, offset, filters, sort, desc):
        asked.append((limit, offset, filters.search, filters.status))
        return []

    monkeypatch.setattr(repository, "tenants", fetch)
    assert signed_in().get(f"{ADMIN}/tenants?status=suspended&limit=2").status_code == 200
    # limit+1 is asked for, so paging still offers a cursor past the first page of the filter.
    assert asked == [(3, 0, None, ("suspended",))]


def test_no_status_leaves_the_list_whole(signed_in, monkeypatch):
    asked: list = []
    monkeypatch.setattr(
        repository, "tenants", lambda s, **f: asked.append(f["filters"]) or []
    )
    signed_in().get(f"{ADMIN}/tenants")
    assert asked == [repository.NO_FILTERS]


def test_the_total_counts_the_same_filtered_salons(signed_in, monkeypatch):
    asked: list = []
    client = signed_in()
    monkeypatch.setattr(repository, "tenants", lambda s, **f: [])
    monkeypatch.setattr(repository, "count_tenants", lambda s, *f: asked.append(f) or 7)
    body = client.get(f"{ADMIN}/tenants?status=pending&search=noir").json()
    assert body["total"] == 7
    # The matching salons are counted, then every salon.
    assert asked == [(repository.TenantFilters(search="noir", status=("pending",)),), ()]


def test_every_filter_and_the_sort_reach_the_query(signed_in, monkeypatch):
    asked: list = []
    client = signed_in()
    monkeypatch.setattr(repository, "tenants", lambda s, **f: asked.append(f) or [])
    monkeypatch.setattr(repository, "facets", lambda s, f: {"plan": [("", 3)]})
    answer = client.get(
        f"{ADMIN}/tenants?status=pending&status=closed&city=Chennai&city=Kochi"
        "&plan=&invite=pending&pin=added&sort=name&desc=true"
    )
    assert answer.json()["options"] == {"plan": [{"value": "", "count": 3}]}
    assert asked[0]["filters"] == repository.TenantFilters(
        status=("pending", "closed"),
        city=("Chennai", "Kochi"),
        plan="",
        invite="pending",
        pin="added",
    )
    assert (asked[0]["sort"], asked[0]["desc"]) == ("name", True)


@pytest.mark.parametrize("query", ["sort=price", "invite=sent", "pin=none", "desc=maybe"])
def test_an_unknown_choice_is_422(signed_in, monkeypatch, query):
    monkeypatch.setattr(repository, "tenants", lambda s, **f: [])
    assert signed_in().get(f"{ADMIN}/tenants?{query}").status_code == 422


@pytest.mark.parametrize("status", ["active", "", "APPROVED", "unknown", "trial"])
def test_an_unknown_status_is_422(signed_in, monkeypatch, status):
    monkeypatch.setattr(repository, "tenants", lambda s, **f: [])
    assert signed_in().get(f"{ADMIN}/tenants?status={status}").status_code == 422


# -- the clause matches the status each row is shown under -----------------------------------


def _sql(status: str) -> str:
    clause = repository._status_clause(status)
    return str(clause.compile(compile_kwargs={"literal_binds": True})).lower()


def test_each_status_clause_follows_the_derived_state_precedence():
    assert "closed_at is not null" in _sql("closed")

    rejected = _sql("rejected")
    assert "closed_at is null" in rejected and "rejected_at is not null" in rejected

    suspended = _sql("suspended")
    assert "subscription_status = 'suspended'" in suspended
    assert "closed_at is null" in suspended and "rejected_at is null" in suspended

    approved = _sql("approved")
    assert "subscription_status != 'suspended'" in approved
    assert "approved_at is not null" in approved

    pending = _sql("pending")
    assert "approved_at is null" in pending
    assert "subscription_status != 'suspended'" in pending


@pytest.mark.parametrize(
    "values",
    [{"postal_code": "0600042"}, {"postal_code": "abc"}, {"status": "suspended"},
     {"plan_id": "nope"}, {"password": "not accepted here"}],
)
def test_a_new_salon_refuses_bad_details(signed_in, values):
    new = {"name": "S", "owner_name": "O", "owner_email": "o@example.test", "city": "Chennai"}
    answer = signed_in().post(f"{ADMIN}/tenants", json={"values": new | values})
    assert answer.status_code in (422, 503)  # 503 when no onboarding service is wired
