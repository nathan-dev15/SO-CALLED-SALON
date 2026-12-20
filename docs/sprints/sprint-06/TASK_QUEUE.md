# Sprint 6 task queue

Rules: Work on task branches off `development`. Commit often, do not merge into development
without Product Owner approval. When a task is done, update status here and take the next
open task for your role.

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| S6-DB1 | Migration 0011: `platform.settings`, `salon.tenants.rejected_at`; grants for `salon_platform`; run `pytest tests/unit -q` | Karthik | none | Done ✅ |
| S6-T1 | Plans + subscriptions: `GET /POST /PATCH /api/v1/admin/plans`; `GET /POST /api/v1/admin/subscriptions`; `GET /api/v1/partner/subscriptions`; unit + integration tests | Vikram | S6-DB1 | Done ✅ |
| S6-T2 | Admin management: `GET /api/v1/admin/users`; `GET /api/v1/admin/audit`; `GET /api/v1/admin/reports`; `GET /PATCH /api/v1/admin/settings`; `PATCH /api/v1/admin/tenants/{id}/status`; unit + integration tests | Vikram | S6-DB1 | Done (unit tests only; DB/integration not run, no PostgreSQL) |
| S6-T3 | Account lifecycle: `DELETE /api/v1/account`, `/api/v1/partner/account`, `/api/v1/stylist/account`; anonymise user, revoke sessions, release holds; integration tests | Surya | S6-DB1 | Done (unit tests only): customer `DELETE /api/v1/account`, owner `DELETE /api/v1/partner/account` and stylist `DELETE /api/v1/stylist/account`. Migrations 0013 and 0014 (the latter holds two SECURITY DEFINER functions: `close_own_salon`, `leave_as_stylist`) and their DB/integration tests have NOT run: no PostgreSQL available. Ananya to review 0014 in S6-T5 |
| S6-T4 | Wire admin frontend: tenant status actions; subscriptions; reports; settings; owner subscription screen in apps/web; Vitest + Playwright e2e (mock) | Meera | S6-T1, S6-T2 | Done (mock mode only; branch `feat/S6-T4-admin-frontend-wiring`, not merged). Built: tenant status buttons (approve, reject, suspend, reactivate via `PATCH /admin/tenants/{id}/status`); editable platform settings; assign-plan form on subscriptions; report totals; owner subscription screen released in apps/web. Verified: `pnpm typecheck` and `pnpm build` pass; new Vitest tests pass (800 pass, 13 older ones fail, see below); Playwright mock-mode specs `sprint6.spec.ts` (4 tests) and `salons.spec.ts` pass, `admin.spec.ts` Overview test fails (pre-existing). NOT verified: nothing was run against the real backend or a database. Backend gap: `GET /admin/tenants` only reports `approved` or `pending`, so suspended and rejected salons cannot be told apart in the list. 13 older Vitest tests (unreleased-screen and menu lists in apps/web and the admin Overview) were already failing and are untouched |
| S6-T5 | Security hardening: suspended-salon banner; account-deletion UI; CSP review (PB-24); rate-limit audit; security review report | Ananya | S6-T2, S6-T3 | Open |
