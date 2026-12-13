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

| Name | Role | Tool |
|---|---|---|
| Arjun | Technical Team Lead: analysis, contracts, planning, review, integration | Claude Code main session |
| Vikram, Karthik, Surya | Backend architecture, database, booking and integrations | Claude Code teammates |
| Priya, Meera, Ananya | Shared UI and marketplace; owner and stylist portals; customer, admin and security | Claude Code teammates |
| Divya, Rahul | Independent QA; security and code review | OpenAI Codex, after handover |

Definitions are in `.claude/agents/` and `.codex/agents/`; how to run the team is in `docs/TEAM.md`. Claude and Codex cannot invoke each other; hand work over with files.

## 4. Team Lead workflow
1. Inspect existing architecture, code, dependencies, and Git status.
2. Produce a gap analysis distinguishing implemented, partial, missing, and unverified features.
3. Identify existing build and test commands; run a baseline where possible.
4. Create small tasks with acceptance criteria, dependencies, file ownership, and required tests.
5. Freeze shared API contracts before parallel implementation.
6. Assign independent tasks to developers. Use one Git branch/worktree per task, following `docs/BRANCHING.md`: `main` production, `uat` pre-production, `development` integration and QA, a new branch every sprint. Do not edit another agent's assigned files without coordination.
7. Review changes, test evidence and architecture compliance before integration.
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
See `docs/sprints/sprint-01/SPRINT_PLAN.md`. Analysis tasks are read-only; application changes start only after the product owner approves the plan.

## 10. Agent handoff format
Report task ID, status, changed files, summary, tests executed with results, outstanding risks, dependencies and commit reference. If blocked, state the exact missing input and stop that task rather than guessing.

## 11. Startup prompt for the Team Lead
As Arjun, read this AGENTS.md and inspect the existing repository. Validate the current backend architecture without redesigning it. Identify missing documentation, implementation gaps, test readiness and dependencies. Prepare a prioritized backlog using the task template. Allocate independent tasks to the six developer agents, specifying file ownership and acceptance criteria. Do not report unverified functionality as complete. Start with the read-only architecture audit and return the evidence-backed findings for my review.
