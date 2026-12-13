# Sprint 2 task list

| ID | Task | Developer | Pri | Depends | Size | Acceptance criteria | Required tests | Files |
|---|---|---|---|---|---|---|---|---|
| S2-01 | Backend skeleton | Vikram | P0 | | M | Application starts; health endpoint, configuration from environment, error format, logging with request id, password and token hashing, permission map; pinned dependencies with licences checked; no secrets in code | Unit | `backend/` except `app/db`, `migrations`, `tests/db` |
| S2-02 | Database foundation | Karthik | P0 | S2-01, Docker running | L | Bootstrap script, migrations 0001 and 0002, session and identity models; upgrade and downgrade work on an empty PostGIS database; row security forced | Database, on real PostgreSQL | `backend/app/db`, `backend/migrations`, `backend/tests/db` |
| S2-03 | Sign-in, sessions, Super Admin code, rate limits, tenant scope | Vikram | P0 | S2-02 | L | Sprint exit check in the plan | Unit, integration, two-tenant isolation | `backend/app/core`, `api`, `modules/identity`, `cli.py` |
| S2-04 | Forward caller identity to the backend (F1) | Ananya | P0 | Sprint 1 tasks | M | Both apps send the shared key, client IP and request id; key only on the server | Unit | `apps/*/lib/backend.ts` |
| S2-05 | Token revocation on sign-in and sign-out (F7, SEC-13) | Ananya | P1 | Sprint 1 tasks | S | Old token revoked at re-sign-in; failed sign-out is reported | Unit | `apps/*/lib/actions.ts` |
