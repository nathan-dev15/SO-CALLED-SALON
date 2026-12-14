# Risk register

Updated 2026-12-13. L = likelihood, I = impact: H, M or L.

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
| R16 | Concurrent invitation acceptance and D-017 changes may contend on locks in opposite order | Unverified | M | Verify the outcome for both operations in a disposable PostgreSQL test | Vikram, Karthik |
