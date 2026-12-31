"""`GET /public/salons` and `/public/salons/{salon_id}`.

Listing rules, response shape, cache, paging, the 404 that hides an unlisted salon, the rate
limit and the selected columns.
"""

import base64
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace as Row
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import OperationalError

from app.api.services import Services
from app.core.paging import Page
from app.db.roles import DbRole
from app.modules.salons import public, public_repository
from app.modules.salons.public import PublicListing, assemble
from app.modules.salons.public_schemas import PublicSalon

TENANT, BRANCH = uuid4(), uuid4()


def branch(**changes):
    values = {
        "id": BRANCH,
        "tenant_id": TENANT,
        "tenant_name": "Studio",
        "tenant_address": "1 Head Road",
        "tenant_phone": "044 000",
        "tenant_description": "About the business",
        "city": "Chennai",
        "area": "",
        "address": "",
        "phone": "",
        "description": "",
        "logo_upload_id": None,
        "banner_upload_id": None,
    }
    return Row(**values | changes)


def service(**changes):
    values = {
        "id": uuid4(),
        "tenant_id": TENANT,
        "name": "Haircut",
        "category": "Hair",
        "price": Decimal("500.50"),
        "price_varies": False,
        "duration_minutes": 30,
    }
    return Row(**values | changes)


def stylist(**changes):
    values = {
        "id": uuid4(),
        "branch_id": BRANCH,
        "display_name": "Asha",
        "specialty": "",
        "bio": "",
    }
    return Row(**values | changes)


def test_a_listed_branch_has_the_contract_shape():
    cut, asha = service(), stylist()
    [salon] = assemble([branch()], [cut], [asha])
    assert salon.model_dump(mode="json") == {
        "id": str(BRANCH),
        "name": "Studio",
        "city": "Chennai",
        "area": "",
        "address": "1 Head Road",
        "phone": "044 000",
        "description": "About the business",
        "rating": None,
        "logo_url": None,
        "banner_url": None,
        "services": [
            {
                "id": str(cut.id),
                "name": "Haircut",
                "category": "Hair",
                "price": 500.5,
                "price_varies": False,
                "minutes": 30,
            }
        ],
        "stylists": [{"id": str(asha.id), "name": "Asha", "specialty": "", "bio": ""}],
    }


def test_the_branch_values_win_over_the_business_values():
    own = branch(address="2 Side Street", phone="98", description="This branch")
    [salon] = assemble([own], [service()], [stylist()])
    assert (salon.address, salon.phone, salon.description) == (
        "2 Side Street",
        "98",
        "This branch",
    )


def test_a_branch_needs_a_city_a_stylist_and_a_service_of_its_business():
    assert assemble([branch(city="")], [service()], [stylist()]) == []
    assert assemble([branch()], [], [stylist()]) == []
    assert assemble([branch()], [service(tenant_id=uuid4())], [stylist()]) == []
    assert assemble([branch()], [service()], [stylist(branch_id=uuid4())]) == []


class _Session:
    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        return Row(all=lambda: [])


class _Database:
    def __init__(self):
        self.roles = []
        self.session = _Session()

    @contextmanager
    def transaction(self, role):
        self.roles.append(role)
        yield self.session


class _Limiter:
    def __init__(self):
        self.counted = []

    def count(self, checks):
        self.counted += [(limit.name, subject) for limit, subject in checks]


def test_the_list_is_read_as_salon_public_and_cached_for_a_minute(monkeypatch):
    now = [1000.0]
    database, limiter = _Database(), _Limiter()
    listing = PublicListing(database, limiter, lambda: now[0])

    assert listing.salons(None) == []
    now[0] += public.CACHE_SECONDS - 1
    listing.salons(None)
    assert database.roles == [DbRole.PUBLIC]

    now[0] += 1
    listing.salons(None)
    assert database.roles == [DbRole.PUBLIC, DbRole.PUBLIC]


def test_the_limit_is_per_trusted_client_ip_and_skipped_without_one():
    limiter = _Limiter()
    listing = PublicListing(_Database(), limiter, lambda: 0.0)
    listing.salons(None)
    listing.salons("203.0.113.7")
    assert limiter.counted == [("public.ip", "203.0.113.7")]


def test_a_call_for_one_salon_has_a_limit_of_its_own():
    """The web server makes one for every salon image, which must not use up the list's limit."""
    limiter = _Limiter()
    listing = PublicListing(_Database(), limiter, lambda: 0.0)
    listing.page("203.0.113.7", Page())
    listing.salon("203.0.113.7", str(uuid4()))
    assert limiter.counted == [("public.ip", "203.0.113.7"), ("public.salon.ip", "203.0.113.7")]


class _Uploads:
    """In place of the upload service: resolves the ids it knows, or fails."""

    def __init__(self, urls=None, error=None):
        self.urls, self.error = urls or {}, error
        self.asked = []

    def public_image_urls(self, upload_ids):
        self.asked.append(set(upload_ids))
        if self.error:
            raise self.error
        return self.urls


@pytest.fixture
def listed(monkeypatch):
    """Two businesses with images, one of them with two branches, and one without images."""
    logo, banner, unreadable = uuid4(), uuid4(), uuid4()
    other, bare = uuid4(), uuid4()
    rows = [
        branch(logo_upload_id=logo, banner_upload_id=banner),
        branch(id=uuid4(), logo_upload_id=logo, banner_upload_id=banner),
        branch(id=uuid4(), tenant_id=other, logo_upload_id=unreadable, banner_upload_id=banner),
        branch(id=uuid4(), tenant_id=bare),
    ]
    monkeypatch.setattr(public_repository, "branches", lambda session: rows)
    monkeypatch.setattr(
        public_repository,
        "services",
        lambda session: [service(tenant_id=t) for t in (TENANT, other, bare)],
    )
    monkeypatch.setattr(
        public_repository, "stylists", lambda session: [stylist(branch_id=r.id) for r in rows]
    )
    return Row(logo=logo, banner=banner, unreadable=unreadable)


def _images(salons):
    return [(salon.logo_url, salon.banner_url) for salon in salons]


def test_the_images_of_all_salons_are_read_once_and_an_unreadable_one_is_null(listed):
    uploads = _Uploads({listed.logo: "https://x/logo", listed.banner: "https://x/banner"})
    listing = PublicListing(_Database(), _Limiter(), lambda: 0.0, uploads)

    salons = listing.salons(None)

    both = ("https://x/logo", "https://x/banner")
    assert _images(salons) == [both, both, (None, "https://x/banner"), (None, None)]
    assert uploads.asked == [{listed.logo, listed.banner, listed.unreadable}]
    assert listing.salon(None, salons[0].id).logo_url == "https://x/logo"


def test_without_uploads_every_salon_is_listed_without_images(listed):
    listing = PublicListing(_Database(), _Limiter(), lambda: 0.0)
    assert _images(listing.salons(None)) == [(None, None)] * 4


def test_a_failed_image_read_leaves_the_list_without_images_and_is_logged(listed, caplog):
    uploads = _Uploads(error=OperationalError("SELECT secret", {}, Exception("down")))
    listing = PublicListing(_Database(), _Limiter(), lambda: 0.0, uploads)
    assert _images(listing.salons(None)) == [(None, None)] * 4
    assert "images" in caplog.text


def test_nothing_is_read_when_no_salon_has_an_image():
    uploads = _Uploads()
    PublicListing(_Database(), _Limiter(), lambda: 0.0, uploads).salons(None)
    assert uploads.asked == []


def _selected(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect()))


def test_only_columns_granted_to_salon_public_are_read():
    session = _Session()
    for read in (public_repository.branches, public_repository.services):
        read(session)
    public_repository.stylists(session)
    branches_sql, services_sql, stylists_sql = map(_selected, session.statements)

    for hidden in ("approved_at", "plan_id", "subscription_status", "tenants.created_at"):
        assert hidden not in branches_sql
    for shown in ("tenants.logo_upload_id", "tenants.banner_upload_id"):
        assert shown in branches_sql
    for hidden in ("stylists.phone", "membership_id", "stylists.created_at"):
        assert hidden not in stylists_sql
    assert "users" not in branches_sql + services_sql + stylists_sql


def _made(count: int) -> list[PublicSalon]:
    """`count` listed branches, one business each, in the order the list keeps them in."""
    salons: list[PublicSalon] = []
    for number in range(count):
        tenant, branch_id = uuid4(), uuid4()
        salons += assemble(
            [branch(id=branch_id, tenant_id=tenant, tenant_name=f"Studio {number:03d}")],
            [service(tenant_id=tenant)],
            [stylist(branch_id=branch_id)],
        )
    return salons


def _serving(app, salons: list[PublicSalon]) -> TestClient:
    """The app with a listing already loaded, so no database is touched."""
    listing = PublicListing(_Database(), _Limiter(), lambda: 0.0)
    listing._cached = salons
    listing._expires = 1.0
    app.state.services = Services(app.state.settings, listing=listing)
    return TestClient(app)


def test_the_route_answers_without_a_session_and_may_be_cached(app):
    response = _serving(app, assemble([branch()], [service()], [stylist()])).get("/public/salons")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=60"
    [salon] = response.json()
    assert "rating" in salon and salon["rating"] is None
    assert isinstance(salon["services"][0]["price"], float)


def test_a_caller_that_asks_for_no_paging_gets_every_salon_and_no_cursor(app):
    """The marketplace sends no query and reads no header, so it must still get the whole list.

    A default limit would have dropped the 51st salon onward from the page customers browse,
    with no error and nothing to notice.
    """
    response = _serving(app, _made(51)).get("/public/salons")

    names = [salon["name"] for salon in response.json()]
    assert names == [f"Studio {number:03d}" for number in range(51)]
    assert "X-Next-Cursor" not in response.headers


def test_paging_starts_when_a_limit_is_given_and_names_the_next_page_in_a_header(app):
    client = _serving(app, _made(51))

    first = client.get("/public/salons", params={"limit": 50})
    following = client.get("/public/salons", params={"cursor": first.headers["X-Next-Cursor"]})

    assert [s["name"] for s in first.json()] == [f"Studio {n:03d}" for n in range(50)]
    assert [s["name"] for s in following.json()] == ["Studio 050"]
    assert "X-Next-Cursor" not in following.headers
    assert following.headers["Cache-Control"] == "public, max-age=60"


@pytest.mark.parametrize(("limit", "returned", "more"), [(1, 1, True), (100, 51, False)])
def test_the_limit_bounds_are_accepted(app, limit, returned, more):
    response = _serving(app, _made(51)).get("/public/salons", params={"limit": limit})

    assert len(response.json()) == returned
    assert ("X-Next-Cursor" in response.headers) is more


@pytest.mark.parametrize(
    "query", [{"limit": 0}, {"limit": 101}, {"cursor": "%%"}, {"cursor": "x" * 501}]
)
def test_a_limit_out_of_range_or_a_malformed_cursor_is_refused(app, query):
    assert _serving(app, _made(3)).get("/public/salons", params=query).status_code == 422


def test_a_cursor_past_the_end_is_an_empty_list_and_not_an_error(app):
    stale = base64.urlsafe_b64encode(b"999").decode()

    response = _serving(app, _made(3)).get("/public/salons", params={"cursor": stale})

    assert response.status_code == 200
    assert response.json() == []
    assert "X-Next-Cursor" not in response.headers


def test_the_schema_declares_the_next_page_header_beside_the_salon_list(client):
    answer = client.get("/openapi.json").json()["paths"]["/public/salons"]["get"]
    ok = answer["responses"]["200"]

    assert "X-Next-Cursor" in ok["headers"]
    assert ok["content"]["application/json"]["schema"]["type"] == "array"
    assert {parameter["name"] for parameter in answer["parameters"]} == {"limit", "cursor"}


def test_one_salon_is_answered_in_the_same_shape_as_in_the_list(app):
    [listed] = _made(1)
    client = _serving(app, [listed])

    response = client.get(f"/public/salons/{listed.id}")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=60"
    assert response.json() == client.get("/public/salons").json()[0]


def _refusal(response) -> tuple:
    error = response.json()["error"]
    return (
        response.status_code,
        error["code"],
        error["message"],
        response.headers["Cache-Control"],
    )


def test_an_unlisted_salon_answers_exactly_as_one_that_never_existed(app):
    # Row security keeps an unapproved, suspended or inactive branch out of the list entirely,
    # so the route cannot tell it from an id nobody ever had, and must not try.
    unlisted = branch(id=uuid4(), tenant_id=uuid4())
    client = _serving(app, _made(1))

    hidden = client.get(f"/public/salons/{unlisted.id}")
    never = client.get(f"/public/salons/{uuid4()}")

    assert _refusal(hidden) == _refusal(never) == (404, "not_found", "Not found", "no-store")


def test_a_salon_id_that_is_not_a_branch_id_is_refused(app):
    assert _serving(app, _made(1)).get("/public/salons/not-a-uuid").status_code == 422


@pytest.mark.parametrize("path", ["/public/salons", f"/public/salons/{uuid4()}"])
def test_without_a_database_the_route_is_unavailable(client, path):
    assert client.get(path).status_code == 503
