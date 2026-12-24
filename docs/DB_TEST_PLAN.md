# Database test plan and coverage

Owner: Karthik. The cases are defined in [DATABASE_DESIGN.md section 9](DATABASE_DESIGN.md#9-test-plan); this file records which of them have tests.

## Running

### The database and integration tests: one command

`backend/scripts/run-db-tests.sh` starts a PostgreSQL 16 + PostGIS container that exists only for the run, runs `tests/db` and `tests/integration` (about 900 tests) against it and removes the container at the end, also after a failure or Ctrl+C. It needs Docker with Linux containers, Python 3.12 or newer and the backend requirements: `python -m pip install -r requirements-dev.txt` (it includes `schemathesis`, which `tests/integration/test_schemathesis.py` imports). No PostgreSQL on the machine and no `backend/.env` are needed.

```
bash backend/scripts/run-db-tests.sh                               # all of tests/db and tests/integration
bash backend/scripts/run-db-tests.sh -x -k isolation               # other arguments go to pytest
bash backend/scripts/run-db-tests.sh tests/db/test_migrations.py   # only the paths you name (relative to backend/)
```

Use Git Bash on Windows or bash on Linux. From PowerShell, `powershell -NoProfile -ExecutionPolicy Bypass -File backend\scripts\run-db-tests.ps1 [arguments]` finds Git Bash itself (a plain `bash` there is often the one of WSL, which the script does not expect). Start Docker Desktop first and wait until it reports that the engine is running: otherwise the script says so, starts nothing and exits with 10.

| Setting | Value |
|---|---|
| Image | `postgis/postgis:16-3.5`, the one `docker-compose.yml` uses. Override with `SALON_TEST_DB_IMAGE` |
| Address | `127.0.0.1:55432` only. `SALON_TEST_DB_PORT` accepts 55432 to 55436 and 55600 to 55604, the ranges kept for test databases (Windows can reserve 55425 to 55524; `netsh interface ipv4 show excludedportrange protocol=tcp` shows them) |
| Data | memory only, `fsync` off, 200 connections: the server is thrown away |
| Passwords | random for every run, held in the environment of the run only: never printed, never written to a file |

**The run cannot reach any other database.** `load_env()` in `app/db/envfile.py` completes the process environment from `backend/.env`, which in the main working tree holds the real development connection strings, so a setting the runner forgot would silently come from there. The runner therefore sets every setting the tests read itself (`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and the five URLs of `LOGIN_ROLES`), removes the libpq variables (`PGHOST`, `PGHOSTADDR` and the rest) from the environment, and refuses to go on (exit 13) unless the settings, resolved with the same `load_env()` as the tests use, lead to 127.0.0.1 or localhost on the container's port only. The check runs before the container is created and again just before pytest. It also refuses a URL that is missing, has query options or logs in as another role, and any other variable that holds a database URL for another host. It names variables and never prints a value. `backend/tests/unit/test_db_test_runner.py` tests the check (no database needed) and fails if a login role is added to `LOGIN_ROLES` but not to the script.

Exit codes: 0 all passed; 1 to 5 as pytest (1: some tests failed); 10 Docker not usable; 11 port in use; 12 database not ready; 13 refused for safety; 14 Python setup problem. After pytest's own summary line the script prints passed, failed, error and skipped counts per directory, counted from a junit report that it keeps in a temporary folder.

If a run is killed hard (not Ctrl+C), the container stays. Its name starts with `socalled-dbtest-` and is printed at the start of every run; remove it with `docker rm -f <name>`. While it is there the port is held, so the next run stops with exit 11 and names the containers that publish it. The database tests of two runs would otherwise drop each other's `socalled_test` database ([S3-QA-04](sprints/sprint-03/BUG_REPORT.md)); with one container per run that cannot happen.

### Without Docker: your own server

Only against a PostgreSQL 16 with PostGIS and `btree_gist` that you own and whose administrator login you may use. The tests create the login roles and set their passwords, then create and drop `socalled_test` and `socalled_test_migrations`: never point them at a shared, cloud or development database. Put `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and the five role URLs (`DATABASE_URL`, `ADMIN_DATABASE_URL`, `MIGRATION_DATABASE_URL`, `WORKER_DATABASE_URL`, `OPERATOR_DATABASE_URL`) in the environment. Every one you leave out is read from `backend/.env`; that is how a sprint 2 test run reached a container it should not have touched ([DEVELOPER_REPORTS.md](sprints/sprint-02/DEVELOPER_REPORTS.md)). Do not run two test runs against one server at the same time: they use the same database names.

```
python -m pytest -q tests/db tests/integration   # from backend/
python -m pytest -q tests/unit                   # no database needed
```

### Development database (not needed for the tests)

```
python -m app.db.bootstrap --write-env --database socalled_dev   # once per machine; writes backend/.env
alembic -c migrations/alembic.ini upgrade head                   # development database
```

## Coverage after S2-07 (tables of migrations 0001 to 0004)

| Design case | Status | Where |
|---|---|---|
| DI-1 upgrade, downgrade, no drift, each step | Covered | `test_migrations.py` |
| DI-5 bad status and values | Identity, outbox, tenants, memberships, branches, services, plans | `test_integrity.py`, `test_outbox.py`, `test_salon_integrity.py` |
| DI-6 overlapping or inverted hours | Covered | `test_salon_integrity.py` |
| DI-9 anonymise | Identity data only; no appointments yet | `test_integrity.py` |
| DI-10 audit append only | Covered | `test_integrity.py` |
| DI-11 radius and distance order | Covered | `test_salon_integrity.py` |
| DI-12 one-time tokens | Covered | `test_integrity.py` |
| DI-13 one active business; Super Admin without membership | Membership part (holds need 0005), including two races | `test_salon_integrity.py` |
| IS-1 row security catalogue check | Covered | `test_migrations.py` |
| IS-2 cross-tenant access | Every tenant table, audit, outbox and sessions | `test_salon_isolation.py`, `test_isolation.py` |
| IS-3 no context, pooled reuse | Covered | `test_session.py`, `test_isolation.py`, `test_salon_isolation.py` |
| IS-4 child row with another tenant's parent | Covered for 0004 | `test_salon_isolation.py` |
| IS-5 stylist sees own record and hours only; no catalogue writes | Covered; appointments need 0005 | `test_salon_isolation.py` |
| IS-6 another customer's rows | Accounts, audit and outbox | `test_isolation.py` |
| IS-7 public role: unlisted, inactive, private columns | Covered, also for the customer role | `test_salon_isolation.py` |
| IS-8 role switching | Covered | `test_session.py` |
| IS-9 owner and approval or subscription columns | Covered | `test_salon_isolation.py` |
| IS-10 MFA, Super Admin, admin sessions | Covered | `test_isolation.py` |
| CB-18 rate limit, parallel requests | Atomic count; the login rule is in `tests/integration` | `test_integrity.py` |
| Super Admin accounts closed to `salon_auth`; app sign-in refusal | Covered | `test_platform_admin.py` |
| Membership lookup for sign-in; what `salon_auth` may read | Covered | `test_membership.py` |
| Outbox: M1 to M3, M7, M11, M12, G13 to G15 | Database side | `test_outbox.py`, `test_isolation.py` |

## Not yet testable

DI-2 to DI-4, DI-7, DI-8, the hold part of DI-13 and CB-1 to CB-17 need the tables of migration 0005. So do the appointment parts of IS-5 and IS-6 and "linked to own appointments" for customers.
