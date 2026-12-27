"""Super Admin's review moderation: access, the list, hide and restore, and the audit trail.

No database: the repository is replaced by an in-memory table.
"""

from datetime import UTC, datetime
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.identity import actor as actor_module
from app.modules.reviews import repository
from tests.unit.fakes import actor

URL = "/api/v1/admin/reviews"
WHEN = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)


class Store(dict):
    asked: dict


@pytest.fixture
def store(monkeypatch):
    rows = Store()

    def listed(session, *, limit, offset, **asked):
        rows.asked = asked
        return list(rows.values())[offset : offset + limit]

    def counts(session, filters):
        groups = [(r.status, str(r.rating), r.salon_name, 1) for r in rows.values()]
        return len(rows), groups

    def change(session, review_id, status):
        rows[review_id].status = status

    monkeypatch.setattr(repository, "reviews", listed)
    monkeypatch.setattr(repository, "review_counts", counts)
    monkeypatch.setattr(repository, "review", lambda session, review_id: rows.get(review_id))
    monkeypatch.setattr(repository, "set_status", change)
    return rows


def _review(store, **values):
    defaults = {
        "id": uuid4(), "tenant_id": uuid4(), "body": "Lovely cut", "rating": 4,
        "status": "visible", "created_at": WHEN, "customer_name": "Asha",
        "salon_name": "Lotus",
    }
    row = Found(**defaults | values)
    store[row.id] = row
    return row


@pytest.fixture
def signed_in(app, monkeypatch, store):
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )

    def sign_in(role=Role.SUPER_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.events, client.who = events, who
        return client

    return sign_in


def _calls(review_id):
    return [
        ("GET", None),
        ("PATCH", {"id": str(review_id), "values": {"status": "hidden"}}),
    ]


@pytest.mark.parametrize("index", range(2))
def test_every_route_needs_a_session(app, index):
    method, body = _calls(uuid4())[index]
    assert TestClient(app).request(method, URL, json=body).status_code == 401


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.TENANT_ADMIN, Role.STYLIST])
@pytest.mark.parametrize("index", range(2))
def test_every_route_refuses_other_roles(signed_in, role, index):
    method, body = _calls(uuid4())[index]
    assert signed_in(role).request(method, URL, json=body).status_code == 403


def test_an_unknown_review_is_not_found(signed_in):
    client = signed_in()
    method, body = _calls(uuid4())[1]
    assert client.request(method, URL, json=body).status_code == 404
    assert client.events == []


def test_the_list_gives_each_review_and_its_choices(signed_in, store):
    row = _review(store)
    answer = signed_in().get(
        f"{URL}?search=cut&status=visible&rating=4&salon=Lotus&sort=rating&desc=true"
    ).json()
    [found] = answer["rows"]
    assert found == {
        "id": str(row.id),
        "values": {
            "body": "Lovely cut", "customer_name": "Asha", "salon_name": "Lotus",
            "rating": 4, "status": "visible", "created_at": WHEN.isoformat(),
        },
    }
    assert (answer["total"], answer["all_total"]) == (1, 1)
    assert answer["options"]["status"] == [
        {"value": "visible", "count": 1}, {"value": "hidden", "count": 0}
    ]
    assert [c["value"] for c in answer["options"]["rating"]] == ["5", "4", "3", "2", "1"]
    assert answer["options"]["salon"] == [{"value": "Lotus", "count": 1}]
    assert store.asked["filters"] == repository.ReviewFilters("cut", "visible", "4", "Lotus")
    assert (store.asked["sort"], store.asked["desc"]) == ("rating", True)


def test_no_reviews_is_an_empty_list(signed_in):
    answer = signed_in().get(URL).json()
    assert (answer["rows"], answer["total"], answer["all_total"]) == ([], 0, 0)


@pytest.mark.parametrize("query", ["status=deleted", "rating=6", "sort=body"])
def test_a_bad_filter_is_refused(signed_in, query):
    assert signed_in().get(f"{URL}?{query}").status_code == 422


@pytest.mark.parametrize(
    "before, after", [("visible", "hidden"), ("hidden", "visible")]
)
def test_hiding_and_restoring_are_audited_for_the_salon(signed_in, store, before, after):
    row = _review(store, status=before)
    client = signed_in()
    answer = client.patch(URL, json={"id": str(row.id), "values": {"status": after}})
    assert answer.status_code == 200
    assert answer.json()["rows"][0]["values"]["status"] == after
    assert row.status == after
    [event] = client.events
    assert (event["action"], event["entity_id"], event["tenant_id"]) == (
        "review.hidden" if after == "hidden" else "review.restored", row.id, row.tenant_id
    )


def test_the_same_status_again_records_nothing(signed_in, store):
    row = _review(store)
    client = signed_in()
    body = {"id": str(row.id), "values": {"status": "visible"}}
    assert client.patch(URL, json=body).status_code == 200
    assert client.events == []


@pytest.mark.parametrize(
    "values",
    [{}, {"status": "deleted"}, {"status": "hidden", "rating": 5},
     {"status": "hidden", "body": "x"}],
)
def test_only_the_status_is_changed(signed_in, store, values):
    row = _review(store)
    client = signed_in()
    assert client.patch(URL, json={"id": str(row.id), "values": values}).status_code == 422
    assert (row.status, row.rating, row.body, client.events) == ("visible", 4, "Lovely cut", [])
