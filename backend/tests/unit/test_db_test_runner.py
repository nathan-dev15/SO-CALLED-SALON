"""The safety checks of `scripts/run-db-tests.sh` (they need no database and no Docker).

The runner must never let the database tests reach a server other than its own throw-away
container, even when `backend/.env` holds real connection strings.
"""

import importlib.util
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from app.db.envfile import read_env_file
from app.db.roles import LOGIN_ROLES

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
PORT = 55432
REMOTE = "db.remote.example.test"
PASSWORD = "not-a-real-password-0123"


def _load_support():
    spec = importlib.util.spec_from_file_location(
        "db_tests_support", SCRIPTS / "db_tests_support.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


support = _load_support()


def _url(role: str, host: str = "127.0.0.1", port: int = PORT, query: str = "") -> str:
    return f"postgresql+psycopg://{role}:{PASSWORD}@{host}:{port}/socalled_test{query}"


def _local_env() -> dict[str, str]:
    env = {variable: _url(role) for role, variable in LOGIN_ROLES.items()}
    env.update(
        POSTGRES_HOST="127.0.0.1",
        POSTGRES_PORT=str(PORT),
        POSTGRES_USER="postgres",
        POSTGRES_PASSWORD=PASSWORD,
    )
    return env


def _check(env, process_env=None) -> list[str]:
    return support.check_environment(env, process_env or {}, LOGIN_ROLES, PORT)


def test_settings_that_all_point_at_the_container_are_accepted():
    assert _check(_local_env()) == []


def test_localhost_counts_as_local():
    env = _local_env()
    env["POSTGRES_HOST"] = "localhost"
    env["DATABASE_URL"] = _url("salon_api", host="localhost")
    assert _check(env) == []


@pytest.mark.parametrize("variable", sorted(LOGIN_ROLES.values()))
def test_a_role_url_for_another_host_is_refused(variable):
    role = next(role for role, name in LOGIN_ROLES.items() if name == variable)
    env = _local_env()
    env[variable] = _url(role, host=REMOTE)
    assert _check(env) == [f"{variable} does not point at 127.0.0.1 or localhost"]


@pytest.mark.parametrize("variable", sorted(LOGIN_ROLES.values()))
def test_a_role_url_that_is_missing_is_refused(variable):
    # Without the runner's own value the tests would fall back to `backend/.env`.
    env = _local_env()
    del env[variable]
    assert _check(env) == [f"{variable} is not set"]


def test_the_administrator_login_must_name_the_container():
    env = _local_env()
    env["POSTGRES_HOST"] = REMOTE
    assert _check(env) == ["POSTGRES_HOST is not 127.0.0.1 or localhost"]
    del env["POSTGRES_HOST"]  # the default is localhost:5432, which is not the container
    assert _check(env) == ["POSTGRES_HOST is not 127.0.0.1 or localhost"]
    env.update(POSTGRES_HOST="127.0.0.1", POSTGRES_PORT="5432")
    assert _check(env) == [f"POSTGRES_PORT is not {PORT}"]


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ({"DATABASE_URL": _url("salon_api", port=5432)}, "DATABASE_URL does not use port 55432"),
        ({"DATABASE_URL": _url("salon_admin_api")}, "DATABASE_URL does not log in as salon_api"),
        (
            {"DATABASE_URL": "postgresql+psycopg://salon_api@127.0.0.1:55432/x"},
            "DATABASE_URL has no password",
        ),
        ({"DATABASE_URL": "not a url"}, "DATABASE_URL is not a database URL"),
        ({"POSTGRES_PASSWORD": ""}, "POSTGRES_PASSWORD is not set"),
    ],
)
def test_other_ways_of_missing_the_container_are_refused(change, problem):
    env = {**_local_env(), **change}
    assert problem in _check(env)


@pytest.mark.parametrize("query", [f"?host={REMOTE}", f"?hostaddr={REMOTE}", "?service=other"])
def test_connection_options_that_could_change_the_host_are_refused(query):
    env = {**_local_env(), "WORKER_DATABASE_URL": _url("salon_worker", query=query)}
    assert _check(env) == [
        "WORKER_DATABASE_URL carries connection options (they could change the host)"
    ]


def test_another_variable_with_a_remote_database_url_is_refused():
    env = {**_local_env(), "DIRECT_URL": _url("postgres", host=REMOTE, port=5432)}
    assert _check(env) == ["DIRECT_URL holds a database URL for another host"]
    env["DIRECT_URL"] = "postgresql://u:p@host:notaport/db"
    assert _check(env) == ["DIRECT_URL holds a database URL that cannot be read"]
    env["DIRECT_URL"] = _url("postgres")  # a local one is fine
    assert _check(env) == []


def test_libpq_variables_are_refused_because_pghostaddr_redirects_the_connection():
    process_env = {"PGHOSTADDR": "203.0.113.7", "PATH": "/usr/bin", "PGDATABASE": "x"}
    assert _check(_local_env(), process_env) == [
        "PGDATABASE is set in the process environment (libpq reads it)",
        "PGHOSTADDR is set in the process environment (libpq reads it)",
    ]


def test_problems_name_variables_and_never_quote_a_value():
    env = {
        **_local_env(),
        "DATABASE_URL": _url("salon_api", host=REMOTE),
        "POSTGRES_HOST": REMOTE,
        "DIRECT_URL": _url("postgres", host=REMOTE, port=5432),
    }
    printed = "\n".join(_check(env, {"PGHOST": REMOTE}))
    assert REMOTE not in printed
    assert PASSWORD not in printed


def test_a_setting_left_to_the_env_file_is_seen(tmp_path):
    """`load_env()` fills what the process leaves out from the file; the check sees the result."""
    env_file = tmp_path / "fake.env"
    env_file.write_text(
        f"OPERATOR_DATABASE_URL={_url('salon_operator', host=REMOTE, port=5432)}\n"
        f"DATABASE_URL={_url('salon_api', host=REMOTE, port=5432)}\n",
        encoding="utf-8",
    )
    process_env = {
        key: value for key, value in _local_env().items() if key != "OPERATOR_DATABASE_URL"
    }

    resolved = {**read_env_file(env_file), **process_env}

    # The process wins for DATABASE_URL; OPERATOR_DATABASE_URL would come from the file.
    assert _check(resolved) == [
        "OPERATOR_DATABASE_URL does not point at 127.0.0.1 or localhost",
        "OPERATOR_DATABASE_URL does not use port 55432",
    ]


def test_a_file_full_of_remote_settings_is_harmless_when_the_process_sets_every_one(tmp_path):
    """The main working tree: backend/.env holds the real connection strings."""
    remote = {
        variable: _url(role, host=REMOTE, port=5432) for role, variable in LOGIN_ROLES.items()
    }
    remote.update(POSTGRES_HOST=REMOTE, POSTGRES_PORT="5432", MFA_ENCRYPTION_KEY="whatever")
    env_file = tmp_path / "fake.env"
    env_file.write_text("".join(f"{k}={v}\n" for k, v in remote.items()), encoding="utf-8")

    resolved = {**read_env_file(env_file), **_local_env()}

    assert _check(resolved) == []
    assert resolved["MFA_ENCRYPTION_KEY"] == "whatever"  # a setting that is no URL is left alone


def test_the_script_covers_every_login_role_of_the_application():
    script = (SCRIPTS / "run-db-tests.sh").read_text(encoding="utf-8")
    listed = dict(re.findall(r'^\s+"(salon_\w+):(\w+)"$', script, re.MULTILINE))
    assert listed == dict(LOGIN_ROLES)


def test_the_script_sets_the_administrator_login_and_defaults_to_the_reserved_port():
    script = (SCRIPTS / "run-db-tests.sh").read_text(encoding="utf-8")
    for variable in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_USER", "POSTGRES_PASSWORD"):
        assert re.search(rf"^export {variable}=", script, re.MULTILINE), variable
    assert 'PORT="${SALON_TEST_DB_PORT:-55432}"' in script
    assert 'BIND_ADDRESS="127.0.0.1"' in script
    assert b"\r" not in (SCRIPTS / "run-db-tests.sh").read_bytes()


def test_missing_modules_are_named():
    assert support.missing_modules(("os", "no_such_module_for_the_runner")) == [
        "no_such_module_for_the_runner"
    ]
    assert support.REQUIRED_MODULES  # the list the runner checks is not empty


REPORT = """<testsuites><testsuite>
<testcase classname="tests.db.test_a" name="one"/>
<testcase classname="tests.db.test_a" name="two"><failure message="x"/></testcase>
<testcase classname="tests.db.test_b.TestCase" name="three"><skipped/></testcase>
<testcase classname="tests.integration.test_c" name="four"><error message="setup"/></testcase>
<testcase classname="tests.integration.test_c" name="five"/>
<testcase classname="tests.integration.test_c" name="six"><failure/><error/></testcase>
</testsuite></testsuites>"""


def test_the_summary_counts_each_directory():
    totals = support.summarise(ET.fromstring(REPORT))
    assert dict(totals["tests/db"]) == {
        "total": 3,
        "failed": 1,
        "errors": 0,
        "skipped": 1,
        "passed": 1,
    }
    assert dict(totals["tests/integration"]) == {
        "total": 3,
        "failed": 1,
        "errors": 2,
        "skipped": 0,
        "passed": 1,
    }
