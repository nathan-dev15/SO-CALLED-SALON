# Salon SaaS — Coding Standards

Applies to Claude Code, Codex and human contributors. Existing approved architecture and repository-specific conventions take priority. Stack-specific commands must be discovered from manifests and CI; examples are not proof of execution.

## 1. General engineering
Use meaningful names, cohesive modules, explicit boundaries and small reviewable changes. Apply SOLID, DRY and KISS pragmatically; avoid speculative abstractions, giant functions, duplicated rules and unrelated refactoring. Comments explain why, not obvious code. No placeholder production logic or swallowed exceptions. Pin dependencies through existing lockfiles and verify commercial-use licenses/security before adding packages.

## 2. Backend
Follow existing language/framework and architecture. Keep controllers/handlers thin; place use cases and business invariants in appropriate application/domain modules. Validate all untrusted input server-side. Use typed DTOs/contracts where supported, dependency injection where appropriate, consistent errors and cancellation/timeouts. Do not expose internal stack traces. Use parameterized queries or ORM parameters. Avoid N+1 queries, unbounded lists and needless round trips. Preserve transaction boundaries and API compatibility.

## 3. Next.js and TypeScript
Use strict TypeScript where supported; avoid `any` and unsafe assertions. Follow existing App Router or Pages Router, not both without justification. Default to server components in App Router; use client components only for interactivity or browser APIs. Keep sensitive imports server-only. Use semantic HTML, accessible labels, keyboard controls and responsive layouts. Reuse shared UI through documented interfaces. Keep components focused and avoid duplicating business validation as authoritative client logic.

Suggested feature layout (adapt to existing code):
```text
features/bookings/
  components/
  hooks/
  api/
  schemas/
  types/
  tests/
```
Use PascalCase for React components/types, camelCase for functions and variables, and existing filename conventions. Use existing lint/formatter. Prefer named exports for shared modules where consistent with framework requirements.

## 4. State and rendering
Server data belongs in server fetching or an approved query cache; local state for local interactions; form state for inputs; shared client store only for genuinely shared UI state. Do not duplicate server cache in global state. Query keys and caches must respect tenant/user boundaries and be invalidated on writes or identity changes. Use pagination, selective data loading, dynamic imports for heavy calendar UI when useful, and measurable optimizations rather than premature memoization.

## 5. Security and privacy
Never commit credentials, tokens or real customer data. Validate identity, tenant, role and ownership on every protected backend request. Use default-deny authorization, safe cookie/session configuration, CSRF controls when applicable, rate limiting and output encoding. Do not rely on hidden admin URLs, client checks or obfuscated identifiers as protection. Redact sensitive fields from logs. Use sanitized fixtures. Record privileged mutations in audit events. Review third-party packages and avoid exposing secrets in NEXT_PUBLIC variables.

## 6. Database and booking
Use reviewed, reproducible migrations; do not modify applied migrations or reset production. Prefer backward-compatible rollout steps. Index actual query patterns, enforce appropriate tenant-aware foreign keys/constraints and test migrations. Use transactions/locking/constraints to enforce capacity and prevent overlapping bookings, including concurrent requests. Test timezone boundaries and status transitions. Never run destructive operations on production without explicit authorization and recovery plan.

## 7. Testing
| Level | Required coverage |
|---|---|
| Unit | Changed business rules, validation, permissions, edge cases |
| Integration | API/database, authentication, cross-tenant denial, booking concurrency, migrations as applicable |
| Frontend | Component behavior, loading/error states, accessible interaction |
| End-to-end | Customer booking, owner/stylist calendars, role separation, direct admin access denial |
| Regression | Previously reported defects and affected flows |

Use existing test stack; consider Vitest/React Testing Library and Playwright only if compatible. Test behavior, not implementation internals. No disabling tests or lowering coverage to hide failures. Establish coverage baseline; numerical thresholds need approval. Report exact commands, pass/fail counts and skipped tests honestly.

## 8. Git and collaboration
One task per branch/worktree; inspect git status first. Do not overwrite user changes. Team Lead assigns file ownership and shared contract dependencies. Use descriptive commits (e.g. `feat(calendar): add stylist schedule view`). Coordinate migration order and shared package changes. No force pushes, destructive resets or merges to protected branches without permission. Never assume Claude and Codex are automatically connected.

## 9. Review and release gates
Before marking DONE: acceptance criteria satisfied; changes scoped; build, lint, type check and affected tests pass; security/tenant checks reviewed; migrations safe; docs updated; QA independently verifies integrated behavior. Record blockers and unrun checks. Human approves final merge/deployment. Do not fabricate test evidence.

## 10. Agent handoff template
```text
Task ID / owner / branch:
Requirements and acceptance criteria:
Files changed:
Contract or migration changes:
Commands executed and actual results:
Known risks, failures and untested areas:
Review/QA status:
```
