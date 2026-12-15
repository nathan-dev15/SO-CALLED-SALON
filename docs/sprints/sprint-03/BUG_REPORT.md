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
