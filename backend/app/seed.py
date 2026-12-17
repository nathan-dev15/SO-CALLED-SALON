"""Local test accounts: two salons, each with an owner and a stylist, and one customer.

    APP_ENV=development python -m app.seed

No screen or command can create these yet (invitations and registration come later). No
application role may create an owner membership, so this uses the database administrator
login (`POSTGRES_USER`), which row security does not limit. No grant is changed.

Refuses to run unless `APP_ENV` is `development` or `test`. All accounts get the password in
`SEED_PASSWORD`, or a generated one that is printed once. Running it again keeps the rows,
makes them active again and sets the new password.
"""

import secrets
import sys
import uuid
from collections.abc import Mapping
from dataclasses import dataclass

import psycopg
from sqlalchemy.engine import make_url

from app.core.config import Environment
from app.core.permissions import Role
from app.core.security import hash_password
from app.db.bootstrap import BootstrapError, admin_connection
from app.db.envfile import load_env

LOCAL_ENVIRONMENTS = (Environment.DEVELOPMENT, Environment.TEST)
_NAMESPACE = uuid.UUID("6f0c2c1e-8a53-4d8e-9d55-3b0a2f6e7c11")


@dataclass(frozen=True)
class Account:
    email: str
    name: str
    role: Role
    salon: str | None = None  # None for the customer


ACCOUNTS = (
    Account("owner.a@example.test", "Owner A", Role.TENANT_ADMIN, "Test Salon A"),
    Account("stylist.a@example.test", "Stylist A", Role.STYLIST, "Test Salon A"),
    Account("owner.b@example.test", "Owner B", Role.TENANT_ADMIN, "Test Salon B"),
    Account("stylist.b@example.test", "Stylist B", Role.STYLIST, "Test Salon B"),
    Account("customer@example.test", "Test Customer", Role.CUSTOMER),
)


def _id(kind: str, key: str) -> uuid.UUID:
    """The same row id on every run."""
    return uuid.uuid5(_NAMESPACE, f"{kind}:{key}")


def seed(connection: psycopg.Connection, password_hash: str) -> None:
    for account in ACCOUNTS:
        _add_user(connection, account, password_hash)
        if account.salon:
            _add_member(connection, account)


def _add_user(connection: psycopg.Connection, account: Account, password_hash: str) -> None:
    user_id = _id("user", account.email)
    connection.execute(
        "INSERT INTO identity.users (id, email, name, status, email_verified_at)"
        " VALUES (%s, %s, %s, 'active', now())"
        " ON CONFLICT (id) DO UPDATE SET status = 'active'",
        (user_id, account.email, account.name),
    )
    connection.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)"
        " ON CONFLICT (user_id) DO UPDATE SET password_hash = EXCLUDED.password_hash",
        (user_id, password_hash),
    )


def _add_member(connection: psycopg.Connection, account: Account) -> None:
    tenant_id = _id("tenant", account.salon)
    membership_id = _id("membership", account.email)
    connection.execute(
        "INSERT INTO salon.tenants (id, name, approved_at) VALUES (%s, %s, now())"
        " ON CONFLICT (id) DO NOTHING",
        (tenant_id, account.salon),
    )
    connection.execute(
        "INSERT INTO salon.memberships (id, tenant_id, user_id, role, status, accepted_at)"
        " VALUES (%s, %s, %s, %s, 'active', now())"
        " ON CONFLICT (id) DO UPDATE SET status = 'active',"
        " accepted_at = COALESCE(salon.memberships.accepted_at, now())",
        (
            membership_id,
            tenant_id,
            _id("user", account.email),
            "owner" if account.role is Role.TENANT_ADMIN else "stylist",
        ),
    )
    if account.role is Role.STYLIST:
        connection.execute(
            "INSERT INTO salon.stylists (id, tenant_id, membership_id, display_name)"
            " VALUES (%s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET active = true",
            (_id("stylist", account.email), tenant_id, membership_id, account.name),
        )


def _run(env: Mapping[str, str]) -> str | None:
    """Returns the password if it was generated here."""
    if env.get("APP_ENV", "").strip().lower() not in LOCAL_ENVIRONMENTS:
        raise BootstrapError("Test accounts need APP_ENV=development or test")
    if not env.get("MIGRATION_DATABASE_URL"):
        raise BootstrapError("Missing setting: MIGRATION_DATABASE_URL")
    given = env.get("SEED_PASSWORD")
    password = given or secrets.token_urlsafe(12)
    password_hash = hash_password(password)
    database = make_url(env["MIGRATION_DATABASE_URL"]).database
    with admin_connection(env, database) as connection, connection.transaction():
        seed(connection, password_hash)
    return None if given else password


def main() -> int:
    try:
        generated = _run(load_env())
    except (BootstrapError, ValueError) as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    for account in ACCOUNTS:
        print(f"{account.email:<24} {account.role:<13} {account.salon or ''}".rstrip())
    if generated:
        print(f"Password for all of them: {generated}")
    else:
        print("Password for all of them: the value of SEED_PASSWORD")
    return 0


if __name__ == "__main__":
    sys.exit(main())
