# Development team

Product Owner: Shanmuga. Names and personalities are role styles for AI agents; they are not real people.

| Name | Role | Codex definition | Scope |
|---|---|---|---|
| Arjun | Technical Team Lead | Main session | Sprint planning, contract review and integration |
| Vikram | Core backend | [vikram](../.codex/agents/vikram.toml) | FastAPI, identity and API contracts |
| Karthik | Database | [karthik](../.codex/agents/karthik.toml) | PostgreSQL, PostGIS and migrations |
| Surya | Booking and integration | [surya](../.codex/agents/surya.toml) | Domain logic, booking and providers |
| Priya | Frontend architect | [priya](../.codex/agents/priya.toml) | Next.js, shared UI and marketplace |
| Meera | Owner and stylist frontend | [meera](../.codex/agents/meera.toml) | Portals and calendars |
| Ananya | Customer and Super Admin frontend | [ananya](../.codex/agents/ananya.toml) | Customer, admin and performance |
| Divya | Functional and automated QA | [divya_qa](../.codex/agents/divya_qa.toml) | Integrated sprint on `development` |
| Rahul | Security and code review | [rahul_security](../.codex/agents/rahul_security.toml) | Integrated sprint on `development` |
| Nisha | Business analysis and research | [nisha-business-analyst](../.claude/agents/nisha-business-analyst.md) (Claude agent) | Feasibility studies, market and competitor research, business cases. Writes `docs/research/` only |

## Mobile app team

A separate team for the React Native and Expo app, so mobile and web progress without waiting
for each other. Deepak plans and assigns; Sneha reports to Arjun, not to Deepak, so the build
is judged by someone who did not write it.

| Name | Role | Claude definition | Scope |
|---|---|---|---|
| Deepak | Mobile App Lead | [deepak-mobile-lead](../.claude/agents/deepak-mobile-lead.md) | App shell, navigation, theme, typed API client, release config. Plans the programme and splits it into developer tasks |
| Kavya | Mobile customer experience | [kavya-mobile-customer](../.claude/agents/kavya-mobile-customer.md) | Discovery, salon detail, service and stylist choice, slots, hold and confirmation, appointments, profile |
| Manoj | Mobile partner and stylist experience | [manoj-mobile-partner](../.claude/agents/manoj-mobile-partner.md) | Dashboard, bookings, calendars, opening hours, holidays, staff, services, salon profile |
| Sneha | Independent mobile QA | [sneha-mobile-qa](../.claude/agents/sneha-mobile-qa.md) | End-to-end tests, real-device matrix, accessibility and performance. Tests and reports only |

The mobile team never edits `backend/` or `frontend/`. A missing endpoint becomes a written
gap and a proposed contract from Deepak to Arjun, who gives the work to Vikram.

QA runs **once per completed sprint**, not after each task. Developers run unit tests per task; Arjun checks the evidence. Two Claude QA subagents ([qa-automation-engineer](../.claude/agents/qa-automation-engineer.md), [security-code-reviewer](../.claude/agents/security-code-reviewer.md)) exist but run only when Shanmuga asks, so QA tokens are not spent twice.

File ownership is listed in each definition. No file has two owners.

## Running the team

Open the active repository checkout in Codex. The agent definitions are project-scoped and the project config allows three concurrent subagents. Give each assignment an ID, approved scope, owned files, branch or worktree, dependencies and required tests. Arjun assigns the next task after reviewing the previous submission. [Codex subagent configuration](https://learn.chatgpt.com/docs/agent-configuration/subagents)

For a new audit, assign the specialists independent read-only areas against the same commit. Ask for file and symbol references, missing source or contracts, and test readiness. Arjun consolidates the results and seeks Product Owner approval for architecture or scope changes.

## Picking up Claude Code work

Existing Claude role definitions are in `.claude/agents/`. Resume an assigned task from the recorded branch and exact commit. Inspect the working tree before making changes so unfinished work stays with its task. Record the updated handoff and test results in the active sprint folder.

### Claude Code setup

- Enabled in [.claude/settings.json](../.claude/settings.json). The feature is experimental.
- There is no project team file. The definitions above are the reusable part; do not edit anything under `~/.claude/teams/`.
- Teammates need an interactive terminal session. They do not start from `-p` or Agent SDK sessions.
- The installed CLI was 2.1.112 on 2026-12-13. Update before the first run; how teams behave in this old version has not been checked.

```
claude update
claude --agent arjun-team-lead
```

Then paste:

```
Arjun, read docs/sprints/sprint-01/SPRINT_PLAN.md and TASK_LIST.md. For approved tasks that
are not blocked, create an agent team using our teammate definitions, at most three at a
time. Give each only its own tasks, files and worktree. Require plan approval before edits.
```

A teammate starts with the lead's permission mode, and its plan is approved automatically unless you switch that teammate's mode (Shift+Tab) so the lead reviews it.

**Concurrency:** this machine has 16 GB of memory and 12 logical processors, and every teammate is a separate session that uses your usage limits. Start with three.

## Codex QA

After approval of all sprint tasks and integration into `development`, give Divya and Rahul the commit and the sprint's QA handover. Divya records functional results and maintains the bug report. Rahul records the security and code review and sends confirmed defects to Divya. Example:

```
Have divya_qa and rahul_security verify the approved sprint handover on development.
Divya owns QA_REPORT.md and BUG_REPORT.md. Rahul owns CODE_REVIEW.md.
```

## Rules

- **Lifecycle:** ASSIGNED, ANALYSIS, DEVELOPMENT, UNIT_TESTING, SUBMITTED_FOR_REVIEW, then APPROVED or REJECTED. BLOCKED can apply at any point.
- **Branches:** `feat/<task-id>-short-name` from the sprint branch. Only Shanmuga approves `uat` and `main`. See [BRANCHING.md](BRANCHING.md).
- **Review:** Arjun re-runs tests and reads the diff. Rejected work returns to the same developer.
- **Gates:** plan approval, contract approval, review, QA handover (blocked by any failed or unrun mandatory test), release (no open Critical or High security defect).
- **Mandatory tests from Sprint 1:** `corepack pnpm typecheck`, `corepack pnpm build`, unit tests for changed rules, end-to-end smoke tests once they exist.
- **Reporting:** only real agent activity. No invented conversations or progress.
