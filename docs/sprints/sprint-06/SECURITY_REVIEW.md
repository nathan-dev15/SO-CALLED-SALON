# Sprint 6 security review (S6-T5)

Reviewer: Ananya. Date: 2026-12-20. Branch: `feat/S6-T5-security-hardening`, off `origin/development` (02bb780).

Method: code reading only. No database was available and none was contacted, so nothing in migrations 0013/0014 or the account service has been executed. Every finding is from reading the source. Items that depend on runtime behaviour are marked UNVERIFIED.

## Summary

| Severity | Count |
|---|---|
| Critical | 0 |
| High | 0 |
| Medium | 6 |
| Low | 8 |
| Info | 3 |

No Critical or High finding. The two SECURITY DEFINER functions are well constrained: pinned `search_path`, no arguments, identity taken from the session GUCs, caller check inside the body, and RLS policies that bind the definer role to the session tenant. The largest residual risks are state-machine bypasses and an incomplete deletion model (M-1 to M-6), and the fact that none of 0013/0014 has run against PostgreSQL (see Unverified).

## Findings

### Medium

**M-1. Deleting a customer account leaves a live salon or stylist record behind.**
Evidence: `backend/app/modules/account/service.py:102-117` (`delete_customer`) only cancels the person's customer bookings and anonymises the user. Login accepts any non-admin role per request (`backend/app/modules/identity/service.py:111-125`: the membership check applies only `if role in STAFF_ROLES`), so an owner or stylist can sign in as CUSTOMER and call `DELETE /api/v1/account`. The user row is anonymised and credentials deleted (`service.py:117`, `repository.py:38`), but the owner membership, the active salon and its future appointments stay. The salon is then bookable with nobody able to manage it.
Fix (backend, Vikram): in `delete_customer`, refuse with 409 when the user has any non-disabled membership (`SELECT 1 FROM salon.memberships WHERE user_id = :me AND status <> 'disabled'`), telling them to close the salon or leave as a stylist first. No migration needed; `salon_customer` would need a SELECT policy on own memberships, otherwise do the check as `salon_auth`.

**M-2. A salon closed by its owner is indistinguishable from an admin suspension, and can be reinstated.**
Evidence: `0014_staff_account_closure.py:120` sets `subscription_status = 'suspended'`; `backend/app/modules/admin/service.py:14-21` allows `("suspended","active")`; `backend/app/modules/billing/repository.py:179` sets `subscription_status="active"` unconditionally. A Super Admin can bring back a salon whose owner is anonymised and membership disabled; the salon becomes bookable again with no one to run it.
Fix: new migration 0015 adds `salon.tenants.closed_at timestamptz`, set by `close_own_salon` (replace the function; forward-only), plus a CHECK or application rule that a tenant with `closed_at IS NOT NULL` cannot leave `suspended`. Admin service adds `closed` to `_state()` and has no transition out of it.

**M-3. `POST /api/v1/admin/subscriptions` bypasses the tenant status machine.**
Evidence: `billing/repository.py:173-188` `assign_plan` writes `subscription_status='active'` for any tenant: suspended, rejected, closed or pending. It also takes no `catalog` advisory lock, unlike `admin/service.py:126`.
Fix: in `assign_plan` restrict to `WHERE id = :t AND rejected_at IS NULL AND subscription_status <> 'suspended'` (return 409 otherwise), set status only when it was `trial`, and take `advisory_lock(session, "catalog", tenant_id)`.

**M-4. Irreversible account closure needs only the bearer token.**
Evidence: `account/router.py:22-49`, `account/schemas.py:11` (`confirm: Literal[True]`). A stolen session token (cookie lifetime up to 1 h, `apps/web/lib/actions.ts`) can close a salon, cancel every booking and erase the owner. `confirm: true` is a flag, not a second factor.
Fix: add `password: str` to `ConfirmDeletion`, verify it in the service before the transaction (reuse the sign-in verifier and its rate limit `LOGIN_ACCOUNT_AND_IP`), then ask for it in the UI. The frontend deliberately sends exactly `{"confirm": true}` today because the backend uses `extra="forbid"`.

**M-5. The 0013 anonymise policy is not bound to the caller or to non-admins.**
Evidence: `0013_account_anonymisation.py:23-26`: `USING (status <> 'anonymised')` with no `id = app.current_user_id()`. Any `salon_auth` code path can anonymise any user, including a Super Admin. `anonymise_user` filters by id (`account/repository.py:24`), so only the application layer protects it.
Fix: new migration replacing the policy with `USING (status <> 'anonymised' AND id = app.current_user_id() AND NOT EXISTS (SELECT 1 FROM identity.platform_admins p WHERE p.user_id = users.id))`. Note the service calls `set_scope(Scope(user_id=...))` in the customer path (`service.py:109`); the owner and stylist paths keep the session scope, so the GUC is set in all three.

**M-6. Owner closure leaves other staff and co-owners active.**
Evidence: `0014:118-131` disables only the closing owner's own membership. Other owners and all stylists keep `status='active'` and live sessions on a suspended tenant. If M-2 is not fixed, reinstatement would also reactivate them silently.
Fix: in a replacement `close_own_salon`, disable all memberships of the tenant (needs the policy `USING tenant_id = MY_TENANT AND status = 'active'`) and revoke their sessions in the service. Decide with the Product Owner whether co-owner closure should be allowed at all (today one owner closes the salon for all).

### Low

**L-1. Unvalidated UUID strings in billing.** `billing/schemas.py:20-23` types `tenant_id` and `plan_id` as `str`; `billing/router.py:127-128` calls `UUID(...)`, so a malformed value raises `ValueError` and returns 500. Fix: type them `UUID` (as `Update` already does for `id`).

**L-2. Plan price accepts NaN and unbounded values.** `billing/schemas.py:11,16` `Decimal` with no bounds. `NaN` passes `CHECK (price >= 0)` in PostgreSQL (NaN sorts above all numbers); a very large value overflows `numeric(10,2)` and returns 500. `billing_interval` is a free `str`; a bad value hits the `plans_billing_interval` CHECK and returns 500. Fix: `price: Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]`, `billing_interval: Literal["monthly","yearly"]`.

**L-3. `identity.rate_limits` has no row security at all.** Evidence: `0002_identity_audit_outbox.py:396-406` (`SECURED` omits it; the comment says it is the one table without row security), `0002:355-357` grants `salon_ratelimit` SELECT/INSERT/UPDATE (all columns) and `salon_worker` DELETE. It is not "ENABLE without FORCE": RLS is never enabled, so `FORCE` is moot. Exposure is limited to those two roles and the table holds only HMAC keys and counts, but it breaks the "every table forced" invariant. Fix: migration 0015 `ALTER TABLE identity.rate_limits ENABLE ROW LEVEL SECURITY; ... FORCE ...;` with permissive policies `FOR SELECT, INSERT, UPDATE TO salon_ratelimit USING (true) WITH CHECK (true)` and `FOR SELECT, DELETE TO salon_worker USING (true)`. Add a DB test asserting `relforcerowsecurity` for every table.

**L-4. No tighter limit on destructive or heavy routes.** `backend/app/api/access.py:39-40`: every signed-in request is counted, so all new routes are covered by `ACCOUNT_READS` (300/min) and `ACCOUNT_WRITES` (60/min) per account (verified by reading; the access rule is declared on every route). But `DELETE .../account` has no dedicated limit and `GET /api/v1/admin/reports` (`admin/repository.py:204-237`, a 30-day aggregate over all appointments of all tenants) is allowed 300/min. Fix: add `Limit("account.delete", 3, 3600)` and `Limit("admin.reports", 6, 60)` in `core/rate_limit.py` and count them in the routes; cache the report for 60 s.

**L-5. `0014` policies are broader than the two functions need.** `tenants_salon_owner_update` (`0014:43-44`) lets a statement run as `salon_owner` for the session tenant change any column as long as the result is suspended (for example `plan_id`, `approved_at`). `appointments_salon_owner_update` accepts any confirmed to cancelled change for the session tenant, not only future ones. All of this is reachable only by code running as `salon_owner` (the two functions and migrations), and the function bodies narrow it, so this is defence in depth. Fix: if wanted, a BEFORE UPDATE trigger on `salon.tenants` rejecting changes to columns other than `subscription_status` when `current_user = 'salon_owner'`.

**L-6. Account service ordering and role switch are untested against a database.** `account/service.py:144` does `switch_role(session, DbRole.TENANT)` inside a stylist transaction; `db/session.py:121` raises `ValueError` when the role is not in the session's allowed set. If the stylist database object is not allowed `TENANT`, `DELETE /api/v1/stylist/account` returns 500 and rolls back (fails closed, but the feature would not work). UNVERIFIED.

**L-7. Customer bookings of staff are not cancelled.** An owner or stylist who also has future bookings as a customer elsewhere keeps them after anonymisation (see M-1). Folded into the M-1 fix by refusing, or call `cancel_future_bookings_for_user` in the staff paths.

**L-8. Possible residual PII after erasure.** Queued `messaging.email_outbox` rows for the old address, and `audit.events.source_ip`, are not cleared by `service._anonymise` (`service.py:77-84`). `delete_one_time_tokens` cascades the token emails only. UNVERIFIED which columns the outbox keeps. Fix: have the worker purge outbox rows for an anonymised user, and set a retention period for `source_ip`.

### Low findings: status (2026-12-23, branch `fix/S6-low-findings`)

| # | Status | How |
|---|---|---|
| L-1 | Fixed | `SubscriptionAssign` ids are `UUID`; a malformed value is 422 |
| L-2 | Fixed | `Price` refuses NaN, infinity, negatives and more than numeric(10,2); interval is `monthly` or `yearly` |
| L-3 | Fixed in code, 0017 | Row security forced on `identity.rate_limits` with one policy per command per role; catalogue test no longer excepts it. Applied to the dev database (it is now at 0019) |
| L-4 | Fixed | Account closure already had `ACCOUNT_CLOSURE` (the M-4 fix); `GET /admin/reports` now 6 a minute per admin. No report cache: the limit bounds the cost |
| L-5 | Accepted | Defence in depth only; reachable by the two definer functions and migrations, whose bodies narrow it. A trigger can be added later |
| L-6 | Resolved by reading | `API_ROLES` allows `TENANT` and `CUSTOMER`, and the stylist uses the API database. Hand test of `leave_as_stylist` on the dev database passed earlier |
| L-7 | Fixed | Owner and stylist deletion now cancel their own future bookings as a customer and release holds, audited as `account.own_bookings_cancelled` under the sign-in role |
| L-8 | Partly | The outbox stores a user id and non-personal booking values, no address, and the email worker already skips anonymised accounts. `audit.events.source_ip` retention is a policy decision for the Product Owner and is not changed |

### Info

- **I-1.** SQL injection: none found. `admin/repository.py:204-237` (`_REPORT`) is a constant string with no interpolation and no parameters. `account/repository.py:59-62` builds SQL with an f-string, but only from two constants; consider two explicit statements so the pattern is not copied. Every other query in the admin and billing modules uses SQLAlchemy expressions.
- **I-2.** Role guards and tenant isolation are sound. All admin and billing routes use `allow(Role.SUPER_ADMIN, permission=...)`, which also requires `mfa_verified` (`api/access.py:66-68`); `assert_access_declared` fails start-up if a route has no or more than one rule. Owner routes take the tenant from the principal, never the request (`billing/service.py:92`). The `{tenant_id}` path parameter in `PATCH /admin/tenants/{id}/status` is a `UUID`.
- **I-3.** The RLS design trusts the `app.*` settings, which any SQL running on a connection could set. This is the standard pattern here and the server is the only caller; it matters only if SQL injection is ever introduced.

## Migration 0014 and 0013 checklist

| Check | Result |
|---|---|
| `search_path` | `SET search_path = pg_catalog, pg_temp` on all three functions; every other object is schema-qualified (`app.current_user_id()`, `salon.*`, `booking.*`). Good. |
| Who can execute | `0001` runs `ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ... FROM PUBLIC` as `salon_owner` (alembic `env.py` does `SET ROLE salon_owner`), so `cancel_future_appointments(target_tenant, target_stylist)` is not callable by the API roles. This function takes arbitrary tenant ids, so a missing revoke would be cross-tenant cancellation. UNVERIFIED at runtime: confirm with `\df+ salon.cancel_future_appointments` that the ACL is owner-only. |
| Caller check | `close_own_salon` requires an active owner membership of the session tenant for the session user; `leave_as_stylist` requires an active stylist membership and the session stylist id. Both fail with `insufficient_privilege`. |
| Privilege escalation | None found: no arguments, fixed effects (suspend, disable own membership, anonymise own stylist record, cancel, release). `GRANT EXECUTE` is `salon_tenant` for `close_own_salon` and `salon_stylist` for `leave_as_stylist` only. |
| Cross-tenant reach | The function bodies filter by the session tenant, and the new UPDATE/DELETE policies repeat `tenant_id = app.current_tenant_id()` so the definer role is bound twice. Pre-existing `salon_owner` SELECT policies are `USING (true)` (0003:315, 0007:315/347, 0008:192-194); that is read-only reach for the definer role and not used beyond the tenant filter. |
| Policy composition with 0005 | `memberships_salon_owner_update` (invited to active) and the new `memberships_salon_owner_leave` (own active to disabled) are permissive and OR together; no widening beyond the union of the two. |
| Broader than needed | See L-5. |
| 0013 | Narrow in shape (the exact anonymised row) but not bound to the caller: M-5. |
| Downgrade | Drops functions and policies in reverse order; fine. |

## CSP (PB-24)

Both apps already send a nonce-based CSP from `proxy.ts` through `packages/ui/csp.ts` (verified in `apps/web/proxy.ts`, `apps/admin/proxy.ts`, tests in `csp.test.ts` and both `proxy.test.ts`). The `next.config.ts` files deliberately send none, so a response carries one policy.

- Good: `script-src 'self' 'nonce-...' 'strict-dynamic'`, no `unsafe-inline` for scripts, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`, `frame-ancestors 'none'`, new nonce per request.
- Nonces only reach dynamically rendered pages. `next build` output for both apps shows every page as dynamic (`ƒ`) except `/robots.txt` in admin, so no page is prerendered without nonces today. A future static page would have its scripts blocked: keep it this way or add `export const dynamic = 'force-dynamic'`.
- **Low:** `style-src 'self' 'unsafe-inline'` (comment cites the built-in Next.js not-found page). Style injection is a weaker risk than script injection but allows CSS-based data exfiltration. Fix: nonce styles, or provide a custom `not-found.tsx` and drop `unsafe-inline`.
  - **Fixed 2026-12-23 (`feat/PB-24-nonce-csp`).** Production now sends `style-src 'self'`; `'unsafe-inline'` stays in development only, where hot reload injects styles. The admin app got its own `not-found.tsx` (the web app already had one); no app code writes inline styles. Checked on production builds of both apps in Chromium: 8 pages including the three 404 pages, 0 CSP violations, and an injected `<style>` block does not apply.
- Changed in this task: production adds `upgrade-insecure-requests`; both apps add `Cross-Origin-Opener-Policy: same-origin`. Tests updated.
- Not done: a `report-to` endpoint, because the backend has no CSP-report route.

## Frontend changes in this task (apps/web)

- Account deletion UI: `features/account/delete-account.ts` (server action, endpoint chosen from the session role, body `{"confirm": true}` validated by a strict Zod object, requires typing `DELETE`, clears the cookie and redirects on 204) and `delete-account-panel.tsx` (confirm dialog with role-specific consequences). Shown on `/account/profile` (customer), `/partner/salon` (owner) and `/stylist/profile` (stylist). New env names `ACCOUNT_DELETE_PATH`, `PARTNER_ACCOUNT_DELETE_PATH`, `STYLIST_ACCOUNT_DELETE_PATH` are in `.env.example` and must be set in every environment.
- Suspended-salon banner: shown on every owner (TENANT_ADMIN) management screen when `GET /api/v1/partner/subscriptions` reports `subscription_status = "suspended"` (`salonSuspended` in `features/management/repository.ts`). It adds one backend read per owner page view, counted against the 300/min read limit.
- **Gap, stylist banner (closed 2026-12-24, `feat/S6-stylist-suspended-banner`; `SessionInfo.salon_status` added and the banner shown on the stylist screens):** a stylist could not read the salon status: `GET /api/v1/session` (`identity/router.py:98-105`, `SessionInfo`) has no such field and `/partner/subscriptions` is owner-only. Proposed backend patch: add `salon_status: Literal["active","suspended"] | None` to `SessionInfo`, read from `salon.tenants` (the `salon_stylist` role already has SELECT on its own tenant, 0003:180). The frontend can then reuse `SuspendedBanner` for `STYLIST`.

## Unverified

- Migrations 0013 and 0014, the account service, and the admin/billing routes against PostgreSQL (no database available).
- The function ACL on `cancel_future_appointments` (see checklist).
- L-6 (`switch_role` to `TENANT` in the stylist path) and L-8 (what the outbox stores).
- Playwright e2e was not run.
