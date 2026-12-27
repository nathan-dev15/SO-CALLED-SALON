# Decision log

| ID | Date | Decision | By |
|---|---|---|---|
| D-001 | 2026-12-13 | Do not recreate the missing backend or invent API contracts without approval | Product Owner |
| D-002 | 2026-12-13 | Developers are Claude Code agent-team teammates; QA handover goes to OpenAI Codex. Replaces the earlier Codex-developer table in AGENTS.md | Product Owner |
| D-003 | 2026-12-13 | The task board is `docs/TASK_BOARD.md`, not `docs/TASKS.md` | Product Owner |
| D-004 | 2026-12-13 | Named team: Arjun, six developers, Divya and Rahul in Codex. Replaces the four-role setup in D-002 | Product Owner |
| D-005 | 2026-12-13 | Task lifecycle ASSIGNED to SUBMITTED_FOR_REVIEW; only the Team Lead approves | Product Owner |
| D-006 | 2026-12-13 | If the backend cannot be recovered, a replacement needs Product Owner approval first | Product Owner |
| D-007 | 2026-12-13 | Unit tests per task; QA once per completed sprint, not per task, to save tokens | Product Owner |
| D-008 | 2026-12-13 | Sprint 1 and foundation approved, including Git and frontend code changes. No replacement backend approved | Product Owner |
| D-009 | 2026-12-13 | Build a replacement backend. Design is approved before any backend code. Replaces the hold in D-008 | Product Owner |
| D-010 | 2026-12-13 | Business rules in BUSINESS_RULES_PROPOSED.md approved as written | Product Owner |
| D-011 | 2026-12-13 | main is production, uat pre-production, development integration and QA; a new branch every sprint | Product Owner |
| D-012 | 2026-12-13 | Agents push only development and sprint or task branches, never uat or main | Product Owner |
| D-013 | 2026-12-13 | API design, database design and the ten design answers approved; backend coding starts on sprint/02-backend | Product Owner |
| D-014 | 2026-12-13 | Sprint work and pushes of sprint and task branches need no further approval; every merge or rebase into development, uat or main needs confirmation. Replaces D-012 | Product Owner |
| D-015 | 2026-12-13 | One phase is one sprint, planned in PHASE_PLAN.md; from Phase 3, a phase starts only after the previous one passes QA | Product Owner |

## Differences from the architecture guide

[ARCHITECTURE_GUIDE.md](ARCHITECTURE_GUIDE.md) is a proposed guide. These are the points where it differs from the repository or from [ARCHITECTURE.md](ARCHITECTURE.md), and what the team follows unless the Product Owner says otherwise.

| Guide | Followed | Reason |
|---|---|---|
| §3: apps at the repository root; do not move them | Apps stay under `frontend/` | Moved earlier at the Product Owner's request (TASK 01) |
| §3: `docs/TASKS.md` | `docs/TASK_BOARD.md` | D-003 |
| §3: `docs/CODING_STANDARDS.md` | [CODING_STANDARDS.md](CODING_STANDARDS.md) applies, together with AGENTS.md section 6 | Added to `docs/` on 2026-12-13 |
| §6: MFA "preferably" for platform admins | MFA is mandatory | Product Owner brief |
| §7: decide holds before implementation | 120-second hold | Already set by the brief and the frontend |

## Pending

- Foundation and Sprint 1 approval.
- Backend: recover or replace ([proposal](BACKEND_PROPOSAL.md)).
- Which requirements file takes precedence.
- The business decisions in [REQUIREMENTS.md section 8](REQUIREMENTS.md#8-open-business-decisions-tbd-register).

**D-016 (2026-12-14, Shanmuga).** Sprint 3 development starts before Sprint 2 passes QA, with all six developers. This suspends the waiting rule of D-015 for Sprint 3 only. Sprint 3 work stays on `sprint/03-catalogue`; Sprint 2 defects found by QA are fixed first.

**D-017 (2026-12-14, Shanmuga).** Added to Sprint 3: deactivate a stylist; change a salon owner's email before acceptance; confirm before "Withdraw approval"; resend an expired stylist invitation. Vikram builds the backend now; Meera (stylist screen) and Ananya (admin screen) follow after the responsive work (RESP-1) is committed, to avoid editing the same files.

**D-018 (2026-12-17, Shanmuga).** Booking rules for release 1 (Phase 4): (1) a customer cannot hold overlapping bookings; (2) rescheduling with the same services keeps the old price, changed services use current prices; (3) a reschedule may change the service or the stylist; (4) at most 5 upcoming bookings per customer; (5) no walk-in or phone booking entry in release 1; (6) a single day off for a stylist is added before launch; (7) deleting an account cancels future bookings; (8) bookings are kept, sent emails are deleted after 90 days; (9) phone number is optional; (10) customers cannot change their email in release 1. Coding starts only after Sprint 3 passes QA (D-015). The Phase 4 prep notes (docs/sprints/sprint-04) must be updated to match.

**D-019 (2026-12-17, Shanmuga).** Phase 4 (booking) development starts now on `sprint/04-booking`, before Sprint 3 passes independent QA, with all six developers kept busy from the task queue in `docs/sprints/sprint-04/TASK_QUEUE.md`. This suspends the waiting rule of D-015 for Phase 4, as D-016 did for Sprint 3. Sprint 3 QA defects are fixed first. Every merge into development, uat or main still needs the Product Owner's confirmation.

**D-020 (2026-12-17, Shanmuga).** Salon owners and stylists may read a customer's `name` and `email` columns from `identity.users` for their own bookings (via migration 0008 row-security policies). Phone and all other columns are not exposed to owners or stylists.

**D-021 (2026-12-27, Shanmuga).** Owner onboarding (amends D-017). The Super Admin verifies the owner's email with a six-digit code before the salon is created; the code lasts 10 minutes, allows 5 tries and 3 sends to one address in an hour. Creation requires a business category and returns the sign-in address and a temporary password once; no invitation email is sent for a new salon. The owner must replace the temporary password at first sign-in. A new temporary password can be made until the owner has set their own. Invitations stay for stylists and for owners invited earlier. Business categories are managed by the Super Admin, carry a picture, and the first five (by the Order column) show on the home page. Routes: `POST /api/v1/admin/tenants/email-code`, `POST /api/v1/admin/tenants/email-code/{id}/verify`, `POST /api/v1/admin/tenants/{id}/temporary-password`, `POST /api/v1/auth/password/change`, `GET /api/v1/public/tenant-categories`, and CRUD on `/api/v1/admin/tenant-categories`. New email kind `owner_email_code`. Logo upload and several branches per tenant are later releases.

