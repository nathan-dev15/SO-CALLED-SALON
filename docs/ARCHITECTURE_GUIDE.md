# Salon SaaS — Architecture

> Provided by the Product Owner on 2026-12-13. Read together with [ARCHITECTURE.md](ARCHITECTURE.md); differences are recorded in [DECISION_LOG.md](DECISION_LOG.md).

Status: Proposed integration guide; existing backend architecture has not been supplied or verified. Do not replace it with this document. Team Lead must reconcile this guide with the approved architecture and record discrepancies in docs/DECISIONS.md.

## 1. Objectives
Multi-tenant salon booking, owner and stylist management, customer-facing booking, independent platform administration. Favor maintainability, secure defaults, fast rendering, reusable modules and incremental delivery.

## 2. System boundaries
```mermaid
flowchart TD
 C[Customer] --> W[Public Next.js web]
 O[Salon owner] --> W
 S[Stylist] --> W
 A[Super Admin] --> P[Separate admin app]
 W --> B[Existing backend API]
 P --> B
 B --> D[(Existing database)]
 B --> N[Notification adapter if approved]
```
Backend owns business rules, authorization and transactions. Frontend never directly accesses the database or holds privileged credentials. Reuse existing API and persistence technology; do not choose a replacement without approval.

## 3. Repository structure
Existing root-level apps/web, apps/admin and packages are reported but not verified. Do not move them merely to match this example.
```text
AGENTS.md
CLAUDE.md
docs/
  ARCHITECTURE.md
  REQUIREMENTS.md
  CODING_STANDARDS.md
  TASKS.md
  DECISIONS.md
apps/web/
apps/admin/
packages/          # shared UI, types, API client where justified
backend/           # illustrative only; locate existing backend first
```
## 4. Backend boundaries
Map existing modules to identity/access, tenants, salons/locations, services, stylists, availability, bookings, calendars and platform administration. Notifications, billing and analytics require confirmed scope. Separate transport, application use cases, domain rules and persistence using existing conventions. Transactions belong at the application boundary; controllers must not implement booking rules. Preserve existing migrations and public contracts.

## 5. Frontend architecture
Use existing Next.js conventions; prefer App Router if already adopted. Separate route layouts for public, customer, owner and stylist experiences. Keep admin as a separate app/deployment where practical. Organize feature modules around bookings, calendar, staff, services and settings. Shared packages expose stable public interfaces. Use server rendering for public pages and server-side data where appropriate; client components for interactive calendars/forms. Keep server state, form state and shared UI state separate. Reuse existing libraries; consider TanStack Query, React Hook Form, Zod and Zustand only when justified and compatible. Do not add duplicate state or component frameworks. Verify free/open-source licensing, particularly calendar packages.

## 6. Identity and tenancy
Resolve tenant from authenticated membership or validated public salon lookup, not untrusted request headers alone. Check tenant, role and resource ownership on each backend operation. Default deny. Stylists see their authorized schedules; owners see authorized salon calendars. Separate platform admin authentication entry point and authorization policies. An opaque admin path or separate hostname reduces discovery only; it is not encryption or an authorization boundary. Require strong authentication, preferably MFA for platform admins, secure session handling, audit trails and rate limits. No admin links on public/owner/stylist navigation. Avoid caching tenant-specific responses in shared caches.

## 7. Data and booking consistency
Conceptual entities: tenant, salon/location, user/membership, stylist, service, stylist-service assignment, availability, time off, booking and audit event. Map names and relationships to actual schema before coding. Use foreign keys and tenant-aware constraints where supported. Store instants consistently (normally UTC), retain salon timezone and display local time. Derive duration and eligibility on server. Enforce booking conflicts atomically with database constraints or appropriate transaction/locking strategy; UI checks alone are insufficient. Test concurrent overlaps, boundaries, cancellation and rescheduling. Decide capacity, buffers, holds and status lifecycle with product owner before implementation.

## 8. API contracts
Inventory existing endpoints and schemas. Freeze contracts before parallel development. Prefer existing API style and versioning, consistent validation errors, pagination, authorization and idempotency for retryable booking writes. Never change response shapes silently. Generate or share typed contracts where supported.

## 9. Operational requirements
Separate development, test and production environments. Keep secrets server-side, inject through environment/secret manager. Structured logs with correlation IDs and redacted personal data. Health/readiness checks, backups and tested restore, reviewed migrations, CI build/lint/type checks and automated tests. Define measurable latency and availability targets after baseline; avoid invented SLA commitments.

## 10. Agent execution gates
Team Lead audits repository and architecture, maps requirements to code, runs baseline checks and records blockers. Assign backend, frontend and database work in separate branches/worktrees with explicit file ownership. QA tests integrated build independently. Human approves architecture changes and merge. Do not claim features are complete without evidence.
