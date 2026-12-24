"""`GET /public/salons`: listing rules, response shape, cache, limit and selected columns."""

from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace as Row
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from app.api.services import Services
from app.core.caller import identify
from app.db.roles import DbRole
from app.modules.salons import public, public_repository
from app.modules.salons.public import PublicListing, assemble

TENANT, BRANCH = uuid4(), uuid4()

WEB_KEY = "web-key-" + "w" * 32


def caller(*, key=None, client_ip=None, peer=None):
    return identify(
        supplied_key=key,
        supplied_ip=client_ip,
        peer_ip=peer,
        request_id="r1",
        web_key=WEB_KEY,
        admin_key=None,
    )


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
    }
    return Row(**values | changes)


def service(**changes):
    values = {
        "id": uuid4(),
        "tenant_id": TENANT,
        "name": "Haircut",
        "category": "Hair",
        "price": Decimal("500.50"),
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
        "services": [
            {
                "id": str(cut.id),
                "name": "Haircut",
                "category": "Hair",
                "price": 500.5,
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

    nowhere = caller()  # keyless, no peer address: nothing to count
    assert listing.salons(nowhere) == []
    now[0] += public.CACHE_SECONDS - 1
    listing.salons(nowhere)
    assert database.roles == [DbRole.PUBLIC]

    now[0] += 1
    listing.salons(nowhere)
    assert database.roles == [DbRole.PUBLIC, DbRole.PUBLIC]


def test_a_bff_caller_is_limited_on_its_vouched_address_at_the_tight_number():
    limiter = _Limiter()
    listing = PublicListing(_Database(), limiter, lambda: 0.0)
    listing.salons(caller())  # no address at all: skipped
    listing.salons(caller(key=WEB_KEY, client_ip="203.0.113.7", peer="10.0.0.1"))
    assert limiter.counted == [("public.ip", "203.0.113.7")]


def test_a_keyless_caller_is_now_limited_on_the_peer_address():
    """The G9 regression: a caller with no BFF key used to skip the public limit entirely."""
    limiter = _Limiter()
    listing = PublicListing(_Database(), limiter, lambda: 0.0)
    listing.salons(caller(peer="198.51.100.4"))
    assert limiter.counted == [("public.ip", "198.51.100.4")]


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
    for hidden in ("stylists.phone", "membership_id", "stylists.created_at"):
        assert hidden not in stylists_sql
    assert "users" not in branches_sql + services_sql + stylists_sql


def test_the_route_answers_without_a_session_and_may_be_cached(app):
    listing = PublicListing(_Database(), _Limiter(), lambda: 0.0)
    listing._cached = assemble([branch()], [service()], [stylist()])
    listing._expires = 1.0
    app.state.services = Services(app.state.settings, listing=listing)

    response = TestClient(app).get("/public/salons")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=60"
    [salon] = response.json()
    assert "rating" in salon and salon["rating"] is None
    assert isinstance(salon["services"][0]["price"], float)


def test_without_a_database_the_route_is_unavailable(client):
    assert client.get("/public/salons").status_code == 503
