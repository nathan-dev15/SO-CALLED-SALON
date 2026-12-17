"""Database tests run against a real PostgreSQL server, never SQLite or mocks.

A database named `socalled_test...` is created from nothing, migrated, used and dropped.
Settings come from the environment or `backend/.env`. Tests connect with the application
login roles; the administrator connection (`su`) only sets up and inspects data.
"""

import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url

from app.db.bootstrap import admin_connection, bootstrap
from app.db.envfile import load_env
from app.db.roles import LOGIN_ROLES
from app.db.session import Database, admin_database, api_database

TEST_DATABASE = "socalled_test"
ALEMBIC_INI = Path(__file__).parents[2] / "migrations" / "alembic.ini"


def _test_env(database: str) -> dict[str, str]:
    env = load_env()
    missing = [
        name
        for name in ("POSTGRES_USER", "POSTGRES_PASSWORD", *LOGIN_ROLES.values())
        if not env.get(name)
    ]
    if missing:
        pytest.fail(
            f"Database tests need these settings: {', '.join(missing)}. See app/db/bootstrap.py",
            pytrace=False,
        )
    for variable in LOGIN_ROLES.values():
        url = make_url(env[variable]).set(database=database)
        env[variable] = url.render_as_string(hide_password=False)
    return env


def _drop(env: Mapping[str, str], database: str) -> None:
    assert database.startswith("socalled_test"), "tests only drop their own databases"
    with admin_connection(env) as connection:
        connection.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database))
        )


class MigratedDatabase:
    def __init__(self, database: str, env: dict[str, str]) -> None:
        self.name = database
        self.env = env
        self.alembic = Config(ALEMBIC_INI)
        self.alembic.attributes["url"] = env["MIGRATION_DATABASE_URL"]

    def url(self, variable: str) -> str:
        return self.env[variable]

    def upgrade(self, revision: str = "head") -> None:
        command.upgrade(self.alembic, revision)

    def downgrade(self, revision: str = "base") -> None:
        command.downgrade(self.alembic, revision)

    def check_drift(self) -> None:
        command.check(self.alembic)

    def superuser(self):
        return admin_connection(self.env, self.name)


@contextmanager
def _migrated(database: str) -> Iterator[MigratedDatabase]:
    env = _test_env(database)
    _drop(env, database)
    try:
        bootstrap(env, database)
        yield MigratedDatabase(database, env)
    finally:
        _drop(env, database)


@pytest.fixture(scope="session")
def db() -> Iterator[MigratedDatabase]:
    with _migrated(TEST_DATABASE) as migrated:
        migrated.upgrade()
        yield migrated


@pytest.fixture
def empty_db() -> Iterator[MigratedDatabase]:
    """A second database, bootstrapped but not migrated."""
    with _migrated(f"{TEST_DATABASE}_migrations") as migrated:
        yield migrated


@pytest.fixture
def su(db):
    with db.superuser() as connection:
        yield connection


def _pool(factory, url: str) -> Iterator[Database]:
    database = factory(url)
    yield database
    database.dispose()


@pytest.fixture
def api(db) -> Iterator[Database]:
    yield from _pool(api_database, db.url("DATABASE_URL"))


@pytest.fixture
def admin(db) -> Iterator[Database]:
    yield from _pool(admin_database, db.url("ADMIN_DATABASE_URL"))


@pytest.fixture
def worker(db) -> Iterator[Database]:
    yield from _pool(Database, db.url("WORKER_DATABASE_URL"))


@pytest.fixture
def operator(db) -> Iterator[Database]:
    yield from _pool(Database, db.url("OPERATOR_DATABASE_URL"))


class Data:
    """Sets up rows with the administrator connection."""

    def __init__(self, connection) -> None:
        self.connection = connection

    def user(self, *, status: str = "active", name: str = "Test Person") -> uuid.UUID:
        user_id = uuid.uuid4()
        self.connection.execute(
            "INSERT INTO identity.users (id, email, name, phone, status)"
            " VALUES (%s, %s, %s, '000', %s)",
            (user_id, f"{user_id.hex}@example.test", name, status),
        )
        return user_id

    def tenant(
        self,
        tenant_id: uuid.UUID | None = None,
        *,
        approved: bool = True,
        status: str = "trial",
        plan_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        """Creates the business unless it exists. Returns its id."""
        tenant_id = tenant_id or uuid.uuid4()
        self.connection.execute(
            "INSERT INTO salon.tenants"
            " (id, name, approved_at, subscription_status, plan_id)"
            " VALUES (%s, %s, CASE WHEN %s THEN now() END, %s, %s) ON CONFLICT (id) DO NOTHING",
            (tenant_id, f"Salon {tenant_id.hex[:8]}", approved, status, plan_id),
        )
        return tenant_id

    def membership(
        self,
        tenant_id: uuid.UUID | None = None,
        *,
        user: uuid.UUID | None = None,
        role: str = "stylist",
        status: str = "active",
        membership_id: uuid.UUID | None = None,
    ) -> uuid.UUID:
        """An active membership counts as accepted."""
        membership_id = membership_id or uuid.uuid4()
        self.connection.execute(
            "INSERT INTO salon.memberships (id, tenant_id, user_id, role, status, accepted_at)"
            " VALUES (%s, %s, %s, %s, %s, CASE WHEN %s THEN now() END)",
            (membership_id, self.tenant(tenant_id), user or self.user(), role, status,
             status == "active"),
        )
        return membership_id

    def stylist(
        self,
        tenant_id: uuid.UUID,
        membership_id: uuid.UUID,
        *,
        stylist_id: uuid.UUID | None = None,
        active: bool = True,
    ) -> uuid.UUID:
        stylist_id = stylist_id or uuid.uuid4()
        self.connection.execute(
            "INSERT INTO salon.stylists (id, tenant_id, membership_id, display_name, phone,"
            " active) VALUES (%s, %s, %s, 'Test Stylist', '111', %s)",
            (stylist_id, tenant_id, membership_id, active),
        )
        return stylist_id

    def token(
        self,
        user_id: uuid.UUID,
        *,
        kind: str = "password_reset",
        token_hash: bytes | None = None,
        expires: str | None = None,
        membership: uuid.UUID | None = None,
    ) -> uuid.UUID:
        """`expires` is an interval from now, such as '1 hour' or '-1 second'."""
        if kind == "invitation" and membership is None:
            membership = self.membership(user=user_id)
        return self.scalar(
            "INSERT INTO identity.one_time_tokens"
            " (user_id, kind, membership_id, token_hash, expires_at)"
            " VALUES (%s, %s, %s, %s, clock_timestamp() + %s::interval) RETURNING id",
            (user_id, kind, membership, token_hash, expires),
        )

    def session(
        self, user_id: uuid.UUID, *, audience: str = "app", expires: str = "1 hour"
    ) -> uuid.UUID:
        role = "SUPER_ADMIN" if audience == "admin" else "CUSTOMER"
        return self.scalar(
            "INSERT INTO identity.sessions"
            " (token_hash, user_id, role, audience, mfa_verified, expires_at)"
            " VALUES (sha256(gen_random_uuid()::text::bytea), %s, %s, %s, %s,"
            " clock_timestamp() + %s::interval) RETURNING id",
            (user_id, role, audience, audience == "admin", expires),
        )

    def scalar(self, query: str, parameters: tuple = ()):
        row = self.connection.execute(query, parameters).fetchone()
        return row[0] if row else None


@pytest.fixture
def data(su) -> Data:
    return Data(su)
