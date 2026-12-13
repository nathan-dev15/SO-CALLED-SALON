# Proposed backend structure

**Status: proposal for Shanmuga. Nothing has been created.** No endpoints or database schema are defined here.

## Recovery comes first

`API-COVERAGE.md` and `RELEASE-STATUS.md` describe a release candidate with FastAPI routes that call SQL routines in numbered migrations. Whoever produced those two files should have the source.

| Option | What happens | Recommendation |
|---|---|---|
| A. Recover | Put the code in `backend/` as it is, run its tests and migrations, then fill the gaps listed in `RELEASE-STATUS.md`. Its structure is kept | **Recommended** |
| B. Replace | Write a new backend using the structure below. Much larger, and the 122 documented routes and their SQL would be lost or rebuilt | Only if the code cannot be found |

Under option A, SQLAlchemy and Alembic are adopted only where they fit what exists; changing its persistence approach needs a separate decision.

## Structure for option B

```
backend/
  app/
    main.py
    core/           configuration, logging, errors, security
    api/            dependencies: session, current user, tenant, permission
    modules/        identity, tenants, salons, catalog, staff, availability, billing, admin
      <module>/     router.py, schemas.py, service.py, repository.py
    booking/        holds, appointments, calendars
    integrations/   payments, messaging (behind interfaces)
    jobs/
    db/             session and SQLAlchemy models
  migrations/       Alembic
  tests/            unit, integration, db
  requirements.txt
```

- Routers hold no business rules; services own transactions; repositories hold no HTTP concerns.
- Tenant scope comes from the session, never the request. Row-level security is the backstop, with a least-privilege database role.
- Overlapping bookings are prevented in the database; hold and confirm are idempotent; reschedule is one transaction.
- Secrets come from the environment. Structured logs carry a request id and no sensitive values.
- Ownership: Vikram (core, api, modules), Karthik (db, migrations), Surya (booking, integrations, jobs).

## Needed before option B

Decisions on tenant definition, role matrix, category model, cancellation rules and appointment statuses ([REQUIREMENTS.md section 8](REQUIREMENTS.md#8-open-business-decisions-tbd-register)), then an API and schema design for approval.
