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
| Nisha | Business analysis and research: feasibility studies, market and competitor research, business cases (writes `docs/research/` only, no product code) | `nisha-business-analyst` (Claude agent, `.claude/agents/`) |

### Mobile app team

A separate team builds the React Native and Expo app. It does not share people with the web
team, so work on the web product and work on the mobile app run side by side without either
waiting for the other.

| Name | Role | Codex session or agent |
|---|---|---|
| Deepak | Mobile App Lead: app shell, navigation, theme, typed API client, release configuration; plans the mobile programme and splits it into developer tasks | `deepak-mobile-lead` (Claude agent, `.claude/agents/`) |
| Kavya | Mobile customer experience: discovery, salon detail, service and stylist choice, slots, hold and confirmation, appointments, profile | `kavya-mobile-customer` (Claude agent, `.claude/agents/`) |
| Manoj | Mobile partner and stylist experience: dashboard, bookings, calendars, opening hours, holidays, staff, services, salon profile | `manoj-mobile-partner` (Claude agent, `.claude/agents/`) |
| Sneha | Independent mobile QA for Android and iOS: end-to-end tests, real-device matrix, accessibility and performance (tests and reports only, no application code) | `sneha-mobile-qa` (Claude agent, `.claude/agents/`) |

**How the two teams meet.** Deepak reports to Arjun and assigns tasks to Kavya, Manoj and
Sneha. The mobile team never edits `backend/` or `frontend/`: when a screen needs an endpoint
that does not exist, Deepak writes the gap and a proposed contract and sends it to Arjun, who
gives the work to Vikram. Backend contracts, database schemas and the web apps stay with the
web team. Sneha reports to Arjun rather than to Deepak, so the mobile build is judged by
someone who did not write it. Every merge into `development`, `uat` or `main` still needs the
Product Owner's approval through Arjun. See `docs/MOBILE_PLAN.md` and `docs/MOBILE_TASKS.md`.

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

## 12. Cloud session startup checklist

Run this checklist at the very start of every new cloud Claude session before picking up any task.

### Step 1 — Orient
```bash
git log --oneline -5          # confirm you are on development at the latest commit
cat docs/sprints/sprint-04/TASK_QUEUE.md   # see what is open
cat docs/sprints/sprint-04/SPRINT_PLAN.md  # understand sprint goals
```

### Step 2 — Database (first cloud session only)
The Supabase host is `db.yiaymrmmxxnartileqok.supabase.co`. The env vars below must be set as project secrets before this step — never hard-code them.

Required secrets: `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `MFA_ENCRYPTION_KEY`, `RATE_LIMIT_HMAC_KEY`, `BFF_KEY_WEB`, `BFF_KEY_ADMIN`

```bash
cd backend
python -m app.db.bootstrap --write-env --database postgres
# ^ generates role URLs with random passwords and writes them to backend/.env
alembic upgrade head
# ^ applies migrations 0001–0009; expected head: 0009_stylist_days_off
alembic current   # verify
```

Skip Step 2 on subsequent sessions — migrations only run once.

### Step 3 — Install dependencies
```bash
bash setup.sh      # installs Python 3.13, Node 20, pnpm 10, all deps (idempotent)
# or manually:
cd backend && python -m pip install -e ".[dev]"
cd ../frontend && corepack pnpm install
```

### Step 4 — Verify backend starts
```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload &
curl -s http://localhost:8000/health   # expect {"status":"ok"}
```

### Step 5 — Pick up the next open task
Read `docs/sprints/sprint-04/TASK_QUEUE.md`. Take the first task whose status is `Open` and whose dependencies are met. Create a task branch off `sprint/04-booking`:
```bash
git checkout sprint/04-booking
git checkout -b feat/<task-id>-<short-name>
```

### Rules for cloud sessions
- Never commit `.env` files or secrets.
- Never merge into `development`, `uat` or `main` without Product Owner approval.
- Never touch `socalled_dev` database.
- Push task branches to GitHub so local sessions can see them: `git push -u origin <branch>`.
- Read `docs/CLOUD_SETUP.md` for the full Supabase setup guide.
