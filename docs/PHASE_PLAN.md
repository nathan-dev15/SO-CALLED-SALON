# Phase plan

One phase is one sprint. Based on [the API design, section 12](BACKEND_API_DESIGN.md#12-delivery-order). Planned 2026-12-13 on Shanmuga's instruction.

| Phase | Goal | Backend | Frontend | Done when | State |
|---|---|---|---|---|---|
| 1 | Sound frontend and approved design | Designs, booking scenarios | Build, tests, form and sign-in hardening | [Sprint 1 plan](sprints/sprint-01/SPRINT_PLAN.md) | In progress |
| 2 | Foundation and identity | Project, database, sign-in, permissions, tenant separation, rate limits | F1, F7 | Every role signs in; admin refused without a code; every route has a declared permission; two-tenant tests pass | In progress |
| 3 | Salons and catalogue | Onboarding, invitations, password reset, email, salons, branches, services, stylists, hours, public marketplace | F2, F3, F4 | An invited owner sets up a salon that appears publicly after approval | Planned |
| 4 | Booking | Registration, slots, holds, confirm, cancel, reschedule, booking emails, clean-up jobs | F6, F13 | 50 simultaneous holds give one success; expiry and repeat tests pass | Planned |
| 5 | Daily operations | Calendars, lists, dashboards, status changes, deactivation | F8, F9, F10 | Every owner and stylist screen works with real data | Planned |
| 6 | Platform and release | Subscriptions, users, audit, reports, settings, deletion, security review | F5, F11, F12 | No open Critical or High security defect | Planned |

## How each phase runs

1. Arjun writes the sprint task list (developer, priority, dependencies, acceptance criteria, tests, files) at the start of the phase.
2. Branch `sprint/NN` from `development`; developers work on task branches, at most three at a time.
3. Unit tests per task; Arjun reviews before approval.
4. When all tasks are approved, Shanmuga confirms the merge into `development`; QA runs once.
5. A phase is complete when QA passes. **From Phase 3 on, the next phase starts only after that.** Phases 1 and 2 already overlap.

Task lists for Phases 3 to 6 are written when each starts, so they reflect what the earlier phases actually delivered.
