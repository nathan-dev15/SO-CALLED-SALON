# Phase plan

One phase is one sprint. Based on [the API design, section 12](BACKEND_API_DESIGN.md#12-delivery-order). Planned 2026-12-13 on Shanmuga's instruction.

| Phase | Goal | Backend | Frontend | Done when | State |
|---|---|---|---|---|---|
| 1 | Sound frontend and approved design | Designs, booking scenarios | Build, tests, form and sign-in hardening | [Sprint 1 plan](sprints/sprint-01/SPRINT_PLAN.md) | Built and merged into `development` |
| 2 | Foundation and identity | Project, database, sign-in, permissions, tenant separation, rate limits | F1, F7 | Every role signs in; admin refused without a code; every route has a declared permission; two-tenant tests pass | Built and merged. Isolation tests pass on PostgreSQL (2026-12-24) |
| 3 | Salons and catalogue | Onboarding, invitations, password reset, email, salons, branches, services, stylists, hours, public marketplace | F2, F3, F4 | An invited owner sets up a salon that appears publicly after approval | Built and merged. Passed QA 2026-12-17 |
| 4 | Booking | Registration, slots, holds, confirm, cancel, reschedule, booking emails, clean-up jobs | F6, F13 | 50 simultaneous holds give one success; expiry and repeat tests pass | Built and merged. Product Owner approved 2026-12-17. Database and concurrency tests pass on PostgreSQL (2026-12-24) |
| 5 | Daily operations | Calendars, lists, dashboards, status changes, deactivation | F8, F9, F10 | Every owner and stylist screen works with real data | Built and merged. Owner screens fixed against the real API shapes (2026-12-24); real-backend QA re-run pending |
| 6 | Platform and release | Subscriptions, users, audit, reports, settings, deletion, security review | F5, F11, F12 | No open Critical or High security defect | Built and merged. Security review: 0 Critical, 0 High; delta review ship with conditions. Real-backend QA re-run pending |

## Status on 2026-12-24

All six phases are built and merged into `development`, and `uat` is at the same commit (261729e). Migrations are applied to the Supabase dev database up to 0019. Release is not done: nothing is on `main`.

Verified on 2026-12-24:

- `tests/db` and `tests/integration` (911 tests) pass on PostgreSQL 16 with PostGIS, run for the first time with `backend/scripts/run-db-tests.sh`. That run found three real server errors that no mock or unit test could see (plan edit, stylist dashboard, owner stylist calendar); all three are fixed and merged. The plan-assignment error and the owner-who-is-also-a-stylist deletion from the security delta review are fixed too.
- Backend unit tests 790, frontend unit tests 1,063, browser tests against the mock backend 99 of 99 (plus 3 booking-off), all screens at 390, 768, 1024 and 1280 px.

Still open before release:

- **Real-backend browser QA** of the release commit (the mock backend hides mismatches between the screens and the API). Known gaps: stylist day-off routes and admin Global categories routes do not exist ([API_PARITY.md](sprints/sprint-06/API_PARITY.md)).
- **The production Content-Security-Policy** has not been checked in a browser, and no email has been sent through a real mail server.
- **Decisions and set-up from the Product Owner:** whether customer booking is on at launch, an email provider and sender domain, plan names and prices, creating the first Super Admin ([runbook](SUPER_ADMIN_SETUP.md)), rotating the passwords that were shared in chat, and privacy policy, terms and a support contact.
- **Deploy order:** migrations first, then the email worker, then the API ([EMAIL_GO_LIVE.md](EMAIL_GO_LIVE.md), [RELEASE_CONFIG.md](RELEASE_CONFIG.md)).

## How each phase runs

1. Arjun writes the sprint task list (developer, priority, dependencies, acceptance criteria, tests, files) at the start of the phase.
2. Branch `sprint/NN` from `development`; developers work on task branches, at most three at a time.
3. Unit tests per task; Arjun reviews before approval.
4. When all tasks are approved, Shanmuga confirms the merge into `development`; QA runs once.
5. A phase is complete when QA passes. **From Phase 3 on, the next phase starts only after that.** Phases 1 and 2 already overlap.

Task lists for Phases 3 to 6 are written when each starts, so they reflect what the earlier phases actually delivered.
