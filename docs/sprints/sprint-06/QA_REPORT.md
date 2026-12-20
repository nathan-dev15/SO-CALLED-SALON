# Sprint 5 and 6 QA gate

QA: Divya. Date: 2026-12-20. Branch: `chore/qa-sprint5-6-gate`. No product code was changed.

Two commits were tested, because `origin/development` moved while the gate ran:

- **b3fd947** (merge of S6-T5 security hardening): the state this gate was asked to test.
- **6a78265** (current tip; adds the stale-test fix `a3d1bb4`, the Medium security fixes M-1 to M-6, the required `password` in account deletion, migrations 0015 and 0016).

No database was contacted and no `.env` file was read. Tests that need PostgreSQL were not run.

## Verdict: FAIL (not releasable as a gate)

Unit tests, typecheck, lint-as-known and build are green. The gate fails on the Playwright mock-mode e2e suite: 16 of 99 tests fail on both commits, and all of them are a drifted mock backend or stale e2e expectations, not a visible product regression. The DB layer (migrations 0011 to 0016, RLS, SECURITY DEFINER functions, all Sprint 5/6 integration tests) is still entirely unverified. Fix the e2e drift (D-1, D-2) and the stale integration test (D-3), then the gate can be re-run; the real pass/fail of Sprint 5/6 still requires a PostgreSQL run.

## Commands run

| Command | b3fd947 | 6a78265 (tip) |
|---|---|---|
| `python -m pytest tests/unit -q` (backend) | 641 passed, 1 warning | 657 passed, 1 warning |
| `python -m ruff check .` (backend) | 15 errors (F401, all in `tests/unit/booking/test_cancel_window.py` and `test_reschedule_window.py`, known) | 15 errors, same files |
| `corepack pnpm install` (frontend) | Done; `@types/node` now present | Done |
| `corepack pnpm typecheck` | PASS (packages/ui, apps/admin, apps/web all Done). The known `@types/node` failure disappears after `pnpm install` | PASS |
| `corepack pnpm test` (Vitest) | **13 failed**, 822 passed, 7 skipped (46 files: 4 failed, 41 passed, 1 skipped) | 835 passed, 7 skipped, 0 failed |
| `corepack pnpm build` | PASS (web and admin, all routes dynamic) | not re-run (no source change in tests-only commits; typecheck passed) |
| `corepack pnpm exec playwright test` (mock mode, all specs, default config) | 16 failed, 83 passed (12.8 min); rerun of the 4 failing files reproduced the same 16 | 16 failed, 83 passed (15.3 min), same 16 tests |
| `python scripts/gitleaks.py` | 4 findings, all `generic-api-key`, 337 commits scanned | not re-run |

Not run: `playwright test -c playwright.booking-off.config.ts` (second half of `pnpm test:e2e`), `playwright.verify.config.ts`, the live configs, `tests/db`, `tests/integration`.

### The 13 Vitest failures on b3fd947

All in the "screens still unreleased" assumption:
- `apps/web/features/management/page.test.tsx`: 10 tests (owner dashboard, appointments, calendar, customers, stylist-calendar; stylist dashboard, appointments, calendar; plus the two "menu lists only the working screens" tests).
- `apps/admin/features/management/actions.test.ts`: "refuses the unreleased overview without calling the backend".
- `apps/admin/lib/titles.test.ts`: "gives no name to the unreleased Overview".
- `apps/web/lib/titles.test.ts`: "gives no name to a screen that is not released".

**Fix branch confirmed.** A local throwaway merge of `origin/fix/S6-stale-unreleased-tests` (a3d1bb4, a fast-forward over b3fd947, test files only: 4 files) gave 832 passed, 7 skipped, 0 failed. The throwaway branch was deleted, nothing was pushed. That fix has since been merged into development (`cab6e1a`), and the tip run above shows 835 passed.

## Playwright: the 16 failures (same on both commits)

| Test | Cause |
|---|---|
| `admin.spec.ts:33` "the unreleased Overview is not linked or served" | Stale expectation: the admin Overview (dashboard) is live in Sprint 5, the test still expects no link and a 404 (`admin.spec.ts:36-37`). |
| `responsive.spec.ts:231` "owner screens fit" x4 widths | Stale expectation: the case `owner-unreleased` looks for the "Discover salons" link on a screen that is now live. |
| `booking.spec.ts:14` and `:41` (hold and reschedule) | Mock drift (D-1). The page shows "Service unavailable or invalid API response." after "Reserve temporarily". |
| `responsive.spec.ts:231` "customer screens fit" x4 widths | The booking step inside it fails on "Confirm appointment" (`responsive.spec.ts` line 41 of the flow), same cause as D-1. A separate `account-appointments` check in the same test also fails; not diagnosed. |
| `verify-email.spec.ts:67` "refused cancellation explains the cutoff" | Waits 90 s for the "Cancel" button, which never renders. Not diagnosed; likely the same mock/schema family as D-1, unconfirmed. |
| `responsive.spec.ts:225` "public, sign-in, password, invitation and error screens fit" x4 widths | The password form (`getByLabel('New password')`, `responsive.spec.ts:207`) does not appear within 30 s on the `#token=` pages. Not diagnosed: could be a real hydration problem or the slow `next dev` first compile on this Windows machine. Needs a rerun on a second machine or CI. |

Passing and relevant: `sprint6.spec.ts` (4 tests: tenant status actions, settings, plan assignment, owner subscription), `salons.spec.ts`, `no-admin-links.spec.ts`, `security-headers.spec.ts`, `accessibility.spec.ts`, `titles.spec.ts`.

## Secret scan

All 4 findings are `generic-api-key` in two `.eml` files under `.qa-s3-independent-bbf384e/backend/.mail/` (lines 18 and 32 of each). They are **not real credentials in the repository**:
- The folder is not tracked on any branch (`git ls-files` shows 0 entries; it is not in this worktree). The scanner runs `git log --all`, and the files exist only inside the untracked-files commit of a local git stash (`bf7dc49`, "untracked files on feat/F-02-foundation"). It is local to the main checkout (`refs/stash`), not on any remote branch.
- The content is a dev-outbox invitation mail from a Sprint 3 QA run: the matched text is the one-time token in an invitation link to `http://localhost:<port>/invitation/accept#token=...`, sent to an `example.test` address. It is an invitation token for a throwaway local database, not an API key.
- Recommendation: drop that stash entry (`git stash drop`, by its tag) and delete the folder in the main checkout so the scan is clean; add `--log-opts` without `--all` or an allowlist for `refs/stash` if it recurs. No secret value is repeated in this report.

## Defects

### Critical
None found.

### High
None found by reading. All High-risk areas (SECURITY DEFINER functions, RLS) are unverified at runtime, see "Not verified".

### Medium

**D-1. The e2e mock backend sends a hold the frontend rejects.** `frontend/e2e/mock-backend.mjs:246` returns `services: [{id, name, price}]`; the shared schema `frontend/apps/web/features/booking/model.ts:12` (`optionalServices = z.array(z.string()).nullish()`, comment on line 7: the real backend sends plain names) rejects it, so the booking page shows "Service unavailable or invalid API response". Reproduce: `corepack pnpm exec playwright test e2e/booking.spec.ts`. The production code matches the real backend; the mock is wrong since `eab394f`. Explains booking x2, customer-screens x4 and probably more. Fix: mock returns `services: ['Haircut']`.

**D-2. Stale e2e expectations for screens released in Sprint 5.** `frontend/e2e/admin.spec.ts:33-37` (Overview) and the `owner-unreleased` case in `frontend/e2e/responsive.spec.ts` still describe screens as unreleased. The Vitest equivalent was fixed by `a3d1bb4`; the Playwright files were not touched. Fix: update both to the live behaviour.

**D-3. Integration tests for account deletion are stale.** `backend/tests/integration/test_booking_cancel_reschedule.py:482` (`_delete_account` default body), `:558` and `:578` send `{"confirm": true}` only. On tip, `backend/app/modules/account/schemas.py` requires `password` (`extra="forbid"`), so the 204 expectations (for example `test_rule7_delete_account_cancels_future_bookings`, `test_rule14_...`) will fail with 422 once a database is available. Cannot be run here. Fix: send the fixture customer's password.

**D-4. The Sprint 5/6 routes do not meet the CLAUDE.md route-test rule (success, 401, 403, another tenant's or customer's id).** Read, not run:
- Sprint 5 routes have only DB-dependent integration tests (none in `tests/unit`), so the 641/657 unit pass says nothing about them.
- `GET /partner/calendar`: no 403 test. `GET /partner/stylist-calendar`: no 401, 403 or cross-tenant test. `GET /stylist/calendar`: no 403 test. `GET /partner/dashboard`, `/stylist/dashboard`, `/admin/dashboard`: no cross-tenant test (`tests/integration/test_owner_stylist_calendars.py`, `test_dashboards_and_status.py`). `PATCH /partner/appointments/{id}/status` does have a cross-tenant test (`test_status_update_cannot_reach_other_tenant`).
- Sprint 6 billing (`tests/unit/test_billing.py`): `PATCH /admin/plans` has no 403 test; `POST /admin/subscriptions` has no 403 test; `POST /admin/plans` and the owner GET have 401 and 403.
- Admin management and account deletion unit tests (`test_admin_management.py`, `test_account_deletion.py`) cover success, 401, 403 and 404 for every route in the task.
- The task queue says S6-T1, S6-T2 and S6-T3 (owner and stylist deletion) need integration tests. None exist for `/admin/plans`, `/admin/subscriptions`, `/admin/users`, `/admin/audit`, `/admin/reports`, `/admin/settings`, `/admin/tenants/{id}/status`, `/partner/subscriptions`, `DELETE /partner/account`, `DELETE /stylist/account` (only `DELETE /account` has integration tests). DB tests exist for 0013, 0014 and 0015/0016 (`tests/db/test_account_anonymisation.py`, `test_staff_account_closure.py`, `test_closed_salons.py`), and `test_migrations.py` lists revisions through 0016 and `platform.settings` in its table lists.

**D-5. `docs/API_CONTRACT.md` is out of date.** It says admin `settings` and `subscriptions` are read only (lines 170-171) and lists as "not defined" the appointment status change, tenant approval or suspension, and does not mention `PATCH /partner/appointments/{id}/status`, `PATCH /admin/tenants/{id}/status`, `PATCH /admin/settings` (`{id: "platform", values}`), `POST /admin/subscriptions`, or the three `DELETE` account routes with `{confirm, password}`. Read paths for all Sprint 5/6 screens match the code (`/partner/{dashboard,appointments,calendar,stylist-calendar,customers,subscriptions}`, `/stylist/{dashboard,appointments,calendar}`, `/admin/{dashboard,plans,subscriptions,users,audit,reports,settings}`).

### Low

- **D-6.** Ruff: 15 F401 in `tests/unit/booking/test_cancel_window.py` and `test_reschedule_window.py` (known, autofixable with `--fix`). The `ruff check .` gate is red.
- **D-7.** `PATCH /partner/appointments/{id}/status` (`booking/dashboard_router.py:44-65`) answers a missing or other tenant's appointment with 409 and a raw `HTTPException(detail=...)`, not a 404 and not the `AppError` error shape used elsewhere. The frontend (`features/management/repository.ts`) treats any non-ok as a failure, so it works; the contract is inconsistent.
- **D-8.** The remaining Low and the unfixed items of `SECURITY_REVIEW.md` (L-1 to L-8, CSP `style-src 'unsafe-inline'`) were not re-verified; the stylist suspended banner (`salon_status` in `/session`) is still absent.
- **D-9.** The `.qa-s3-independent-*` folder and a stash holding dev-outbox mails make `gitleaks.py` report 4 findings; see the secret scan section.

## Frontend vs backend body check (by reading)

| Call | Frontend sends | Backend accepts | Result |
|---|---|---|---|
| `DELETE /account`, `/partner/account`, `/stylist/account` | b3fd947: `{"confirm": true}`; 6a78265: `{"confirm": true, "password": "..."}` (`apps/web/features/account/delete-account.ts:14,40`) | b3fd947: `{confirm}`; tip: `{confirm, password}` required, `extra="forbid"` | On b3fd947 the frontend matched the backend; on the tip it matches too. Any build between the backend password change and the frontend change would 422: the two must ship together. Flagged as asked. |
| `PATCH /admin/tenants/{id}/status` | `{status: "active"\|"rejected"\|"suspended"}` (`apps/admin/features/salons/actions.ts:117-125`) | `StatusChange` Literal of the same three | Match; invalid transition is 422 in both |
| `PATCH /admin/tenants` approve | `{id, values: {status: "approved"\|"pending"}}` | `TenantChanges.status` Literal approved/pending | Match |
| `PATCH /partner/appointments/{id}/status` | `{status: "completed"\|"no_show"}` | `_ALLOWED_STATUSES` completed, no_show | Match |
| `POST /admin/subscriptions`, `/admin/plans`, `PATCH /admin/settings` | `{values: {...}}` / `{id: "platform", values}` via the generic form config | `Create[...]`, `Update[...]`, `SettingsUpdate` | Match by reading (not exercised against the real backend) |

Migration chain 0010 to 0016 is linear (`down_revision` each previous). The DB tests for 0011 to 0016 look plausible by reading, but nothing was executed.

## Not verified, and why

- Everything that needs PostgreSQL: `tests/db`, `tests/integration` (including all Sprint 5 integration tests and Schemathesis), migrations 0011 to 0016 up and down, RLS and FORCE on `platform.settings`, SECURITY DEFINER functions `close_own_salon` and `leave_as_stylist`, the execute ACL on `cancel_future_appointments`, L-6 (`switch_role` in the stylist path), L-8 (outbox PII). No database was available, and the task forbade connecting to one.
- The real backend with the real frontend: all e2e ran against the mock backend only; mock drift (D-1) shows the mock cannot be trusted as proof of the contract.
- `playwright.booking-off.config.ts`, `playwright.verify.config.ts`, `playwright.sprint-03-live.config.ts`, `e2e-live`.
- Three of the 16 e2e failures were not diagnosed (the `#token=` password form, `account-appointments`, the verify-email cancel); they may be machine-speed related.
- `corepack pnpm build` on 6a78265 (not re-run).
- `gitleaks.py` on 6a78265 (not re-run; only history-wide, and unchanged by tests-only commits is not guaranteed for the two later security commits).
- The Medium security fixes (M-1 to M-6, migrations 0015 and 0016) were read only at the schema level; their unit tests pass (657) but their database behaviour is untested.
- Email delivery, MFA, rate limits under load, accessibility beyond the existing axe specs, and any deployed environment.
