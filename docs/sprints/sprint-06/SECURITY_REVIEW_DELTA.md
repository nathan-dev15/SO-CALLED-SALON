# Sprint 6 security review of the delta (S6-T5 follow-up)

Reviewer: Ananya. Date: 2026-12-24. Branch: `docs/S6-security-delta-review`, off `origin/development` (5c3a9b3).

## Verdict

**SHIP WITH CONDITIONS.**

No Critical and no High finding: 2 Medium, 5 Low, 5 Info. By reading the code and migrations I found no way for one salon or one person to reach another's data and no route open to the wrong role. The production CSP has no `unsafe-inline` or `unsafe-eval` (executed), gitleaks found nothing in the git history, and the email templates I tested allow no header or markup injection. The two Medium findings are a hole in the account-deletion rules (D-2) and a database statement that should fail whenever it runs (D-1). No database was available, so most database behaviour is static only: see "Not verified".

The release can go once these four conditions are met:

| # | Condition | Finding |
|---|---|---|
| C-1 | Make `DELETE /api/v1/stylist/account` refuse with 409 when the person still holds another active membership (an owner who also lists themself as a stylist), and add a test. Or the Product Owner accepts the risk in writing. | D-2 |
| C-2 | Fix `assign_plan` (drop `Plan.name` from the `RETURNING` list), then run `tests/db` and `tests/integration` (909 tests, 106 new in Sprint 6) on a disposable PostgreSQL against the release commit. None of them has run since it was written, and D-1 is expected to fail there. | D-1 |
| C-3 | Deploy in this order: migrations 0018 and 0019, then the email worker, then the API. Merge 0019 only together with `feat/S6-salon-approved-email`. | D-7 |
| C-4 | Rotate the passwords that were shared in chat (open item in `docs/PHASE_PLAN.md`, 2026-12-24) before any environment other than local development can be reached. I did not see them and did not look for them. | none |

Scope B: both feature branches can merge once the conditions hold. `feat/S6-salon-approved-email` (5d9dcff) needs migration 0019 and the order in C-3. `feat/S6-stylist-suspended-banner` has no finding. The banner branch holds 7 commits (tip 89e53bb), not the 1 named in the request: the 6 later commits (web session schema, banner wording, day-off screen, tests, API contract) were reviewed too.

## What was reviewed

- Scope A: `git log origin/uat..origin/development` (14 commits) and `git diff --ignore-cr-at-eol origin/uat...origin/development` (29 files, +1168/-35; the raw diff shows +4586/-3453 because several files changed line endings only). Migrations 0015 to 0018 (0015 and 0016 already sit in `uat`, they were re-read because the task lists them), the account, admin, billing, email-worker and template code, CSP and both `proxy.ts`, the admin `not-found.tsx`, the Super Admin runbook, and the route tests.
- Scope B: `origin/feat/S6-salon-approved-email` and `origin/feat/S6-stylist-suspended-banner`, each diffed against `origin/development`.
- The old review (`SECURITY_REVIEW.md`) was re-read first; settled findings are not repeated, and each status claim in it is checked below.
- Method: reading the code and migrations, plus throw-away Python and Node snippets on pure functions (nothing committed). I never connected to a database. Anything that needs PostgreSQL is marked **static only: needs PostgreSQL to confirm**.

## Findings

| ID | Severity | Where | Evidence | Recommendation | Blocks release |
|---|---|---|---|---|---|
| D-1 | Medium | `backend/app/modules/billing/repository.py:83-89` | `assign_plan` returns `Plan.name` from an `UPDATE ... RETURNING` that has no `FROM`. PostgreSQL refuses that when it parses the statement, so every `POST /api/v1/admin/subscriptions` with an existing plan should answer 500, the 409 and 404 answers included. Static only: needs PostgreSQL to confirm | Drop `Plan.name` from `returning(...)`; use the plan the service already read (`billing/service.py:76`) | C-2 (not a security risk, fails closed) |
| D-2 | Medium | `backend/app/modules/account/service.py:136-148` | An owner who also lists themself as a stylist can sign in as STYLIST and delete the account: only the stylist membership ends, the person is anonymised, the owner membership stays active, the salon stays open with nobody able to run it. `delete_customer` has the check (`:99-104`), `delete_stylist` has none. Static only: needs PostgreSQL to confirm | After `leave_as_stylist`, refuse with 409 (the transaction rolls back) while `has_active_membership` is still true; add a unit test and a DB test | C-1 |
| D-3 | Low | `backend/app/modules/tenants/service.py:121-122`, `tenants/schemas.py:20`, `0003:158`, `0008:52` | Legacy `PATCH /api/v1/admin/tenants` with `status: approved` sets `approved_at` on a rejected salon. The new state machine has no way back from rejected, but the public listing and `is_bookable_tenant` test only `approved_at` and `subscription_status`, never `rejected_at`, so the salon becomes public and bookable, with no email. Super Admin only | Refuse `approved` for a rejected or closed salon, or route it through `change_tenant_status`; add `rejected_at IS NULL` to both database tests in a new migration | No |
| D-4 | Low | `0002:297-304`, `0018:41-44`, `0019:38-41` | The `email_outbox` INSERT policies do not bind who a mail is for. `salon_tenant` may insert any kind the CHECKs allow, for any user id, in its own tenant. `salon_platform` may insert `invitation`, `salon_rejected` and `salon_approved` for any tenant and user; 0018 and 0019 widen that policy. Reachable only by SQL running as those roles (injection or an application bug) | New migration: `salon_tenant` limited to the three booking kinds; the platform notice kinds limited to a real tenant and that tenant's owner | No |
| D-5 | Low | `backend/app/modules/customer/repository.py:100-102`, `customer/service.py:91-93`, `jobs/email_worker.py:45,111` | Since 88b05f8 the worker really sends `account_exists`; before, it marked it `failed: unsupported_kind`. An anonymous caller can now make a real email go to any registered address: 3 an hour per address (`REGISTRATION_EMAIL`), 5 an hour per IP, 100 an hour in all (`REGISTRATION_ALL`, which also lets one caller stop all new registrations for the hour: pre-existing). The mail has no link | Accept and record it; optionally cap sends per recipient per day in the worker | No |
| D-6 | Low (privacy) | `0015:57-63`, `0014:49-51`, `account/service.py:93-117`, `staff/service.py:150-165` | A stylist's profile row (display name, phone, specialty, bio) is scrubbed only when that stylist leaves through `leave_as_stylist`. If the owner closed the salon or deactivated them first, the row stays as it was; the person can then only use the customer route, which does not touch it. Static only: needs PostgreSQL to confirm | In `close_own_salon` scrub every stylist row of the closed salon (it can never reopen); scrub a person's stylist rows when they are anonymised by any route. Retention is a Product Owner decision (Q2) | No |
| D-7 | Low (rollout) | `jobs/email_worker.py:111-112`, `admin/service.py:138-158` | Order matters. API before migration 0018 or 0019: the status change fails with 500 and rolls back (the CHECK or policy refuses the insert), which fails closed. API before worker: the row is marked `failed: unsupported_kind` and the email is lost for good, because `failed` is never retried | Migrations, then worker, then API; merge 0019 only with the approved-email branch | C-3 |
| D-8 | Info | `0018:47-53`, `0019:44-50` | Downgrade deletes the new kinds as `salon_owner`, which has no policy on `email_outbox` under forced row security, so it deletes nothing and re-adding the CHECK fails if such rows exist. Dropping and re-adding the CHECK also rescans the table under an exclusive lock. Static only | Treat 0018 and 0019 as forward-only | No |
| D-9 | Info | `backend/app/core/rate_limit.py:85-100`, `jobs/cleanup_worker.py`, `0017:29-30`, `db/models/identity.py:158` | Nothing deletes expired rows from `identity.rate_limits`, although 0017 gives the worker a DELETE policy: rows grow with every new account, IP or address key. The `RateLimit` docstring still says "so no row security" | Add `DELETE ... WHERE expires_at < now()` to the cleanup worker; fix the docstring | No |
| D-10 | Info | `docs/sprints/sprint-06/SECURITY_REVIEW.md:71-72`, `:43-45` | Status text is out of step: L-3 says "Not yet applied to the dev database" (it is at 0018); L-4 calls the closure limit "(M-2 fix)", it is the M-4 fix; there is no status table for M-1 to M-6; M-6 speaks of co-owners, which cannot exist (`memberships_one_owner_key`: one non-disabled owner per salon) | Update that file; the checked status is in this one | No |
| D-11 | Info | tests, see "New route tests" | `GET /api/v1/partner/subscriptions` has no 403 test for a stylist or a customer, and its other-salon test has no positive control. `salon_status` on `/session` is tested only with fakes. No new route test has run against PostgreSQL | Add the cases; run the suite (C-2) | No |
| D-12 | Info | `frontend/packages/ui/csp.ts`, both `proxy.ts` | The production CSP is correct (executed below) but no automated browser test sees it: the e2e gate runs `next dev`, which sends the development policy. The "8 pages, 0 violations" claim is a one-off manual check | Add one production-build browser check (three pages and a 404) to the final QA re-run | No |

### D-1 detail

- Reproduction (static): `POST /api/v1/admin/subscriptions` as a Super Admin with an existing tenant that is `trial` or `active`, and an existing plan. `assign_plan` (`billing/repository.py:69-90`) compiles to `UPDATE salon.tenants SET ... WHERE ... RETURNING salon.tenants.id, salon.tenants.name AS tenant_name, platform.plans.name AS plan_name, ...`. I compiled it offline with SQLAlchemy's PostgreSQL dialect: there is no `FROM platform.plans`.
- Expected: 200 with the row (409 for a suspended, closed or rejected salon, 404 for an unknown one). Actual (expected from PostgreSQL's rules, not run): `missing FROM-clause entry for table "plans"`, raised when the statement is analysed, so every call that reaches it is a 500 and nothing changes. Five of the 106 new tests go through it (`test_sprint6_admin.py:231`, the three 409 cases, and the unknown-salon 404 case) and should fail.
- Why nobody saw it: `tests/unit/test_billing.py:98` replaces `assign_plan` with a stub, and the integration tests that would run it have never run. The statement has been this way since S6-T1.
- Proven by: execution of the SQL compile; the PostgreSQL error is by reading the rules.

### D-2 detail

- Reproduction (static): (1) the owner calls `POST /api/v1/partner/stylists` with their own email: `staff/service.py:47-49,85-86` makes the stylist membership active at once. (2) The owner signs in at `/stylist/login`; sign-in picks the membership by the role asked for (`identity/service.py:121-123`), and `memberships_one_active_business_excl` allows an owner and a stylist membership in the same salon. (3) `DELETE /api/v1/stylist/account` with the password: `leave_as_stylist` (`0014:139-155`) ends only the `role = 'stylist'` membership, cancels that stylist's bookings and scrubs the record; then `_anonymise` (`account/service.py:30-37`) anonymises the person, deletes the credentials and revokes every session.
- Expected: the same refusal as `delete_customer` ("Close your salon or leave it as a stylist before deleting this account"), or the salon is closed through the owner route.
- Actual: the owner membership stays `active` on an anonymised person with no password and no email. The salon stays approved, listed and bookable; nobody can sign in as its owner; the Super Admin can only suspend it. No unit test covers the stylist route with a second membership (`tests/unit/test_account_deletion.py:76-80` stubs `has_active_membership` for the customer route only).
- Cross-tenant effect: none. A person has one active business (the exclusion constraint), so this can only happen inside one salon.
- Proven by: reading, with every step traced. Needs PostgreSQL to confirm.

### D-3 to D-7, short

- D-3 reproduction: reject a pending salon with `PATCH /api/v1/admin/tenants/{id}/status`, then `PATCH /api/v1/admin/tenants` with `{"id": "...", "values": {"status": "approved"}}`. `set_approved` (`tenants/repository.py:154-157`) writes `approved_at`. `LISTED_TENANT` (`0003:158`) and `is_bookable_tenant` (`0008:48-52`) then accept the salon, and no application code filters `rejected_at` on a public path (grep of `app/`). The admin app still offers this route for "Withdraw approval" (`frontend/apps/admin/features/salons/actions.ts:100-109`).
- D-4 matrix I worked out from the policies: `salon_auth` cannot insert the new kinds (its policy lists the four account kinds); `salon_customer` is bound to its own user, its own tenant and the booking kinds; `salon_tenant` has no kind or user binding; `salon_platform` has no tenant or user binding. The table CHECKs keep notice rows free of tokens, appointments and snapshot data, so the most a misuse could add is a notice mail that names a salon, sent to a user id the caller must already know.
- D-5: the notice text contains no link, so the mail carries no phishing link of its own; at worst it is nuisance mail.
- D-6: the 0014 policy `stylists_salon_owner_update` lets the definer role touch only the caller's own stylist record (`MY_STYLIST_RECORD`), so scrubbing the other records needs a policy change as well as a function change.
- D-7: the approved-email branch only enqueues after `approve_tenant`, inside the same transaction as the status change, so a rejected insert rolls the approval back.

## Status of the claims in `SECURITY_REVIEW.md`

| Claim | True in the code? | How checked |
|---|---|---|
| L-1 fixed: ids are `UUID`, malformed is 422 | Yes | Executed: `SubscriptionAssign` refuses "nope", integers, None and extra fields; `billing/router.py:68-73` passes the UUIDs on |
| L-2 fixed: `Price` and `BillingInterval` | Yes | Executed: price refuses NaN, sNaN, Infinity, -Infinity, -1, 100000000.00, 0.001, 1E+8, "", "abc", None, True; accepts 0, 49.99, 99999999.99, 1E+7, " 10 "; interval refuses "weekly", "", None, "MONTHLY" |
| L-3 fixed in code (0017) | Yes in code; "not yet applied to the dev database" is stale | Read 0017 against `_COUNT` and `_GIVE_BACK`: INSERT, UPDATE and SELECT are all granted to `salon_ratelimit`. Dev database is at 0018 per the Team Lead. No DB test has run |
| L-4 fixed: reports 6 a minute | Yes | Read `core/rate_limit.py:41`, `admin/router.py:36-40` (counted after the role guard, per admin id); unit tests `test_admin_management.py:209-226` pass. The "(M-2 fix)" label should be M-4 |
| L-5 accepted | Agree | Only the definer functions and migrations run as `salon_owner` |
| L-6 resolved by reading | Yes, by reading | `db/roles.py:20-29` lets the API connection take TENANT and CUSTOMER. The hand test on the dev database was not re-run |
| L-7 fixed | Yes, by reading | `account/service.py:55-74` runs after the salon work and before `_anonymise`, as `salon_customer` with the person's own id, and audits `account.own_bookings_cancelled` as `salon_auth` |
| L-8 partly | Matches the code | The worker skips `disabled` and `anonymised` recipients (`email_worker.py:115`); outbox rows hold ids and non-personal values (CHECK `email_outbox_snapshot`, `0002:215-221`) |
| CSP: production `style-src 'self'` | Yes | Executed (see Verified OK) |
| CSP: "8 pages, 0 violations in Chromium" | Not re-checked | See D-12 and Not verified |
| M-1 customer deletion leaves a live salon | Partly | Customer route yes (`account/service.py:99-104`); stylist route no: D-2 |
| M-2 closed salon cannot return | Yes, by reading | `0015:101-105` column and CHECK; `closed_at` is not in `salon_platform`'s column grant (`0003:232-233`, `0012:24`); `admin/service.py:118-126` tests closed first; no transition leaves "closed" |
| M-3 plan assignment bypasses the machine | WHERE clause yes, success path broken | `billing/repository.py:71-75`, catalog lock at `billing/service.py:80`; D-1 |
| M-4 password step-up | Yes, by reading | `account/service.py:77-90`; `ACCOUNT_CLOSURE` 5 per 15 minutes, counted before the check and given back on success; the web action sends `{confirm: true, password}` (`delete-account.ts:14,40`) |
| M-5 anonymise policy | Yes, by reading | 0015 and 0016 together; composition worked out under Verified OK |
| M-6 other staff left active | Yes, by reading | `0015:57-58` disables every non-disabled membership of the salon; sessions re-read the membership on each request (`identity/service.py:196-250`) |

## New route tests: 401, 403, other tenant

106 route tests were collected (`pytest --collect-only`): 82 in `test_sprint6_admin.py` and 24 in `test_sprint6_account_closure.py`. None has run (they need a PostgreSQL superuser). The unit tests that do run (711 passed) cover most of the same ground with fakes.

| Route | 401 | 403 for the wrong roles | Other tenant or person | Gap |
|---|---|---|---|---|
| 11 admin routes (users, audit, reports, settings GET and PATCH, plans GET, POST, PATCH, subscriptions GET and POST, tenants/{id}/status PATCH) | Integration, all 11; unit tests cover the admin and billing routes with fakes | Integration: owner, stylist, customer and a second owner on all 11; unit: owner and stylist on the admin routes, owner, stylist and customer on the billing routes | Not applicable (platform-wide); status change: unknown id 404 and "a decision on one salon leaves the other alone" | An admin session without MFA is tested at the guard (`tests/unit/test_access.py:175-177`), not per route |
| `GET /partner/subscriptions` | Yes | Unit: Super Admin only | `test_an_owner_reads_only_their_own_subscription` asserts the other salon's id is absent from the other owner's answer, with no positive control | **No stylist or customer 403 anywhere** |
| `DELETE /partner/account`, `/stylist/account`, `/account` | Yes, all three (unit and integration) | Yes, each route against every other role (unit includes Super Admin) | Closing one salon and one stylist leaving leave other salons untouched; customer route refuses with 409 when the person runs a salon | **No test for an owner who is also a stylist on the stylist route (D-2)** |
| `GET /api/v1/session` field `salon_status` (banner branch) | Yes | Not a role route; nobody but a stylist gets the field | Tenant comes from the principal, so a stylist cannot ask about another salon | Fakes only: no DB test of the read as `salon_stylist` |
| `GET /admin/reports` limit | n/a | n/a | n/a | Unit: the route counts `ADMIN_REPORTS` under the admin's id and passes a 429 through. Integration: the seventh call in a minute gets 429 |

## Verified OK

Method tags: [E] executed by me, [R] read, [TL] verified live by the Team Lead, read-only (relayed to me; I did not run it).

1. [TL] All 10 application SECURITY DEFINER functions are owned by `salon_owner`, have `search_path` pinned to `pg_catalog, pg_temp`, and have EXECUTE revoked from PUBLIC (dev database at 0018). `salon.cancel_future_appointments(target_tenant uuid, target_stylist uuid)` is granted to `salon_owner` only: no application role can call it, only `close_own_salon` and `leave_as_stylist` reach it. `close_own_salon()` goes to `salon_tenant`, `leave_as_stylist()` to `salon_stylist`, `accept_invitation(bytea)` and `identity.is_platform_admin(uuid)` to `salon_auth`, `is_bookable_tenant(uuid)` to `salon_customer`, and the four trigger functions to `salon_owner` only. This closes the "function ACL unverified" item of the old review. The function bodies and the row security behaviour are still static only.
2. [R] 0015 `CREATE OR REPLACE FUNCTION salon.close_own_salon()` keeps SECURITY DEFINER and the pinned `search_path`, takes no argument, takes user and salon from `app.current_*`, checks the active owner of the session salon, and uses schema-qualified names. `CREATE OR REPLACE` keeps the owner and ACL, which the live check [TL] confirms.
3. [R] Anonymise policy after 0015 and 0016. Permissive policies are OR-ed separately for USING and WITH CHECK, and `users_salon_auth_update` (`0002:255`) still selects any non-anonymised row. A row can only get `status = 'anonymised'` through the 0013 policy, whose WITH CHECK now demands `id = app.current_user_id() AND NOT identity.is_platform_admin(id)` and the anonymised shape. So `salon_auth` can anonymise only the session's own non-admin row. 0016's header states the same reasoning.
4. [R] 0017: row security enabled and forced; five per-command policies (`salon_ratelimit` SELECT, INSERT, UPDATE; `salon_worker` SELECT, DELETE). `INSERT ... ON CONFLICT DO UPDATE ... RETURNING` needs INSERT, UPDATE and SELECT, all present; the give-back UPDATE needs UPDATE and SELECT, present. Grants are unchanged from 0002, so no role gains access. Static only for the runtime behaviour.
5. [R] 0018 and 0019: `ALTER POLICY ... WITH CHECK` replaces only the check on `email_outbox_salon_platform_insert`; `salon_auth` can insert only the four account kinds, so it cannot queue the new kinds; `salon_customer` is bound to itself, its tenant and the booking kinds; the existing CHECKs make notice kinds carry no token, no appointment and an empty snapshot. A new notice kind needs no secret or link.
6. [R] A closed salon stays closed: the CHECK `tenants_closed_stays_suspended`, no `closed_at` column grant to `salon_platform`, `_state()` testing closed first, and no transition out of closed.
7. [R] Every admin route (all 11 method and path pairs) is `allow(Role.SUPER_ADMIN, permission=...)`, which requires a verified second factor (`api/access.py`; guard test `tests/unit/test_access.py:175-177`). Every mutation writes an audit row: `tenant.status_changed`, `settings.updated`, `plan.created`, `plan.updated`, `subscription.assigned`. `{tenant_id}` is a UUID path parameter and the admin web action checks it before building the URL. There is no extra step-up for irreversible actions (reject, suspend); the confirm dialog is the only gate. I treat that as a design choice, not a defect.
8. [R] `change_tenant_status`: the state machine is the whole `_TRANSITIONS` set, a catalog advisory lock serialises decisions, an unknown move is 422, and the rejection email uses `event_id = tenant_id` with `UNIQUE(kind, event_id)` and `ON CONFLICT DO NOTHING` (no `RETURNING`, so no SELECT is needed), so a repeat sends nothing. Only a Super Admin can trigger it, once per salon.
9. [E] Email templates `salon_rejected`, `salon_approved` (branch), `account_exists`, `invitation`, with hostile names and salon names (`<script>`, CR LF, U+2028, NEL, zero-width and right-to-left marks, NUL): no extra MIME header (only From, To, Subject, Date, Message-ID, MIME-Version, Content-Type), no CR or LF in the Subject, HTML escaped, and the notices contain no link or `href`. `_one_line` collapses every Unicode line separator. `is_address` refuses CR LF, comma, semicolon, angle brackets, quotes, spaces, double `@` and U+2028; `to_mime` with CR LF in the recipient raises a permanent `SendError`.
10. [R] Worker (`jobs/email_worker.py`): an unknown kind is terminal; retries stop at 5 attempts with 1, 5, 15, 60 minute delays; a send error keeps only the exception type in the log; a template error is caught and retried like a send error; a failing row gets a later `next_attempt_at`, so it does not block the others; `disabled` and `anonymised` recipients and a missing address are skipped. Delivery is at least once (a crash between send and record repeats the mail), which is acceptable for notices.
11. [R] Account closure reach: owner and stylist deletion take the person, salon and stylist from the session (`actor.principal`), never the request; the booking steps run as `salon_customer` bound to `customer_id = app.current_user_id()`; the audit rows are written as `salon_tenant`, `salon_stylist` or `salon_customer` for the salon steps and as `salon_auth` for `account.own_bookings_cancelled`; `audit.events` has append-only triggers and no UPDATE or DELETE grant, so the audited person cannot change the rows. The 5 per 15 minutes `ACCOUNT_CLOSURE` limit is counted before the password check.
12. [R] `salon_status` (banner branch, `identity/router.py:101-111`): returns a value only for STYLIST, with the tenant and stylist ids from the principal, read as `salon_stylist` (policy `OWN_ID`, `0003:180`), and maps `trial` and `active` to `active` so no billing detail leaks. Every other role gets nothing and no database read. The web schema (`frontend/apps/web/lib/session.ts`) accepts only `active` and `suspended`, drops anything else, and the banner is fixed text with nothing interpolated.
13. [E] CSP: I ran the real `frontend/packages/ui/csp.ts` under Node v22.22.0. Production gives `default-src 'self'; script-src 'self' 'nonce-<n>' 'strict-dynamic'; style-src 'self'; img-src 'self' data: blob:; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; upgrade-insecure-requests`, identical to the vitest expectation; no `unsafe-inline` or `unsafe-eval`. `unsafe-eval` and `unsafe-inline` appear only when `NODE_ENV` is `development`. 50 calls gave 50 distinct nonces (48 characters, from `btoa(crypto.randomUUID())`). [R] Both `proxy.ts` files are byte-identical, set the policy on the request headers (so a client-supplied header is overwritten, and Next puts the nonce on its scripts) and on the response, and neither `next.config.ts` sends a second policy. `grep` finds no `style={`, `style="`, `<style` or `dangerouslySetInnerHTML` in app or package code.
14. [R] Registration (the only trigger of `account_exists`) answers `{accepted: true}` whatever the state of the account and hashes the password before it looks the account up (`customer/service.py:54-100`), so neither the answer nor the cost of the hash step tells a caller whether an address is registered. Only the address's owner receives the notice.
15. [R] `docs/SUPER_ADMIN_SETUP.md` matches `backend/app/cli.py`: the password comes from `getpass` and is never printed or stored; the `otpauth://` link is printed once; `create-super-admin` refuses an existing email; `reset-super-admin` replaces the password and secret and revokes every session (`identity/repository.py:365-370`); both audit (`super_admin.create`, `super_admin.reset`); only `OPERATOR_DATABASE_URL` and `MFA_ENCRYPTION_KEY` are needed.
16. [R] Approved-email branch: the enqueue runs only on `pending` to `active` (`admin/service.py:149-158` on the branch), once per salon, and the worker, template, enum and migration are in step.
17. [E] `python scripts/gitleaks.py`: no leaks (see Checks run). A pattern grep over the three diffs for connection strings with passwords, private keys and common token shapes found nothing; no `.env` file was opened.
18. [E] Unit tests and lint pass on development and on both feature branches (see Checks run).

## Not verified

- Everything that needs PostgreSQL: the runtime behaviour of migrations 0015 to 0019 (policies, CHECKs, the `CREATE OR REPLACE`), the bodies of `close_own_salon`, `leave_as_stylist` and `cancel_future_appointments`, the whole L-7 flow, `INSERT ... ON CONFLICT` under row security, D-1's error message, D-2 and D-6 end to end, all 106 new route tests, and `tests/db`. No database was contacted by me.
- Migration 0019 is applied nowhere (the dev database is at 0018).
- The production CSP in a real browser, including the old "8 pages, 0 violations" claim and the 404 pages (a prerendered page cannot carry a nonce). Only `csp.ts` was executed; the two `proxy.ts` files were read.
- Frontend `vitest`, typecheck, build and Playwright: not run (see Checks run). The frontend changes of the banner branch were reviewed by reading.
- The email worker against a real mail server and a real database; deliverability (SPF, DKIM) and the mail provider, which is still an open decision.
- The hand test of `leave_as_stylist` on the dev database claimed in `SECURITY_REVIEW.md` (L-6).
- The customer-deletion tests in `backend/tests/integration/test_booking_cancel_reschedule.py` were not read.
- The Team Lead's live ACL result was relayed to me; I did not run that SQL.
- Whether `next dev` prints form values for `apps/web` actions (the admin app switches that logging off, the web app does not). Development only.
- Dependency vulnerability audit (`pip-audit`, `pnpm audit`): not run.
- If production uses a managed PostgreSQL with a built-in HTTP data API, nothing in the repository shows that the API cannot see the app schemas.

## Questions for the Product Owner

1. D-2: when an owner who also works as a stylist deletes their account from the stylist screen, should we refuse and point them to "close the salon" (my advice), or let them leave as a stylist while the salon carries on? If the second, who owns the salon afterwards?
2. D-6: after a salon closes, or after the owner deactivated a stylist, how long may that stylist's name, phone and bio stay once the person deletes their account? Erase at once (my advice) or keep for appointment history?
3. D-3: can a rejected salon ever be approved later? The API contract says no. If yes, it must be an explicit step with an email; if no, the old approve route must refuse it.
4. C-4: have the passwords that were shared in chat been rotated, and in which environments?
5. D-5: is it acceptable that "an account with this address already exists" emails are now really sent (at most 3 an hour per address)?

## Checks run

| Check | Result |
|---|---|
| `cd backend && python -m pytest tests/unit -q -p no:cacheprovider` (worktree at 5c3a9b3) | 711 passed, 1 warning (Starlette and httpx deprecation) in 54.90s |
| Same on a `git archive` export of `origin/feat/S6-salon-approved-email` (5d9dcff), `backend/` plus the two `config.ts` files the permission test reads | 715 passed, 1 warning |
| Same on an export of `origin/feat/S6-stylist-suspended-banner` (89e53bb) | 723 passed, 1 warning |
| `cd backend && python -m ruff check .` (development and both exports) | All checks passed! |
| `python scripts/gitleaks.py` from the worktree root (gitleaks 8.30.1, git history of all refs) | 365 commits scanned, no leaks found, 0 findings |
| `python -m pytest tests/integration/test_sprint6_admin.py tests/integration/test_sprint6_account_closure.py --collect-only -q` | 106 tests collected, none executed (need PostgreSQL) |
| Throw-away Python, not committed: validators (L-1, L-2), the four mail templates, one offline SQL compile of `assign_plan` | Results as quoted above |
| Throw-away Node script, not committed: the real `csp.ts` under Node v22.22.0 for production, test, development and no `NODE_ENV` | Results as quoted above |
| Frontend vitest, typecheck, build, Playwright | NOT RUN: no `node_modules` in this worktree and `pnpm` is not installed; I chose not to install the workspace for a review |
| Any database test, `alembic`, any connection to a database | NOT RUN, as required |

## Appendix: read-only SQL for the Team Lead

Query 1 was already run by the Team Lead. I did not run any of them. All are `SELECT` only.

```sql
-- 0. The exact check for salon.cancel_future_appointments. Expected: owner salon_owner,
--    proconfig {"search_path=pg_catalog, pg_temp"}, proacl {salon_owner=X/salon_owner},
--    and can_execute true for salon_owner only (PUBLIC would make every row true).
SELECT p.oid::regprocedure AS fn, pg_get_userbyid(p.proowner) AS owner, p.prosecdef AS definer,
       p.proconfig, p.proacl
FROM pg_proc p WHERE p.oid = 'salon.cancel_future_appointments(uuid, uuid)'::regprocedure;
SELECT r.rolname, has_function_privilege(r.rolname, 'salon.cancel_future_appointments(uuid, uuid)', 'EXECUTE') AS can_execute
FROM pg_roles r WHERE r.rolname LIKE 'salon\_%' ORDER BY 1;

-- 1. All definer functions: owner, search_path, ACL.
SELECT p.oid::regprocedure AS fn, pg_get_userbyid(p.proowner) AS owner, p.prosecdef AS definer, p.proconfig,
       CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(a.grantee) END AS grantee, a.privilege_type
FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
LEFT JOIN LATERAL aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a ON true
WHERE n.nspname IN ('salon','identity','booking','app') AND p.prosecdef ORDER BY 1, 5;
SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname LIKE 'salon\_%';

-- 2. Row security flags and policies on the tables that 0017 to 0019 touch.
SELECT n.nspname, c.relname, c.relrowsecurity AS enabled, c.relforcerowsecurity AS forced
FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE (n.nspname, c.relname) IN (('identity','rate_limits'), ('messaging','email_outbox'));
SELECT schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check
FROM pg_policies
WHERE (schemaname, tablename) IN (('identity','rate_limits'), ('messaging','email_outbox'))
ORDER BY tablename, cmd, policyname;

-- 3. The kind CHECK on the outbox (0018 adds salon_rejected, 0019 adds salon_approved).
SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
WHERE conrelid = 'messaging.email_outbox'::regclass AND conname = 'email_outbox_kind';

-- 4. A closed salon stays suspended (0015), and nobody but the owner role can write closed_at.
SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint
WHERE conrelid = 'salon.tenants'::regclass AND conname = 'tenants_closed_stays_suspended';
SELECT grantee, privilege_type FROM information_schema.column_privileges
WHERE table_schema = 'salon' AND table_name = 'tenants' AND column_name = 'closed_at';
```
