"""One-off database setup, run by a database administrator before the first migration.

    python -m app.db.bootstrap --write-env --database socalled_dev   # local development
    python -m app.db.bootstrap                                       # URLs already set

Creates the roles, the database, the role memberships and the extensions. It is safe to run
again. It never drops anything and stops if an existing role has more rights than designed.

Settings: `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` for the
administrator, and one connection URL per login role (see `app.db.roles.LOGIN_ROLES`), which
supplies that role's password.
"""

import argparse
import secrets
import sys
from collections.abc import Mapping
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.engine import URL, make_url

from app.db.envfile import ENV_FILE, load_env
from app.db.roles import LOGIN_ROLES, MEMBERSHIPS, NOLOGIN_ROLES, OWNER_ROLE

EXTENSIONS = ("postgis", "btree_gist")


class BootstrapError(RuntimeError):
    pass


def admin_connection(env: Mapping[str, str], database: str = "postgres") -> psycopg.Connection:
    missing = [n for n in ("POSTGRES_USER", "POSTGRES_PASSWORD") if not env.get(n)]
    if missing:
        raise BootstrapError(f"Missing settings: {', '.join(missing)}")
    return psycopg.connect(
        host=env.get("POSTGRES_HOST") or "localhost",
        port=env.get("POSTGRES_PORT") or "5432",
        user=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
        dbname=database,
        autocommit=True,
    )


def login_passwords(env: Mapping[str, str]) -> dict[str, str]:
    passwords = {}
    for role, variable in LOGIN_ROLES.items():
        if not env.get(variable):
            raise BootstrapError(f"Missing setting: {variable}")
        url = make_url(env[variable])
        if url.username != role or not url.password:
            raise BootstrapError(f"{variable} must log in as {role} with a password")
        passwords[role] = str(url.password)
    return passwords


def bootstrap(env: Mapping[str, str], database: str) -> None:
    passwords = login_passwords(env)
    with admin_connection(env) as connection:
        for role in (*NOLOGIN_ROLES, *LOGIN_ROLES):
            _ensure_role(connection, role, login=role in LOGIN_ROLES)
        _check_memberships(connection)
        for role, password in passwords.items():
            # Hashed here, so the password never appears in a statement or the server log.
            verifier = connection.pgconn.encrypt_password(
                password.encode(), role.encode(), b"scram-sha-256"
            ).decode()
            connection.execute(
                sql.SQL("ALTER ROLE {} PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(verifier)
                )
            )
        for role, groups in MEMBERSHIPS.items():
            for group in sorted(groups):
                connection.execute(
                    sql.SQL("GRANT {} TO {} WITH INHERIT FALSE, SET TRUE").format(
                        sql.Identifier(group), sql.Identifier(role)
                    )
                )
        _ensure_database(connection, database)
    with admin_connection(env, database) as connection:
        for extension in EXTENSIONS:
            connection.execute(
                sql.SQL("CREATE EXTENSION IF NOT EXISTS {}").format(sql.Identifier(extension))
            )
        # Alembic keeps its version table in `public`.
        connection.execute(
            sql.SQL("GRANT USAGE, CREATE ON SCHEMA public TO {}").format(
                sql.Identifier(OWNER_ROLE)
            )
        )


def _ensure_role(connection: psycopg.Connection, role: str, *, login: bool) -> None:
    row = connection.execute(
        "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, rolcanlogin"
        " FROM pg_roles WHERE rolname = %s",
        (role,),
    ).fetchone()
    if row is None:
        connection.execute(
            sql.SQL("CREATE ROLE {} {}").format(
                sql.Identifier(role), sql.SQL("LOGIN" if login else "NOLOGIN")
            )
        )
    elif any(row[:4]) or row[4] != login:
        raise BootstrapError(f"Role {role} exists with other attributes than designed")


def _check_memberships(connection: psycopg.Connection) -> None:
    rows = connection.execute(
        "SELECT member.rolname, grp.rolname, m.inherit_option"
        " FROM pg_auth_members m"
        " JOIN pg_roles member ON member.oid = m.member"
        " JOIN pg_roles grp ON grp.oid = m.roleid"
        " WHERE member.rolname = ANY(%s)",
        ([*NOLOGIN_ROLES, *LOGIN_ROLES],),
    ).fetchall()
    for member, group, inherited in rows:
        if group not in MEMBERSHIPS.get(member, ()) or inherited:
            raise BootstrapError(f"Unexpected or inherited membership: {member} in {group}")


def _ensure_database(connection: psycopg.Connection, database: str) -> None:
    name = sql.Identifier(database)
    exists = connection.execute(
        "SELECT 1 FROM pg_database WHERE datname = %s", (database,)
    ).fetchone()
    if not exists:
        connection.execute(
            sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(name)
        )
    connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(name))
    connection.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            name, sql.SQL(", ").join(map(sql.Identifier, LOGIN_ROLES))
        )
    )
    connection.execute(
        sql.SQL("GRANT CREATE ON DATABASE {} TO {}").format(name, sql.Identifier(OWNER_ROLE))
    )


def write_env(path: Path, env: Mapping[str, str], database: str) -> list[str]:
    """Add a URL with a random password for every login role that has none. Returns the names."""
    added: dict[str, str] = {}
    for role, variable in LOGIN_ROLES.items():
        if not env.get(variable):
            added[variable] = URL.create(
                "postgresql+psycopg",
                username=role,
                password=secrets.token_urlsafe(32),
                host=env.get("POSTGRES_HOST") or "localhost",
                port=int(env.get("POSTGRES_PORT") or 5432),
                database=database,
            ).render_as_string(hide_password=False)
    if added:
        content = path.read_text(encoding="utf-8") if path.is_file() else ""
        separator = "" if not content or content.endswith("\n") else "\n"
        lines = "".join(f"{name}={value}\n" for name, value in added.items())
        path.write_text(content + separator + lines, encoding="utf-8")
    return list(added)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.db.bootstrap", description=__doc__)
    parser.add_argument("--database", help="default: the database in MIGRATION_DATABASE_URL")
    parser.add_argument(
        "--write-env",
        action="store_true",
        help="add missing connection URLs with random passwords to backend/.env (local only)",
    )
    options = parser.parse_args(argv)
    env = load_env()
    try:
        if options.write_env:
            added = write_env(ENV_FILE, env, options.database or "socalled_dev")
            print(f"Added to .env: {', '.join(added) or 'nothing'}")
            env = load_env()
        if not env.get("MIGRATION_DATABASE_URL"):
            raise BootstrapError("Missing setting: MIGRATION_DATABASE_URL")
        database = options.database or make_url(env["MIGRATION_DATABASE_URL"]).database
        bootstrap(env, database)
    except BootstrapError as error:
        print(f"Bootstrap stopped: {error}", file=sys.stderr)
        return 1
    print(f"Bootstrap complete for database {database}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
