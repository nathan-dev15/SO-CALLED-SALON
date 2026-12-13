# Sprint 1 QA handover

**Ready once Shanmuga confirms the merge into `development`.** Test that branch.

| Item | Detail |
|---|---|
| Tasks | F-01 to F-04, S1-04 to S1-10 ([task list](TASK_LIST.md), [review](CODE_REVIEW.md), [developer reports](DEVELOPER_REPORTS.md)) |
| Checks run by Arjun | `corepack pnpm install --frozen-lockfile`, `typecheck`, `build`: pass. `test`: 216 passed, 0 failed. `test:e2e`: 34 passed, 0 failed. `audit`: no known vulnerabilities. All from `frontend/` |
| Migration checks | Not applicable: no database change in Sprint 1 |
| Not tested | Against a real backend; production CSP and HSTS in the end-to-end run (it uses `next dev`); accessibility |
| Known gaps | Web script policy allows inline scripts (PB-24); expired session still ends on 404 (PB-12); no lint or CI (SEC-11); duplicates and stale edits need backend checks (SEC-09); rate limiting needs the backend (SEC-02) |
| How to run | `corepack pnpm install`, then `corepack pnpm dev`. Variable names are in each app's `.env.example` |
