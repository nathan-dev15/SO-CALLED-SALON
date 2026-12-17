# Sprint 2 developer reports

## Vikram, S2-01

```
Developer / task ID:
Vikram, S2-01 (backend skeleton). Status: SUBMITTED_FOR_REVIEW.

Implementation summary:
- App factory `app.main:create_app`, redirect_slashes off, API docs off in production.
- Settings from environment variables. APP_ENV unset means production; production refuses to start when a
  required secret is missing and names only the variable.
- Errors as {"error": {"code", "message", "request_id"}}; validation and HTTPException details are not echoed;
  unhandled errors give a plain 500.
- JSON logs with request id, method, route template, status, duration, user and tenant when known. Exception
  messages, headers, query strings, raw paths and bodies are not logged; the uvicorn access log is off.
- GET /health/live returns 200. GET /health/ready returns 503 until S2-03 adds the database ping.
- Argon2id password hashing (12 to 128 characters), 256-bit tokens, SHA-256 token hash.
- Role-to-permission map from design section 5, using the frontend's names.
- Access rules: every route declares `Depends(public)` or `Depends(allow(role, permission=...))`. create_app
  refuses to start otherwise. Protected routes answer 401 until S2-03 supplies the session lookup.

Changed files:
backend/.env.example, backend/pytest.ini, backend/requirements.txt
backend/app/__init__.py, main.py, api/{__init__,access,health}.py
backend/app/core/{__init__,config,errors,logging,middleware,permissions,security}.py
backend/tests/unit/{conftest,test_access,test_app,test_config,test_permissions,test_security}.py
docs/sprints/sprint-02/DEVELOPER_REPORTS.md

Branch and commit:
feat/S2-01-backend-setup, code in 66e035c. This report is the following commit. Not pushed, not merged.

Unit test commands (from backend/, Python 3.13):
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pytest -q
Run the app (development):
APP_ENV=development .venv/Scripts/python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8765

Passed / failed counts:
75 passed, 0 failed, 0 skipped, 1 warning. Same result in a second, fresh environment installed from
requirements.txt. The warning: Starlette deprecates `httpx` for its test client in favour of `httpx2`.

Build result:
No build step. `pip check`: no broken requirements. Application started once with uvicorn:
/health/live 200, /health/ready 503, /health/live/ 404 (no redirect); a query-string value did not appear in
the log. Process stopped and port 8765 free afterwards. Start without APP_ENV or secrets exited 1 and named
the six missing variables.

Acceptance criteria check:
Application starts: yes. Health endpoint: yes (ready is 503 by design until there is a database).
Configuration from environment: yes. Error format: yes. Logging with request id: yes. Password and token
hashing: yes. Permission map: yes. Dependencies pinned, licences checked: yes, read from installed package
metadata. No secrets in code: yes; .env.example holds names only.
OSV database query for the 34 pinned versions: no known vulnerabilities.

Remaining issues and dependencies:
1. Licences: psycopg and psycopg-binary are LGPL-3.0-only; certifi (via httpx) is MPL-2.0. Both are free and
   open source but not permissive. All others are MIT, BSD, Apache-2.0 or PSF.
2. pyotp and cryptography are not added yet; they come with S2-03.
3. For Karthik (S2-02): settings read DATABASE_URL (salon_api) and ADMIN_DATABASE_URL (salon_admin_api);
   MIGRATION_DATABASE_URL in .env.example is a proposed name for Alembic. SQLAlchemy is 2.1; `greenlet` is
   not installed (only needed for asyncio). Worker and operator connection names are not defined yet.
   Put database tests in backend/tests/db; pytest.ini uses --import-mode=importlib, so no __init__.py is needed.
4. Only Windows was tested. Linux markers in requirements.txt are untested.
5. Key and secret format or length is not validated yet (S2-03, where they are first used).
6. HTTPS-only is left to the hosting layer; hosting is not decided.
7. The request log reads FastAPI's internal effective route to include router prefixes. A test covers it, so
   a FastAPI upgrade that changes it will fail visibly.
8. Package downloads from files.pythonhosted.org failed twice with timeouts and resets before succeeding.

Review request:
Arjun, please review S2-01 on feat/S2-01-backend-setup.
```

## Code review

| Task | Developer | Checks re-run | Verdict |
|---|---|---|---|
| S2-01 | Vikram | pytest 75/75, pip check clean | APPROVED. psycopg (LGPL-3.0) and certifi (MPL-2.0) accepted as libraries |

| S1-03 | Surya | Document review | APPROVED |

## Ananya: S2-04 (F1) and S2-05 (F7, SEC-13)

**Status:** SUBMITTED_FOR_REVIEW. **Branch:** `feat/S2-04-ananya`. **Commits:** `ac52b18` (S2-04), `038f6da` (S2-05). Tested against stubs only; the backend is not ready.

### Changes

- **S2-04:** both `lib/backend.ts` send `X-BFF-Key` (from `BFF_KEY`), `X-Request-ID` (new UUID per call) and `X-Client-IP`. The IP comes only from the request header named in `CLIENT_IP_HEADER` (last entry, must be a valid address). Unset by default, so no IP is sent. Both names added empty to the `.env.example` files. Tests: `lib/backend.test.ts` in both apps.
- **S2-05:** both `lib/actions.ts` log out the old token before signing in; 2xx or 401 counts as revoked. If it fails, sign-in stops with "Could not end your previous session. Try again." and the old cookie is kept. A failed sign-out still clears the cookie and lands on `/login/sign-out-unconfirmed` (web) or `/signed-out/unconfirmed` (admin), both new pages. Tests: `lib/actions.test.ts` in both apps, two cases in `e2e/sign-in.spec.ts`, a stuck account in the mock backend.

### Commands and results (from `frontend/`)

| Command | Result |
|---|---|
| `corepack pnpm test` | Before: 216 passed. After S2-04: 238 passed. After S2-05: 258 passed, 0 failed |
| `corepack pnpm --filter @salon/web --filter @salon/admin typecheck` | Passed |
| `corepack pnpm build` | Passed; also with `CLIENT_IP_HEADER` set, same route table |
| `corepack pnpm test:e2e` | 36 passed, 0 failed (after S2-05) |
| `corepack pnpm typecheck` | **Fails** in `packages/ui` (`management.warnings.test.tsx`, no Node types); that file is not touched here |

A throwaway Playwright script against `next dev` (web app only) and a recording stub showed the three headers on the marketplace, sign-in, session and logout calls, and the key in none of 28 browser responses. No end-to-end test asserts these headers.

### Acceptance criteria

- S2-04, both apps send key, client IP and request id; key only on the server: met, with the IP depending on `CLIENT_IP_HEADER`.
- S2-05, old token revoked at re-sign-in; failed sign-out reported: met.

### Open issues and dependencies

1. **Hosting (Q11):** set `CLIENT_IP_HEADER` to a header the proxy overwrites or appends to, and make the apps reachable only through that proxy. With several appending proxies the last entry is an inner proxy, so name a single-value header instead. An address with a port is not sent.
2. **Deployment:** with `BFF_KEY` unset nothing fails; the backend just skips per-IP limits on authentication.
3. Because the old token is revoked first (design F7), a failed new sign-in leaves the user signed out. A broken logout endpoint blocks re-sign-in until the old cookie expires (up to 1 hour).
4. A token issued at login but then refused by the frontend's session check is still not revoked; outside F7.
5. **Priya:** fix the `packages/ui` typecheck error so the root `typecheck` passes. No dependency was added.

**Review requested from Arjun.**

| S2-04, S2-05 | Ananya | typecheck, build; unit 258/258; e2e 36/36 | APPROVED. Follow-up: a broken logout endpoint blocks signing in again, as design F7 says |

## Karthik, S2-02

```
Developer / task ID:
Karthik, S2-02 (database foundation). Status: SUBMITTED_FOR_REVIEW.

Implementation summary:
- Bootstrap `python -m app.db.bootstrap`: roles, database, memberships (never inherited), postgis and
  btree_gist. Safe to repeat, drops nothing. `--write-env` adds missing URLs with random passwords to
  backend/.env. Passwords are sent to the server as SCRAM verifiers.
- Migration 0001: schemas, no default EXECUTE for PUBLIC, context and updated_at functions.
- Migration 0002: users, credentials, platform_admins, mfa_factors, sessions, one_time_tokens,
  rate_limits, audit.events (append only by grant and trigger), messaging.email_outbox. Row security
  enabled and forced on all except rate_limits (design 2.1). Column grants per role.
- G13 to G15: status pending/sent/failed, attempts 0 to 5, next_attempt_at; one row per (kind,
  event_id); non-personal booking snapshot enforced by a check; outbox insert policies per writing role;
  worker reads limited to pending mail.
- app/db/session.py: api_database / admin_database, `transaction(role, scope)` with SET LOCAL ROLE and
  transaction-local context, switch_role, set_scope, advisory_lock, one retry on deadlock, ping, UTC,
  statement timeout 5 s, lock timeout 3 s.
- Models for the identity tables, audit and outbox; `record_event` and `enqueue_email` (no RETURNING).

Changed files:
backend/app/db/{__init__,roles,envfile,session,base,audit,outbox,bootstrap}.py
backend/app/db/models/{__init__,identity,audit,messaging}.py
backend/migrations/{alembic.ini,env.py,script.py.mako,versions/0001_*,versions/0002_*}
backend/tests/db/{conftest,test_migrations,test_session,test_isolation,test_integrity,test_outbox}.py
backend/.env.example (names only: WORKER_DATABASE_URL, OPERATOR_DATABASE_URL, POSTGRES_*)
docs/DB_TEST_PLAN.md, this report

Branch and commit:
feat/S2-02-database, code in c6e92f4. This report is the following commit. Not pushed, not merged.

Commands (from backend/, Python 3.13, native PostgreSQL 18.3, postgis 3.6.1):
python -m app.db.bootstrap --write-env --database socalled_dev
alembic -c migrations/alembic.ini upgrade head | check | downgrade base | upgrade head
python -m pytest -q                 (unit and database)
python -m pytest -q tests/unit      (no database needed)
python -m pip check

Passed / failed counts:
Full suite: 248 passed, 0 failed, 0 skipped, 1 warning, twice in a row (67.8 s and 97.2 s).
Of these, 75 are the existing unit tests (also run alone: 75 passed) and 173 are database tests.
The warning is the Starlette httpx deprecation already reported under S2-01.
Failure check: four temporary breakages of migration 0002 (no FORCE row security; customer sees all
users; tenant audit insert unscoped; no UPDATE trigger on audit) each made 1 or 2 database tests fail
(173 run each time). The file was restored and compared byte for byte. The other tests were not
checked this way, and they were written after the code, not before it.

Build result:
No build step. `pip check`: no broken requirements. No new package. No linter or type checker is
configured in the repository, so none was run. socalled_dev is at 0002 with no model drift. Test
databases dropped. salon_ roles and socalled_dev are left on the server for development.

Acceptance criteria check:
Bootstrap script: yes. Migrations 0001 and 0002: yes. Session and identity models: yes. Upgrade and
downgrade on an empty PostGIS database: yes (twice in one test). Row security forced: yes, on every
table with personal or tenant data; rate_limits has none, as designed. Database tests on real
PostgreSQL: yes. Secrets: none in tracked files (checked against the values in backend/.env).

Design cases:
Covered: DI-1, DI-10, DI-12, IS-1, IS-3, IS-8, IS-10. Partly, for these tables only: DI-5, DI-9,
IS-2, IS-6, CB-18. The rest need tables from 0003 to 0005 (see docs/DB_TEST_PLAN.md).

Added or settled beyond the design text (please confirm):
1. email_outbox.event_id with unique (kind, event_id), for "one row per event".
2. Snapshot keys: starts_at, ends_at, services, total, previous_starts_at (optional). This is a
   contract with Surya (app/db/outbox.py). No stylist name: it is personal data.
3. Sessions: staff roles must have membership_id and tenant_id; other roles must not.
4. salon_platform may update mfa_factors.last_used_step, or a TOTP step could be reused.
5. salon_auth may insert a one-time token only without a hash.
6. Deleting a user or token also deletes its outbox rows, sent ones included.

Open issues:
1. Security gap in the design, needs a decision: salon_api cannot read platform_admins, so app sign-in
   cannot apply "CUSTOMER: not a Super Admin account" (API 4.1), and salon_auth can change a Super
   Admin's password although reset is "not for Super Admin". MFA secrets and admin sessions stay
   protected. A fix needs an approved schema change.
2. M11 and M12 say a superseded or anonymised outbox row is "skipped"; the G13 decision has only
   pending, sent, failed. I followed G13. The worker (Surya) needs a rule for those two cases.
3. rate_limits has no row security, so salon_worker could delete live counters as well as expired ones.
4. salon_tenant can queue any mail kind to any user id within its own tenant until memberships exist.
5. Deferred until the tables exist: tenant, membership and appointment foreign keys; owner and stylist
   visibility of users; Super Admin triggers (DI-13); worker reads of tenants, branches, appointments.

Dependencies and notes for others:
- Vikram: `/health/ready` still returns 503; wire `Database.ping()` in app/api/health.py (S2-03). Roles
  are stored under the names in app.core.permissions.Role. Revoking sessions after a tenant action needs
  `switch_role(session, DbRole.AUTH)`.
- `pytest -q` now includes database tests and fails, not skips, without database settings. Do not run
  two test runs on one server at once.

Review request:
Arjun, please review S2-02 on feat/S2-02-database.
```

### S2-02 changes after review (Arjun)

```
1. Super Admin accounts (open issue 1, now closed). In migration 0002, amended because it is not merged:
- identity.is_platform_admin(uuid) returns boolean: SECURITY DEFINER, owner salon_owner, search_path
  pg_catalog, pg_temp, EXECUTE for salon_auth only. An owner SELECT policy on platform_admins lets it
  work under forced row security. No role gained read access to the table.
- Restrictive policies for salon_auth: no change to a Super Admin's users row (status, email, name,
  phone, verification); no insert, update or delete of their credentials; no app session and no one-time
  link for them; no un-revoking of their sessions. Revoking still works.
- A trigger revokes all sessions of an account when it is made a platform admin.
MFA rows were already closed to salon_api and salon_auth (no grants).

2. Outbox status `skipped` added (EmailStatus.SKIPPED) for M11 and M12 (open issue 2, closed).

Vikram must call, as salon_auth: app.db.identity.is_platform_admin(session, user_id) -> bool
and refuse app sign-in when it is true. Also for S2-03:
- A blocked update or delete changes 0 rows without an error; a blocked insert raises 42501.
- Do not rehash a Super Admin password at admin sign-in: salon_auth cannot write it (the ORM would raise
  StaleDataError). Reset is by the operator.
- Update last_seen_at of admin sessions as salon_platform, not salon_auth.
- SELECT ... FOR UPDATE as salon_auth returns no row for a Super Admin's users or credentials row.

Still possible: salon_api, switched to salon_customer with a Super Admin's id as context, can change that
account's name and phone. Credentials, MFA data and status are not reachable that way.

Commands (from backend/): alembic downgrade base with the old 0002 on socalled_dev, then upgrade head,
check, downgrade base, upgrade head with the new one; python -m pytest -q.

Results: before the fix, the new tests and test_outbox.py gave 27 failed, 23 passed. After it, the full
suite gave 278 passed, 0 failed, 0 skipped, 1 warning (the same httpx deprecation), twice.
Of these, 75 are unit tests and 203 database tests. socalled_dev at 0002, no drift, test databases dropped.
Changed: migrations/versions/0002, app/db/identity.py (new), app/db/models/messaging.py,
tests/db/test_platform_admin.py (new), tests/db/test_outbox.py, docs/DB_TEST_PLAN.md.
```

| S2-02 | Karthik | pytest 278/278 on local PostgreSQL 18.3 | APPROVED. Super Admin gap closed. Known limit: the customer role can change an admin account name and phone |

## Vikram, S2-03

```
Developer / task ID:
Vikram, S2-03 (sign-in, sessions, Super Admin code, rate limits, tenant scope).
Status: SUBMITTED_FOR_REVIEW, with one exit criterion NOT met (owner and stylist sign-in, blocked on
the database).

Blocker:
salon.memberships and salon.stylists do not exist (migrations stop at 0002). The shipped membership
directory (app/modules/identity/memberships.py) finds nothing, so TENANT_ADMIN and STYLIST sign-in
answers 401. The staff paths are tested with a stand-in directory; everything else in those tests is
real. Needed from Karthik: both tables; salon_auth read of a user's active memberships; a way to get
the stylist id of a membership at sign-in and per request. Then a database-backed directory (Vikram).

Implementation summary:
- POST /api/v1/auth/login, POST /api/v1/auth/logout, GET /api/v1/session in the frontend's shapes.
  Every sign-in refusal is the same 401. Sessions: 3600 s, token hash only, 5 per account (admin 1),
  account, membership and Super Admin status read again on every request.
- Super Admin: TOTP (one step of drift, a step works once), secret AES-256-GCM encrypted and bound to
  the account, admin pool, admin app key required (always in production), 15 min idle timeout.
  Password hash is not rewritten; last_seen_at is updated as salon_platform. App sign-in calls
  is_platform_admin as salon_auth and refuses.
- `python -m app.cli create-super-admin | reset-super-admin`.
- Rate limits in PostgreSQL with HMAC keys: counted before the password check, given back on success.
  Per-IP limits only with a valid BFF key. 300 reads / 60 writes per minute per signed-in account.
- app/api/scope.py: database role and tenant/stylist context from the session.
- /health/ready pings both pools. An unreachable database answers 503.
- Sign-in success, failure and sign-out are audited (ids only).

Changed files:
backend/app/api/{access,health}.py (changed), {scope,services}.py (new)
backend/app/core/{config,errors}.py (changed), {caller,rate_limit,secretbox}.py (new)
backend/app/{main.py, cli.py}
backend/app/modules/identity/{memberships,principal,repository,router,schemas,service,totp}.py
backend/tests/unit/{test_access,test_identity}.py
backend/tests/integration/{conftest,test_sign_in,test_super_admin,test_rate_limits,
test_tenant_isolation}.py
backend/.env.example, backend/requirements.txt, this report
No change to app/db, migrations or tests/db.

Branch and commit:
feat/S2-03-identity, code in 61efbc7. This report is the following commit. Not pushed, not merged.

Commands (from backend/, Python 3.13, local PostgreSQL):
python -m pip install -r requirements.txt   (only the two new packages were installed)
python -m pytest -q tests/unit
python -m pytest -q
python -m pip check

Passed / failed counts:
Full suite: 402 passed, 0 failed, 0 skipped, 1 warning (425 s). Of these, 132 unit, 67 integration,
203 database (unchanged). The warning is the Starlette httpx deprecation. The full suite was run to
completion once. Integration tests were written after the code, not before it.

Build result:
No build step. `pip check`: no broken requirements. No linter or type checker is configured.
Run once with uvicorn on port 8765, APP_ENV=production, socalled_dev, throwaway secrets: live 200,
ready 200, openapi 404; customer and Super Admin sign-in, session, logout then 401; admin without a
code 401; owner 401; wrong passwords then 429; no password, token, email or key in the log. Accounts
removed afterwards (audit rows stay, append only); process stopped, port free.

New packages: pyotp 2.12.5 (MIT), cryptography 51.0.1 (Apache-2.0 OR BSD-3-Clause). OSV: no known
vulnerabilities for either. cffi and pycparser were already pinned.

Exit check:
Every role signs in: NO. Customer and Super Admin yes; owner and stylist blocked (above).
Admin refused without a code: yes.
Every route has a declared permission: yes (start-up check and tests; login and logout added to the
listed public routes).
Two tenants cannot see each other: partly. Shown for the per-request context, audit.events writes and
identity.users; there are no salon tables to test yet.

Open issues and dependencies:
1. Rate limit numbers are constants in app/core/rate_limit.py, not yet configurable (design 9).
2. Outside production, an unset BFF_KEY_ADMIN switches the admin key check off.
3. 429 answers, and admin sign-ins without the admin key, are not audited.
4. Per-IP limits count each IPv6 address separately.
5. Local use needs MFA_ENCRYPTION_KEY, RATE_LIMIT_HMAC_KEY and the BFF keys (.env.example explains);
   backend/.env was not changed. Each frontend's BFF_KEY must equal the matching backend key.
6. The CLI password prompt was tested with a stand-in, not typed in a real terminal. The frontend apps
   were not run against this backend; shapes were compared with their schemas.
7. For Karthik: Database has no connect timeout; the API adds connect_timeout=5 to the URL.
8. Integration tests reuse tests/db/conftest.py helpers and the socalled_test database, so two test
   runs must not share a server.

Review request:
Arjun, please review S2-03 on feat/S2-03-identity and decide how to schedule the membership tables.
```

| S2-03 | Vikram | pytest 402/402 on local PostgreSQL | APPROVED for what was delivered. Owner and stylist sign-in waits for S2-07 |

## Karthik, S2-07 (database part)

```
Developer / task ID:
Karthik, S2-07 database part (membership and stylist tables). Status: SUBMITTED_FOR_REVIEW.

Implementation summary:
- 0003: platform.categories, platform.plans, salon.tenants, memberships, branches.
- 0004: salon.services, stylists, stylist_branches, working_hours, stylist_hours, closures.
- Row security enabled and forced on all eleven, with policies and grants per role.
- Deferred foreign keys: sessions (tenant_id, membership_id), one_time_tokens.membership_id,
  audit.events.tenant_id, email_outbox.tenant_id.
- From the 0002 notes: owner's view of members in identity.users, worker reads of tenants and
  branches, Super Admin accounts and memberships kept apart in both directions.
- Models, and app/db/membership.py for sign-in.

Vikram must call, inside a salon_auth transaction:
  from app.db.membership import find_active_membership
  found = find_active_membership(session, user_id, role, membership_id)  # membership_id optional
  # None, or ActiveMembership(membership_id, tenant_id, stylist_id)
The database directory (modules/identity, not changed here):
  def find_active(self, session, user_id, role, membership_id=None):
      found = find_active_membership(session, user_id, role, membership_id)
      return found and Membership(found.membership_id, found.tenant_id, found.stylist_id)
Then: use it instead of NoMemberships in app/api/services.py, and change
test_with_the_shipped_directory_staff_cannot_sign_in_yet. The stand-in in
tests/integration/conftest.py can go if the tests create rows with Data instead.

Changed files (backend/ unless stated):
app/db/membership.py, app/db/models/{catalogue,salon}.py (new)
app/db/models/{__init__,identity,audit,messaging}.py
migrations/versions/0003_*, 0004_* (new)
tests/db/{salon_data,test_membership,test_salon_integrity,test_salon_isolation}.py (new)
tests/db/{conftest,test_integrity,test_isolation,test_migrations,test_outbox,test_platform_admin}.py
tests/integration/{conftest,test_tenant_isolation}.py (Vikram's files, see below)
docs/DB_TEST_PLAN.md, this report

Edits in Vikram's test files (please confirm):
1. The stand-in membership directory now also inserts tenant, membership and stylist rows,
   because sessions and audit events have foreign keys to them.
2. An owner now sees the accounts of their own members (design 3.2), so one assertion expects
   owner and stylist, not the owner alone.

Branch and commit:
feat/S2-07-memberships. The commit that contains this report. Not pushed, not merged.

Commands (from backend/, .venv, Python 3.13, local PostgreSQL):
python -m pytest -q          (before any change, and after)
python -m pytest -q tests/db
alembic -c migrations/alembic.ini upgrade head | check | downgrade 0002 | upgrade head
python -m pip check

Passed / failed counts:
Before: 402 passed. After: 584 passed, 0 failed, 0 skipped, 1 warning (the same httpx
deprecation). Of these, 385 are database tests (203 before).
Failure check: five temporary breakages (no FORCE row security in 0004; sign-in sees every
membership; no owner limits; stylist sees colleagues; suspended salons listed) each made 1 to
13 tests fail. Files restored. Tests were written after the code, not before it.

Build result:
No build step. pip check clean. No new package. No linter or type checker is configured.
socalled_dev is now at 0004 with no model drift. Test databases dropped by the tests.

Acceptance criteria check (database part):
Tables, models, forced row security, policies, grants, deferred foreign keys: yes. Sign-in role
reads active memberships and stylist ids only: yes. Two-tenant isolation on every new tenant
table: yes. Upgrade and downgrade, also step by step: yes. Existing tests pass: yes, with the
edits above. Owners and stylists can sign in: NO, not until Vikram wires the directory; the
path has not been run through the API with the real function.

Added or settled beyond the design text (please confirm):
1. Two SECURITY DEFINER trigger functions (design 3.3 asks for review): pinned search_path,
   EXECUTE granted to nobody. Neither writer may read the other table.
2. salon_auth also reads (id, tenant_id, membership_id) of salon.stylists, and only active
   memberships.
3. Restrictive policies from T11: an owner inserts only invited stylist memberships and
   updates only stylist memberships (status column only).
4. A stylist reads only their own stylists row and branch links (T5; design 3.2 says tenant).
5. The public role has no access to working hours, stylist hours or closures.
6. tenant_id is part of the stylist_hours exclusion, so no overlap is reported across tenants.

Open issues and dependencies:
1. No role can yet create an owner membership or activate an invited one. Tenant onboarding
   and invitation acceptance need a new migration with those grants.
2. An owner can set a stylist membership to active without an acceptance, by UPDATE of
   status. The API must not offer it; the invitation task should settle it in the database.
3. An owner who adds an invited membership for a known user id then sees that account's email,
   name and phone, before the person accepts.
4. Deactivating a stylist must also disable the membership: stylists.active does not block
   sign-in.
5. Names have no length or non-empty check in the database (the design gives none).
6. 0005: "linked to own appointments" for customers. The visitor policies rely on the tenants
   policy, so widening that one widens them too (noted in 0003).

Review request:
Arjun, please review S2-07 (database part) on feat/S2-07-memberships.
```

## Vikram, S2-07 (owner and stylist sign-in)

```
Developer / task ID:
Vikram, S2-07 sign-in part. Status: SUBMITTED_FOR_REVIEW.

Implementation summary:
DatabaseMemberships (find_active_membership in the salon_auth transaction) replaces NoMemberships
for sign-in and for the check on every staff request.

Changed files:
backend/app/modules/identity/memberships.py, backend/app/api/services.py
backend/tests/integration/{conftest,test_sign_in}.py, backend/tests/unit/test_identity.py
docs/TASK_BOARD.md, this report

Tests:
The stand-in directory is gone; integration tests create rows and use the real function. Added:
invited or disabled membership refused; stylist without a record refused; a disabled or invited
membership, or a removed stylist record, stops the next request. One test wraps the real directory to force a
tenant mismatch, which the database itself prevents. Removed the NoMemberships unit test.
Karthik's two edits in my test files are accepted.

Branch and commit:
feat/S2-07-memberships. The commit that contains this report. Not pushed, not merged.

Commands and counts (from backend/, .venv, local PostgreSQL):
python -m pytest -q                    before any change: 584 passed
python -m pytest -q tests/integration  tests written, before the code: test_sign_in.py failed to
                                       import DatabaseMemberships; with it ignored, 36 passed,
                                       5 errors (staff sign-in 401)
python -m pytest -q                    after: 589 passed, 0 failed, 1 warning (httpx deprecation)
python -m pip check                    clean

Build result:
No build step. No new package. No linter or type checker is configured.

Acceptance criteria check:
Owners and stylists sign in: yes, through the API. Sign-in role reads only what it needs and
salon table isolation: Karthik's database tests, in the same run.

Open issues and dependencies:
Karthik's open issues and Arjun's review notes stand (invitation acceptance, owner membership
creation, deactivating a stylist). The frontend apps were not run against this backend.

Review request:
Arjun, please review S2-07 on feat/S2-07-memberships.
```

## Surya, S2-06 (local Docker setup)

```
Developer / task ID:
Surya, S2-06. Status: SUBMITTED_FOR_REVIEW.

Implementation summary:
`python docker/make_env.py` once, then `docker compose up --build -d`: PostGIS on
127.0.0.1:55433, bootstrap and migrations, backend 8000, web 3000, admin 3001. Its own volume;
socalled-postgres was not touched. Super Admin creation: `docker compose run --rm operator`.

Changed files:
docker-compose.yml, docker/make_env.py, .env.example, backend/{Dockerfile,.dockerignore},
frontend/{Dockerfile,.dockerignore}, docs/TASK_BOARD.md, this report

Branch and commit:
feat/S2-06-docker. The commit that contains this report. Not pushed, not merged.

Checks run (Docker 29.5.3, Compose 5.1.4, Windows 11):
docker compose config -q and up --build -d: OK. All four services healthy, migrate exit 0,
alembic_version 0004.
HTTP: /health/live 200, /health/ready 200, web / and /login 200, admin /robots.txt 200,
admin / 404 (by design).
Sign-in (headless Chromium through the admin app): operator created the Super Admin and then
reset it, sign-in with TOTP reached /dashboard, /api/v1/session 200 (SUPER_ADMIN, mfa true),
sign-out, old token 401.
down then up: ready again, the account was still there. No .env file in the backend image.
Afterwards `docker compose down -v` (only the volume this run created) and the generated .env
was deleted. The socalled-backend and socalled-frontend images remain.

Unit tests: not run; no application code changed.

Open issues:
1. Local development only. The apps run `next dev`, because a production build refuses an
   HTTP backend; a change in source needs a rebuild.
2. `next dev` logs request paths, so `docker compose logs admin` can show the secret admin
   entry path.
3. Only Super Admin sign-in was exercised. Web, customer, owner and stylist sign-in were not
   run in the stack (no command creates those accounts).
4. Keep .env while the database volume exists: new values do not match an old volume.
5. docker/make_env.py and .env.example are beyond the files listed for the task.

Review request:
Arjun, please review S2-06 on feat/S2-06-docker.
```

## Vikram, S2-08 (Sprint 2 exit check)

```
Developer / task ID:
Vikram, S2-08. Status: SUBMITTED_FOR_REVIEW.

Implementation summary:
- backend/app/seed.py: two salons (owner and stylist each) and one customer, through the database
  administrator login; no grant changed; refuses unless APP_ENV is development or test.
- docs/sprints/sprint-02/QA_HANDOVER.md for Codex.
No other application, Docker or frontend file changed.

Changed files:
backend/app/seed.py, backend/tests/integration/test_seed.py (new), QA_HANDOVER.md (new), this report

Branch and commit:
feat/S2-08-exit-check. The commit that contains this report. Not pushed, not merged.

Run and results:
- python -m pytest -q (native PostgreSQL): 599 passed, 0 failed, 1 warning (httpx deprecation).
- docker compose up --build -d: all services started, /health/ready 200.
- Seed and create-super-admin in the stack: worked; seed without APP_ENV refused.
- Headless Chromium through web and admin apps (throwaway script, not committed): 46 of 46 passed:
  sign-in, sign-out and token refusal for customer, two owners, two stylists and Super Admin;
  admin refused without a code, with a wrong code and with a used code.
  Two earlier runs had one failure each: my script omitted the admin key; then the admin rate
  limit blocked the second run (expected behaviour), so I cleared the counters.
- As salon_tenant in the seeded database, each salon sees only its own tenant, members and stylist.
- Stack stopped with down -v; its volume and the .env I made are removed.

Exit criterion:
Met: every role signs in; admin refused without a code; the five routes have access rules; two
tenants isolated (database level: no endpoint returns salon data yet).

Open issues:
- admin `next dev` log prints the private entry address (Ananya's app). Local development only.
- Signed-out visitors to portal pages get 404, not a sign-in page. Rate limit shows "Sign in failed.".
- Incident: before noticing that sprint02/backend/.env points at port 55432, I ran test_seed.py
  once against the socalled-postgres container. It created and dropped socalled_test there and
  bootstrap re-applied the login role passwords from that .env. socalled_dev data not written.

Review request:
Arjun, please review S2-08 on feat/S2-08-exit-check.
```
