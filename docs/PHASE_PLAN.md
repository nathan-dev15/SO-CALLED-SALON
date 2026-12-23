# Phase plan

One phase is one sprint. Based on [the API design, section 12](BACKEND_API_DESIGN.md#12-delivery-order). Planned 2026-12-13 on Shanmuga's instruction.

| Phase | Goal | Backend | Frontend | Done when | State |
|---|---|---|---|---|---|
| 1 | Sound frontend and approved design | Designs, booking scenarios | Build, tests, form and sign-in hardening | [Sprint 1 plan](sprints/sprint-01/SPRINT_PLAN.md) | Built and merged into `development` |
| 2 | Foundation and identity | Project, database, sign-in, permissions, tenant separation, rate limits | F1, F7 | Every role signs in; admin refused without a code; every route has a declared permission; two-tenant tests pass | Built and merged. Isolation tests on PostgreSQL not run since the last full run |
| 3 | Salons and catalogue | Onboarding, invitations, password reset, email, salons, branches, services, stylists, hours, public marketplace | F2, F3, F4 | An invited owner sets up a salon that appears publicly after approval | Built and merged. Passed QA 2026-12-17 |
| 4 | Booking | Registration, slots, holds, confirm, cancel, reschedule, booking emails, clean-up jobs | F6, F13 | 50 simultaneous holds give one success; expiry and repeat tests pass | Built and merged. Product Owner approved 2026-12-17. Concurrency test needs PostgreSQL |
| 5 | Daily operations | Calendars, lists, dashboards, status changes, deactivation | F8, F9, F10 | Every owner and stylist screen works with real data | Built and merged. QA gaps fixed; final QA re-run pending |
| 6 | Platform and release | Subscriptions, users, audit, reports, settings, deletion, security review | F5, F11, F12 | No open Critical or High security defect | Built and merged. Security review: 0 Critical, 0 High. Final QA re-run pending |

## Status on 2026-12-24

All six phases are built and merged into `development`. Release is not done: nothing is on `main`, and `uat` is being brought up to date.

Still open before release:

- **Database tests not run.** `tests/db` and `tests/integration` (909 tests, 106 of them new in Sprint 6) need a PostgreSQL with superuser and have not run since they were written. The real-backend browser tests have not run either.
- **Final QA re-run** on the release commit, after the Sprint 6 fixes.
- **Decisions and set-up from the Product Owner:** plan names and prices, an email provider, creating the first Super Admin ([runbook](SUPER_ADMIN_SETUP.md)), and rotating the passwords that were shared in chat.
- **Small gaps:** the stylist suspended-salon banner needs a `salon_status` field on `/session`, and approving a salon sends no email.

## How each phase runs

1. Arjun writes the sprint task list (developer, priority, dependencies, acceptance criteria, tests, files) at the start of the phase.
2. Branch `sprint/NN` from `development`; developers work on task branches, at most three at a time.
3. Unit tests per task; Arjun reviews before approval.
4. When all tasks are approved, Shanmuga confirms the merge into `development`; QA runs once.
5. A phase is complete when QA passes. **From Phase 3 on, the next phase starts only after that.** Phases 1 and 2 already overlap.

Task lists for Phases 3 to 6 are written when each starts, so they reflect what the earlier phases actually delivered.
