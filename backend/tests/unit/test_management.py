"""Owner and stylist catalogue routes: validation, scope, business rules and response shape."""

from datetime import date
from decimal import Decimal
from types import SimpleNamespace as Found
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.availability import service as availability
from app.modules.catalog import service as catalog
from app.modules.identity import actor as actor_module
from app.modules.identity.principal import Principal
from app.modules.salons import service as salons
from tests.unit.fakes import actor, switching

PARTNER = "/api/v1/partner"


@pytest.fixture
def signed_in(app, monkeypatch):
    """A client as the given role, with a fake database and audit."""
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )

    # The salon's locks, its "already stored?" lookups and the booking check read the database;
    # tests/integration/test_salon_booking_check.py covers them.
    check, repository = availability.salon_check, availability.repository
    monkeypatch.setattr(check, "lock_salon", lambda session, tenant_id: None)
    monkeypatch.setattr(check, "refuse_lost_bookings", lambda session, tenant_id, change: None)
    monkeypatch.setattr(repository, "same_period", lambda session, tenant_id, **values: None)
    monkeypatch.setattr(repository, "same_closure", lambda session, tenant_id, **values: None)

    def sign_in(role=Role.TENANT_ADMIN):
        who = actor(role)
        app.dependency_overrides[current_principal] = lambda: who.principal
        app.dependency_overrides[caller_database] = lambda: who.db
        client = TestClient(app)
        client.who, client.events = who, events
        return client

    return sign_in


@pytest.fixture
def services(monkeypatch):
    """An in-memory services table and the one category `Hair`."""
    switching(monkeypatch, catalog)
    hair = Found(id=uuid4(), name="Hair")
    rows: dict = {}
    repository = catalog.repository

    def add(session, tenant_id, **values):
        service_id = uuid4()
        rows[service_id] = Found(
            id=service_id,
            tenant_id=tenant_id,
            category="Hair",
            active=True,
            stylists="Asha",
            stylist_ids="a1",
            **values,
        )
        return service_id

    def update(session, tenant_id, service_id, **values):
        vars(rows[service_id]).update(values)

    def get(session, tenant_id, service_id):
        row = rows.get(service_id)
        return row if row and row.tenant_id == tenant_id else None

    monkeypatch.setattr(
        repository, "category", lambda s, name: hair if name.lower() == "hair" else None
    )
    monkeypatch.setattr(repository, "add_service", add)
    monkeypatch.setattr(repository, "update_service", update)
    monkeypatch.setattr(repository, "service", get)
    monkeypatch.setattr(
        repository,
        "name_holder",
        lambda s, tenant, name, except_id=None: next(
            (
                r
                for r in rows.values()
                if r.name.lower() == name.lower() and r.id != except_id and r.tenant_id == tenant
            ),
            None,
        ),
    )
    monkeypatch.setattr(
        repository,
        "services",
        lambda s, tenant, limit, offset, **asked: list(rows.values())[offset : offset + limit],
    )
    monkeypatch.setattr(repository, "service_counts", lambda s, tenant, filters: (len(rows), []))
    return rows


HAIRCUT = {"name": " Haircut ", "price": 500.5, "duration_minutes": 30, "category": "Hair"}


def test_a_service_is_created_in_the_session_tenant_and_audited(signed_in, services):
    client = signed_in()

    response = client.post(f"{PARTNER}/services", json={"values": HAIRCUT})

    assert response.status_code == 201
    [stored] = services.values()
    assert stored.tenant_id == client.who.principal.tenant_id
    assert stored.price == Decimal("500.5")
    assert response.json() == {
        "rows": [
            {
                "id": str(stored.id),
                "values": {
                    "name": "Haircut",
                    "price": 500.5,
                    "duration_minutes": 30,
                    "category": "Hair",
                    "customer_group": "everyone",
                    "active": True,
                    "stylists": "Asha",
                    "stylist_ids": "a1",
                },
            }
        ]
    }
    [event] = client.events
    assert (event["action"], event["tenant_id"], event["actor_role"]) == (
        "service.created",
        client.who.principal.tenant_id,
        Role.TENANT_ADMIN,
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"price": -1},
        {"price": "free"},
        {"price": 1.005},
        {"duration_minutes": 0},
        {"duration_minutes": 1.5},
        {"name": "  "},
        {"name": "a\x00b"},
        {"category": None},
        {"category": "Cars"},
        {"tenant_id": str(uuid4())},
    ],
)
def test_bad_service_values_are_422_and_nothing_is_stored(signed_in, services, changes):
    response = signed_in().post(f"{PARTNER}/services", json={"values": HAIRCUT | changes})
    assert response.status_code == 422
    assert services == {}


def test_a_service_name_is_unique_within_the_salon(signed_in, services):
    client = signed_in()
    client.post(f"{PARTNER}/services", json={"values": HAIRCUT})
    again = client.post(f"{PARTNER}/services", json={"values": HAIRCUT | {"name": "HAIRCUT"}})
    assert again.status_code == 409
    [stored] = services.values()
    same = client.patch(
        f"{PARTNER}/services", json={"id": str(stored.id), "values": HAIRCUT}
    )
    assert same.status_code == 200  # keeping its own name is not a duplicate


def test_a_partial_update_changes_only_what_was_sent(signed_in, services):
    client = signed_in()
    client.post(f"{PARTNER}/services", json={"values": HAIRCUT})
    [stored] = services.values()

    response = client.patch(
        f"{PARTNER}/services", json={"id": str(stored.id), "values": {"price": 700}}
    )

    assert response.status_code == 200
    assert (stored.price, stored.name, stored.duration_minutes) == (700, "Haircut", 30)


def test_another_tenants_service_is_not_found(signed_in, services):
    owner = signed_in()
    owner.post(f"{PARTNER}/services", json={"values": HAIRCUT})
    [stored] = services.values()

    other = signed_in()
    response = other.patch(
        f"{PARTNER}/services", json={"id": str(stored.id), "values": {"price": 1}}
    )

    assert response.status_code == 404
    assert stored.price == Decimal("500.5")


def test_lists_page_with_an_opaque_cursor(signed_in, services):
    client = signed_in()
    for number in range(3):
        client.post(f"{PARTNER}/services", json={"values": HAIRCUT | {"name": f"S{number}"}})

    first = client.get(f"{PARTNER}/services", params={"limit": 2}).json()
    second = client.get(
        f"{PARTNER}/services", params={"limit": 2, "cursor": first["next_cursor"]}
    ).json()

    assert [r["values"]["name"] for r in first["rows"]] == ["S0", "S1"]
    assert [r["values"]["name"] for r in second["rows"]] == ["S2"]
    assert "next_cursor" not in second
    for bad in ({"limit": 0}, {"limit": 101}, {"cursor": "%%"}, {"cursor": "x" * 501}):
        assert client.get(f"{PARTNER}/services", params=bad).status_code == 422


@pytest.mark.parametrize("method", ["post", "patch"])
def test_an_owner_cannot_write_categories(signed_in, method):
    response = getattr(signed_in(), method)(f"{PARTNER}/categories", json={"values": {}})
    assert response.status_code == 403


@pytest.mark.parametrize(
    ("role", "path"),
    [
        (Role.STYLIST, f"{PARTNER}/services"),
        (Role.STYLIST, f"{PARTNER}/salon"),
        (Role.CUSTOMER, f"{PARTNER}/branches"),
        (Role.TENANT_ADMIN, "/api/v1/stylist/availability"),
        (Role.TENANT_ADMIN, "/api/v1/stylist/profile"),
        (Role.TENANT_ADMIN, "/api/v1/admin/tenants"),
    ],
)
def test_other_roles_are_refused(app, signed_in, role, path):
    client = signed_in()
    principal = Principal(user_id=uuid4(), role=role, tenant_id=uuid4(), mfa_verified=True)
    app.dependency_overrides[current_principal] = lambda: principal
    assert client.get(path).status_code == 403


def test_without_a_session_management_routes_are_401(client):
    for path in (f"{PARTNER}/services", f"{PARTNER}/stylists", "/api/v1/admin/tenants"):
        assert client.get(path).status_code == 401


# Salon and branches


def test_the_salon_is_one_row_and_city_and_area_go_to_the_primary_branch(
    signed_in, monkeypatch
):
    switching(monkeypatch, salons)
    client = signed_in()
    tenant_id = client.who.principal.tenant_id
    tenant = Found(
        id=tenant_id, name="Studio", address="", phone="", description="", **SHOP, **IMAGES
    )
    branch = Found(id=uuid4(), city="", area="", **PLACE)
    repository = salons.repository
    monkeypatch.setattr(repository, "tenant", lambda s, t: tenant)
    monkeypatch.setattr(repository, "primary_branch", lambda s, t: branch)
    monkeypatch.setattr(repository, "update_tenant", lambda s, t, **v: vars(tenant).update(v))
    monkeypatch.setattr(
        repository, "update_branch", lambda s, t, b, **v: vars(branch).update(v)
    )

    response = client.patch(
        f"{PARTNER}/salon",
        json={"id": str(tenant_id), "values": {"phone": "4412345678", "city": "Chennai"}},
    )

    assert response.status_code == 200
    assert (tenant.phone, branch.city) == ("4412345678", "Chennai")
    assert not hasattr(branch, "phone")
    assert response.json()["rows"] == [
        {
            "id": str(tenant_id),
            "values": {
                "name": "Studio",
                "address": "",
                "phone": "4412345678",
                "city": "Chennai",
                "area": "",
                "state": "",
                "postal_code": "",
                "description": "",
                "chairs": 0,
                "category_id": "",
                "category": "",
                "logo_upload_id": "",
                "banner_upload_id": "",
                "listing_id": str(branch.id),
            },
        }
    ]
    foreign = client.patch(f"{PARTNER}/salon", json={"id": str(uuid4()), "values": {}})
    assert foreign.status_code == 404
    assert client.post(f"{PARTNER}/salon", json={"values": {}}).status_code == 409


def test_a_branch_name_is_unique_within_the_salon(signed_in, monkeypatch):
    switching(monkeypatch, salons)
    monkeypatch.setattr(salons.repository, "branch_named", lambda s, t, n: Found(id=uuid4()))
    response = signed_in().post(f"{PARTNER}/branches", json={"values": {"name": "Adyar"}})
    assert response.status_code == 409


# Hours and holidays


@pytest.fixture
def hours(monkeypatch):
    rows: dict = {}
    repository = availability.repository

    def add(session, tenant_id, stylist_id, **values):
        period_id = uuid4()
        rows[period_id] = Found(id=period_id, owner=(tenant_id, stylist_id), **values)
        return period_id

    def get(session, tenant_id, stylist_id, period_id):
        row = rows.get(period_id)
        return row if row and row.owner == (tenant_id, stylist_id) else None

    monkeypatch.setattr(availability, "advisory_lock", lambda session, namespace, key: None)
    monkeypatch.setattr(
        availability.day_off_repository, "editing_allowed", lambda session: True
    )
    monkeypatch.setattr(repository, "add_period", add)
    monkeypatch.setattr(repository, "period", get)
    monkeypatch.setattr(
        repository,
        "update_period",
        lambda s, t, st, period_id, **v: vars(rows[period_id]).update(v),
    )
    return rows


NINE_TO_FIVE = {"day": "Monday", "start": "09:00", "end": "17:30"}


@pytest.mark.parametrize(
    ("role", "path"),
    [
        (Role.TENANT_ADMIN, f"{PARTNER}/working-hours"),
        (Role.STYLIST, "/api/v1/stylist/availability"),
    ],
)
def test_hours_are_stored_as_weekday_and_minutes_for_their_owner(signed_in, hours, role, path):
    client = signed_in(role)

    response = client.post(path, json={"values": NINE_TO_FIVE})

    assert response.status_code == 201
    [stored] = hours.values()
    principal = client.who.principal
    assert stored.owner == (principal.tenant_id, principal.stylist_id)
    assert (stored.weekday, stored.start_minute, stored.end_minute) == (1, 540, 1050)
    assert response.json()["rows"][0]["values"] == NINE_TO_FIVE


@pytest.mark.parametrize(
    "changes", [{"day": "Funday"}, {"start": "24:00"}, {"end": "09:00"}, {"end": "8:00"}]
)
def test_bad_hours_are_422(signed_in, hours, changes):
    response = signed_in().post(
        f"{PARTNER}/working-hours", json={"values": NINE_TO_FIVE | changes}
    )
    assert response.status_code == 422
    assert hours == {}


def test_a_partial_change_is_checked_against_the_stored_times(signed_in, hours):
    client = signed_in()
    client.post(f"{PARTNER}/working-hours", json={"values": NINE_TO_FIVE})
    [stored] = hours.values()

    response = client.patch(
        f"{PARTNER}/working-hours", json={"id": str(stored.id), "values": {"start": "18:00"}}
    )

    assert response.status_code == 422
    assert stored.start_minute == 540


class _Violation(Exception):
    def __init__(self, sqlstate):
        self.sqlstate = sqlstate


@pytest.mark.parametrize(
    ("sqlstate", "status"), [("23P01", 409), ("23505", 409), ("23514", 422), ("23503", 500)]
)
def test_constraint_violations_become_plain_refusals(
    signed_in, monkeypatch, sqlstate, status
):
    def refuse(*arguments, **values):
        raise IntegrityError("INSERT secret", {}, _Violation(sqlstate))

    monkeypatch.setattr(availability.repository, "add_closure", refuse)

    response = signed_in().post(
        f"{PARTNER}/holidays", json={"values": {"name": "Pongal", "date": "2027-01-14"}}
    )

    assert response.status_code == status
    assert "secret" not in response.text


def test_a_holiday_keeps_its_date(signed_in, monkeypatch):
    stored: dict = {}
    repository = availability.repository

    def add(session, tenant_id, **values):
        stored.update(values, id=uuid4())
        return stored["id"]

    monkeypatch.setattr(repository, "add_closure", add)
    monkeypatch.setattr(repository, "closure", lambda s, t, i: Found(**stored))

    response = signed_in().post(
        f"{PARTNER}/holidays", json={"values": {"name": "Pongal", "date": "2027-01-14"}}
    )

    assert stored["on_date"] == date(2027, 1, 14)
    assert response.json()["rows"][0]["values"] == {"name": "Pongal", "date": "2027-01-14"}


# What the owner and stylist screens require of every answer


@pytest.mark.parametrize(
    ("role", "path", "module", "read"),
    [
        (Role.TENANT_ADMIN, f"{PARTNER}/categories", catalog, "categories"),
        (Role.TENANT_ADMIN, f"{PARTNER}/branches", salons, "branches"),
        (Role.TENANT_ADMIN, f"{PARTNER}/working-hours", availability, "hours"),
        (Role.TENANT_ADMIN, f"{PARTNER}/holidays", availability, "closures"),
        (Role.STYLIST, "/api/v1/stylist/availability", availability, "hours"),
    ],
)
def test_an_empty_list_still_has_rows(signed_in, monkeypatch, role, path, module, read):
    monkeypatch.setattr(module.repository, read, lambda *arguments, **options: [])
    response = signed_in(role).get(path)
    assert response.status_code == 200
    assert response.json() == {"rows": []}


def test_an_empty_service_list_says_how_many_there_are(signed_in, services):
    answer = signed_in().get(f"{PARTNER}/services").json()
    assert (answer["rows"], answer["total"], answer["all_total"]) == ([], 0, 0)
    assert set(answer["options"]) == {"status", "category", "customer_group"}


def test_category_rows_have_a_name_and_a_description(signed_in, monkeypatch):
    hair = Found(id=uuid4(), name="Hair", description="")
    monkeypatch.setattr(catalog.repository, "categories", lambda s, limit, offset: [hair])
    [row] = signed_in().get(f"{PARTNER}/categories").json()["rows"]
    assert row == {"id": str(hair.id), "values": {"name": "Hair", "description": ""}}


def test_a_service_without_a_category_still_has_the_key(signed_in, monkeypatch):
    old = Found(
        id=uuid4(), name="Old", price=Decimal("5.00"), duration_minutes=15, category=None,
        customer_group="everyone", active=False, stylists="", stylist_ids="",
    )
    monkeypatch.setattr(catalog.repository, "services", lambda s, t, **asked: [old])
    monkeypatch.setattr(catalog.repository, "service_counts", lambda s, t, filters: (1, []))
    [row] = signed_in().get(f"{PARTNER}/services").json()["rows"]
    assert row["values"] == {
        "name": "Old",
        "price": 5.0,
        "duration_minutes": 15,
        "category": "",
        "customer_group": "everyone",
        "active": False,
        "stylists": "",
        "stylist_ids": "",
    }
    assert isinstance(row["values"]["price"], float)
    assert isinstance(row["values"]["duration_minutes"], int)


def test_times_are_hours_and_minutes_only(signed_in, monkeypatch):
    period = Found(id=uuid4(), weekday=7, start_minute=0, end_minute=545)
    monkeypatch.setattr(
        availability.repository, "hours", lambda s, t, st, limit, offset: [period]
    )
    [row] = signed_in().get(f"{PARTNER}/working-hours").json()["rows"]
    assert row["values"] == {"day": "Sunday", "start": "00:00", "end": "09:05"}


# The frontend's Salon and Branches forms have these three fields only.
SHOP = {"chairs": 0, "category_id": None, "category_name": None}
IMAGES = {"logo_upload_id": None, "banner_upload_id": None}
PLACE = {"state": "", "postal_code": ""}
THREE_FIELDS = {"name": "Renamed", "address": "1 Road", "phone": "4412345678"}
KEPT = {"city": "Chennai", "area": "Adyar", "description": "Since 2001"}


@pytest.mark.parametrize("screen", ["salon", "branches"])
def test_saving_the_frontend_fields_keeps_city_area_and_description(
    signed_in, monkeypatch, screen
):
    switching(monkeypatch, salons)
    client = signed_in()
    record_id = client.who.principal.tenant_id if screen == "salon" else uuid4()
    stored = KEPT | SHOP | IMAGES | PLACE
    record = Found(id=record_id, name="Studio", address="", phone="", **stored)
    written: dict = {}

    def save(session, *keys, **values):
        written.update(values)
        vars(record).update(values)

    repository = salons.repository
    for read in ("tenant", "primary_branch", "branch"):
        monkeypatch.setattr(repository, read, lambda *arguments: record)
    monkeypatch.setattr(repository, "branch_named", lambda *arguments: None)
    monkeypatch.setattr(repository, "update_tenant", save)
    monkeypatch.setattr(repository, "update_branch", save)

    response = client.patch(
        f"{PARTNER}/{screen}", json={"id": str(record_id), "values": THREE_FIELDS}
    )

    assert response.status_code == 200
    assert written == THREE_FIELDS
    [row] = response.json()["rows"]
    assert row["values"].items() >= (THREE_FIELDS | KEPT).items()
