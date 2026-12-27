"""The API against a real PostgreSQL server, with a two-tenant harness.

Uses the database test helpers in `tests/db/conftest.py`. Everything is real: roles, row
security, memberships, sessions, rate limits and audit.
"""

import secrets
import time
import uuid
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core import rate_limit
from app.core.config import Environment, Settings
from app.core.permissions import Role
from app.core.security import hash_password
from app.db.session import Database
from app.main import create_app
from app.modules.identity.memberships import Membership
from tests.db.conftest import Data, _migrated

PASSWORD = "correct horse battery"
PASSWORD_HASH = hash_password(PASSWORD)
# 7.5 minutes into a quarter-hour window and half way through a one-minute window.
RATE_LIMIT_NOW = "TIMESTAMPTZ '2030-01-01 00:07:30+00'"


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
    """Creates the rows that the application's own directory reads."""

    def __init__(self, data: Data) -> None:
        self.data = data

    def add(self, user_id, role, tenant_id=None, *, status="active", record=True) -> Membership:
        """`record=False` leaves a stylist without a row in `salon.stylists`."""
        tenant_id = tenant_id or uuid.uuid4()
        membership_id = self.data.membership(
            tenant_id,
            user=user_id,
            role="stylist" if role is Role.STYLIST else "owner",
            status=status,
        )
        stylist_id = None
        if role is Role.STYLIST and record:
            stylist_id = self.data.stylist(tenant_id, membership_id)
        return Membership(membership_id, tenant_id, stylist_id)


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
def frozen_rate_limit_clock(monkeypatch):
    """Stops the clock that the rate-limit counters are grouped by.

    The windows are fixed periods of the database clock, so a test that happened to run across
    a boundary started counting from zero again. Only the time source in the statement is
    replaced; the limits, the window lengths and the counting are the production ones.
    """
    statement = rate_limit._COUNT.text
    assert "clock_timestamp()" in statement, "the statement no longer reads this clock"
    monkeypatch.setattr(
        rate_limit, "_COUNT", text(statement.replace("clock_timestamp()", RATE_LIMIT_NOW))
    )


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
        web_base_url="https://salon.example",
    )


@pytest.fixture
def app(settings, clock, su):
    application = create_app(settings, clock=clock)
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
