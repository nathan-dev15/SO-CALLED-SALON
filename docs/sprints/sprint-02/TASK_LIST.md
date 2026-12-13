# Sprint 2 task list

| ID | Task | Developer | Pri | Depends | Size | Acceptance criteria | Required tests | Files |
|---|---|---|---|---|---|---|---|---|
| S2-01 | Backend skeleton | Vikram | P0 | | M | Application starts; health endpoint, configuration from environment, error format, logging with request id, password and token hashing, permission map; pinned dependencies with licences checked; no secrets in code | Unit | `backend/` except `app/db`, `migrations`, `tests/db` |
| S2-02 | Database foundation | Karthik | P0 | S2-01, Docker running | L | Bootstrap script, migrations 0001 and 0002, session and identity models; upgrade and downgrade work on an empty PostGIS database; row security forced | Database, on real PostgreSQL | `backend/app/db`, `backend/migrations`, `backend/tests/db` |
| S2-03 | Sign-in, sessions, Super Admin code, rate limits, tenant scope | Vikram | P0 | S2-02 | L | Sprint exit check in the plan | Unit, integration, two-tenant isolation | `backend/app/core`, `api`, `modules/identity`, `cli.py` |
| S2-04 | Forward caller identity to the backend (F1) | Ananya | P0 | Sprint 1 tasks | M | Both apps send the shared key, client IP and request id; key only on the server | Unit | `apps/*/lib/backend.ts` |
| S2-05 | Token revocation on sign-in and sign-out (F7, SEC-13) | Ananya | P1 | Sprint 1 tasks | S | Old token revoked at re-sign-in; failed sign-out is reported | Unit | `apps/*/lib/actions.ts` |
| S2-06 | Local Docker setup | Surya | P1 | S2-03, Sprint 1 QA finished | M | One command starts PostGIS (not on port 5432), migrations, backend on 8000, web on 3000, admin on 3001; no secret in any tracked file | Start-up and health checks | `docker-compose.yml`, Dockerfiles, `.dockerignore` |
| S2-07 | Membership and stylist tables (migrations 0003 and 0004), then owner and stylist sign-in | Karthik, then Vikram | P0 | S2-03 | L | Owners and stylists can sign in; sign-in role reads only what it needs; isolation tested on salon tables | Database, integration | `backend/app/db`, `migrations`, `tests/db`, `modules/identity` |
