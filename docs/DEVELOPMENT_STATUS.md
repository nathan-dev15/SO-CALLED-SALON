# Development Status

**2026-12-14.** Codex resumed the Sprint 3 trial. The FastAPI backend, six migrations, public catalogue and owner and admin features are present in the trial. The public detail page now shows the address and phone supplied by the catalogue. The browser exit test is prepared and still needs a live run. [Current handoff](sprints/sprint-03/CONTINUATION.md) · [Live exit check](sprints/sprint-03/LIVE_EXIT.md)

The status below records the initial audit before the replacement backend.

Last updated: 2026-12-13 (Phase 0 complete). Live tasks: [TASK_BOARD.md](TASK_BOARD.md). Backlog: [PROJECT_BACKLOG.md](PROJECT_BACKLOG.md).

**Implemented** = frontend code present and working as far as checked. **Partial** = incomplete or defective. **Missing** = not in the workspace. **Unverified** = depends on the backend, which is not here.

No feature is verified end to end.

## Tasks

| Task | State | Record |
|---|---|---|
| Project audit | Done | [PROJECT_AUDIT.md](PROJECT_AUDIT.md) |
| Requirements and architecture documents | Draft, awaiting approval | [REQUIREMENTS.md](REQUIREMENTS.md), [ARCHITECTURE.md](ARCHITECTURE.md) |
| TASK 01: move frontend into `frontend/` | Done; behaviour unchanged | [Section 16](PROJECT_AUDIT.md#16-restructuring-record-task-01) |
| TASK 02: backend verification | Done; no backend found | [Section 17](PROJECT_AUDIT.md#17-backend-verification-and-gap-analysis) |
| Named agent team | Definitions created; no teammate started | [TEAM.md](TEAM.md) |
| Phase 0 analysis | Done | [Audit](PROJECT_AUDIT.md), [risks](RISK_REGISTER.md), [backend proposal](BACKEND_PROPOSAL.md) |
| Sprint 1 plan | Awaiting approval | [SPRINT_PLAN.md](sprints/sprint-01/SPRINT_PLAN.md) |
| Baseline security review | Done: 3 High, 8 Medium, 9 Low | [BUG_REPORT.md](BUG_REPORT.md) |
| Baseline QA automation | Stopped before reporting; not run | [QA_REPORT.md](QA_REPORT.md) (verdict FAIL) |

## Current blockers

1. Backend code, migrations and OpenAPI are not in the folder (P0-1). `API-COVERAGE.md` describes a backend whose paths do not match the frontend; 65 frontend requests wait on it.
2. `pnpm typecheck` and `pnpm build` fail in `frontend/` (P0-2).
3. No version control or lockfile (P0-3).
4. Business decisions marked TBD in [REQUIREMENTS.md](REQUIREMENTS.md#8-open-business-decisions-tbd-register).

## Feature status

| Area | Frontend | Backend | Notes | Backlog |
|---|---|---|---|---|
| Home and discovery | Partial | Unverified | One bad record hides all salons; no location search | P1-1, P2-4 |
| Salon and stylist pages | Implemented | Unverified | Fetch the whole catalogue | P2-3 |
| Customer registration | Partial | Unverified | No email verification | P1-11 |
| Sign in and sign out | Partial | Unverified | No reset; 404 when expired | P1-3, P1-11 |
| Booking wizard and holds | Partial | Unverified | Clock skew; no branch | P0-7, P1-5, P1-9 |
| Customer appointments, cancel, reschedule | Partial | Unverified | Reschedule starts empty | P1-3 |
| Customer profile | Implemented | Unverified | | |
| Payments | Missing | Unverified | | P2-6 |
| Owner dashboard | Partial | Unverified | Generic metrics and table | |
| Salon, branches, services, stylists | Partial | Unverified | Marketplace fields not editable | P1-2, P1-5 |
| Categories | Partial | Unverified | Not linked to services | P1-2 |
| Staff and permissions | Partial | Unverified | No permission assignment | P1-8 |
| Working hours and holidays | Partial | Unverified | No branch or stylist link | P1-5 |
| Customers, subscription, appointments lists | Partial | Unverified | Read only | P1-6 |
| Owner appointment calendar | Partial | Unverified | Weekly, read only | P1-6, P1-7 |
| Owner stylist calendar | Partial | Unverified | Idle stylists hidden | P1-7 |
| Stylist personal calendar | Partial | Unverified | Scoping is backend only | P0-5, P1-7 |
| Stylist dashboard, appointments, availability, profile | Partial | Unverified | Extra "Add record" on profile | P1-4 |
| Separate admin app | Implemented | n/a | Deployment not configured | P2-5 |
| Private admin entry URL | Implemented | Unverified | Obscurity only | P0-6 |
| Admin MFA | Partial | Unverified | No enrollment; OTP optional in action | P0-6, P1-11 |
| Admin screens (9) | Partial | Unverified | Only plans and categories writable | P1-6, P2-6 |
| RBAC | Partial | Unverified | Provisional permission names | P0-4, P0-5 |
| Tenant isolation | n/a (no client input) | Unverified | | P0-5 |
| Database, migrations, PostGIS | n/a | Missing | | P0-1 |
| Tests, lint, CI | Missing | Missing | | P1-10 |

## Verification log

| Date | Check | Result |
|---|---|---|
| 2026-12-13 | Typecheck and build, as delivered | Fail (`packages/ui` types) |
| 2026-12-13 | Typecheck and build, scratch copy with `@types/react` in `packages/ui` | Pass |
| 2026-12-13 | `pnpm audit` | No known vulnerabilities |
| 2026-12-13 | Access control probes, mock backend, dev mode | Passed: signed-out, wrong role, wrong entry token, MFA flag |
| 2026-12-13 | Defect probes, mock backend | Reproduced B2, B3, B5, B9; B4's target `/` is a 404 |
| 2026-12-13 | URL resolution check in Node | Reproduced B8 |
| 2026-12-13 | After move: checksums of 95 files, routes, compiled CSS | Identical |
| 2026-12-13 | After move: typecheck and build, as delivered | Fail, unchanged (B1) |
| 2026-12-13 | After move: typecheck and build with trial fix, behaviour probes (scratch copy) | Pass; same results |
| 2026-12-13 | Backend search: workspace, parent folder, source zip | No backend files |

## Next step

Shanmuga: approve the foundation and Sprint 1, and supply the backend code in `backend/` or decide on a replacement.
