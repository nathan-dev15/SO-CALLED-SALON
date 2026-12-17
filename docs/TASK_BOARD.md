# Task board

Sprint 1 criteria are in [TASK_LIST.md](sprints/sprint-01/TASK_LIST.md). For current work see the [Sprint 3 plan](sprints/sprint-03/SPRINT_PLAN.md) and [handoff](sprints/sprint-03/CONTINUATION.md).

**Sprint 1 approved by Shanmuga and started on 2026-12-13.**

| ID | Task | Developer | Status | Waits for |
|---|---|---|---|---|
| F-01 | Git baseline | Arjun | APPROVED | Done |
| F-02 | Fix the build | Priya | APPROVED | Done |
| F-03 | Lockfile | Priya | APPROVED | Done |
| F-04 | Unit test setup | Priya | APPROVED | Done |
| F-05 | Backend replacement decision | Shanmuga | APPROVED | Done: replace |
| S1-01 | Backend API design | Vikram | APPROVED | Done |
| S1-02 | Database design and test plan | Karthik | APPROVED | Done |
| S1-03 | Booking failure scenarios | Surya | APPROVED | Done |
| S1-04 | Marketplace tolerates bad records | Priya | APPROVED | Done |
| S1-05 | Management validation | Meera | APPROVED | Done |
| S1-06 | Sign-in and admin hardening | Ananya | APPROVED | Done |
| S1-07 | Keep typed values; option lists | Priya | APPROVED | Done |
| S1-08 | Security headers | Ananya | APPROVED | Done |
| S1-09 | End-to-end smoke tests | Ananya | APPROVED | Done |
| S1-10 | Booking date validation | Ananya | APPROVED | Done |
| S2-01 | Backend skeleton | Vikram | APPROVED | Done |
| S2-02 | Database foundation | Karthik | APPROVED | Done |
| S2-03 | Sign-in and tenant scope | Vikram | APPROVED | Owner, stylist sign-in moved to S2-07 |
| S2-04 | Forward caller identity | Ananya | APPROVED | Done |
| S2-05 | Token revocation | Ananya | APPROVED | Done |
| S2-06 | Local Docker setup | Surya | APPROVED | Done |
| S2-07 | Owner and stylist sign-in | Karthik, Vikram | APPROVED | Done |
| QA-1 | Owner screens match the API | Meera | APPROVED | Done |
| QA-2 | Keep typed values in customer forms | Ananya | APPROVED | Done |
| QA-3 | Reject non-form arguments | Ananya | APPROVED | Done |
| S2-08 | Sprint exit check and QA handover | Vikram | APPROVED | Done |

## Sprint 3 (branch `sprint/03-catalogue`, D-016)

Shanmuga approved the start of Sprint 3 on 2026-12-14. Codex continued work on `integration/S3-trial`. The three Sprint 2 QA fixes are present in the trial; the `development` checkout holds the updated Sprint 2 retest records.

Final trial checks on 2026-12-15: frontend typecheck, build, 626 unit and 85 browser tests passed; backend 989 tests and Ruff passed. Rows below show review status; independent QA follows the merge into `development`.

| ID | Task | Developer | Status | Waits for |
|---|---|---|---|---|
| S3-DB-01..03 (EM-01) | Migrations 0005, 0006, database helpers | Karthik | SUBMITTED_FOR_REVIEW | Online upgrade and schema check passed; database suite pending |
| EM-02, EM-03 | Email sender and outbox worker | Surya | SUBMITTED_FOR_REVIEW | Unit and PostgreSQL file-delivery tests passed. Full local stack run pending. |
| S3-BE-01, EM-04 | Public and catalogue endpoints, forgot and reset | Vikram | SUBMITTED_FOR_REVIEW | Integrated and unit-tested; see current handoff |
| EM-05 | Accept and resend invitations | Vikram | SUBMITTED_FOR_REVIEW | Unit and PostgreSQL invitation tests passed. Browser acceptance pending. |
| FE3-07, FE3-04a, FE3-06 | Script policy, marketplace states, hide Phase 4 features | Priya | SUBMITTED_FOR_REVIEW | Integrated and unit-tested; browser verification pending |
| FE3-04b | Real public list | Priya, Vikram | SUBMITTED_FOR_REVIEW | Web calls `/public/salons`. Two positive catalogue API tests passed on PostgreSQL. |
| FE3-04c | Show the public address and phone | Priya | APPROVED | `42a2969`; marketplace tests and web type check passed |
| FE3-03 | Owner and stylist screens, hide later-phase screens | Meera | SUBMITTED_FOR_REVIEW | 214 focused tests passed; live owner flow pending |
| FE3-01, FE3-02 | Invitation and reset pages, admin Salons screen | Ananya | SUBMITTED_FOR_REVIEW | Integrated and unit-tested; live invitation and admin flow pending |
| FE3-05 | Exit journey | Ananya | SUBMITTED_FOR_REVIEW | Live test prepared; [browser run pending](sprints/sprint-03/LIVE_EXIT.md) |
| RESP-1 | Responsive web and admin layouts | Priya | SUBMITTED_FOR_REVIEW | `ddf4074` in the trial; browser verification pending |
| D-017-BE | Stylist deactivation and resend; invited-owner email correction | Vikram | SUBMITTED_FOR_REVIEW | `dd23a5f`, `56df5af`; unit tests passed, database verification pending |
| D-017-OWNER | Stylist deactivation and resend in the owner portal | Meera | APPROVED | `580eae7` in the trial; [verification](sprints/sprint-03/CONTINUATION.md#d-017-evidence) |
| D-017-ADMIN | Invited-owner email correction and withdrawal confirmation | Ananya | APPROVED | `04095d6` in the trial; [verification](sprints/sprint-03/CONTINUATION.md#d-017-evidence) |
| S2-QA | Sprint 2 independent QA | Codex | APPROVED | [QA report](sprints/sprint-02/QA_REPORT.md) and [defects](sprints/sprint-02/BUG_REPORT.md) |

## Sprint 3 QA result (2026-12-17)

| Check | Result |
|---|---|
| Ruff | PASS |
| Backend tests (962) | PASS |
| Frontend unit tests (626) | PASS |
| Typecheck and build | PASS |
| Gitleaks (197 commits) | PASS — 0 findings |
| Playwright browser (82 tests) | PASS — 30/30 on focused rerun |
| Booking-off config (3 tests) | PASS |
| Admin axe accessibility | PASS |
| Authorization and RLS review | PASS — no defects |
| Live journey | NOT RUN by reviewer — PASS by dev team at 4958dd0 |

**S3 independent QA: PASS (conditional).** Accepted by Product Owner 2026-12-17. No code defects found. Live journey gap is a tooling constraint only. Sprint 3 is closed. See [QA report](sprints/sprint-03/QA_REPORT.md) and [bug report](sprints/sprint-03/BUG_REPORT.md).
