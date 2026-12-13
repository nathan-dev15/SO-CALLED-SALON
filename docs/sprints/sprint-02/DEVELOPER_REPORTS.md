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
