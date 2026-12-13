# Development team

Product Owner: Shanmuga. Names and personalities are role styles for AI agents; they are not real people.

| Name | Role | Definition | Branch prefix and worktree |
|---|---|---|---|
| Arjun | Technical Team Lead (main session) | [arjun-team-lead](../.claude/agents/arjun-team-lead.md) | `sprint/01-integration` |
| Vikram | Backend architect | [vikram-backend](../.claude/agents/vikram-backend.md) | `.claude/worktrees/vikram` |
| Karthik | Database | [karthik-database](../.claude/agents/karthik-database.md) | `.claude/worktrees/karthik` |
| Surya | Backend integration | [surya-integration](../.claude/agents/surya-integration.md) | `.claude/worktrees/surya` |
| Priya | Frontend architect | [priya-frontend](../.claude/agents/priya-frontend.md) | `.claude/worktrees/priya` |
| Meera | Owner and stylist frontend | [meera-frontend](../.claude/agents/meera-frontend.md) | `.claude/worktrees/meera` |
| Ananya | Customer, admin and security frontend | [ananya-frontend](../.claude/agents/ananya-frontend.md) | `.claude/worktrees/ananya` |
| Divya | QA, in OpenAI Codex | [divya_qa](../.codex/agents/divya_qa.toml) | Tests `development` |
| Rahul | Security and code review, in OpenAI Codex | [rahul_security](../.codex/agents/rahul_security.toml) | Tests `development` |

QA runs **once per completed sprint**, not after each task. Developers run unit tests per task; Arjun checks the evidence. Two Claude QA subagents ([qa-automation-engineer](../.claude/agents/qa-automation-engineer.md), [security-code-reviewer](../.claude/agents/security-code-reviewer.md)) exist but run only when Shanmuga asks, so QA tokens are not spent twice.

File ownership is listed in each definition. No file has two owners.

## Claude Code Agent Teams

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

Open Codex in the project folder (the CLI was not on this machine's PATH) and ask:

```
Have divya_qa and rahul_security verify the Sprint 1 handover in
docs/sprints/sprint-01/QA_HANDOVER.md and write QA_REPORT.md and BUG_REPORT.md there.
```

## Rules

- **Lifecycle:** ASSIGNED, ANALYSIS, DEVELOPMENT, UNIT_TESTING, SUBMITTED_FOR_REVIEW, then APPROVED or REJECTED. BLOCKED can apply at any point.
- **Branches:** `feat/<task-id>-short-name` from the sprint branch. Only Shanmuga approves `uat` and `main`. See [BRANCHING.md](BRANCHING.md).
- **Review:** Arjun re-runs tests and reads the diff. Rejected work returns to the same developer.
- **Gates:** plan approval, contract approval, review, QA handover (blocked by any failed or unrun mandatory test), release (no open Critical or High security defect).
- **Mandatory tests from Sprint 1:** `corepack pnpm typecheck`, `corepack pnpm build`, unit tests for changed rules, end-to-end smoke tests once they exist.
- **Reporting:** only real agent activity. No invented conversations or progress.
