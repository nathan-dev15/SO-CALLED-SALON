# Sprint 1 task list

## Foundation

| ID | Task | Developer | Pri | Depends | Size | Acceptance criteria | Required tests | Files |
|---|---|---|---|---|---|---|---|---|
| F-01 | Git baseline | Arjun | P0 | Approval | S | Repository with baseline commit on `main`; `.env*` (except examples) and `.claude/worktrees/` ignored; integration branch created | Ignore rules checked | `.gitignore` |
| F-02 | Fix the build (SEC-01) | Priya | P0 | F-01 | S | Clean install, type check and build pass for both apps, also with `corepack pnpm` only | typecheck, build | `frontend/packages/ui/package.json`, `frontend/package.json` |
| F-03 | Lockfile (SEC-10) | Priya | P0 | F-02 | S | Lockfile committed; frozen install succeeds | frozen install | `frontend/pnpm-lock.yaml` |
| F-04 | Unit test setup (SEC-11) | Priya | P0 | F-02 | M | `pnpm test` runs, including component tests; first tests cover entry token, role refusal and response parsing; Playwright installed for S1-09; lockfile updated; free tooling | the new suite | `frontend/` config, first tests |
| F-05 | Backend recovery or replacement | Shanmuga, Arjun | P0 | | | Source in `backend/`, or replacement approved in the decision log | | `backend/` |

F-04 is the only task that adds test files in other owners' areas, before their work starts.

## Sprint 1

| ID | Task | Developer | Pri | Depends | Size | Acceptance criteria | Required tests | Files |
|---|---|---|---|---|---|---|---|---|
| S1-01 | Backend API design | Vikram | P0 | D-009 | L | Every frontend request covered; auth, permissions, tenant rules and endpoints defined; open points listed; approved by Shanmuga | Review only | `docs/BACKEND_API_DESIGN.md` |
| S1-02 | Database design and test plan | Karthik | P0 | D-009 | L | Tables, isolation, no-double-booking rules and tests defined; approved by Shanmuga | Review only | `docs/DATABASE_DESIGN.md` |
| S1-03 | Booking failure scenarios | Surya | P0 | Approval | M | Timeouts, retries, expiry, double submit, cancel and reschedule cases with expected behaviour; open rules listed | Review only | `docs/BOOKING_SCENARIOS.md` |
| S1-04 | Bad records do not hide all salons (SEC-08) | Priya | P1 | F-04 | M | One invalid record is skipped and logged; others still render and can be booked | Unit | `apps/web/features/marketplace/` |
| S1-05 | Management validation (SEC-04, 05, 09) | Meera | P1 | F-04, S1-07 | L | Staff role from a fixed list; action arguments validated; no "Add record" on profiles; weekday and end-after-start checked | Unit | `apps/web/features/management/` |
| S1-06 | Sign-in and admin hardening (SEC-05 admin, 06, 12, 14, 17 sign-out) | Ananya | P0 | F-04 | M | Admin sign-in without a six-digit code is rejected before the backend; non-string entry handled; account pages authorize themselves; admin sign-out does not land on 404; admin action arguments validated | Unit | `apps/admin/`, `apps/web/app/account/` |
| S1-07 | Forms keep values after an error (audit B6) | Priya | P1 | F-04 | S | Typed values survive a failed save; a field can offer a fixed list of options; existing forms in both apps unchanged | Component | `packages/ui/` |
| S1-08 | Security headers (SEC-07) | Ananya | P1 | F-02 | M | CSP, HSTS in production and Permissions-Policy on both apps; no console violations | Header check | both `next.config.ts` |
| S1-09 | End-to-end smoke tests | Ananya | P1 | F-04 | M | Mock-backed: discovery, sign-in per role, wrong-role refusal, booking hold, admin refusal, no admin links | Playwright | `frontend/e2e/` |
| S1-10 | Booking date validation (SEC-16) | Ananya | P2 | F-04 | S | Impossible and past dates (India time) are rejected before the backend | Unit | `apps/web/features/booking/` |

Paths under `apps/` and `packages/` are inside `frontend/`. S1-05 and S1-06 change matching copies of the same files, so Meera and Ananya agree the validation rule first.

## Start notes

Checked against the code on 2026-12-13.

| Developer | Order | Where to start |
|---|---|---|
| Priya | F-02, F-03, F-04, S1-07, S1-04 | `RecordEditor` in `packages/ui/management.tsx` only renders text-style inputs; S1-07 adds the option list that Meera needs |
| Meera | S1-05 | `features/management/config.ts` (staff `role` and working-hours `day` are free text) and `page.tsx` (the add form is shown on every editable module, including salon profile) |
| Ananya | S1-06, S1-08, S1-09, S1-10 | `apps/admin/lib/actions.ts`, `lib/entry.ts`, `features/management/actions.ts`; `apps/web/app/account/`; both `next.config.ts`; `features/booking/model.ts` |

S1-01 and S1-02 design the replacement backend. S1-03 (Surya) follows them. No backend code until the design is approved.

Each developer works on `feat/<task-id>-short-name`, runs unit tests, and reports in [DEVELOPER_REPORTS.md](DEVELOPER_REPORTS.md). QA runs once, after all tasks are approved.

## QA fixes (Codex verdict FAIL on b3f1b7a)

| ID | Task | Developer | Pri | Acceptance criteria | Required tests | Files |
|---|---|---|---|---|---|---|
| QA-1 | Match owner screens to the approved API (SEC-03) | Meera | P0 | Categories read-only; new services send a category from the five accepted names; staff screen not offered | Unit | `apps/web/features/management/` |
| QA-2 | Profile and registration keep typed values after a failure (QA-S1-001) | Ananya | P1 | Name, email and phone stay after a failed save; password handling unchanged | Component | `apps/web/features/booking/`, register page |
| QA-3 | Web actions reject a non-form argument (QA-S1-002) | Ananya | P2 | Returns the normal invalid-input message, no backend call | Unit | `apps/web/lib/actions.ts`, booking actions |

SEC-13 is already fixed on the Sprint 2 branch (S2-05) and reaches `development` with it.
