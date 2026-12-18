# SO-CALLED SALON — Claude Code guide

## What this project is

A multi-tenant salon SaaS. Salon owners register, add stylists and services, and publish a public listing. Customers browse salons, book appointments online, reschedule and cancel. A platform admin approves salons and manages the platform.

## Team roles (see AGENTS.md for full details)

| Role | Responsibility |
|---|---|
| Team Lead (Arjun) | Coordinates, plans, reviews — that is you unless assigned another role |
| Vikram | Backend routes and business logic |
| Karthik | Database migrations, row-level security |
| Surya | Integrations, booking engine, emails |
| Priya | Shared UI, marketplace, booking wizard |
| Meera | Owner and stylist portals |
| Ananya | Customer flows, admin screens, security |

Read `AGENTS.md` for the full startup prompt, architecture rules, task workflow and QA gates.

## Repository layout

```
SoCalledSalon/
  backend/          FastAPI app, Alembic migrations, pytest tests
  frontend/         Next.js monorepo (pnpm)
    apps/web        Customer and owner portal (port 3000)
    apps/admin      Platform admin (port 3001)
    packages/ui     Shared components
  docs/             Architecture, decisions, sprint plans, QA reports
  setup.sh          Fresh Linux machine setup script
```

## Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy, Alembic |
| Database | PostgreSQL 16+ with PostGIS, row-level security |
| Frontend | Next.js 15, TypeScript, pnpm 10 monorepo |
| Testing | pytest, Vitest, Playwright, axe-core, Ruff, Gitleaks |

## Run commands

```bash
# Backend (from backend/)
source .venv/bin/activate
uvicorn app.main:app --reload          # API on http://localhost:8000

# Frontend (from frontend/)
corepack pnpm dev                      # web on :3000, admin on :3001

# Database bootstrap (first time only)
cd backend && python -m app.db.bootstrap
alembic upgrade head
```

## Test commands

```bash
# Backend (from backend/, venv active)
pytest                                 # all tests
pytest tests/unit                     # unit only (no database needed)
pytest tests/db                       # database tests (needs PostgreSQL)
ruff check .                          # linting

# Frontend (from frontend/)
corepack pnpm test                    # Vitest unit tests
corepack pnpm exec playwright test    # browser e2e tests
corepack pnpm typecheck               # TypeScript check
corepack pnpm build                   # production build

# Secret scan (from repo root)
python scripts/gitleaks.py
```

## Environment variables

Copy `backend/.env.example` to `backend/.env` and fill in real values.
Copy `frontend/apps/web/.env.example` to `frontend/apps/web/.env.local`.
Copy `frontend/apps/admin/.env.example` to `frontend/apps/admin/.env.local`.

**Never commit `.env` files.** They are git-ignored. See `.env.example` for all variable names.

Key variables:
- `DATABASE_URL` — PostgreSQL connection string for the API
- `MFA_ENCRYPTION_KEY` — 32 random bytes, base64url (generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`)
- `RATE_LIMIT_HMAC_KEY` — at least 32 characters
- `BFF_KEY_WEB`, `BFF_KEY_ADMIN` — backend-for-frontend shared secrets

## Coding rules

1. **Backend:** follow `CODING_STANDARDS.md` and `AGENTS.md` section 6. All routes declare an explicit role (`allow(Role.X)` or `public`). Never bypass row-level security.
2. **Frontend:** TypeScript strict mode. No `any`. Zod schemas for all API shapes.
3. **Tests:** every new route needs tests for success, 401, 403, and another customer's id. Run `ruff check .` and the full test suite before committing.
4. **Secrets:** never print, log or commit `.env` values, tokens, invitation links or MFA secrets.
5. **Git:** small commits. Commit messages in `type(scope): description` format. Trailer: `Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>`.
6. **Branches:** work on task branches off `development` (see "Current phase" below for why — `sprint/04-booking` can't be branched from as-is). Never commit directly to `development`, `uat` or `main`. Every merge into those branches needs the Product Owner's approval.
7. **Database:** migrations are forward-only after release. Never edit a pushed migration. Booking migrations start at 0007.
8. **Ports:** backend 8000, web 3000, admin 3001, test DB 55432–55436. Never touch `socalled_dev`.

## Branch rules (BRANCHING.md)

- `main` = production, never touch directly
- `uat` = pre-production, needs Product Owner approval to merge
- `development` = integration, needs Product Owner approval to merge
- `sprint/04-booking` = named as the sprint branch, but see "Current phase" below — it's stale, not current
- Task branches: `feat/`, `fix/`, `chore/` off `development` (not off `sprint/04-booking`)

## Current phase

**Phase 4 — Online Booking** is merged into `development` (Product Owner approved
2026-12-17, commit `a62f0b4`). `sprint/04-booking` can't be branched from or merged as-is:
it forked before `development`'s migrations were renumbered, so its own booking migration
(`0005_booking.py`) collides with `development`'s (`0007_booking.py`) — this isn't just a
branch that fell behind, it's an abandoned, diverged line (confirmed at the commit level:
`git merge-base origin/sprint/04-booking origin/development` lands at the Sprint-2 merge,
well before Phase 4 started). Task branches for Phase-4 fixes and follow-ups go off
`development` directly, same as any other branch (never commit to `development` itself without
Product Owner approval).
`docs/sprints/sprint-04/TASK_QUEUE.md` has an unresolved merge-conflict block and references
the old `sprint/04-booking` workflow; a fix for both is pending Product Owner review on
`docs/S4-task-queue-conflict-resolve`.
See `docs/sprints/sprint-04/SPRINT_PLAN.md` and `TASK_QUEUE.md`.

## Cloud setup

Run `bash setup.sh` on a fresh Ubuntu 22.04/24.04 machine.
You need a PostgreSQL 16+ database with PostGIS. Free options:
- **Supabase** (free tier, has PostGIS built in) — recommended
- **Render** PostgreSQL free tier

Set `DATABASE_URL` and the other variables in `backend/.env` before running bootstrap.
