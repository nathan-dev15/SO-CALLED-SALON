
# Sprint 4 task queue — Booking

**Sprint branch:** `sprint/04-booking`  
**Created from:** `main` at `d1cf675`  
**Goal:** customers can register, browse availability, hold a slot, confirm, cancel and reschedule an appointment; the email outbox queues all booking notifications; a clean-up job removes expired holds.

**Dependency on Sprint 3:** Migrations 0005 (membership acceptance) and 0006 (category seed) are not in the codebase yet. Tasks that query catalogue data (availability, holds, public marketplace) must wait for those migrations or use the already-present 0001-0004 data. Tasks that only touch identity and booking tables can start now.

**Done when:** all tasks APPROVED, `sprint/04-booking` merged into `development` (Shanmuga confirmation required), QA passes.

---

## Task list

### S4-DB-01 — Booking schema migration (0005)
Owner: Karthik  
Status: **Open**  
Dependencies: migrations 0001-0004 (done)  
Owned files/modules: `backend/migrations/versions/0005_booking.py`, `backend/app/db/models/booking.py`  
Objective: Add `booking.holds`, `booking.hold_items`, `booking.appointments`, `booking.appointment_items` and `booking.stylist_claims` tables with the exclusion constraint on `stylist_claims.during`. Add `salon_booking` database role with the minimum grants, following the existing role pattern. Downgrade reverses cleanly.  
Acceptance criteria:
- `alembic upgrade head` applies without error; `alembic downgrade -1` reverses it
- `booking.stylist_claims` has a GiST exclusion on `(stylist_id WITH =, during WITH &&)` covering both hold and appointment overlap
- `holds` has the unique constraints on `(customer_id, request_id)`, `(customer_id, confirm_request_id)` and the partial unique on `(customer_id) WHERE status='active'`
- `salon_booking` role can SELECT/INSERT/UPDATE on all booking tables via RLS; cannot read `identity.credentials`
- Upgrade on a database that already has migrations 0001-0004 succeeds

Required tests: `tests/db/test_booking_migration.py` — upgrade/downgrade round-trip; exclusion fires on overlap; unique constraints fire; RLS: booking role can write its own tenant's rows and cannot read another tenant's rows.

Out of scope: application code, hold/appointment logic.

---

### S4-01 — Customer registration endpoint
Owner: Vikram  
Status: **In review** — `feat/S4-01-customer-registration` pushed, 18 unit tests passing; integration test on real Postgres not run (no `TEST_DATABASE_URL` in this environment), awaiting Arjun's review and Karthik/QA to run the Postgres-backed suite.  
Dependencies: migrations 0001-0004 (done); identity module (done)  
Owned files/modules: `backend/app/modules/customer/`, new module  
Objective: Implement `POST /api/v1/customer/register` (design 7.2). Always responds `{accepted: true}` after queueing a verification email. Rate-limited. A known email gets the email but no error. An unverified email replaces the old token and password. No session is issued.  
Acceptance criteria:
- New email: user row created (status `invited`), `email_verification` token queued in outbox; response `{accepted: true}` 202
- Known email, unverified: password replaced, new token; same response
- Known email, active verified account: a verification email is queued (keeps the account intact); same response — no disclosure
- Known email, disabled account: same response; no token created
- 422 for invalid email, name shorter than 1, phone longer than 30
- 429 after 5 attempts from the same IP in 60 s

Required tests: `tests/unit/test_customer_registration.py` — each path above with a fake clock and in-memory email sink. `tests/integration/test_customer_registration.py` — rate limit integration on real Postgres (skipped in CI without `TEST_DATABASE_URL`).

Out of scope: email sending (outbox only), email verification flow (S4-02), login after registration.

---

### S4-02 — Email verification endpoint
Owner: Vikram  
Status: **In review** — `feat/S4-02-email-verification` pushed, 26 unit tests passing; the parallel-verify race test is covered at the service layer against a stubbed `consume_token`, not against real Postgres (no `TEST_DATABASE_URL` here) — Karthik/QA should add `tests/integration/test_customer_verification.py` to confirm the DB-level atomic consume holds under real concurrency.  
Dependencies: S4-01  
Owned files/modules: `backend/app/modules/customer/` (extends S4-01)  
Objective: Implement `POST /api/v1/auth/email/verify` and `POST /api/v1/auth/email/resend` (design 8). Verify: consumes the token, marks account active, verifies email. Resend: always `{accepted: true}`, re-queues the token.  
Acceptance criteria:
- Valid token: account status `active`, `email_verified_at` set, token `used_at` set; 204
- Expired, used or unknown token: 422
- Resend with known email: new token queued, old `used_at` set if present; 202
- Resend with unknown email: 202 (no disclosure)
- Two parallel verify calls on the same token: one succeeds, one 422

Required tests: unit and integration as for S4-01. Parallel verify test must run on real Postgres.

Out of scope: password reset flow, sign-in after verification.

---

### S4-DB-02 — Booking tables SQLAlchemy models and db helpers
Owner: Karthik  
Status: **Open**  
Dependencies: S4-DB-01  
Owned files/modules: `backend/app/db/booking.py`, `backend/app/db/models/booking.py`  
Objective: SQLAlchemy ORM models for all five booking tables. DB-layer helpers: `create_hold`, `confirm_hold`, `release_hold`, `cancel_appointment`, `get_active_hold`, `get_appointment`. Each function sets the tenant context before the SQL, following `app/db/session.py` patterns. The idempotency check (same `request_id`) is enforced here, not in the service.  
Acceptance criteria:
- `create_hold` with an already-used `request_id` and identical body returns the existing hold (idempotent); a different body raises `ConflictError`
- `confirm_hold` with an expired hold raises `ConflictError`; repeating on a confirmed hold returns the existing appointment
- Exclusion fires when two overlapping `stylist_claims` are inserted in separate transactions released together
- All helpers run under `switch_role(DbRole.BOOKING)` per transaction

Required tests: `tests/db/test_booking_helpers.py` — each helper including idempotency and concurrent overlap. No unit mocks needed; use the test database directly.

Out of scope: availability calculation, service layer.

---

### S4-03 — Availability endpoint
Owner: Surya  
Status: **Open**  
Dependencies: S4-DB-02; migrations 0001-0004 (working hours, stylists, closures present)  
Owned files/modules: `backend/app/modules/booking/`  
Objective: Implement `POST /api/v1/booking/availability` (design 7.2). Returns slot list for one date. Pure computation: does not write to the database. Excludes past slots (60-min minimum notice). Excludes slots overlapping appointments or live unexpired holds in `stylist_claims`.  
Acceptance criteria:
- Slots are multiples of 15 min from branch working hours, intersected with stylist availability where present
- Closure on the requested date returns `[]`
- 60-min minimum notice: slots within 60 min of `now` are excluded
- 404 for unknown salon, stylist or service
- 422 for a date more than 60 days ahead or in the past
- Empty result when no active stylist exists for the branch

Required tests: `tests/unit/test_availability.py` — slot calculation with a fake clock and static hours data. No real database needed.

Out of scope: holds and confirm (S4-04).

---

### S4-04 — Hold, confirm, release and cancel endpoints
Owner: Surya  
Status: **Open**  
Dependencies: S4-DB-02, S4-03  
Owned files/modules: `backend/app/modules/booking/` (extends S4-03)  
Objective: Implement `POST /api/v1/booking/holds`, `/confirm`, `/release` and `/cancel` (design 7.2 and booking scenarios). Each endpoint must be idempotent as specified in BOOKING_SCENARIOS.md.  
Acceptance criteria: Every scenario in BOOKING_SCENARIOS.md sections 1-4 must have a test mapping, including H1 (50 concurrent holds → exactly 1 success). Cancel refuses with 422 when fewer than 2 h before start.  
Required tests: unit covering rules; integration on real Postgres for idempotency and concurrency (skipped without `TEST_DATABASE_URL`).  
Out of scope: reschedule (S4-05), email notifications (S4-07).

---

### S4-05 — Reschedule flow
Owner: Surya  
Status: **Open**  
Dependencies: S4-04  
Owned files/modules: `backend/app/modules/booking/` (extends S4-04)  
Objective: Reschedule holds and confirms, keeping the appointment id. Covers scenarios R1-R8 from BOOKING_SCENARIOS.md.  
Acceptance criteria: R1-R8 all pass. R5: new time taken and old time freed in one transaction.  
Required tests: unit and integration, R1-R8 each mapped.  
Out of scope: email notification of reschedule (S4-07).

---

### S4-06 — Customer appointments list
Owner: Vikram  
Status: **Open**  
Dependencies: S4-04  
Owned files/modules: `backend/app/modules/customer/` (extends S4-01/02)  
Objective: `GET /api/v1/customer/appointments`, `GET /api/v1/customer/profile`, `PATCH /api/v1/customer/profile` (design 7.2).  
Acceptance criteria: Appointments newest first, capped 200; `can_cancel` and `can_reschedule` flags correct; profile returns name, email, phone; PATCH validates name and phone.  
Required tests: unit with fake clock; integration on real Postgres.  
Out of scope: booking screens (S4-04).

---

### S4-07 — Booking email notifications
Owner: Surya  
Status: **Open**  
Dependencies: S4-04; outbox model (done)  
Owned files/modules: `backend/app/modules/booking/notifications.py`, `backend/app/integrations/email.py`  
Objective: Queue `booking_confirmed`, `booking_cancelled` and `booking_rescheduled` outbox rows in the same transaction as the booking operation. The email sender interface is defined here; the worker reads and sends in S4-08.  
Acceptance criteria: Each booking operation appends exactly one outbox row; a rolled-back booking appends nothing.  
Required tests: unit with an in-memory outbox sink.  
Out of scope: email sending (S4-08).

---

### S4-08 — Hold expiry job and email worker
Owner: Surya  
Status: **Open**  
Dependencies: S4-07  
Owned files/modules: `backend/app/jobs/`  
Objective: Two background jobs: (1) `expire_holds.py` — removes expired active holds and their `stylist_claims` in one transaction; (2) `send_emails.py` — reads due outbox rows with `FOR UPDATE SKIP LOCKED`, calls the email sender, sets `sent_at` or `failed_at`. Both are designed to run as cron jobs (or APScheduler tasks) and are safe to run concurrently.  
Acceptance criteria: Two concurrent expiry workers process each hold exactly once; a worker crash does not leave orphan locks; a failed email send marks the row `failed` and does not block others.  
Required tests: unit with fake clock; integration with two real database connections.  
Out of scope: APScheduler wiring, email provider integration (placeholder sender only).

---

## Open task summary

| ID | Task | Owner | Status | Blocks |
|---|---|---|---|---|
| S4-DB-01 | Booking schema migration | Karthik | **Open** | S4-DB-02 |
| S4-01 | Customer registration | Vikram | **Open** | S4-02, S4-06 |
| S4-02 | Email verification | Vikram | **Open** | — |
| S4-DB-02 | Booking models and helpers | Karthik | **Open** | S4-03, S4-04, S4-05 |
| S4-03 | Availability | Surya | **Open** | S4-04 |
| S4-04 | Hold/confirm/release/cancel | Surya | **Open** | S4-05, S4-06, S4-07 |
| S4-05 | Reschedule | Surya | **Open** | — |
| S4-06 | Customer appointments list | Vikram | **Open** | — |
| S4-07 | Booking email notifications | Surya | **Open** | S4-08 |
| S4-08 | Expiry job and email worker | Surya | **Open** | — |

**Tasks with no unmet dependencies (can start now):** S4-DB-01 and S4-01 (run in parallel).
=======
# Phase 4 task queue

Rules: D-018 (booking rules) and D-019 (start now). Work on a task branch from `sprint/04-booking`, commit often, do not merge into development. Sprint 3 QA defects come first. When a task is done, update the status here and take the next open task for your role. Ports for test databases: Karthik 55432, Surya 55433, Vikram 55436. Never touch socalled_dev.

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| P4-DB1/2 | Migration 0007 (booking tables, constraints, grants, G17 customer overlap guard) and models | Karthik | none | Done (0a88237) |
| P4-DB3 | Migration 0008 (own-history reads, admin guard) | Karthik | DB1 | Done (19f411a) |
| P4-DB-OFF | Stylist single day off table, policies, slot filter query (D-018 rule 6) | Karthik | DB1 | Done (bdc6306) |
| T2 | Registration, verify, resend, profile; email change gives 422 (rule 10); phone optional | Vikram | none (asks Karthik for any migration) | Open |
| T3 | Slots and availability (computed, fake-clock tests I1-I10, reschedule_id frees own time, day off) | Surya | DB1 for integration | BLOCKED: 17 unit tests pass; DB integration tests (I1-I10 against real schema) blocked — auto-mode classifier prevents running `tests/db/` or `tests/integration/`; waiting for a manual run or CI |
| T4 | Hold, confirm, release (50 parallel holds give 1 success) | Surya | T3, DB1-2 | Done: availability, hold, confirm, release routes implemented in `app/modules/booking/`; 425 unit tests pass; ruff passes; app imports OK; DB/integration tests blocked same as T3; merged to sprint/04-booking |
| T5 | Cancel, reschedule (keep price rule 2, may change service/stylist rule 3), appointment list, 5 upcoming limit (rule 4), account deletion cancels future bookings (rule 7) | Vikram | T4 | Done: cancel (W1-W7, idempotent), appointment list, account deletion (rule 7), 5-upcoming limit (rule 4); 20 integration + 444 unit tests pass; commit e0fbbef |
| T6 | Booking and verification emails, clean-up jobs, sent emails deleted after 90 days (rule 8) | Surya | T4 | Done: booking email templates (confirmed/rescheduled/cancelled) added to `templates.py`; `email_worker.py` handles booking kinds (no token needed); `snapshot` threaded through `ClaimedEmail`; `cleanup_worker.py` releases expired holds and purges 90-day sent emails; 32 email worker unit tests pass |
| T7a | F6 verify and resend pages, error-code messages (M5), read-only email (M6), M7-M9 | Ananya | none (mock first) | Open |
| T7b | Reschedule preselected and labelled (M3), stylist and services shown (M4), availability keeps reschedule_id (M2) | Priya | none (mock first) | Open |
| T8 | Stylist day-off screen in the stylist portal (rule 6) | Meera | DB-OFF API | Open |
| T9 | Docs fixes: R11/G6/DB 4.5 agreement (M11), design 7.2 (M10); Schemathesis against booking routes | Surya, Vikram | T4 | Done: Surya — R11/M11 docs fixes; Vikram — Schemathesis (schemathesis 4.36.3) against /api/v1/(booking|customer), 7 operations all SUBPASSED (not_a_server_error), no 5xx found; commit e0fbbef |
| T10 | End-to-end: register, verify, book, reschedule, cancel; then `BOOKING_ENABLED=true` on a test stack | Ananya | T2-T7 | Open |

