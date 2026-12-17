# Risk register

Updated 2026-12-14. L means likelihood and I means impact. H, M and L mean high, medium and low.

| ID | Risk | L | I | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | Original backend was unavailable | Closed | H | The replacement FastAPI backend is present; see the [Sprint 3 reassessment](sprints/sprint-03/CONTINUATION.md#read-only-reassessment) | Shanmuga |
| R2 | Frontend paths do not match the documented backend (SEC-03) | H | H | Contract matrix, then one agreed OpenAPI contract | Vikram |
| R3 | Tenant isolation and authorization cannot be verified | H | H | Isolation tests against the real database before any release | Karthik |
| R4 | No double-booking protection can be verified | H | H | Concurrency tests on PostgreSQL | Karthik, Surya |
| R5 | No rate limiting (SEC-02) | H | H | Decide gateway and backend limits; forward client IP | Vikram, Ananya |
| R6 | No version control: changes cannot be reviewed or undone | H | H | F-01 before any code change | Arjun |
| R7 | Build fails from a clean install (SEC-01) | H | H | F-02 | Priya |
| R8 | No tests, so regressions go unseen (SEC-11) | H | M | F-04 and S1-09 | Priya, Ananya |
| R9 | Admin second factor rests on the backend (SEC-06) | M | H | S1-06 plus backend enforcement | Ananya, Vikram |
| R10 | Global booking lock limits scale (stated in RELEASE-STATUS.md) | M | M | Measure once the backend arrives | Karthik |
| R11 | Functional and browser testing is incomplete | H | M | Run it on the Sprint 1 handover | Divya |
| R12 | Duplicated code in the two apps causes one-sided fixes | M | M | Paired tasks; shared package later | Priya |
| R13 | Whole salon catalogue fetched on every request | M | M | Server-side search and pagination (needs contract) | Priya, Vikram |
| R14 | Two requirements documents, neither approved | H | M | Shanmuga chooses precedence | Shanmuga |
| R15 | Agent teams are experimental and use much more quota | M | M | At most three teammates; small tasks to subagents | Arjun |
| R16 | Invitation acceptance can overlap with stylist deactivation or owner email correction | Mitigation implemented | M | `56df5af` aligns the order of the database operations. Unit tests passed. PostgreSQL concurrency verification remains open. | Vikram, Karthik |
