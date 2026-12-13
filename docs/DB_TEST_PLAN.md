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

## Coverage after S2-07 (tables of migrations 0001 to 0004)

| Design case | Status | Where |
|---|---|---|
| DI-1 upgrade, downgrade, no drift, each step | Covered | `test_migrations.py` |
| DI-5 bad status and values | Identity, outbox, tenants, memberships, branches, services, plans | `test_integrity.py`, `test_outbox.py`, `test_salon_integrity.py` |
| DI-6 overlapping or inverted hours | Covered | `test_salon_integrity.py` |
| DI-9 anonymise | Identity data only; no appointments yet | `test_integrity.py` |
| DI-10 audit append only | Covered | `test_integrity.py` |
| DI-11 radius and distance order | Covered | `test_salon_integrity.py` |
| DI-12 one-time tokens | Covered | `test_integrity.py` |
| DI-13 one active business; Super Admin without membership | Membership part (holds need 0005), including two races | `test_salon_integrity.py` |
| IS-1 row security catalogue check | Covered | `test_migrations.py` |
| IS-2 cross-tenant access | Every tenant table, audit, outbox and sessions | `test_salon_isolation.py`, `test_isolation.py` |
| IS-3 no context, pooled reuse | Covered | `test_session.py`, `test_isolation.py`, `test_salon_isolation.py` |
| IS-4 child row with another tenant's parent | Covered for 0004 | `test_salon_isolation.py` |
| IS-5 stylist sees own record and hours only; no catalogue writes | Covered; appointments need 0005 | `test_salon_isolation.py` |
| IS-6 another customer's rows | Accounts, audit and outbox | `test_isolation.py` |
| IS-7 public role: unlisted, inactive, private columns | Covered, also for the customer role | `test_salon_isolation.py` |
| IS-8 role switching | Covered | `test_session.py` |
| IS-9 owner and approval or subscription columns | Covered | `test_salon_isolation.py` |
| IS-10 MFA, Super Admin, admin sessions | Covered | `test_isolation.py` |
| CB-18 rate limit, parallel requests | Atomic count; the login rule is in `tests/integration` | `test_integrity.py` |
| Super Admin accounts closed to `salon_auth`; app sign-in refusal | Covered | `test_platform_admin.py` |
| Membership lookup for sign-in; what `salon_auth` may read | Covered | `test_membership.py` |
| Outbox: M1 to M3, M7, M11, M12, G13 to G15 | Database side | `test_outbox.py`, `test_isolation.py` |

## Not yet testable

DI-2 to DI-4, DI-7, DI-8, the hold part of DI-13 and CB-1 to CB-17 need the tables of migration 0005. So do the appointment parts of IS-5 and IS-6 and "linked to own appointments" for customers.
