# Create tenant, release 1: email code and temporary password

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Super Admin verifies the owner's email with an emailed code, creates the tenant, and hands over a login URL and a temporary password that the owner must replace at first sign-in.

**Architecture:** A new `identity.email_codes` table and two columns on `identity.credentials`. The email worker makes the code when it sends it, as it does link tokens. The access rule refuses every route except session and password change while the password is temporary.

**Tech Stack:** FastAPI, SQLAlchemy, Alembic, PostgreSQL row-level security, Next.js (apps/admin, apps/web), Vitest, pytest.

**Spec:** `docs/superpowers/specs/2026-12-27-create-tenant-design.md`. Releases 2 (logo) and 3 (branches) get their own plans.

## Global Constraints

- Code: 6 digits, valid 10 minutes, at most 5 wrong tries, at most 3 sends per address per hour.
- A tenant is created only for an address verified in the last 30 minutes by the same Super Admin.
- Temporary password: server-generated, stored as Argon2, shown once, never logged, audited or emailed, dead after 72 hours unused.
- An owner who already has a password keeps it; no temporary one is made.
- Login URL: `WEB_BASE_URL` + `/partner/login`, from server configuration only.
- Every new route has tests for success, 401, 403 and another person's id. Migrations are forward-only.
- Test database ports 55432–55436. Commit trailer: `Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>`.
- Branch `feat/S10-owner-onboarding` off `development`, after `feat/S09-platform` is merged. Migration number `0037`.

## Review Focus

1. Two Super Admin tabs: a code verified for one address, then the address changed. Create must refuse (Task 4).
2. The same create request sent twice: one tenant, and the second answer carries no password (Task 4).
3. An owner with a temporary password calling a salon route directly, not through the site: 403 (Task 2).
4. "Forgot password" while the password is temporary: the reset clears the temporary state (Task 2).
5. The email worker is not running: the form says the code was requested, offers "Send again", and never claims delivery (Task 6).

---

### Task 1: Migration 0037 and models

**Files:**
- Create: `backend/migrations/versions/0037_owner_onboarding.py`
- Modify: `backend/app/db/models/identity.py`, `backend/app/db/models/messaging.py`, `backend/tests/db/test_migrations.py`
- Test: `backend/tests/db/test_owner_onboarding.py`

**Interfaces — produces:**
- `identity.email_codes(id, user_id, requested_by, code_hash bytea null, expires_at null, attempts smallint default 0, verified_at null, used_at null, created_at)`; forced RLS. `salon_auth`: SELECT, INSERT, UPDATE. `salon_worker`: SELECT, UPDATE (code_hash, expires_at) on unused rows.
- `identity.credentials.must_change boolean not null default false`, `temporary_expires_at timestamptz null`, check `temporary_expires_at IS NULL OR must_change`.
- `EmailKind.OWNER_EMAIL_CODE = "owner_email_code"`, added to the outbox kind constraint (as `0018` does).
- `salon.activate_new_owner(membership_id uuid) RETURNS boolean`, SECURITY DEFINER, pinned search_path, `salon_auth` only: sets an `invited` owner membership to `active` with `accepted_at`, only when the account is active and verified.
- `identity.has_temporary_password(user_id uuid) RETURNS boolean`, SECURITY DEFINER, `salon_platform` only.
- `class EmailCode(Base)` in `models/identity.py`.

- [ ] **Step 1: Write the failing tests.** `test_platform_cannot_read_code_hashes`, `test_worker_cannot_mark_a_code_verified`, `test_temporary_expiry_needs_must_change` (insert is refused), `test_activate_new_owner_only_touches_invited_owners` (a stylist membership and an active one return false). Update `test_migrations.py`: head `"0037"`, `email_codes` in `TABLES` and `PRIVILEGES`.
- [ ] **Step 2: Run** `SALON_TEST_DB_PORT=55601 bash scripts/run-db-tests.sh -q tests/db/test_owner_onboarding.py tests/db/test_migrations.py`. Expected: FAIL, relation `identity.email_codes` does not exist.
- [ ] **Step 3: Write the migration and models.**
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(db): email codes and temporary passwords (0037)`.

### Task 2: Forced password change

**Files:**
- Modify: `app/modules/identity/{repository,service,principal,router,schemas}.py`, `app/api/access.py`, `app/core/errors.py`
- Create: `app/modules/identity/password_change.py`
- Test: `tests/unit/test_password_change.py`, `tests/db/test_owner_onboarding.py`

**Interfaces — produces:**
- `Principal.must_change_password: bool = False`, read by `find_session` from `credentials.must_change`.
- `allow(*roles, permission=None, temporary=False)`. When the principal must change and the rule is not `temporary`: `AppError(403)` with code `password_change_required`.
- `SessionInfo.must_change_password: bool | None`.
- `POST /api/v1/auth/password/change` `{current_password, new_password}` → 204, rule `allow(*Role except SUPER_ADMIN, temporary=True)`. Sets the password, clears both columns, revokes every session of the account. Rate limit `Limit("password.change", 5, 900)`.
- Sign-in refuses (the usual 401) when `temporary_expires_at` is past.
- `repository.replace_password` also clears `must_change` and `temporary_expires_at`.

- [ ] **Step 1: Write the failing tests.** `test_temporary_password_blocks_every_other_route` (walk `access_rules(app)`; only the session and change routes are `temporary`), `test_change_password_ends_every_session`, `test_change_refuses_the_same_password_again` (422), `test_wrong_current_password_is_401`, `test_expired_temporary_password_cannot_sign_in`, `test_password_reset_clears_temporary_state`, 401 and 403 (Super Admin) for the route.
- [ ] **Step 2: Run** `python -m pytest tests/unit/test_password_change.py -q`. Expected: FAIL, route not found (404).
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** unit and the DB file. Expected: PASS.
- [ ] **Step 5: Commit** `feat(auth): owners must replace a temporary password`.

### Task 3: Email code

**Files:**
- Create: `app/modules/identity/email_codes.py`
- Modify: `app/modules/tenants/{router,schemas}.py`, `app/core/rate_limit.py`, `app/db/outbox.py`, `app/jobs/email_worker.py`, `app/integrations/mail/templates.py`, `app/api/services.py`
- Test: `tests/unit/test_email_codes.py`, `tests/db/test_owner_onboarding.py`, `tests/unit/test_email_worker.py`

**Interfaces — produces:**
- `POST /api/v1/admin/tenants/email-code` `{values:{owner_email, owner_name}}` → 201 `{id}`. 409 when the address already works at a business; 422 for a Super Admin address; 429 after 3 in an hour. Creates the invited account if there is none (as `Invitations.account_for`).
- `POST /api/v1/admin/tenants/email-code/{id}/verify` `{values:{code}}` → 204. 422 wrong or expired; 429 after 5 wrong; 404 for another Super Admin's id.
- `EmailCodes.verified_account(session, *, code_id: UUID, email: str, requested_by: UUID) -> UUID` (raises 422; marks the row used).
- The worker makes the code at send time (`secrets.randbelow(10**6)`, six digits), stores `sha256(f"{id}:{code}")`, sets `expires_at = now + 10 min`.
- `templates.owner_email_code(*, to, name, code) -> OutgoingEmail`: says the code is for confirming the address to the SO-CALLED SALON team, lasts 10 minutes, and to ignore it if not expected. No link.

- [ ] **Step 1: Write the failing tests.** `test_sixth_wrong_try_is_refused_even_with_the_right_code`, `test_wrong_tries_are_kept_when_the_request_fails` (counted in their own transaction), `test_expired_code_is_refused`, `test_resend_replaces_the_earlier_code`, `test_code_of_another_admin_is_404`, `test_fourth_send_in_an_hour_is_429`, `test_code_is_never_logged` (caplog holds no six-digit code), 401 and 403 for both routes.
- [ ] **Step 2: Run** `python -m pytest tests/unit/test_email_codes.py -q`. Expected: FAIL (404).
- [ ] **Step 3: Implement.** A new send marks earlier unused codes of that account and admin as used.
- [ ] **Step 4: Run** unit, worker and DB tests. Expected: PASS.
- [ ] **Step 5: Commit** `feat(tenants): verify the owner's email with a code`.

### Task 4: Create the tenant with a temporary password

**Files:**
- Modify: `app/modules/tenants/{schemas,service,router,repository}.py`, `app/core/security.py`, `app/core/config.py`, `backend/.env.example`
- Test: `tests/unit/test_tenants.py`, `tests/db/test_owner_onboarding.py`, and every existing test that creates a tenant

**Interfaces:**
- Consumes: `EmailCodes.verified_account`, `salon.activate_new_owner`, `identity.has_temporary_password`.
- Produces: `NewTenant.email_code_id: UUID` (required).
  `TenantAccess = {id: str, login_url: str, temporary_password: str | None}` returned by `POST /tenants` (201, `Cache-Control: no-store`).
  `POST /api/v1/admin/tenants/{tenant_id}/temporary-password` → the same shape; 409 once the owner has set their own; limit `INVITATIONS`.
  `security.temporary_password() -> str`: 16 characters from an alphabet without `0 O 1 l I`, via `secrets`.
  Tenant list rows: `owner_status` gains `"temporary"`.

- [ ] **Step 1: Write the failing tests.** `test_create_returns_password_once` (works for sign-in; absent from audit rows and logs), `test_existing_account_gets_no_password`, `test_unverified_email_is_refused` (422), `test_code_for_another_address_is_refused`, `test_code_cannot_be_used_twice` (second create: 422, one tenant), `test_verification_older_than_30_minutes_is_refused`, `test_new_password_replaces_the_old_one`, `test_new_password_refused_after_owner_changed_it` (409), 401, 403, unknown tenant 404.
- [ ] **Step 2: Run** the DB file. Expected: FAIL.
- [ ] **Step 3: Implement.** Everything stays one transaction. Hash the password before opening it (Argon2 is slow). The invitation email is no longer sent for a new tenant; resend and change-email stay for owners invited before this release.
- [ ] **Step 4: Run** the full backend: `python -m ruff check . && python -m pytest tests/unit -q` and `bash scripts/run-db-tests.sh -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(tenants): hand the owner a temporary password`.

### Task 5: Owner sets a new password (apps/web)

**Files:**
- Create: `frontend/apps/web/app/password/change/page.tsx`, `frontend/apps/web/features/account/change-temporary-password.tsx`
- Modify: `frontend/apps/web/lib/session.ts`, `lib/account-actions.ts`, the partner sign-in and page guard
- Test: beside each file

**Interfaces:**
- Consumes: `SessionInfo.must_change_password`, `POST /api/v1/auth/password/change`.
- Produces: `changeTemporaryPassword(previous, form): Promise<ActionResult>`; on success the session cookie is removed and the owner is sent to `/partner/login` with "Password changed. Sign in with the new one."

- [ ] **Step 1: Write the failing tests.** `sends an owner with a temporary password to /password/change`, `refuses two different new passwords`, `signs out after a successful change`, `shows the backend's refusal and keeps the fields`.
- [ ] **Step 2: Run** `corepack pnpm exec vitest run apps/web --testTimeout=60000`. Expected: FAIL.
- [ ] **Step 3: Implement**, using the existing password form styles and `PASSWORD_MIN_LENGTH`.
- [ ] **Step 4: Run tests and** `corepack pnpm typecheck`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(web): set a new password at first sign-in`.

### Task 6: Super Admin screens

**Files:**
- Create: `frontend/apps/admin/features/salons/email-verify.tsx`, `access-card.tsx`
- Modify: `features/salons/{actions.ts,create-tenant.tsx,drawers.tsx}`, `.env.example`
- Test: `features/salons/{actions.test.ts,create-tenant.test.tsx,tenants-view.test.tsx}`

**Interfaces:**
- Consumes: the three routes of Tasks 3 and 4.
- Produces: `sendOwnerCode`, `verifyOwnerCode`, `createSalon` returning `SalonResult & {access?: {loginUrl: string; email: string; password: string | null}}`, `newTemporaryPassword(id, previous)`.

- [ ] **Step 1: Write the failing tests.** `create stays disabled until the email is verified`, `locks a verified email and Change email clears the verification`, `shows login URL, email and password with copy buttons once`, `says the owner keeps their password when none is returned`, `offers Send again and says "requested", not "sent"`, `Manage offers New temporary password only while owner_status is temporary`, `a second click sends nothing`.
- [ ] **Step 2: Run** `corepack pnpm exec vitest run apps/admin/features/salons --testTimeout=60000`. Expected: FAIL.
- [ ] **Step 3: Implement** within the existing form and pop-up styles. The password lives only in the action result: never in a URL, cookie or storage.
- [ ] **Step 4: Run tests and typecheck,** then in a browser with the email worker writing to files: create a tenant, sign in as the owner, change the password.
- [ ] **Step 5: Commit** `feat(admin): create a tenant with verified email and temporary password`.

### Task 7: Records

**Files:** `docs/DECISION_LOG.md` (amends D-017), `docs/API_CONTRACT.md`, `docs/EMAIL_GO_LIVE.md`.

- [ ] **Step 1:** Record the decision, the five routes and the new email kind.
- [ ] **Step 2:** Run `ruff check .`, both full test suites and the secret scan. Expected: PASS, no leaks.
- [ ] **Step 3: Commit** `docs: owner onboarding with a temporary password`.

### Task 8: Tenant categories (run before Task 4)

**Spec:** `docs/superpowers/specs/2026-12-27-tenant-categories-design.md` (approved 2026-12-27).

**Files:**
- Create: `backend/migrations/versions/0038_tenant_categories.py`, `backend/app/modules/tenant_categories/{__init__,router,service,repository,schemas}.py`, `backend/tests/unit/test_tenant_categories.py`, `backend/tests/db/test_tenant_categories.py`, `frontend/apps/admin/features/tenant-categories/*`, `frontend/apps/admin/app/dashboard/tenant-categories/page.tsx`
- Modify: `app/db/models/platform_pages.py`, the Tenant model, `app/main.py`, `app/core/permissions.py`, `tests/db/test_migrations.py`, `features/management/{config.ts,page.tsx}`, `components/console/console-shell.tsx`, `docs/API_CONTRACT.md`
- Pattern to follow: the `menus` module and `features/menus/`.

**Interfaces — produces:**
- `platform.tenant_categories(id, name, position int 0..9999, active, created_at, updated_at)`, unique on `lower(name)`, seeded from the spec; `salon.tenants.category_id uuid NULL` referencing it (no cascade).
- `GET/POST/PATCH /api/v1/admin/tenant-categories`, `DELETE /api/v1/admin/tenant-categories/{id}`; permissions `super_admin.tenant_categories.read|write`; row values `name, position, active, tenants` (count); filter `status=active|inactive`; sorts `order|name|tenants|status`; 409 for a taken name and for deleting a used category; POST without `position` takes the largest plus 10.
- Module slug `tenant-categories`, page `/dashboard/tenant-categories`, under Platform in the menu.

Tests: success, 401, 403, another role, duplicate name whatever the capitals, delete used → 409, delete unused → 204, default position, audit entry.

Task 4 takes `NewTenant.category_id: UUID` (required; 422 for an unknown or inactive one) and `TenantChanges.category_id` (optional). Task 6 adds the Category dropdown to Create tenant and the edit pop-up, filled from the active categories in order.
