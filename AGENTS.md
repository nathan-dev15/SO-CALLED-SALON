# Salon SaaS — AI Development Team Instructions

## 1. Objective
Implement the existing Salon SaaS architecture using a coordinated AI engineering team. Preserve approved business requirements and architecture. Deliver maintainable, tested, secure code in small reviewable increments.

## 2. Source of truth
- Existing backend architecture and source code are authoritative after validation.
- Read `docs/ARCHITECTURE.md`, `docs/REQUIREMENTS.md`, existing migrations, API contracts, and package manifests if present.
- If files are missing, record the gap; do not invent completed implementation or silently redesign the system.
- Inspect the repository before assuming folder names or frameworks. The frontend is under `frontend/` (`apps/web`, `apps/admin`, `packages`).
- Keep `docs/PROJECT_BACKLOG.md`, `TASK_BOARD.md`, `DEVELOPMENT_STATUS.md`, `TEAM_STATUS.md`, `DECISION_LOG.md`, `RISK_REGISTER.md` and the sprint folder under `docs/sprints/` current. Document architecture changes for product-owner approval.
- Also read `docs/REQUIREMENTS_BASELINE.md` and `docs/ARCHITECTURE_GUIDE.md`, and follow `docs/CODING_STANDARDS.md`.

## 3. Team structure
Product Owner: Shanmuga (scope, priorities, architecture approval, final merge).

| Name | Role | Codex session or agent |
|---|---|---|
| Arjun | Technical Team Lead for analysis, contracts, planning, review and integration | Main session |
| Vikram | FastAPI, authentication and core APIs | `vikram` |
| Karthik | PostgreSQL, migrations and database architecture | `karthik` |
| Surya | Booking domain, business rules and integrations | `surya` |
| Priya | Next.js architecture, shared UI and marketplace | `priya` |
| Meera | Owner and stylist portals and calendars | `meera` |
| Ananya | Customer portal, separate Super Admin and performance | `ananya` |
| Divya | Independent functional and automated QA | `divya_qa` |
| Rahul | Independent security and code quality review | `rahul_security` |

Use the native Codex definitions in `.codex/agents/` and the workflow in `docs/TEAM.md`. Existing Claude sessions hand off by branch, worktree and sprint notes. Before resuming, record the exact commit and inspect the working tree for unsaved work.

## 4. Team Lead workflow
1. Inspect existing architecture, code, dependencies and Git status. On a new audit, delegate independent read-only sections to the relevant specialist agents and reconcile their findings against the same commit.
2. Produce a gap analysis distinguishing implemented, partial, missing, and unverified features.
3. Identify existing build and test commands; run a baseline where possible.
4. Create small tasks with acceptance criteria, dependencies, file ownership, and required tests.
5. Freeze shared API contracts before parallel implementation.
6. Assign independent, approved tasks to developers in parallel, with up to three agents active. Use one Git branch and worktree per task under `docs/BRANCHING.md`. Coordinate shared files before any edits.
7. Review each submission, verify test evidence and contract compliance, then approve the next eligible task. Return rejected work to its owner for correction and retest.
8. Hand integrated work to QA. Fix failures and retest before requesting human approval to merge.

## 5. Product scope to validate against existing requirements
- Multi-tenant salon management and tenant isolation.
- Customer booking and public salon discovery/homepage.
- Salon owner dashboard and salon calendar.
- Separate stylist calendar for owners and stylists, with role-specific access.
- Services, staff availability, appointments, and booking conflict prevention.
- Separate Super Admin application/login with server-side authorization. An opaque URL may reduce discoverability but is not a security boundary.
- Confirm all other features against approved requirements; do not introduce scope without approval.

## 6. Engineering standards
- Follow the existing backend architecture and framework conventions.
- Apply SOLID principles pragmatically; avoid needless abstractions and duplication.
- Keep business rules separate from transport and UI concerns.
- Reuse frontend components; prefer small feature modules and appropriate server/client rendering in Next.js.
- Keep client state minimal; distinguish server data, form state and shared UI state.
- Prefer maintained open-source dependencies; inspect licenses and security implications before adding packages.
- Validate inputs server-side, enforce tenant isolation and authorization on every protected operation, and never expose secrets to clients.
- Use transactional database operations and constraints for booking concurrency where appropriate.
- Make database changes through reviewed migrations; never run destructive commands against production.
- Do not commit credentials or personal data. Use environment variables and sanitized fixtures.

## 7. Task template
```markdown
### TASK-001 — Title
Owner: Backend / Frontend / Database / QA
Status: ASSIGNED
Dependencies: None
Owned files/modules:
Objective:
Acceptance criteria:
Required tests:
Out of scope:
Evidence / commit:
Blockers:
```
Status flow: ASSIGNED → ANALYSIS → DEVELOPMENT → UNIT_TESTING → SUBMITTED_FOR_REVIEW → APPROVED (or REJECTED, BLOCKED). A sprint is done only after independent QA.

## 8. QA and definition of done
QA runs **once per completed sprint**, not after each task. Developers run unit tests per task; Arjun checks the evidence. No QA agent, internal or Codex, is started before every sprint task is approved. A bug fix is retested on its own, without repeating the full QA run.

- Acceptance criteria satisfied and reviewed.
- Unit tests cover happy paths, errors and relevant edge cases.
- Integration tests cover API/database boundaries, authentication and tenant isolation where applicable.
- Booking tests cover concurrent requests, duplicate bookings, cancellations and availability rules as applicable.
- Frontend changes pass accessibility, responsive layout and relevant end-to-end checks.
- Build, lint, type checks and affected tests pass using repository-defined commands.
- No unapproved architecture changes, exposed secrets or unrelated modifications.
- QA records commands, actual results, defects and any tests not run.
- Human approval is required for final merge or deployment. Never claim a test passed without execution evidence.

## 9. Current sprint
See `docs/sprints/sprint-03/SPRINT_PLAN.md` and `docs/TASK_BOARD.md`. Analysis tasks remain read-only. Application changes require an approved sprint scope or product decision.

## 10. Agent handoff format
Report task ID, status, changed files, summary, tests executed with results, outstanding risks, dependencies and commit reference. If blocked, state the exact missing input and stop that task rather than guessing.

## 11. Startup prompt for the Team Lead
As Arjun, start from the active sprint handoff and check Git status. Continue approved work from the recorded branch and retain uncommitted changes. For a new architecture audit, delegate read-only analysis and distinguish implemented, partial, missing and unverified items. Update the audit and prioritized backlog with evidence before requesting approval for a new architecture.
