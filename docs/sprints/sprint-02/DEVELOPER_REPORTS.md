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
