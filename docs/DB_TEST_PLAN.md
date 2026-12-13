# Database test plan and coverage

Owner: Karthik. The cases are defined in [DATABASE_DESIGN.md section 9](DATABASE_DESIGN.md#9-test-plan); this file records which of them have tests.

## Running

From `backend/`, against a real PostgreSQL with PostGIS and `btree_gist` available:

```
python -m app.db.bootstrap --write-env --database socalled_dev   # once per machine
alembic -c migrations/alembic.ini upgrade head                   # development database
python -m pytest -q                                              # unit and database tests
python -m pytest -q tests/unit                                   # without a database
```

The administrator settings (`POSTGRES_*`) come from the environment or `backend/.env`. The database tests create `socalled_test` and `socalled_test_migrations`, and drop them afterwards. Roles are shared by the whole server. Do not run two test runs against one server at the same time: they use the same database names.

## Coverage after S2-02 (tables of migrations 0001 and 0002)

| Design case | Status | Where |
|---|---|---|
| DI-1 upgrade, downgrade, no drift | Covered | `test_migrations.py` |
| DI-5 bad status and values | Identity and outbox only | `test_integrity.py`, `test_outbox.py` |
| DI-9 anonymise | Identity data only; no appointments yet | `test_integrity.py` |
| DI-10 audit append only | Covered | `test_integrity.py` |
| DI-12 one-time tokens | Covered | `test_integrity.py` |
| IS-1 row security catalogue check | Covered | `test_migrations.py` |
| IS-2 cross-tenant access | Audit, outbox and sessions | `test_isolation.py` |
| IS-3 no context, pooled reuse | Covered | `test_session.py`, `test_isolation.py` |
| IS-6 another customer's rows | Accounts, audit and outbox | `test_isolation.py` |
| IS-8 role switching | Covered | `test_session.py` |
| IS-10 MFA, Super Admin, admin sessions | Covered | `test_isolation.py` |
| CB-18 rate limit, parallel requests | Atomic count only; the login rule is S2-03 | `test_integrity.py` |
| Super Admin accounts closed to `salon_auth`; app sign-in refusal | Covered (added in review) | `test_platform_admin.py` |
| Outbox: M11 and M12 `skipped` status | Database side | `test_outbox.py` |
| Outbox: M1 to M3, M7, G13 to G15 | Database side | `test_outbox.py`, `test_isolation.py` |

## Not yet testable

DI-2 to DI-4, DI-6 to DI-8, DI-11, DI-13 (memberships and holds), IS-4, IS-5, IS-7, IS-9 and CB-1 to CB-17 need the tables of migrations 0003 to 0005.
