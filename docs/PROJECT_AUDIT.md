# SO-CALLED SALON: Project Audit

The sections below record the Phase 0 snapshot. See the [Sprint 3 read-only reassessment](sprints/sprint-03/CONTINUATION.md#read-only-reassessment) for the replacement backend now present in the integration trial and the gaps still open.

Audit date: 2026-12-13. No application source was changed.

**Update, same day:** the frontend was moved under `frontend/` ([section 16](#16-restructuring-record-task-01)) and the backend search and gap analysis were added ([section 17](#17-backend-verification-and-gap-analysis)). Paths such as `apps/web` and `packages/ui` in sections 1 to 15 are now under `frontend/`.

## 1. Summary

1. **There is no backend in this workspace.** No FastAPI code, database models, Alembic migrations, SQL or OpenAPI document. The source zip (`salon-frontend-phase8.zip`) is identical to the workspace. [PHASE5-8.md](../PHASE5-8.md) also states that no backend was available. Database, migration, endpoint, tenant isolation and server-side RBAC checks are therefore **Unverified**.
2. **The apps do not build as delivered.** `packages/ui` has no React type dependency. Adding it (tried in a scratch copy only) made both apps type-check and build.
3. **The frontend is a thin, fail-closed scaffold.** Its security habits are sound, but most business workflows are read-only or absent, and every API path and schema is a guess.
4. **Several defects reproduce against a mock backend**, the worst being that one unknown service category takes down the whole public marketplace.
5. **The project is not under version control and has no lockfile, tests, linter or CI.**

## 2. Scope and method

| Check | How | Result |
|---|---|---|
| Source review | All 101 files read | Complete |
| Install | `pnpm@10.11.0` via corepack, on a scratch copy | OK |
| `typecheck` and `build` | As delivered | **Fail** |
| `typecheck` and `build` | With `@types/react` added to `packages/ui` in the copy | Pass |
| `pnpm audit` | Same copy | No known vulnerabilities |
| Behaviour probes | Both apps in `next dev` against a throwaway mock backend | See the "Probed" items below |

Not done: no real backend or database, no production-mode run, no browser or visual testing, no accessibility or load testing.

Status words used in all three documents:

- **Implemented**: the frontend code is there and works as far as it could be checked. It never means verified end to end.
- **Partial**: present, but incomplete or defective.
- **Missing**: not in the workspace.
- **Unverified**: depends on something that is not available here, mainly the backend.

"Probed" means reproduced by running the app. "Code" means concluded from reading it.

## 3. Architecture

```
apps/web    (port 3000)  public marketplace, customer, salon owner, stylist
apps/admin  (port 3001)  super admin only
packages/ui              DashboardShell, RecordEditor, RecordsTable, a few primitives
```

- Next.js 16 App Router with server components. The browser never calls the backend directly. Server components and server actions act as a backend-for-frontend (BFF).
- Each app holds the bearer token in an HttpOnly cookie and validates it with the backend (`GET SESSION_ENDPOINT`) on every protected page.
- Backend paths come from server-only environment variables. Responses are validated with Zod.
- Owner, stylist and admin screens are one generic module system: a config entry per screen ([config.ts](../frontend/apps/web/features/management/config.ts)), one page component and one record shape.
- Zustand and TanStack Query are installed but effectively unused (section 11).

This shape is reasonable. Nothing found here calls for a rewrite.

## 4. Database, migrations and API endpoints

| Item | Status |
|---|---|
| PostgreSQL schema and models | Missing from workspace; Unverified |
| Migrations | Missing from workspace; Unverified |
| PostGIS and geo queries | Missing from workspace. The frontend has no latitude, longitude, distance or map code |
| FastAPI routes | Missing from workspace; Unverified |
| OpenAPI contract | Missing |
| Server-side auth, RBAC, tenant isolation | Unverified |

If a backend exists elsewhere, it must be added before points 2, 3 and 5 of the audit request can be completed. If it does not exist, building it is the largest remaining piece of work, not an integration task.

## 5. Frontend and backend contract

Full detail is in [API_CONTRACT.md](API_CONTRACT.md). No comparison with real backend routes was possible. Likely mismatches with a typical FastAPI backend:

- `null` for `display_name` or `mfa_verified` in the session response is rejected, so sign-in fails.
- `Decimal` money fields are serialized as strings by Pydantic v2 and fail `z.number()`.
- Updates are sent as `PATCH <collection>` with `{id, values}`, not `PATCH <collection>/{id}`.
- Any redirect is treated as an error, including a trailing-slash redirect.
- A path prefix in `API_BASE_URL` (for example `/api/v1`) is silently dropped. (Probed)
- A datetime without a UTC offset is rejected.

## 6. Incomplete features and mock data

**Mock data:** only the two sample salons in [repository.ts](../frontend/apps/web/features/marketplace/repository.ts), used when `MARKETPLACE_DEMO=true` and `NODE_ENV` is not `production`. They are labelled and cannot be booked. No fabricated data was found elsewhere.

**Placeholders:** the stylist profile page still says availability "will be connected in the booking phase". The home page says services "near you" although there is no location search.

**Owner data cannot produce marketplace data.** The marketplace requires fields that no owner screen can set:

| Marketplace needs | Owner form offers |
|---|---|
| Salon `city`, `area`, `description` | `name`, `address`, `phone` |
| Service `category`, `minutes` | `name`, `price`, `duration_minutes` (no category) |
| Stylist `specialty`, `bio` | `name`, `email` |

There is also no way to assign services to stylists, or stylists, working hours and holidays to a branch.

**Missing workflows:**

- Accounts: password reset, email verification, MFA enrollment and recovery, salon owner sign-up.
- Appointments: owner or stylist create (walk-in or phone), confirm, cancel, reschedule, complete, no-show.
- Records: delete or deactivate anything; search or filter tables.
- Roles: assign permissions (the screen is named "Staff & permissions" but edits only `name`, `email`, `role`).
- Platform: tenant approval or suspension, editable platform settings, report export.
- Commerce: payments, subscription billing, notifications, reviews.
- Booking: branch selection, price breakdown.

## 7. Authentication, RBAC and tenant isolation

**Implemented in the frontend (Probed unless noted):**

- Protected pages return 404 without a valid session, for the wrong role, or for a rejected token.
- Stylist tokens cannot open owner pages, owner tokens cannot open stylist pages, and the web app has no admin routes.
- Each screen requires a named read permission; writes require a write permission, re-checked in the server action (Code).
- Cookie: `HttpOnly`, `SameSite=Strict`, `Secure` in production, maximum 1 hour.

**Limits:**

- Roles are fixed at `SUPER_ADMIN`, `TENANT_ADMIN`, `STYLIST`, `CUSTOMER`. There is no receptionist or branch manager role.
- Permission names (`tenant_admin.services.write` and so on) were invented by the frontend and must be mapped to real backend permissions.
- The frontend never sends a tenant or branch identifier. That is the right default, but it means **tenant isolation rests entirely on the backend**. Record ids, `appointment_id`, `hold_id` and `salon_id` come from the client and must be ownership-checked on the server.
- The stylist calendar renders whatever events the backend returns, including other stylists'. (Probed)

## 8. Super Admin separation, private URL and MFA

| Requirement | Status | Evidence |
|---|---|---|
| Separate application | Implemented | Own package, port and cookie; web build has no admin routes |
| Separate deployment | Partial | Nothing prevents it, but there is no deployment, gateway or network configuration |
| Private entry URL | Implemented as obscurity | 64-hex token, timing-safe compare; wrong token, `/` and `/dashboard` return 404 (Probed) |
| No indexing or referrer leak | Implemented | `noindex`, `no-referrer`, `no-store` headers (Probed) |
| MFA required to use admin pages | Implemented, trusts backend flag | `mfa_verified=false` gets 404, `true` gets 200 (Probed) |
| OTP required at sign-in | Partial | Only the HTML `required` attribute; a POST without `otp` was accepted and redirected when the mock returned a verified session (Probed) |
| MFA enrollment, recovery, step-up | Missing | |
| Backend enforcement | Unverified | |

The private URL does not protect the backend. The same `LOGIN_ENDPOINT` accepts a `role` field, so anyone who can reach the API can try `SUPER_ADMIN` directly. The token is also visible in plain text in the login form's hidden fields, in browser history and in access logs. Treat it as noise reduction, and put real control in the backend and the network.

## 9. Calendars

All three use one weekly agenda component ([calendar.tsx](../frontend/apps/web/features/management/calendar.tsx)) fed by `GET ...?from=YYYY-MM-DD&days=7`.

| Calendar | Route | Status | Notes |
|---|---|---|---|
| Owner appointments | `/partner/calendar` | Partial | Renders events (Probed). Read-only |
| Owner stylist | `/partner/stylist-calendar` | Partial | Groups by stylist with a filter. Stylists with no events that week do not appear |
| Stylist personal | `/stylist/calendar` | Partial | Renders events (Probed). Own-events scoping is backend only |

Shared gaps (Code): no previous or next week, day or month view, time grid, free and busy display, working hours, holidays, event detail or actions, branch filter or live refresh. `next_cursor` is ignored, so a paginated response is silently truncated. An event with a missing stylist (`null`) makes the whole week fail validation. `from=2026-02-31` is accepted and sent to the backend (Probed) while the grid would start on 3 March.

## 10. Security findings

No committed secrets were found; the `.env.example` files hold placeholders and `ADMIN_ENTRY_TOKEN` is empty.

| ID | Severity | Finding | Basis |
|---|---|---|---|
| S1 | High | Tenant isolation and object-level authorization cannot be verified | No backend |
| S2 | High | Admin sign-in is separated only in the UI; no token audience or network restriction is visible | Code |
| S3 | High | No rate limiting on sign-in or registration, and the BFF forwards no client IP, so backend IP limits would see one address for everybody | Probed (headers) |
| S4 | Medium | Admin sign-in action accepts a missing OTP; MFA depends wholly on the backend | Probed |
| S5 | Medium | No Content-Security-Policy or HSTS header | Probed on the admin app; config for web |
| S6 | Medium | Staff `role` is free text; escalation is possible unless the backend allow-lists it | Code |
| S7 | Low | Server action bound arguments (`role`, `slug`, record id, admin entry token) are readable and editable by the client. Role and permission are re-checked; record ownership is not | Probed for login, Code for mutations |
| S8 | Low | One cookie name for three roles in the web app; no `__Host-` prefix | Code |
| S9 | Low | Sign-out ignores a failed backend logout, leaving the token valid until expiry | Code |
| S10 | Low | No layout or proxy guard: a new dashboard page that skips `ManagementPage` would be unprotected | Code |

Good practice already present: server-only API access, Zod validation of input and responses, fixed API origin, no redirects, 10 s timeout, HTTPS required in production, no `dangerouslySetInnerHTML`, token never exposed to browser JavaScript.

## 11. Defects

| ID | Defect | Basis |
|---|---|---|
| B1 | Type check and build fail: `packages/ui` lacks `@types/react` | Probed |
| B2 | A service with a category outside Hair, Skin, Nails, Spa, Grooming hides **every** salon. Any single invalid record does the same | Probed |
| B3 | Singleton screens (salon profile, stylist profile) show an "Add record" form | Probed |
| B4 | Admin sign-out redirects to `/`, which is a 404 | Probed `/`; redirect from code |
| B5 | Signed-out or expired users get 404 instead of a sign-in page | Probed |
| B6 | Forms clear their fields after an error, because React resets a form on every form action | Code, confirmed in the installed `react-dom` |
| B7 | The hold countdown compares server expiry with the client clock; a fast clock disables "Confirm" | Code |
| B8 | A `/api/v1` style prefix in `API_BASE_URL` is dropped | Probed |
| B9 | Calendar accepts impossible dates and ignores pagination (section 9) | Probed, Code |
| B10 | Rescheduling does not preselect services or stylist; the date field allows past dates; sign-in does not return to the booking page | Code |
| B11 | `/public/salons` has no `/api/v1` prefix, unlike every other example path | Code |

## 12. Code quality

**Design and SOLID**

- Good: repository functions isolate backend access; Zod schemas define boundaries; the module config lets most screens be added without new components.
- [page.tsx](../frontend/apps/web/features/management/page.tsx) does authorization, data loading, navigation, layout and rendering, and branches on role strings (single responsibility, open/closed).
- One generic record shape for 28 screens keeps code small but cannot express relations, selects, validation per field, or appointment actions. Expect real screens to need their own components.

**Reuse:** 11 of the 17 files that exist at the same path in both apps are byte-identical, including the whole management feature except its config. Fixes must currently be made twice.

**State management:** `useUIStore` is defined and never used. `QueryClientProvider` wraps both apps but there is no `useQuery` or `useMutation`. `react-hook-form` and `lucide-react` are declared and never imported.

**Rendering and performance**

- The session is fetched twice per management page (Probed: two session calls, one data call). React `cache()` would remove one.
- The whole salon catalogue is fetched uncached for discover, salon, stylist and booking pages, then filtered in memory.
- `DashboardShell` uses `<a>`, so every navigation is a full page load, with no active-link state.
- The calendar creates `Intl.DateTimeFormat` objects per event and per day cell.
- Editable tables render one full form per row, up to 50.
- Only `/discover` has a loading state. No route has `error.tsx` or `not-found.tsx`.

**Maintainability:** most files are a few very long lines, the booking wizard uses one-letter state setters, and there is no formatter, linter or test.

## 13. Dependencies and configuration

| Package | Installed | Note |
|---|---|---|
| next | 16.5.1 | |
| react, react-dom | 19.3.1 | |
| typescript | 5.9.3 | 7.0.2 is out; do not upgrade as part of fixes |
| zod | 4.6.7 | |
| tailwindcss | 4.3.5 | |
| @tanstack/react-query | 5.108.7 | Unused |
| zustand | 5.1.0 | Unused in practice |
| lucide-react | 0.468.0 | Unused; 1.x is out |

- Every range is a caret range and there is no lockfile, so two installs can differ.
- `pnpm` is not installed on this machine; `corepack pnpm` works. Node is 22.22.0.
- The first `next build` rewrites each `tsconfig.json` and creates `next-env.d.ts`.
- No `engines` field, deployment configuration, CI or health check.
- With `NODE_ENV=production`, `API_BASE_URL` must be HTTPS, including private-network calls.

## 14. Prioritized backlog

P0 blocks further work or any real use. P1 is required before launch. P2 follows.

### P0

| ID | Task | Acceptance criteria |
|---|---|---|
| P0-1 | Provide the backend, or decide to build it | FastAPI app and Alembic migrations are in the repository; `alembic upgrade head` succeeds on an empty PostGIS database; `openapi.json` is exported |
| P0-2 | Fix the build (B1) | On a clean checkout, `pnpm install`, `pnpm typecheck` and `pnpm build` exit 0 |
| P0-3 | Version control and lockfile | Git repository with `pnpm-lock.yaml`; `.env*` secrets ignored; `pnpm install --frozen-lockfile` succeeds |
| P0-4 | Agree the API contract (section 5) | Every row in API_CONTRACT.md is Verified against OpenAPI or has a ticket; a contract test fails when a response no longer matches its Zod schema |
| P0-5 | Tenant and object authorization (S1) | Tests show tenant A gets 403 or 404 on every read and write of tenant B's ids; a stylist sees only their own events; a customer cannot release, cancel or reschedule another's booking |
| P0-6 | Admin and auth hardening (S2, S3, S4) | `SUPER_ADMIN` login without a valid OTP returns no token; admin routes reject non-admin-audience tokens; repeated failures return 429 per client, not per BFF host; the admin action rejects an empty OTP |
| P0-7 | Booking integrity | 50 concurrent holds on one slot give exactly one success; a hold expires at 120 s; a repeated `request_id` returns the same result; a failed reschedule keeps the old appointment |

### P1

| ID | Task | Acceptance criteria |
|---|---|---|
| P1-1 | Resilient marketplace (B2) | Categories come from data; an invalid salon is skipped and logged, others still render |
| P1-2 | Owner data feeds the marketplace (section 6) | An owner can set every field the marketplace shows and assign services to stylists, and a new salon appears correctly without database edits |
| P1-3 | Sign-in and sign-out flow (B4, B5, B10) | Signed-out web users go to their role's sign-in and return afterwards; wrong-role access stays 404; admin sign-out lands on a neutral page that does not reveal the entry URL |
| P1-4 | Singleton and form fixes (B3, B6) | No "Add record" on profiles; typed values survive a failed submit |
| P1-5 | Branch support | Stylists, working hours, holidays, booking and calendars are branch-scoped; a two-branch salon can be configured and booked |
| P1-6 | Appointment actions | Owner and stylist can confirm, cancel, complete, mark no-show and reschedule within permission; owner can add a walk-in |
| P1-7 | Calendar completion (B9) | Previous and next week, day view, every active stylist shown, free and busy visible, all pages loaded, invalid dates rejected, events open a detail view |
| P1-8 | Headers and client identity (S5, S6) | CSP and HSTS set on both apps without console violations; the client IP reaches the backend through a trusted header; staff role is a fixed list validated on the server |
| P1-9 | Booking countdown (B7) | Countdown is correct with the client clock 10 minutes fast or slow |
| P1-10 | Tests, lint and CI | CI runs format check, lint, type check, tests and build; tests cover `authorize`, admin entry, booking actions and response parsing |
| P1-11 | Account lifecycle | Password reset, email verification, owner onboarding, MFA enrollment and recovery work end to end with expiry and rate limits |

### P2

| ID | Task | Acceptance criteria |
|---|---|---|
| P2-1 | Share duplicated code in a package | No byte-identical source files between the apps; admin modules are still absent from the web build |
| P2-2 | Use or remove unused dependencies | Every declared dependency is imported |
| P2-3 | Rendering performance | One session call per page; marketplace search and pagination run on the server; client-side navigation in dashboards |
| P2-4 | Location search with PostGIS | Results can be filtered and sorted by distance, using a spatial index |
| P2-5 | Admin deployment | Documented separate deploy behind an access gateway; entry path redacted from logs; token rotation procedure |
| P2-6 | Payments, billing, notifications, reviews, report export | Written business rules are approved first, then criteria per feature |

## 15. Questions that change the plan

1. Where is the FastAPI backend? If it does not exist, P0-1 becomes the main project.
2. Is there a written product specification for the workflows in section 6?
3. Should owners manage several branches from one sign-in?
4. Where will the two apps be hosted, and can the admin app and admin API sit behind a VPN or IP allow-list?

## 16. Restructuring record (TASK 01)

Done 2026-12-13.

**Moved into `frontend/`:** `apps/`, `packages/`, `package.json`, `pnpm-workspace.yaml`. There was no lockfile and no other root-level frontend configuration.

**Kept at the root:** `docs/`, `AGENTS.md`, `CLAUDE.md`, `README.md`, the `PHASE*.md` notes and `.gitignore`. There is no Git repository.

**Edits:** no source or configuration file changed. Relative paths inside the frontend (workspace globs, the Tailwind `@source` to `packages/ui`) are still correct. Only documentation paths and the run instructions in `README.md` and `AGENTS.md` were updated. The `PHASE*.md` notes are historical and still use the old paths.

| Check | Result |
|---|---|
| All 95 moved files, SHA-256 before and after | Identical |
| pnpm workspace from `frontend/` | Root, `@salon/web`, `@salon/admin`, `@salon/ui` |
| Typecheck and build, as delivered | **Fail**, same error as before the move (B1) |
| Typecheck and build, trial type fix in a scratch copy | Pass |
| Route table, old and new layout | Identical |
| Compiled CSS, fresh builds of old and new layout | Identical for both apps |
| Behaviour probes on the new layout (mock backend) | Same results as before: private entry URL, separate admin cookie, MFA flag and role refusal intact; known defects B2, B3, B9 unchanged |
| `.gitignore` at the root | Still ignores `node_modules`, `.next` and `.env` files under `frontend/`; `.env.example` stays tracked |

Validation ran in scratch copies, so `frontend/` has no `node_modules`, build output or lockfile. There are no test or lint commands to run.

## 17. Backend verification and gap analysis

### 17.1 What was searched and found

Searched: the whole workspace, its parent folder and `salon-frontend-phase8.zip`, for Python, SQL, database, ORM model, migration, OpenAPI, Python dependency and Docker files.

| Sought | Found |
|---|---|
| Python or FastAPI source | None |
| SQL scripts or database files | None |
| Database models | None. The Zod schemas in the frontend validate API responses; they are not database models |
| Migrations | None |
| OpenAPI document | None |
| `requirements.txt`, `pyproject.toml`, Docker files | None |

A filename search for "salon" in Downloads, Desktop, Documents and the sibling project folders found no backend. Those sibling folders were not opened; two have booking-related names (`Booking POC`, `Q-Pluse-BookingApp`).

The phase notes state that no backend source or OpenAPI was supplied when the frontend was written ([PHASE2](../PHASE2.md), [PHASE5-8](../PHASE5-8.md)). If a backend exists, it was probably written separately and its contract may not match.

### 17.2 Backend-related files that are available

These describe what the frontend expects. None of them is backend code.

| File | Content |
|---|---|
| [web .env.example](../frontend/apps/web/.env.example), [admin .env.example](../frontend/apps/admin/.env.example) | Provisional paths |
| [lib/backend.ts](../frontend/apps/web/lib/backend.ts) | Transport rules |
| [lib/session.ts](../frontend/apps/web/lib/session.ts), [lib/actions.ts](../frontend/apps/web/lib/actions.ts) (and admin copies) | Session, sign-in, sign-out |
| [booking/model.ts](../frontend/apps/web/features/booking/model.ts), [actions.ts](../frontend/apps/web/features/booking/actions.ts), [repository.ts](../frontend/apps/web/features/booking/repository.ts) | Booking and customer shapes |
| [marketplace/model.ts](../frontend/apps/web/features/marketplace/model.ts), [repository.ts](../frontend/apps/web/features/marketplace/repository.ts) | Catalogue shape |
| [web config.ts](../frontend/apps/web/features/management/config.ts), [admin config.ts](../frontend/apps/admin/features/management/config.ts), [repository.ts](../frontend/apps/web/features/management/repository.ts) | Screens, permissions, generic record shape |
| [PHASE2](../PHASE2.md), [PHASE4](../PHASE4.md), [PHASE5-8](../PHASE5-8.md) | Stated backend obligations |
| [API_CONTRACT.md](API_CONTRACT.md) | The above, consolidated |

### 17.3 Frontend requests that need implementing

All 65 distinct method and path combinations need a backend. Shapes are in [API_CONTRACT.md](API_CONTRACT.md).

| Group | Count | Requests |
|---|---|---|
| Sign-in and session | 3 | `POST /api/v1/auth/login`, `GET /api/v1/session`, `POST /api/v1/auth/logout` |
| Customer account | 3 | `POST /api/v1/customer/register`, `GET` and `PATCH /api/v1/customer/profile` |
| Marketplace | 1 | `GET /public/salons` |
| Booking | 6 | `POST /api/v1/booking/{availability,holds,confirm,release,cancel}`, `GET /api/v1/customer/appointments` |
| Salon owner, under `/api/v1/partner/` | 30 | `GET`, `POST`, `PATCH`: salon, branches, categories, services, stylists, staff, working-hours, holidays. `GET`: dashboard, customers, subscriptions, appointments, calendar, stylist-calendar |
| Stylist, under `/api/v1/stylist/` | 9 | `GET`, `POST`, `PATCH`: availability, profile. `GET`: dashboard, appointments, calendar |
| Super Admin, under `/api/v1/admin/` | 13 | `GET`, `POST`, `PATCH`: plans, categories. `GET`: dashboard, tenants, users, subscriptions, audit, reports, settings |

### 17.4 Gap analysis

The whole server side is missing. "No contract" lists needs from [REQUIREMENTS.md](REQUIREMENTS.md) that no frontend request covers yet; no endpoints are proposed for them here.

| Capability | Server must provide | No contract yet | Requirements | Priority |
|---|---|---|---|---|
| Identity and sessions | Password hashing, tokens with expiry and revocation, rate limits, admin MFA, admin audience | Password reset, email verification, MFA enrollment and recovery | AUTH, ADM-3, ADM-4 | P0 |
| Authorization and tenancy | Role and permission checks, tenant scope from the token, ownership of every id | Permission assignment | RBAC, TEN | P0 |
| Database | PostgreSQL and PostGIS schema, migrations, constraints, row-level security decision | | All | P0 |
| Booking | Availability, exclusive 120 s holds, idempotency, atomic reschedule, price authority | Appointment status changes, staff-created bookings | BKG, STL, HLD, LCY | P0 |
| Salon management | Records for the eight writable screens and six read screens, linked so they can feed the catalogue | Delete or deactivate, service category, stylist skills, branch assignment, salon onboarding | SAL, SVC, STF, AVL, CUS | P1 |
| Calendars | Tenant and stylist scoped events for a date range | Event actions, live updates | CAL, STY | P1 |
| Marketplace | Catalogue of approved salons | Location search, pagination | MKT | P1 |
| Platform administration | Tenants, users, plans, categories, audit, reports, settings | Tenant approval and suspension | ADM | P1 |
| Audit and operations | Audit trail, structured logs, health checks, backups | | NFR-5, NFR-11, NFR-12 | P1 |
| Billing, payments, notifications | Per decisions still to be made | All of it | SUB, PAY, NTF | P2 |

### 17.5 Way forward

No backend will be generated and no contract invented until one of these happens:

1. **Recover the original.** Needed: source, migrations, dependency file and OpenAPI or a running instance. Then compare it row by row with API_CONTRACT.md.
2. **Approve a replacement.** Needs first: the TBD decisions 2, 3, 4, 7 and 8 in [REQUIREMENTS.md](REQUIREMENTS.md#8-open-business-decisions-tbd-register), then an API and schema design for your review before any code.

## 18. Workspace re-audit: missing source code

Checked 2026-12-13, after `API-COVERAGE.md`, `RELEASE-STATUS.md` and the prototype HTML were added. This updates sections 2 and 17: a backend is now **described**, but its code is still absent. The folder holds no `.py` or `.sql` file.

| Missing | Evidence that it should exist |
|---|---|
| FastAPI application: routers, auth, business API gate | `API-COVERAGE.md` route list; `RELEASE-STATUS.md` |
| SQL migrations: 002, 003, 005 and 008 to 022 (18 files named). Whether 001, 004, 006 and 007 exist is unverified | `API-COVERAGE.md` |
| Database definitions ("V2.3") used to generate the contracts | `RELEASE-STATUS.md` |
| Python tests, dependency file, OpenAPI generator or document | `RELEASE-STATUS.md` |
| Excel template generation and parsing code | `API-COVERAGE.md`, `RELEASE-STATUS.md` |
| Paths of the six authentication and two health endpoints | Mentioned but not listed |

Also absent from the frontend side: Git repository, lockfile, tests, lint and CI.

`RELEASE-STATUS.md` states that customer registration, Super Admin MFA, password recovery, public discovery and shop or staff list views are still required, so recovering the backend will not by itself complete the product. The frontend request paths do not match the listed routes (task S01-07 in [TASK_BOARD.md](TASK_BOARD.md)).

## 19. Backend recovery status (Phase 0)

Checked 2026-12-13 inside the project folder: no `.py`, `.pyc`, `.sql`, archive, patch, Git history, OpenAPI file or Python dependency file. **Nothing is recoverable from this folder.** Section 17 records an earlier search of the parent folder and the source zip that also found nothing. Other locations have not been searched, on the Product Owner's instruction. The next step is to obtain the package that produced `API-COVERAGE.md` and `RELEASE-STATUS.md`. Proposal: [BACKEND_PROPOSAL.md](BACKEND_PROPOSAL.md).
