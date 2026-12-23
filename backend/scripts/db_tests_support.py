"""Support for scripts/run-db-tests.sh. It is not part of the application.

    python scripts/db_tests_support.py deps             the Python packages the tests import
    python scripts/db_tests_support.py port-free PORT   nothing listens on 127.0.0.1:PORT
    python scripts/db_tests_support.py check-env PORT   every database setting is local
    python scripts/db_tests_support.py probe PORT       the container accepts the admin login
    python scripts/db_tests_support.py summary XML      pass, fail and error counts per directory

Settings are the ones the runner exported. `check-env` resolves them with the same `load_env()`
the tests use, so a value that is missing from the environment and would come from
`backend/.env` is seen here too. No command prints a password, a connection URL or a host taken
from the settings: messages name variables only.
"""

import argparse
import importlib.util
import os
import re
import socket
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})

# Everything the tests and the application they start import from outside the standard library.
REQUIRED_MODULES = (
    "alembic",
    "argon2",
    "cryptography",
    "fastapi",
    "httpx",
    "psycopg",
    "pydantic",
    "pyotp",
    "pytest",
    "schemathesis",
    "sqlalchemy",
    "starlette",
)

EXIT_PORT_IN_USE = 11
EXIT_NOT_READY = 12
EXIT_REFUSED = 13
EXIT_SETUP = 14

_DATABASE_URL = re.compile(r"postgres(?:ql)?(?:\+\w+)?://", re.IGNORECASE)
# Every variable libpq reads. PGHOSTADDR in particular redirects a connection whose host is given.
_LIBPQ_VARIABLE = re.compile(r"PG[A-Z0-9_]+")


def missing_modules(modules: tuple[str, ...] = REQUIRED_MODULES) -> list[str]:
    return [name for name in modules if importlib.util.find_spec(name) is None]


def check_environment(
    env: Mapping[str, str],
    process_env: Mapping[str, str],
    login_roles: Mapping[str, str],
    port: int,
) -> list[str]:
    """What stops the tests from using only the container on 127.0.0.1:`port`.

    `env` is what `load_env()` returns (the file completed by the process environment) and
    `login_roles` maps each login role to the variable that holds its URL. Each problem names a
    variable and never quotes a value.
    """
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import ArgumentError

    problems: list[str] = []
    named = {"POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_USER", "POSTGRES_PASSWORD"}

    for role, variable in login_roles.items():
        named.add(variable)
        value = (env.get(variable) or "").strip()
        if not value:
            problems.append(f"{variable} is not set")
            continue
        try:
            url = make_url(value)
        except (ArgumentError, ValueError):
            problems.append(f"{variable} is not a database URL")
            continue
        if url.host not in LOCAL_HOSTS:
            problems.append(f"{variable} does not point at 127.0.0.1 or localhost")
        if url.port != port:
            problems.append(f"{variable} does not use port {port}")
        if url.query:
            problems.append(f"{variable} carries connection options (they could change the host)")
        if url.username != role:
            problems.append(f"{variable} does not log in as {role}")
        if not url.password:
            problems.append(f"{variable} has no password")

    # The administrator connection falls back to localhost:5432 when these are empty.
    if (env.get("POSTGRES_HOST") or "").strip() not in LOCAL_HOSTS:
        problems.append("POSTGRES_HOST is not 127.0.0.1 or localhost")
    if (env.get("POSTGRES_PORT") or "").strip() != str(port):
        problems.append(f"POSTGRES_PORT is not {port}")
    for variable in ("POSTGRES_USER", "POSTGRES_PASSWORD"):
        if not (env.get(variable) or "").strip():
            problems.append(f"{variable} is not set")

    # Any other variable that holds a database URL could be read by a test written later.
    for name, value in env.items():
        if name in named:
            continue
        text = value.strip().strip("'\"")
        if not _DATABASE_URL.search(text):
            continue
        try:
            host = make_url(text).host
        except (ArgumentError, ValueError):
            problems.append(f"{name} holds a database URL that cannot be read")
            continue
        if host not in LOCAL_HOSTS:
            problems.append(f"{name} holds a database URL for another host")

    problems.extend(
        f"{name} is set in the process environment (libpq reads it)"
        for name in sorted(process_env)
        if _LIBPQ_VARIABLE.fullmatch(name)
    )
    return problems


def summarise(root: ET.Element) -> dict[str, Counter[str]]:
    """Counts per test directory from a pytest junit report."""
    totals: dict[str, Counter[str]] = defaultdict(Counter)
    for case in root.iter("testcase"):
        parts = case.get("classname", "").split(".")
        # `tests.db.test_x` -> `tests/db`; a file directly under `tests/` -> `tests`.
        directory = "/".join(parts[:2] if len(parts) > 2 else parts[:-1]) or "(unknown)"
        counts = totals[directory]
        failures = len(case.findall("failure"))
        errors = len(case.findall("error"))
        skipped = case.find("skipped") is not None
        counts["total"] += 1
        counts["failed"] += failures
        counts["errors"] += errors
        counts["skipped"] += int(skipped)
        counts["passed"] += int(not (failures or errors or skipped))
    return totals


def command_deps() -> int:
    missing = missing_modules()
    if not missing:
        return 0
    print(f"Missing Python packages: {', '.join(missing)}", file=sys.stderr)
    print("Install them with: python -m pip install -r requirements-dev.txt", file=sys.stderr)
    if "schemathesis" in missing:
        print(
            "schemathesis is imported by tests/integration/test_schemathesis.py but is not in"
            " requirements-dev.txt: python -m pip install schemathesis",
            file=sys.stderr,
        )
    return EXIT_SETUP


def command_port_free(port: int) -> int:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            pass
    except OSError:
        return 0
    print(f"Something is already listening on 127.0.0.1:{port}.", file=sys.stderr)
    return EXIT_PORT_IN_USE


def command_check_env(port: int) -> int:
    sys.path.insert(0, str(BACKEND))
    from app.db.envfile import load_env
    from app.db.roles import LOGIN_ROLES

    problems = check_environment(load_env(), os.environ, LOGIN_ROLES, port)
    if problems:
        print(
            f"REFUSED: pytest was not started. The tests would not use only the throw-away"
            f" container on 127.0.0.1:{port}:",
            file=sys.stderr,
        )
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return EXIT_REFUSED
    print(
        f"Environment check passed: {len(LOGIN_ROLES)} role URLs and the administrator login"
        f" all use 127.0.0.1:{port}, and no libpq variable is set."
    )
    return 0


def command_probe(port: int, timeout: float = 60.0) -> int:
    """Waits for the administrator login with the random password, then reports the versions."""
    import psycopg

    deadline = time.monotonic() + timeout
    reason = "no attempt was made"
    while True:
        try:
            with psycopg.connect(
                host="127.0.0.1",
                port=port,
                user=os.environ["POSTGRES_USER"],
                password=os.environ["POSTGRES_PASSWORD"],
                dbname="postgres",
                connect_timeout=3,
                autocommit=True,
            ) as connection:
                version = connection.execute("SHOW server_version").fetchone()[0]
                available = dict(
                    connection.execute(
                        "SELECT name, default_version FROM pg_available_extensions"
                        " WHERE name IN ('postgis', 'btree_gist')"
                    ).fetchall()
                )
            break
        except psycopg.Error as error:
            reason = str(error).strip().splitlines()[0] if str(error).strip() else "unknown"
            if time.monotonic() > deadline:
                print(f"The database did not accept the login in time: {reason}", file=sys.stderr)
                return EXIT_NOT_READY
            time.sleep(1)
    missing = sorted({"postgis", "btree_gist"} - available.keys())
    if missing:
        print(f"The image lacks the extensions: {', '.join(missing)}", file=sys.stderr)
        return EXIT_NOT_READY
    print(
        f"PostgreSQL {version}; PostGIS {available['postgis']} and"
        f" btree_gist {available['btree_gist']} are available."
    )
    return 0


def command_summary(report: Path) -> int:
    try:
        root = ET.parse(report).getroot()
    except (OSError, ET.ParseError):
        print("No per-directory summary: pytest wrote no usable junit report.")
        return 0
    totals = summarise(root)
    columns = ("passed", "failed", "errors", "skipped", "total")
    print()
    print("Per directory, counted from the junit report (the pytest line above is authoritative):")
    print(f"  {'directory':<20}" + "".join(f"{name:>9}" for name in columns))
    everything: Counter[str] = Counter()
    for directory in sorted(totals):
        everything.update(totals[directory])
        print(f"  {directory:<20}" + "".join(f"{totals[directory][c]:>9}" for c in columns))
    print(f"  {'all':<20}" + "".join(f"{everything[c]:>9}" for c in columns))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="db_tests_support.py", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("deps")
    for name in ("port-free", "check-env", "probe"):
        commands.add_parser(name).add_argument("port", type=int)
    commands.add_parser("summary").add_argument("report", type=Path)
    options = parser.parse_args(argv)

    match options.command:
        case "deps":
            return command_deps()
        case "port-free":
            return command_port_free(options.port)
        case "check-env":
            return command_check_env(options.port)
        case "probe":
            return command_probe(options.port)
        case _:
            return command_summary(options.report)


if __name__ == "__main__":
    sys.exit(main())
