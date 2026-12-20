# Sprint 4 QA Brief — Online Booking

**To:** Divya (independent QA)
**From:** Arjun (Team Lead)
**Date:** 2026-12-20
**Branch:** `development` (commit `7a9ddf9`)
**Status:** All development tasks complete — ready for independent QA gate

---

## Sprint goal

A customer can register, verify their email, browse available slots, hold and confirm a
booking, reschedule, and cancel. Salon owners and stylists see confirmed bookings. The
booking engine enforces all rules in D-018.

---

## Acceptance criteria to verify

| # | Criterion |
|---|---|
| AC-1 | Register, verify email, and sign in as a customer |
| AC-2 | Browse available slots for a service and stylist |
| AC-3 | Hold a slot (expires in 120 s), confirm it, receive a confirmation email |
| AC-4 | Reschedule: same services keep the original price; changed services use current prices; may change stylist |
| AC-5 | Cancel at least 2 hours ahead; customer receives a cancellation email |
| AC-6 | A customer cannot hold overlapping bookings (D-018 rule 1) |
| AC-7 | At most 5 upcoming bookings per customer (D-018 rule 4) |
| AC-8 | Stylist can add a single day off; that day shows no availability |
| AC-9 | 50 concurrent hold attempts give exactly 1 success and 49 × 409 |
| AC-10 | All booking routes enforce tenant isolation and customer-scoped access |
| AC-11 | No secrets in the repository (Gitleaks) |
| AC-12 | `BOOKING_ENABLED=true` end-to-end Playwright test passes |

---

## Test commands

Run from the repo root on `development` at the current HEAD. Use a dedicated disposable
PostgreSQL instance (do **not** use `socalled_dev`).

### Backend setup
```bash
cd backend
python -m app.db.bootstrap
alembic upgrade head       # expect head: 0009_stylist_days_off
alembic current            # verify
source .venv/bin/activate
uvicorn app.main:app --reload &
curl -s http://localhost:8000/health   # expect {"status":"ok"}
```

### Backend lint
```bash
cd backend
ruff check .
```

### Backend unit + integration tests
```bash
cd backend
pytest -q                              # full suite
pytest tests/unit -q                   # unit only (no DB)
pytest tests/db -q                     # DB tests (needs PostgreSQL)
pytest tests/integration -q            # integration tests
```

### Booking-specific tests (critical — run separately)
```bash
cd backend
# Concurrent holds (AC-9)
pytest tests/integration/test_booking_holds.py -v

# Availability + tenant scope (AC-10)
pytest tests/integration/test_booking_availability.py -v

# Reschedule pricing (AC-4)
pytest tests/integration/test_reschedule_pricing.py -v

# Cancel + limits (AC-5, AC-7)
pytest tests/integration/test_booking_cancel.py -v

# T2 registration race (AC-1)
pytest tests/db/test_customer_registration.py -v
```

### Secret scan
```bash
python scripts/gitleaks.py
```

### Frontend
```bash
cd frontend
corepack pnpm typecheck
corepack pnpm test                            # Vitest unit tests
corepack pnpm build                           # production build
```

### Frontend e2e (mock backend)
```bash
cd frontend
corepack pnpm exec playwright test            # all Playwright specs
```

### Booking e2e (requires real stack with BOOKING_ENABLED=true)
```bash
cd frontend
BOOKING_ENABLED=true corepack pnpm exec playwright test e2e/booking.spec.ts -v
```

---

## Open items to note (not blocking QA, but record as NOT RUN if skipped)

| # | Item |
|---|---|
| B1 | T3/T4 DB integration tests (I1–I10, `tests/db/test_booking_availability.py`) — previously blocked by auto-mode classifier; run manually here |
| B2 | Email provider + sender domain not chosen — verification emails cannot go live; use the local file worker (`EMAIL_BACKEND=file`) for QA |
| B3 | Hosting not chosen — per-IP rate limits use a placeholder client IP in tests |
| B4 | Stylist portal phone read (D-020 side effect) — Meera to confirm separately |

---

## Prior sprint QA pattern

See `docs/sprints/sprint-03/QA_REPORT.md` for the format expected.
Record: command, actual result (pass/fail/not run), and any defects found.
Findings go in a new `docs/sprints/sprint-04/BUG_REPORT.md`.

**Definition of done (AGENTS.md §8):**
- All acceptance criteria satisfied or failure explained
- Unit, integration and booking tests all pass (or failures root-caused)
- Build, lint and typecheck clean
- Gitleaks: 0 findings
- Playwright e2e: all pass (environmental failures noted separately)
- No unapproved architecture changes or exposed secrets found
- Product Owner approval required before merge to `uat` or `main`
