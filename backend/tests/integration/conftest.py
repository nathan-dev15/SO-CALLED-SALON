"""The API against a real PostgreSQL server, with a two-tenant harness.

Uses the database test helpers in `tests/db/conftest.py`. `Memberships` stands in for the
database directory until it is written; it also creates the rows, which sessions and audit
events now need as foreign keys. Everything else is real: roles, row security, sessions, rate
limits and audit.
"""

import secrets
import time
import uuid
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from app.core.config import Environment, Settings
from app.core.permissions import Role
from app.core.security import hash_password
from app.db.session import Database
from app.main import create_app
from app.modules.identity.memberships import Membership
from tests.db.conftest import Data, _migrated

PASSWORD = "correct horse battery"
PASSWORD_HASH = hash_password(PASSWORD)


@pytest.fixture(scope="session")
def database():
    with _migrated("socalled_test") as migrated:
        migrated.upgrade()
        yield migrated


@pytest.fixture
def su(database):
    with database.superuser() as connection:
        connection.execute("DELETE FROM identity.rate_limits")  # each test counts from zero
        yield connection


class Memberships:
    """A directory the tests can change at will, backed by real rows."""

    def __init__(self, data: Data) -> None:
        self.data = data
        self.rows: dict[tuple[uuid.UUID, Role], Membership] = {}

    def add(self, user_id, role, tenant_id=None, stylist_id=None) -> Membership:
        if role is Role.STYLIST and stylist_id is None:
            stylist_id = uuid.uuid4()
        membership = Membership(uuid.uuid4(), tenant_id or uuid.uuid4(), stylist_id)
        self.data.membership(
            membership.tenant_id,
            user=user_id,
            role="stylist" if role is Role.STYLIST else "owner",
            membership_id=membership.membership_id,
        )
        if role is Role.STYLIST:
            self.data.stylist(
                membership.tenant_id, membership.membership_id, stylist_id=stylist_id
            )
        self.rows[user_id, role] = membership
        return membership

    def find_active(self, session, user_id, role, membership_id=None):
        found = self.rows.get((user_id, role))
        if found and membership_id and found.membership_id != membership_id:
            return None
        return found


class Clock:
    """Real time plus an offset, for TOTP steps."""

    offset = 0.0

    def __call__(self) -> float:
        return time.time() + self.offset


@pytest.fixture
def memberships(su):
    return Memberships(Data(su))


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def settings(database):
    return Settings(
        environment=Environment.TEST,
        database_url=database.url("DATABASE_URL"),
        admin_database_url=database.url("ADMIN_DATABASE_URL"),
        bff_key_web=secrets.token_urlsafe(32),
        bff_key_admin=secrets.token_urlsafe(32),
        mfa_encryption_key=secrets.token_urlsafe(32),
        rate_limit_hmac_key=secrets.token_urlsafe(32),
    )


@pytest.fixture
def app(settings, memberships, clock, su):
    application = create_app(settings, memberships=memberships, clock=clock)
    yield application
    application.state.services.dispose()


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def operator(database):
    connection = Database(database.url("OPERATOR_DATABASE_URL"))
    yield connection
    connection.dispose()


@dataclass(frozen=True)
class Person:
    id: uuid.UUID
    email: str


class People:
    def __init__(self, su) -> None:
        self.su = su
        self.data = Data(su)

    def add(self, *, status="active", verified=True, name="Test Person") -> Person:
        user_id = self.data.user(status=status, name=name)
        if verified:
            self.su.execute(
                "UPDATE identity.users SET email_verified_at = now() WHERE id = %s", (user_id,)
            )
        self.su.execute(
            "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)",
            (user_id, PASSWORD_HASH),
        )
        return Person(user_id, f"{user_id.hex}@example.test")


@pytest.fixture
def people(su):
    return People(su)


def caller_headers(settings, app="web", ip=None) -> dict[str, str]:
    """What the Next.js server of that app sends."""
    headers = {"X-BFF-Key": settings.bff_key_web if app == "web" else settings.bff_key_admin}
    if ip:
        headers["X-Client-IP"] = ip
    return headers


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def log_in(client, email, role, *, password=PASSWORD, otp=None, headers=None):
    body = {"email": email, "password": password, "role": role}
    if otp is not None:
        body["otp"] = otp
    return client.post("/api/v1/auth/login", json=body, headers=headers or {})


def token_for(client, email, role, **options) -> str:
    response = log_in(client, email, role, **options)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@dataclass(frozen=True)
class Tenant:
    id: uuid.UUID
    owner: Person
    owner_token: str
    stylist: Person
    stylist_id: uuid.UUID
    stylist_token: str


@pytest.fixture
def two_tenants(client, people, memberships) -> tuple[Tenant, Tenant]:
    """Two businesses, each with an owner and a stylist who are signed in."""

    def tenant() -> Tenant:
        tenant_id = uuid.uuid4()
        owner, stylist = people.add(name="Owner"), people.add(name="Stylist")
        memberships.add(owner.id, Role.TENANT_ADMIN, tenant_id)
        record = memberships.add(stylist.id, Role.STYLIST, tenant_id)
        return Tenant(
            tenant_id,
            owner,
            token_for(client, owner.email, Role.TENANT_ADMIN),
            stylist,
            record.stylist_id,
            token_for(client, stylist.email, Role.STYLIST),
        )

    return tenant(), tenant()
