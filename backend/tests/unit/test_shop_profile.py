"""The owner's shop profile: `/api/v1/partner/salon` and `/salon/categories`.

Contract: docs/superpowers/specs/2026-12-29-shop-profile-design.md.
"""

from datetime import UTC, datetime
from types import SimpleNamespace as Found
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.db.models.uploads import UploadStatus
from app.modules.identity import actor as actor_module
from app.modules.identity.principal import Principal
from app.modules.salons import service as salons
from app.modules.uploads.repository import UploadRow
from tests.unit.fakes import actor, switching

SALON = "/api/v1/partner/salon"
CATEGORIES = f"{SALON}/categories"
BRANCHES = "/api/v1/partner/branches"
SPA, HAIR, RETIRED = uuid4(), uuid4(), uuid4()
NAMES = {SPA: "Spa", HAIR: "Hair", RETIRED: "Barber"}


class Shop:
    """One business and its primary branch in memory, and everybody's uploads."""

    def __init__(self, client, who, events, locks):
        self.client, self.who, self.events, self.locks = client, who, events, locks
        self.id = who.principal.tenant_id
        self.tenant = Found(
            id=self.id,
            name="Studio",
            address="",
            phone="",
            description="",
            chairs=0,
            category_id=None,
            logo_upload_id=None,
            banner_upload_id=None,
        )
        self.branch = None
        self.uploads: dict = {}
        self.sessions: list = []  # the session of every check and write
        self.writes = 0

    def add_branch(self, **values):
        blank = {"city": "", "area": "", "state": "", "postal_code": ""}
        self.branch = Found(**{"id": uuid4(), "name": "Main"} | blank | values)

    def upload(self, *, owner=None, status=UploadStatus.READY, content_type="image/png") -> UUID:
        upload_id = uuid4()
        row = UploadRow(
            id=upload_id,
            original_name="a.png",
            content_type=content_type,
            s3_key=f"SCPRO/u/images/{upload_id}.png",
            size=10,
            status=status,
            created_at=datetime(2026, 12, 29, tzinfo=UTC),
        )
        self.uploads[upload_id] = (owner or self.who.principal.user_id, row)
        return upload_id

    def save(self, *, salon_id=None, **values):
        body = {"id": str(salon_id or self.id), "values": values}
        return self.client.patch(SALON, json=body)

    def values(self) -> dict:
        [row] = self.client.get(SALON).json()["rows"]
        assert row["id"] == str(self.id)
        return row["values"]


@pytest.fixture
def shop(app, monkeypatch):
    events: list = []
    monkeypatch.setattr(
        actor_module, "record_event", lambda session, **event: events.append(event)
    )
    who = actor(Role.TENANT_ADMIN)
    app.dependency_overrides[current_principal] = lambda: who.principal
    app.dependency_overrides[caller_database] = lambda: who.db
    made = Shop(TestClient(app), who, events, switching(monkeypatch, salons))
    repository = salons.repository

    def tenant(session, tenant_id):
        assert tenant_id == made.id
        return Found(**vars(made.tenant), category_name=NAMES.get(made.tenant.category_id))

    def update_tenant(session, tenant_id, **values):
        assert tenant_id == made.id
        made.writes += 1
        made.sessions.append(session)
        vars(made.tenant).update(values)

    def update_branch(session, tenant_id, branch_id, **values):
        assert (tenant_id, branch_id) == (made.id, made.branch.id)
        made.writes += 1
        vars(made.branch).update(values)

    def add_branch(session, tenant_id, *, is_primary, **values):
        assert tenant_id == made.id and is_primary
        made.writes += 1
        made.add_branch(**values)

    def find_ready(session, upload_ids, *, owner_id=None):
        made.sessions.append(session)
        return [
            row
            for owner, row in made.uploads.values()
            if row.id in upload_ids and owner == owner_id and row.status == UploadStatus.READY
        ]

    monkeypatch.setattr(repository, "tenant", tenant)
    monkeypatch.setattr(repository, "primary_branch", lambda s, t: made.branch)
    monkeypatch.setattr(repository, "update_tenant", update_tenant)
    monkeypatch.setattr(repository, "update_branch", update_branch)
    monkeypatch.setattr(repository, "add_branch", add_branch)
    monkeypatch.setattr(salons.uploads, "find_ready", find_ready)
    monkeypatch.setattr(salons, "category_is_active", lambda s, c: c in (SPA, HAIR))
    return made


def refused(shop, response, code):
    """A 422 with this code that wrote nothing."""
    assert (response.status_code, response.json()["error"]["code"]) == (422, code)
    assert (shop.writes, shop.events) == (0, [])


EMPTY = {
    "name": "Studio",
    "address": "",
    "phone": "",
    "city": "",
    "area": "",
    "state": "",
    "postal_code": "",
    "description": "",
    "chairs": 0,
    "category_id": "",
    "category": "",
    "logo_upload_id": "",
    "banner_upload_id": "",
    "listing_id": "",
}


def test_every_key_is_present_for_a_salon_with_nothing_filled_in(shop):
    assert shop.values() == EMPTY


def test_every_field_is_saved_where_it_belongs_and_answered(shop):
    shop.add_branch()
    logo, banner = shop.upload(), shop.upload(content_type="image/jpeg")
    business = {
        "name": "Studio Two",
        "address": "1 Road",
        "phone": "044 2345 6789",
        "description": "Since 2001",
        "chairs": 6,
    }
    place = {"city": "Chennai", "area": "Adyar", "state": "Tamil Nadu", "postal_code": "600020"}
    ids = {
        "category_id": str(SPA),
        "logo_upload_id": str(logo),
        "banner_upload_id": str(banner),
    }

    response = shop.save(**business, **place, **ids)

    assert response.status_code == 200
    [row] = response.json()["rows"]
    expected = business | place | ids | {"category": "Spa", "listing_id": str(shop.branch.id)}
    assert row == {"id": str(shop.id), "values": expected}
    assert vars(shop.tenant) == business | {
        "id": shop.id,
        "category_id": SPA,
        "logo_upload_id": logo,
        "banner_upload_id": banner,
    }
    assert vars(shop.branch).items() >= place.items()
    assert shop.values() == expected


def test_the_images_are_checked_in_the_transaction_that_saves_them(shop):
    assert shop.save(logo_upload_id=str(shop.upload())).status_code == 200
    checked, written = shop.sessions
    assert checked is written
    assert len(shop.who.db.opened) == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [("city", "Chennai"), ("area", "Adyar"), ("state", "Kerala"), ("postal_code", "600020")],
)
def test_a_place_creates_the_primary_branch_when_there_is_none(shop, field, value):
    response = shop.save(**{field: value})

    [row] = response.json()["rows"]
    assert row["values"] == EMPTY | {field: value, "listing_id": str(shop.branch.id)}
    assert shop.branch.name == "Studio"
    assert shop.locks == [("catalog", shop.id)]


@pytest.mark.parametrize(
    "changes",
    [
        {"postal_code": "012345"},
        {"postal_code": "60002"},
        {"postal_code": "6000200"},
        {"postal_code": "60002a"},
        {"chairs": -1},
        {"chairs": 201},
        {"chairs": 1.5},
        {"chairs": "4"},
        {"chairs": True},
        {"chairs": None},
        {"category_id": ""},
        {"category_id": "spa"},
        {"category_id": None},
        {"logo_upload_id": "logo.png"},
        {"banner_upload_id": "https://example.com/a.png"},
        {"banner_upload_id": None},
        {"name": " "},
        {"phone": ""},
        {"phone": "044"},
        {"phone": "98765abcde"},
        {"phone": "(044) 2345 6789"},
        {"phone": "91 98765 43210"},
        {"phone": "0000000000"},
        {"phone": "987654321012"},
        {"state": "x" * 501},
        {"description": "a\x00b"},
        {"category": "Spa"},
        {"listing_id": str(uuid4())},
        {"approved_at": "2026-12-29"},
        {"plan_id": str(uuid4())},
    ],
)
def test_a_bad_value_is_422_and_nothing_is_stored(shop, changes):
    shop.add_branch()
    refused(shop, shop.save(**changes), "validation_error")


@pytest.mark.parametrize(
    "changes",
    [
        {"chairs": 0},
        {"chairs": 200},
        {"postal_code": ""},
        {"postal_code": "100000"},
        {"phone": "9876543210"},
        {"phone": "+91 98765-43210"},
        {"phone": "044 2345 6789"},
    ],
)
def test_the_limits_themselves_are_accepted(shop, changes):
    shop.add_branch()
    response = shop.save(**changes)
    assert response.status_code == 200
    assert response.json()["rows"][0]["values"].items() >= changes.items()


# Images


@pytest.mark.parametrize("field", ["logo_upload_id", "banner_upload_id"])
def test_every_image_that_cannot_be_used_gets_the_same_answer(shop, field):
    unusable = [
        shop.upload(owner=uuid4()),  # somebody else's
        shop.upload(content_type="application/pdf"),
        shop.upload(status=UploadStatus.PENDING),
        shop.upload(status=UploadStatus.REJECTED),
        uuid4(),  # unknown
    ]
    messages = set()
    for upload_id in unusable:
        response = shop.save(**{field: str(upload_id), "name": "Renamed"})
        refused(shop, response, "image_not_available")
        messages.add(response.json()["error"]["message"])
    assert len(messages) == 1


def test_one_bad_image_refuses_the_good_one_too(shop):
    response = shop.save(logo_upload_id=str(shop.upload()), banner_upload_id=str(uuid4()))
    refused(shop, response, "image_not_available")


def test_the_same_image_can_be_both(shop):
    image = str(shop.upload())
    assert shop.save(logo_upload_id=image, banner_upload_id=image).status_code == 200


@pytest.mark.parametrize("field", ["logo_upload_id", "banner_upload_id"])
def test_an_empty_text_removes_only_that_image(shop, field):
    shop.tenant.logo_upload_id = shop.tenant.banner_upload_id = kept = shop.upload()
    other = {"logo_upload_id", "banner_upload_id"} - {field}

    response = shop.save(**{field: ""})

    assert response.json()["rows"][0]["values"][field] == ""
    assert getattr(shop.tenant, field) is None
    assert getattr(shop.tenant, other.pop()) == kept


# Category


@pytest.mark.parametrize("category_id", [uuid4(), RETIRED])
def test_an_unknown_and_a_retired_category_are_refused(shop, category_id):
    shop.tenant.category_id = SPA
    refused(shop, shop.save(category_id=str(category_id)), "category_not_available")


def test_a_retired_category_the_salon_already_has_is_kept_until_changed(shop):
    shop.tenant.category_id = RETIRED

    response = shop.save(category_id=str(RETIRED), name="Renamed")

    assert response.status_code == 200
    [row] = response.json()["rows"]
    assert (row["values"]["category"], row["values"]["name"]) == ("Barber", "Renamed")
    assert shop.save(category_id=str(HAIR)).status_code == 200
    assert shop.save(category_id=str(RETIRED)).status_code == 422


def test_the_choices_are_rows_of_a_name(shop, monkeypatch):
    found = [Found(id=SPA, name="Spa"), Found(id=HAIR, name="Hair")]
    monkeypatch.setattr(salons.tenant_categories, "active", lambda session: found)
    response = shop.client.get(CATEGORIES)
    assert response.status_code == 200
    assert response.json() == {
        "rows": [
            {"id": str(SPA), "values": {"name": "Spa"}},
            {"id": str(HAIR), "values": {"name": "Hair"}},
        ]
    }


# Audit


def test_a_save_is_one_audit_event_and_an_empty_edit_is_none(shop):
    assert shop.save().status_code == 200
    assert (shop.events, shop.writes) == ([], 0)

    shop.save(name="Renamed", city="Chennai", category_id=str(SPA), logo_upload_id="")

    [event] = shop.events
    assert (event["action"], event["entity_id"], event["tenant_id"]) == (
        "tenant.updated",
        shop.id,
        shop.id,
    )


# Access


def test_another_salons_id_is_not_found_and_nothing_is_read(shop):
    response = shop.save(salon_id=uuid4(), name="Taken", logo_upload_id=str(uuid4()))
    assert response.status_code == 404
    assert (shop.writes, shop.events, shop.sessions) == (0, [], [])


REQUESTS = [("GET", SALON), ("PATCH", SALON), ("GET", CATEGORIES)]


@pytest.mark.parametrize(("method", "path"), REQUESTS)
def test_without_a_session_the_answer_is_401(client, method, path):
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize(("method", "path"), REQUESTS)
@pytest.mark.parametrize(
    "principal",
    [
        {"role": Role.CUSTOMER},
        {"role": Role.STYLIST, "tenant_id": uuid4(), "stylist_id": uuid4()},
        {"role": Role.SUPER_ADMIN, "mfa_verified": True},
        # An owner who still has to replace a temporary password.
        {"role": Role.TENANT_ADMIN, "tenant_id": uuid4(), "must_change_password": True},
    ],
)
def test_everybody_but_a_ready_owner_is_403(app, shop, method, path, principal):
    caller = Principal(**{"user_id": uuid4(), "mfa_verified": False} | principal)
    app.dependency_overrides[current_principal] = lambda: caller
    body = {"id": str(shop.id), "values": {"name": "Taken"}}
    response = shop.client.request(method, path, json=body if method == "PATCH" else None)
    assert response.status_code == 403
    assert shop.writes == 0


# Branch routes keep their fields


@pytest.mark.parametrize(
    "extra",
    [
        {"state": "Kerala"},
        {"postal_code": "600020"},
        {"chairs": 3},
        {"category_id": str(SPA)},
        {"logo_upload_id": ""},
        {"banner_upload_id": str(uuid4())},
    ],
)
def test_a_branch_does_not_take_the_shop_fields(shop, extra):
    shop.add_branch()
    for response in (
        shop.client.post(BRANCHES, json={"values": {"name": "Adyar"} | extra}),
        shop.client.patch(BRANCHES, json={"id": str(shop.branch.id), "values": extra}),
    ):
        refused(shop, response, "validation_error")


def test_a_branch_row_has_only_its_six_fields(shop, monkeypatch):
    six = {
        "name": "Main",
        "address": "1 Road",
        "phone": "044",
        "city": "Chennai",
        "area": "Adyar",
        "description": "Corner",
    }
    shop.add_branch(**six, state="Tamil Nadu", postal_code="600020")
    monkeypatch.setattr(
        salons.repository, "branches", lambda s, t, limit, offset: [shop.branch]
    )
    [row] = shop.client.get(BRANCHES).json()["rows"]
    assert row == {"id": str(shop.branch.id), "values": six}


@pytest.mark.parametrize("sqlstate, status", [("23503", 422), ("XX000", 500)])
def test_a_category_deleted_while_saving_is_refused_like_an_unknown_one(
    shop, monkeypatch, sqlstate, status
):
    def update_tenant(session, tenant_id, **values):
        raise IntegrityError("UPDATE", {}, Found(sqlstate=sqlstate))

    monkeypatch.setattr(salons.repository, "update_tenant", update_tenant)
    response = shop.save(category_id=str(SPA))
    assert response.status_code == status
    if status == 422:
        refused(shop, response, "category_not_available")
