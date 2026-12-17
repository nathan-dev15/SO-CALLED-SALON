# Sprint 3 integration defects

Observed during the integration trial on 2026-12-15.

## S3-QA-01 - Admin accessibility test expects the retired landing page

- **Status** Fixed on `fix/S3-page-titles` (2026-12-15). The test lands on `/dashboard/tenants`, the retired Overview is out of the screen list and the baseline, and all five accessibility cases passed in `corepack pnpm test:e2e` with an empty baseline.
- **Severity** Medium. The admin axe scans are skipped after the incorrect navigation expectation fails.
- **Module** [Admin accessibility browser test](../../../frontend/e2e/accessibility.spec.ts#L52)
- **Reproduce** Run `corepack pnpm exec playwright test accessibility.spec.ts` from `frontend/` on `de9a302`.
- **Expected** Sign-in lands on Salons at `/dashboard/tenants` and the test scans the admin screens listed for this sprint.
- **Actual** Sign-in reached `/dashboard/tenants`. The test expected `/dashboard` and timed out after 30 seconds, before the axe scan. Its screen list also includes the retired Overview.
- **Suggested fix** Update the sign-in expectation and remove the retired Overview from the screen list and its accessibility baseline. Rerun all five accessibility cases.

## S3-QA-02 - Ruff exits with 16 errors under the documented configuration

- **Status** Fixed on `fix/S3-ruff`, awaiting QA retest
- **Fix** `python -m ruff check .` passes with Ruff 0.17.7. The findings are corrected in the code, except B008 on frozen `Scope()` defaults, excluded in three database test files in `backend/ruff.toml`.
- **Severity** Medium. The documented backend lint check fails.
- **Module** [Backend Ruff configuration](../../../backend/ruff.toml)
- **Reproduce** Run `python -m ruff check .` from `backend/` with Ruff 0.17.7.
- **Expected** The documented lint command exits successfully.
- **Actual** Ruff exits 1 with eight B008 findings, four B023 findings, and one each of B007, B018, B905 and E741. Findings include the identity router, worker settings and backend fixtures.
- **Suggested fix** Review the findings with the module owners and correct them or document precise exclusions for deliberate framework patterns. Rerun Ruff before handover.

## S3-QA-03 - Browser suite is fragile on a shared or sleeping machine

- **Status** Closed. Confirmed environmental on 2026-12-17 (focused rerun). All 30 tests in `no-admin-links.spec.ts`, `accessibility.spec.ts` and `responsive.spec.ts` passed on a fresh run with ports free and the machine unloaded. No application defect at any tested viewport. Originally found by the Claude reviewer on `bbf384e` (2026-12-17).
- **Severity** Low. Not an application defect so far; it blocks a clean QA sign-off.
- **Module** [Responsive browser test](../../../frontend/e2e/responsive.spec.ts#L197) and `frontend/playwright.config.ts`
- **Reproduce** From `frontend/` run `corepack pnpm exec playwright test` while the computer sleeps or is busy, or while another user holds ports 3000, 3001 or 8100.
- **Expected** The suite finishes in minutes, fails fast with a clear message, and does not depend on `networkidle`.
- **Actual** Seven tests failed after 4.5 hours: `net::ERR_NETWORK_IO_SUSPENDED` (no-admin-links, admin accessibility at `/dashboard/plans`, responsive admin at 1280px) and `waitForLoadState('networkidle')` timeouts of 600000 ms (responsive customer and stylist at 1024px, customer and owner at 1280px). A rerun was refused because the fixed ports (3000, 3001, 8100) were in use by another worktree. Whether the application also has a defect at those widths is unknown.
- **Suggested fix** Replace `networkidle` waits with a check for the specific element, lower the per-test timeout, and rerun on a quiet machine to confirm the seven cases pass. Consider a configurable port set so two users can run Playwright in parallel.

## S3-QA-04 - Backend database tests collide on a shared PostgreSQL server

- **Status** Open. Found by the Claude reviewer on `bbf384e` (2026-12-17).
- **Severity** Low. It produces false failures when two people test on one server.
- **Module** [Database test fixture](../../../backend/tests/db/conftest.py#L28)
- **Reproduce** Run the full backend suite on native PostgreSQL 5432 while another session also creates or drops `socalled_test`.
- **Expected** Each run uses a database of its own.
- **Actual** The fixed name `socalled_test` is created and dropped by every run. One full run gave 1 failure and 26 errors (`database "socalled_test" does not exist`, a missing `identity.rate_limits` table, a 503). The same three files passed (34 tests) when run again.
- **Suggested fix** Give each run a unique database name that starts with `socalled_test` (the drop guard already allows that prefix), or document one test run per server and check for a running session first.
