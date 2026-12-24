# Cloud Development Setup

This guide covers connecting a cloud Claude session (or fresh Linux machine) to the
shared Supabase database so all agents can run integration tests and migrations.

## Prerequisites

- Supabase project already provisioned (host: `db.yiaymrmmxxnartileqok.supabase.co`)
- Repository cloned and `setup.sh` already run (installs Python 3.13, Node 20, pnpm 10, deps)

---

## Step 1 — Create backend/.env

Copy the example and fill in your real values. **Never commit this file.**

```bash
cp backend/.env.example backend/.env
```

Minimum required variables:

```
DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@db.yiaymrmmxxnartileqok.supabase.co:5432/postgres
ADMIN_DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@db.yiaymrmmxxnartileqok.supabase.co:5432/postgres
MIGRATION_DATABASE_URL=postgresql://postgres:[YOUR-PASSWORD]@db.yiaymrmmxxnartileqok.supabase.co:5432/postgres
MFA_ENCRYPTION_KEY=<run: python -c "import secrets; print(secrets.token_urlsafe(32))">
RATE_LIMIT_HMAC_KEY=<run: python -c "import secrets; print(secrets.token_urlsafe(32))">
BFF_KEY_WEB=<run: python -c "import secrets; print(secrets.token_urlsafe(32))">
BFF_KEY_ADMIN=<run: python -c "import secrets; print(secrets.token_urlsafe(32))">
```

> `WORKER_DATABASE_URL` and `OPERATOR_DATABASE_URL` are filled in after Step 2.

---

## Step 2 — Bootstrap the database

Creates the PostgreSQL roles (`salon_admin`, `salon_tenant`, `salon_stylist`,
`salon_worker`, `salon_operator`) and the initial schema.

```bash
cd backend
source .venv/bin/activate   # Linux/Mac
# or: .\.venv\Scripts\activate  # Windows

python -m app.db.bootstrap
```

The script prints connection strings for each role. Copy the `WORKER_DATABASE_URL`
and `OPERATOR_DATABASE_URL` values into `backend/.env`.

---

## Step 3 — Run all migrations

```bash
cd backend
alembic upgrade head
```

This runs migrations 0001 through 0009 (through the Phase 4 booking tables).
Verify with:

```bash
alembic current
```

Expected output: `0009_stylist_day_off (head)`

---

## Step 4 — Verify the backend starts

```bash
uvicorn app.main:app --reload
```

Open `http://localhost:8000/docs` — you should see the FastAPI swagger UI with
all booking routes listed.

---

## Step 5 — Frontend env

```bash
cp frontend/apps/web/.env.example frontend/apps/web/.env.local
cp frontend/apps/admin/.env.example frontend/apps/admin/.env.local
```

Edit `frontend/apps/web/.env.local`:

```
NEXT_PUBLIC_API_URL=http://localhost:8000
BFF_KEY=<same value as BFF_KEY_WEB in backend/.env>
```

---

## Step 6 — Run tests

```bash
# Backend unit tests (no DB needed)
cd backend && pytest tests/unit

# Backend database and integration tests: one command, in a throw-away container (needs Docker)
bash backend/scripts/run-db-tests.sh

# Frontend e2e
cd frontend && corepack pnpm exec playwright test
```

**Do not run `pytest tests/db tests/integration` with the `backend/.env` of this setup.** Those tests log in with the administrator account of the server the `.env` names, create and set the passwords of the login roles, and create and drop `socalled_test` and `socalled_test_migrations`. Against the Supabase project that is the shared development database. `run-db-tests.sh` starts its own PostgreSQL on `127.0.0.1:55432` and refuses to run against any other address; see [DB_TEST_PLAN.md](DB_TEST_PLAN.md#running).

---

## Notes for cloud agents

- Each cloud session gets its own environment — no port conflicts with local.
- All agents share the same Supabase DB, so run migrations once; do not re-bootstrap.
- Use `APP_ENV=test` for test runs to avoid polluting production data.
- Never print, log or commit `.env` contents, passwords or tokens.
