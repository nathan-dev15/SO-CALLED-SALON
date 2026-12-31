# Owner Branches module: design and plan

Approved by the Product Owner on 2026-12-30: a real branch role with its own database role and
row security; a branch sees only its own details and stylists (no bookings or calendar).

## Intent

The owner manages every branch. A branch signs in with its own User ID and manages its own
stylists. A stylist belongs to exactly one branch. Existing layout and components are reused.

## Approaches

1. **Real `BRANCH` role and `salon_branch` database role (chosen).** Default deny: a table with
   no grant is closed to a branch, whatever the code does.
2. Owner database role filtered in code. Less work; one missed filter exposes the salon.

## Decisions

- Data: `salon.branches` gains `logo_upload_id` and `deleted_at`. `identity.users` gains a unique
  `login_id` (email may then be null). `salon.memberships` gains role `branch` and `branch_id`.
  `salon.stylist_branches` becomes unique per stylist. Migration 0042 stops if a stylist has two.
- Delete is soft. Refused for the main branch (public listing), with active or invited
  stylists, or with upcoming bookings. A deleted name can be reused; a deleted User ID cannot.
- Inactive: hidden from customers (as today), branch login disabled. The main branch cannot be
  made inactive.
- User ID: 4 to 40 of `a-z 0-9 . _ -`, stored lower case, unique across all salons, never
  contains `@`. Branch password: 8 to 128. Other accounts keep 12.
- The sign-in box takes an email or a User ID; a value without `@` signs in as a branch.
- Logo: JPG or PNG, 2 MB, through the existing upload flow.
- Branches that exist today have no login until the owner adds one.
- Services, opening hours and holidays stay salon-wide.

## API

`/api/v1/partner/branches`: GET (search, city, status, limit, cursor), GET `/{id}`, POST,
PATCH, DELETE `/{id}`. Owner: all. Branch: GET only, own branch. `/api/v1/partner/stylists`
also allows a branch (own branch only) and gains a `branch_id` filter. `login_id` and
`password` are optional in the API (given together); the Add form requires them.

## Plan

1. Migration 0042, models, roles, scope, permissions. Test: `tests/db/test_branch_access.py`.
2. Branch sign-in. Test: `tests/integration/test_branch_login.py`.
3. `app/modules/branches` (replaces the branch routes in `salons`). Test:
   `tests/integration/test_owner_branches.py`.
4. Stylists for a branch login and the branch filter. Same test files.
5. Web: branch list, filters, add/edit/view/delete, logo, password field.
6. Web: searchable branch dropdown on stylists, branch portal menu and sign-in.
7. API contract, full test run, check in the running app.

## Deploying

Run `python -m app.db.bootstrap` (creates `salon_branch`) before `alembic upgrade head`.
