# Sprint 6 — Platform and Release

**Phase:** 6 — Platform and Release
**Branch:** task branches off `development` (naming: `feat/S6-{id}-{short-name}`)
**Started:** 2026-12-20
**Status:** Planning — awaiting Product Owner approval to begin
**Frontend modules:** F5 (subscriptions), F11 (admin management), F12 (security/deletion)

---

## Goal

The platform is fully operational and ready for real salon onboarding. The admin can
approve salons, manage subscription plans, browse all users and audit logs, and read
platform reports. Salon owners see their active plan. Accounts can be closed. No open
Critical or High security defect remains.

---

## Pre-sprint findings (Arjun, 2026-12-20)

### What's already done
- **Admin dashboard** (`GET /api/v1/admin/dashboard`) — 5 KPI metrics, merged in Sprint 5.
- **Admin tenants CRUD** (`GET /POST /PATCH /api/v1/admin/tenants`) — in
  `backend/app/modules/tenants/router.py`. Owners can be invited, tenants created and
  updated. `salon.tenants` already carries `plan_id NULL` and
  `subscription_status` (trial / active / suspended) per the database design.
- **Global categories** (`/api/v1/admin/categories`) — editable by Super Admin since
  Sprint 3.
- **Admin frontend** (`apps/admin`) — all 8 modules defined and released:
  `tenants`, `users`, `plans`, `subscriptions`, `categories`, `audit`, `reports`,
  `settings`. Env vars point to backend paths. Reading and saving work generically once
  the backend returns the expected shapes.

### What is missing
- **`platform.plans` table** — designed in `DATABASE_DESIGN.md` (section 2.2) but no
  migration written yet. Needed before plans or subscriptions can be stored.
- **`billing` module** — no `backend/app/modules/billing/` directory exists.
- **`admin` module** — no `backend/app/modules/admin/` directory. Users, audit, reports
  and settings routes are absent.
- **Subscription owner view** — owner has no `GET /api/v1/partner/subscriptions` route.
- **Tenant status action** — the existing `PATCH /api/v1/admin/tenants` accepts
  `TenantChanges` but approval / suspension are not surfaced as explicit actions in the
  admin UI.
- **Account deletion / anonymisation** — `identity.users` has `anonymised_at` and
  `status = 'anonymised'` in the design, but no delete / anonymise route exists.
- **`identity.audit`** — migration 0002 created the outbox table; a separate audit log
  for data-change events does not exist yet. The `/admin/audit` screen will read whatever
  audit table is added in this sprint.

### Latest migration
`0010_worker_cleanup_grants.py` — next migration is **0011**.

---

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | Super Admin can list all subscription plans and create or edit one |
| AC-2 | Super Admin can assign a plan to a tenant (links `plan_id`, sets `subscription_status = active`) |
| AC-3 | Salon owner sees their current plan name and status on `/partner/subscriptions` |
| AC-4 | Super Admin can list all users across all roles, paginated |
| AC-5 | Super Admin can list audit log entries, paginated |
| AC-6 | Super Admin can read platform reports (revenue and booking counts by period) |
| AC-7 | Super Admin can read and update platform settings |
| AC-8 | Super Admin can explicitly approve or suspend a salon from the tenants screen |
| AC-9 | A customer, owner or stylist can delete their own account; data is anonymised, not hard-deleted |
| AC-10 | All new routes enforce role-scoped access and pass 401/403 guard tests |
| AC-11 | Build, lint, typecheck, and affected test suites pass |
| AC-12 | No open Critical or High finding from the security review (Ananya) |

---

## Tenant approval action rules (D-021)

| Transition | Allowed by | Precondition |
|---|---|---|
| `trial → active` | Super Admin (approve) | — |
| `active → suspended` | Super Admin (suspend) | — |
| `suspended → active` | Super Admin (reinstate) | — |
| `trial → rejected` | Super Admin (reject) | Sends notification email (Surya) |

Suspended tenants: sign-in still works but booking routes return 403. Public listing is
hidden. Owner and stylist portals show a banner (frontend, S6-T5).

---

## API contracts (freeze before parallel work)

### Admin — plans

| Route | Method | Role | Shape |
|---|---|---|---|
| `/api/v1/admin/plans` | GET | SUPER_ADMIN | `{rows: [{id, values: {name, price, billing_interval}}]}` |
| `/api/v1/admin/plans` | POST | SUPER_ADMIN | body `{values: {name, price, billing_interval}}`; 201 `{id}` |
| `/api/v1/admin/plans` | PATCH | SUPER_ADMIN | body `{id, values: {name?, price?, billing_interval?}}`; 200 updated row |

### Admin — subscriptions

| Route | Method | Role | Shape |
|---|---|---|---|
| `/api/v1/admin/subscriptions` | GET | SUPER_ADMIN | `{rows: [{id (tenant_id), values: {tenant_name, plan_name, subscription_status, plan_id}}]}` |
| `/api/v1/admin/subscriptions` | POST | SUPER_ADMIN | body `{values: {tenant_id, plan_id}}`; 200 updated row |

### Partner — subscriptions (owner view)

| Route | Method | Role | Shape |
|---|---|---|---|
| `/api/v1/partner/subscriptions` | GET | TENANT_ADMIN | `{rows: [{id, values: {plan_name, billing_interval, price, subscription_status}}]}` |

### Admin — users, audit, reports, settings

| Route | Method | Role | Shape |
|---|---|---|---|
| `/api/v1/admin/users` | GET | SUPER_ADMIN | `{rows: [{id, values: {name, email, role, status, created_at}}], next_cursor}` |
| `/api/v1/admin/audit` | GET | SUPER_ADMIN | `{rows: [{id, values: {actor, action, target, created_at}}], next_cursor}` |
| `/api/v1/admin/reports` | GET | SUPER_ADMIN | `{rows: [{id, values: {period, revenue, bookings, new_salons}}]}` |
| `/api/v1/admin/settings` | GET | SUPER_ADMIN | `{rows: [{id: 'platform', values: {booking_hold_minutes, max_sessions}}]}` |
| `/api/v1/admin/settings` | PATCH | SUPER_ADMIN | body `{id: 'platform', values: {...}}`; 200 |

### Admin — tenant status action

| Route | Method | Role | Shape |
|---|---|---|---|
| `/api/v1/admin/tenants/{id}/status` | PATCH | SUPER_ADMIN | body `{status: "active"\|"suspended"\|"rejected"}`; 200 `{status}` |

### Account deletion

| Route | Method | Role | Shape |
|---|---|---|---|
| `/api/v1/account` | DELETE | CUSTOMER | body `{confirm: true}`; 204 |
| `/api/v1/partner/account` | DELETE | TENANT_ADMIN | body `{confirm: true}`; 204 — closes salon + anonymises owner |
| `/api/v1/stylist/account` | DELETE | STYLIST | body `{confirm: true}`; 204 |

---

## Tasks

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| S6-DB1 | Migration 0011: `platform.plans` (id, name, price, billing_interval, active); `platform.settings` (singleton row: hold_minutes, max_sessions); `identity.audit_log` (actor_id, action, target_table, target_id, detail jsonb, created_at); `salon.tenants` column `rejected_at`; grants for `salon_platform` on all three. Run `pytest tests/unit -q` after | Karthik | none | Open |
| S6-T1 | Plans + subscriptions backend: `GET /POST /PATCH /api/v1/admin/plans`; `GET /POST /api/v1/admin/subscriptions`; `GET /api/v1/partner/subscriptions`; unit + integration tests per route | Vikram | S6-DB1 | Open |
| S6-T2 | Admin management backend: `GET /api/v1/admin/users`; `GET /api/v1/admin/audit`; `GET /api/v1/admin/reports`; `GET /PATCH /api/v1/admin/settings`; `PATCH /api/v1/admin/tenants/{id}/status`; unit + integration tests | Vikram | S6-DB1 | Open |
| S6-T3 | Account lifecycle backend: `DELETE /api/v1/account` (customer); `DELETE /api/v1/partner/account` (owner — closes salon); `DELETE /api/v1/stylist/account` (stylist); anonymises user row, revokes sessions, releases holds; integration tests | Surya | S6-DB1 | Open |
| S6-T4 | Wire admin frontend: tenant status action buttons (approve / suspend / reject); subscriptions screen wired; reports and settings screens wired; owner subscription screen in `apps/web`; Vitest + Playwright e2e (mock) | Meera | S6-T1, S6-T2 | Open |
| S6-T5 | Security hardening + account deletion UI: suspended-salon banner in owner/stylist portals; account-deletion confirmation flow (customer, owner, stylist); CSP header review (PB-24 nonce-based scripts); rate-limit audit for new admin routes; Ananya writes security review report | Ananya | S6-T2, S6-T3 | Open |

---

## Branch rules

Task branches off `development`. Naming: `feat/S6-{task-id}-{short-name}`.
Never commit to `development`, `uat` or `main` without Product Owner approval.

---

## Open questions

| # | Item | Owner |
|---|---|---|
| Q1 | Platform settings scope: hold_minutes and max_sessions only, or more? | Shanmuga |
| Q2 | Reports: last 30 / 90 / 365 days selectable, or fixed period? | Shanmuga |
| Q3 | Account deletion: should a salon owner be forced to cancel all future bookings first, or should deletion auto-cancel them? | Shanmuga |
| Q4 | Billing interval: monthly only for release 1, or yearly too? | Shanmuga |
