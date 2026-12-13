# Task board

Live status only. Descriptions and acceptance criteria are in [TASK_LIST.md](sprints/sprint-01/TASK_LIST.md); the plan is in [SPRINT_PLAN.md](sprints/sprint-01/SPRINT_PLAN.md).

**Sprint 1 approved by Shanmuga and started on 2026-12-13.** No application code has been changed and no task has started.

| ID | Task | Developer | Status | Waits for |
|---|---|---|---|---|
| F-01 | Git baseline | Arjun | APPROVED | Done |

| F-02 | Fix the build | Priya | DEVELOPMENT |  |
| F-03 | Lockfile | Priya | DEVELOPMENT |  |
| F-04 | Unit test setup | Priya | DEVELOPMENT |  |

| F-05 | Backend recovery or replacement decision | Shanmuga | BLOCKED | Decision |
| S1-01 | Contract gap matrix | Vikram | BLOCKED | F-05 |
| S1-02 | Data integrity test plan | Karthik | BLOCKED | F-05 |
| S1-03 | Booking failure scenarios | Surya | BLOCKED | F-05 |


| S1-04 | Marketplace tolerates bad records | Priya | ASSIGNED | F-04 |
| S1-05 | Management validation | Meera | ASSIGNED | F-04, S1-07 |
| S1-06 | Sign-in and admin hardening | Ananya | ASSIGNED | F-04 |
| S1-07 | Keep typed values; option lists | Priya | DEVELOPMENT |  |
| S1-08 | Security headers | Ananya | ASSIGNED | F-02 |
| S1-09 | End-to-end smoke tests | Ananya | ASSIGNED | F-04 |
| S1-10 | Booking date validation | Ananya | ASSIGNED | F-04 |
| S2-01 | Backend skeleton | Vikram | DEVELOPMENT | |
| S2-02 | Database foundation | Karthik | ASSIGNED | S2-01, Docker |
| S2-03 | Sign-in and tenant scope | Vikram | ASSIGNED | S2-02 |
