# Task board

Live status only. Descriptions and acceptance criteria are in [TASK_LIST.md](sprints/sprint-01/TASK_LIST.md); the plan is in [SPRINT_PLAN.md](sprints/sprint-01/SPRINT_PLAN.md).

**Sprint 1 approved by Shanmuga and started on 2026-12-13.** No application code has been changed and no task has started.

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

All six developers started on 2026-12-14 on Shanmuga's instruction. Sprint 2 QA is still pending; its defects are fixed first when it arrives.

| ID | Task | Developer | Status | Waits for |
|---|---|---|---|---|
| S3-DB-01..03 (EM-01) | Migrations 0005, 0006, database helpers | Karthik | DEVELOPMENT | |
| EM-02, EM-03 | Email sender and outbox worker | Surya | DEVELOPMENT | S3-DB-03 for wiring |
| S3-BE-01 (public list first), EM-04 | Public and catalogue endpoints, forgot and reset | Vikram | DEVELOPMENT | S3-DB-01, 03 for writes and tokens |
| EM-05 | Accept and resend invitations | Vikram | ASSIGNED | S3-DB-03, S3-BE-01 |
| FE3-07, FE3-04a, FE3-06 | Script policy, marketplace states, hide Phase 4 features | Priya | DEVELOPMENT | |
| FE3-04b, FE3-04c | Real public list, address and phone | Priya | ASSIGNED | S3-BE-01 |
| FE3-03 | Owner and stylist screens, hide later-phase screens | Meera | DEVELOPMENT | Endpoints for end-to-end only |
| FE3-01, FE3-02 | Invitation and reset pages, admin Salons screen | Ananya | DEVELOPMENT | Endpoints for end-to-end only |
| FE3-05 | Exit journey | Ananya | ASSIGNED | All above |
| D-017-BE | Stylist deactivation and resend; invited-owner email correction | Vikram | SUBMITTED_FOR_REVIEW | `dd23a5f`; [verification](sprints/sprint-03/CONTINUATION.md#d-017-evidence) |
| D-017-OWNER | Stylist deactivation and resend in the owner portal | Meera | APPROVED | `580eae7` in the trial; [verification](sprints/sprint-03/CONTINUATION.md#d-017-evidence) |
| D-017-ADMIN | Invited-owner email correction and withdrawal confirmation | Ananya | APPROVED | `04095d6` in the trial; [verification](sprints/sprint-03/CONTINUATION.md#d-017-evidence) |
| S2-QA | Sprint 2 independent QA | Codex | REJECTED | [QA report](sprints/sprint-02/QA_REPORT.md) and [defects](sprints/sprint-02/BUG_REPORT.md) |
