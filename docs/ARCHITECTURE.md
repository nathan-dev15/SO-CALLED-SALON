# SO-CALLED SALON: Architecture

Version 0.1 (draft). Date: 2026-12-13.

Related: [REQUIREMENTS.md](REQUIREMENTS.md), [API_CONTRACT.md](API_CONTRACT.md), [PROJECT_AUDIT.md](PROJECT_AUDIT.md).

## 1. How to read this document

| Label | Meaning |
|---|---|
| **Current** | Exists in this repository |
| **Intended** | Required by the product owner's brief, not yet built |
| **Proposed** | A recommendation in this document, not approved |
| **Missing** | Needed and absent |
| **Unverified** | Cannot be checked from this repository |
| **TBD** | Undecided |

Only the frontend exists. **Everything about the backend and database below is Intended or Proposed, not a description of running software.** This document defines no new endpoints or database schema. Known endpoint expectations are in [API_CONTRACT.md](API_CONTRACT.md).

## 2. System overview

Dashed boxes do not exist in the repository.

```mermaid
flowchart LR
  V["Visitor / Customer"]
  O["Salon owner"]
  S["Stylist"]
  A["Platform operator"]

  subgraph FE["Frontend (current)"]
    W["apps/web<br/>Next.js"]
    AD["apps/admin<br/>Next.js"]
    UI["packages/ui"]
  end

  API["FastAPI service"]
  DB[("PostgreSQL + PostGIS")]
  EXT["Email / SMS / payments<br/>(TBD)"]

  V --> W
  O --> W
  S --> W
  A --> AD
  UI -.-> W
  UI -.-> AD
  W -->|"server-side HTTP, bearer token"| API
  AD -->|"server-side HTTP, bearer token"| API
  API --> DB
  API --> EXT

  classDef missing stroke-dasharray: 6 4
  class API,DB,EXT missing
```

The Next.js servers act as a **backend-for-frontend (BFF)**: the browser talks only to Next.js, and only Next.js holds the token and calls the API. **This is the current, preserved design.**

## 3. Repository layout

**Current** (frontend moved under `frontend/` on 2026-12-13)

```
frontend/
  package.json, pnpm-workspace.yaml
  apps/web/      app/ (routes), features/{booking,management,marketplace}, components/, lib/
  apps/admin/    app/ (routes), features/management, components/, lib/
  packages/ui/   shared components
docs/            project documents
README.md, AGENTS.md, CLAUDE.md, PHASE*.md, .gitignore
```

Install, run and build from `frontend/`.

**Not yet created:** `backend/` with `app/`, `tests/`, `migrations/` and `requirements.txt` (proposed by the product owner). It waits for the original backend to be recovered or a replacement to be approved ([gap analysis](PROJECT_AUDIT.md#17-backend-verification-and-gap-analysis)).

## 4. Frontend architecture (Next.js App Router)

**Current:** Next.js 16.5, React 19, TypeScript strict, Tailwind CSS 4.

```mermaid
flowchart TD
  R["app/ routes<br/>server components"] --> F["features/*<br/>pages, components, actions"]
  F --> C["client components<br/>forms, wizard, calendar"]
  C -->|"server functions"| ACT["'use server' actions<br/>validate and authorize"]
  F --> REPO["repository.ts<br/>server-only"]
  ACT --> REPO
  REPO --> LIB["lib/backend.ts, lib/session.ts"]
  LIB --> API["Backend API (missing)"]
  C --> UI["packages/ui"]
  R --> UI
  classDef missing stroke-dasharray: 6 4
  class API missing
```

Rules that follow from the current design:

- Route files stay thin and delegate to a feature.
- Only server code reaches the backend. `lib/` and repositories import `server-only`.
- Server actions validate with Zod and check the role before calling the backend.
- Management screens call `authorize()` and are declared in `features/management/config.ts`.

### 4.1 Separate applications

| | `apps/web` | `apps/admin` |
|---|---|---|
| Audience | Public, customer, owner, stylist | Platform operator |
| Dev port | 3000 | 3001 |
| Session cookie | `salon_session` | `salon_admin_session` |
| Sign-in | `/login`, `/partner/login`, `/stylist/login` | `/<64-hex entry token>` |
| Indexing | Allowed | Blocked |

`apps/web` has no admin routes, links or menu items. Keep it that way.

### 4.2 Feature structure, reuse and shared packages

**Current:** `features/booking`, `features/marketplace` and `features/management` group code by domain. `packages/ui` holds `DashboardShell`, `RecordEditor`, `RecordsTable`, `ButtonLink` and `Panel`.

**Gap:** 11 files are byte-identical between the apps.

**Proposed:**

- Move the shared non-UI code (backend client, session, management engine) into one package. Each app keeps its own module config, so admin modules never enter the web build.
- Give a domain its own feature folder and components when the generic table and form cannot express it (calendar actions, services with categories, staff permissions). Keep the generic module for simple lists.
- Define the theme colours once as Tailwind theme tokens instead of repeating hex values.

### 4.3 SOLID and separation of concerns

| Principle | Current | Proposed |
|---|---|---|
| Single responsibility | `ManagementPage` authorizes, loads, builds navigation and renders | Split loading, navigation and view |
| Open/closed | New simple screens are config entries; roles are handled by ternaries | Put per-role title and base path in config |
| Substitution, interface segregation | Small typed props; `Module` type shared by all screens | Keep types narrow as screens specialise |
| Dependency inversion | Features call `backend()` directly and read env by name | Keep; pass a client in only where tests need it |

### 4.4 Repositories and dependency injection

- **Frontend, current:** `repository.ts` files isolate data access. There is no injection container. **Proposed:** do not add one; function parameters and module mocking are enough.
- **Backend, intended:** use FastAPI's `Depends` for the database session, current user, tenant context and services (section 9).

## 5. State management and forms

| Concern | Tool | Current | Intended use |
|---|---|---|---|
| Server data for pages | Server components | Used | Stays the default |
| Server data that changes while open | TanStack Query | Provider only, **no queries** | Calendar and slot refresh |
| Client UI state | Zustand | One store, **never used** | Cross-component UI only, such as the sidebar. Never server data or tokens |
| Form state | React Hook Form | **Installed, not imported** | Multi-field and dependent forms |
| Validation | Zod | Server side only; browser relies on HTML attributes | Share one schema between form and action |

Notes:

- Current forms use native `<form action>` with `useActionState`. React resets such forms after every submit, so typed values are lost on error. Fix this when a form moves to React Hook Form or by returning submitted values.
- Next.js runs server functions one at a time from the client, so do not use them as TanStack Query fetchers. Client-side reads need a route handler in the BFF (**Proposed**, TBD) that applies the same session and permission checks.
- If a declared library ends up with no use, remove it.

## 6. API communication and error handling

**Current** ([backend.ts](../frontend/apps/web/lib/backend.ts)): one function, fixed API origin, path from environment, no redirects, no cache, 10 s timeout, HTTPS required in production.

```mermaid
sequenceDiagram
  participant B as Browser
  participant N as Next.js server
  participant API as Backend API
  B->>N: page request or server action (session cookie)
  N->>API: GET session (bearer token)
  API-->>N: role, permissions, mfa_verified
  alt not allowed
    N-->>B: 404 page or error message
  else allowed
    N->>API: business request
    API-->>N: JSON
    N->>N: validate with Zod
    N-->>B: rendered page or result
  end
```

| Failure | Current | Proposed |
|---|---|---|
| No or expired session | 404 (web) | Redirect to the role's sign-in; keep 404 for wrong role and for admin |
| Backend down | 404 or "unavailable" | A distinct "service unavailable" state with retry |
| Validation errors from API | Generic message | Show field messages from an agreed error format (TBD) |
| 409 conflict | "Availability changed" | Keep; reload slots automatically |
| Response shape mismatch | Whole response rejected, silently | Keep rejecting; log which field failed |
| Unexpected exception | No `error.tsx` | Add error and not-found boundaries |
| Tracing | None | Send a request id and trusted client IP with each call |

## 7. Authentication and authorization

### 7.1 Sign-in flow (current)

```mermaid
sequenceDiagram
  participant U as User
  participant N as Next.js server
  participant API as Backend API
  U->>N: email, password, code (admin only)
  N->>API: login with role
  API-->>N: access_token, expires_in
  N->>API: session check
  API-->>N: role, permissions, mfa_verified
  alt role matches, and MFA verified for admin
    N-->>U: HttpOnly cookie and redirect
  else
    N-->>U: sign-in failed
  end
```

### 7.2 Session cookies (current)

`HttpOnly`, `SameSite=Strict`, `Secure` in production, path `/`, lifetime at most 1 hour, no refresh. **Proposed:** `__Host-` prefix, separate cookie per role, server-side revocation on sign-out, and a decided idle and absolute session length (TBD).

### 7.3 Super Admin entry URL (current)

A 64-hex value from `ADMIN_ENTRY_TOKEN`, compared in constant time. A wrong or unset value gives 404.

It hides the login page; it is **not** access control. The token appears in the address bar, access logs and the form's hidden fields. Dashboard paths are ordinary and protected only by the session.

### 7.4 Mandatory MFA

**Current:** the admin app refuses a session unless the backend reports `mfa_verified: true`. **Intended:** the backend issues no usable admin token until the second factor succeeds; TOTP is the proposed method; enrollment, recovery codes, attempt limits and re-verification for sensitive actions are Missing.

### 7.5 Role and permission checks

The frontend checks role and a named permission on every management page and write. That is a usability and defence layer. **The backend must independently enforce role, permission, tenant and record ownership on every request** (Unverified). Admin tokens should carry a separate audience and be accepted only on admin routes (**Proposed**).

## 8. Multi-tenant isolation and database security

**Current:** the frontend sends no tenant identifier. **Missing:** all server enforcement.

**Proposed defence in depth:**

```mermaid
flowchart LR
  T["Token"] --> C["Tenant context<br/>derived on the server"]
  C --> P["Permission check"]
  P --> S["Service: ownership of every id"]
  S --> R["Repository: tenant filter on every query"]
  R --> L["Database: row-level security"]
```

- Shared database with a tenant key on tenant-owned data. Schema or database per tenant is TBD.
- PostgreSQL row-level security as a backstop. Table owners bypass it unless it is forced, and superusers and `BYPASSRLS` roles always do, so the application must connect with an ordinary, least-privilege role.
- Set the tenant per transaction so a pooled connection cannot carry it over.
- Uniqueness and foreign keys must include the tenant where appropriate; database constraint checks are not filtered by row security.
- Parameterised queries only. Encrypted connections and backups. Isolation tests in CI.

## 9. Backend architecture (FastAPI), intended and missing

No backend code exists here.

```mermaid
flowchart TD
  RT["Routers<br/>HTTP, Pydantic schemas"] --> DEP["Dependencies<br/>session, user, tenant, permission"]
  DEP --> SV["Services<br/>business rules, transactions"]
  SV --> RP["Repositories<br/>queries"]
  RP --> DB[("PostgreSQL + PostGIS")]
  SV --> AD["Adapters<br/>payments, notifications"]
  SV --> AU["Audit and logging"]
```

**Proposed principles:**

- Organise by domain (identity, marketplace, booking, salon management, billing, administration), each with router, schemas, service and repository.
- Routers hold no business rules. Services own transactions. Repositories hold no HTTP concerns.
- External providers sit behind interfaces so they can be replaced and faked in tests.
- Publish OpenAPI and check the frontend against it.
- Match the response rules in [API_CONTRACT.md](API_CONTRACT.md#response-rules-that-commonly-break) (nulls, decimals, offsets, redirects).
- ORM and migration tool: TBD. SQLAlchemy with Alembic is recommended; both are open source.

## 10. Database architecture (PostgreSQL + PostGIS), intended and missing

The concepts below come from the requirements and the frontend's data shapes. **This is a conceptual view, not a schema.** Tables, columns and keys are still to be designed and reviewed.

```mermaid
flowchart LR
  TEN["Salon business (tenant)"] --- BR["Branch and location"]
  TEN --- SVC["Service and category"]
  TEN --- ST["Stylist and staff"]
  TEN --- SUB["Subscription"]
  BR --- HRS["Working hours and closures"]
  ST --- HRS
  CU["Customer"] --- APT["Appointment or hold"]
  APT --- BR
  APT --- ST
  APT --- SVC
  USR["User account and role"] --- ST
  USR --- CU
```

**Proposed:**

- PostGIS geography points for branch locations, a spatial index, radius queries with `ST_DWithin` and distance ordering.
- Store instants as `timestamptz`; keep each salon's time zone; convert only for display.
- Money as fixed-precision `numeric`, never floating point.
- All changes through versioned, reviewed migrations. No manual production edits.
- Keep appointment history; snapshot price and duration at booking time.

## 11. Booking concurrency and transactions

The operations are the existing frontend contract. The server behaviour is **Intended**.

```mermaid
sequenceDiagram
  participant C as Customer (via BFF)
  participant API as Backend
  participant DB as Database
  C->>API: availability(services, stylist, date)
  API-->>C: slots
  C->>API: hold(slot, request_id)
  API->>DB: transaction: release expired, claim time range
  alt time already taken
    API-->>C: 409
  else claimed
    API-->>C: hold with expires_at (120 s)
    C->>API: confirm(hold_id, request_id)
    API->>DB: transaction: verify owner and expiry, convert to appointment
    API-->>C: appointment
  end
```

```mermaid
stateDiagram-v2
  [*] --> Held
  Held --> Confirmed: confirm within 120 s
  Held --> Released: customer releases
  Held --> Expired: 120 s pass
  Confirmed --> Cancelled: allowed by policy
  Confirmed --> Rescheduled: replacement confirmed
```

Statuses after "Confirmed", such as completed or no-show, are TBD.

**Proposed mechanisms:**

- Let the database prevent overlap: a PostgreSQL exclusion constraint over stylist and time range (with `btree_gist`). Holds and appointments must fall under the same constraint or lock.
- A constraint cannot depend on the current time, so expired holds must be released inside the booking transaction, with a cleanup job as a backstop.
- Make hold and confirm idempotent on `request_id`, scoped to the customer.
- Perform reschedule as one transaction.
- Test with real parallel requests against PostgreSQL, not an in-memory substitute.

A separate cache or lock server is not needed for this at the expected starting scale.

## 12. Calendar and real-time synchronization

**Current:** one weekly agenda component for all three calendars, rendered from a `from` and `days=7` query. It updates only on navigation or reload.

**Proposed, in order of effort:**

1. Refresh on window focus and after the user's own changes.
2. Poll the visible range with TanStack Query through a BFF route (interval TBD).
3. Server-sent events only if polling misses the agreed freshness target.

Whatever the transport, the server filters events by tenant and, for stylists, by the stylist. The database remains the source of truth, and conflicting edits are rejected rather than overwritten.

## 13. Rendering strategy

**Current** (from the production build of a corrected scratch copy):

| Rendering | Routes |
|---|---|
| Static | web `/`, `/login`, `/register`, `/partner/login`, `/stylist/login`; admin `/`, `robots.txt` |
| Server rendered per request | everything else, including `/discover`, salon and stylist pages, all account, owner, stylist and admin screens |

**Proposed:**

- Static: home and sign-in pages.
- Cached with revalidation: public salon and stylist pages and the category list.
- Per request, never shared: anything that depends on the session, and availability.
- A nonce-based Content Security Policy forces per-request rendering. Decide between nonces and keeping public pages static before adding CSP.
- Next.js Cache Components is not enabled. Adopting it is TBD.

## 14. Caching and performance

**Current:** every backend call uses `no-store`; the whole catalogue is fetched for each discovery, salon, stylist and booking request; the session is validated twice per management page.

**Proposed:**

- Wrap the session lookup in React `cache()` for one call per request.
- Search, filter and paginate on the server; add endpoints only after the contract is agreed.
- Cache public data only. Never cache authenticated or tenant data in a shared cache.
- Use `next/link` in the dashboard shell.
- Add database indexes from measured queries.
- Measure before optimising further.

## 15. Logging, monitoring and audit trails

**Missing** in the repository.

- **Logs:** structured, with request id, user id, tenant id, route, status and duration. Never passwords, tokens, one-time codes, cookies or the admin entry path.
- **Monitoring:** health checks, error rates, latency, failed sign-ins, hold conflicts, job failures. Tooling TBD, open source.
- **Audit trail:** append-only record of who did what, to which record, when and from where, for sign-ins, permission and staff changes, tenant actions, plan and billing changes, and booking changes. Retention TBD. The admin app already has a screen to read it.

## 16. Testing strategy

**Current:** no tests or linter; type checking only, which fails until `packages/ui` declares React types.

| Level | Covers | Proposed tool |
|---|---|---|
| Unit | Business rules, Zod schemas, filters, entry token | pytest; Vitest |
| Integration | API with real PostgreSQL and PostGIS; tenant isolation; booking concurrency; migrations | pytest |
| Contract | Frontend schemas against OpenAPI | Generated from OpenAPI |
| End to end | Book, cancel, reschedule; owner setup; admin MFA; role refusal | Playwright |

All proposed tools are open source. CI order: format, lint, types, tests, build, dependency audit.

## 17. Docker and deployment

**Missing:** no Dockerfile, compose file or CI.

**Proposed topology** (hosting provider TBD):

```mermaid
flowchart TD
  I["Internet"] --> RP["Reverse proxy, TLS"]
  VPN["VPN or IP allow-list"] --> GW["Admin gateway, TLS"]
  RP --> W["web container"]
  GW --> AD["admin container"]
  subgraph PRIV["Private network"]
    API["api container"]
    DB[("postgis container or managed database")]
    JOB["background jobs"]
  end
  W --> API
  AD --> API
  API --> DB
  JOB --> DB
```

- One image per service; web and admin build and deploy independently.
- Next.js `output: 'standalone'` would give smaller images (a configuration change).
- Run migrations as a separate release step.
- The BFF requires an HTTPS `API_BASE_URL` in production, even on a private network. Provide internal TLS, or decide to change that rule.
- Admin routes of the API should be unreachable from the public network.
- Automated backups with tested restore.

## 18. Environment configuration and secrets

**Current:** server-only variables, documented in each app's `.env.example`, which holds no secrets. Nothing uses a `NEXT_PUBLIC_` variable.

| Group | Variables |
|---|---|
| Connection | `API_BASE_URL`, `SESSION_ENDPOINT`, `LOGIN_ENDPOINT`, `LOGOUT_ENDPOINT` |
| Paths | marketplace, booking, customer and module path variables |
| Admin secret | `ADMIN_ENTRY_TOKEN` (admin app only) |
| Development | `MARKETPLACE_DEMO` |

**Rules:** never commit `.env` files or print their values; inject secrets from the platform's secret store; different values per environment; a documented rotation procedure. **Proposed:** validate all variables at start-up so a missing path fails the deployment instead of a user request.

## 19. Zero-trust summary

| Layer | Trusts | Must check |
|---|---|---|
| Browser | nothing sensitive | convenience validation only |
| BFF | its own config | input shape, session, permission |
| Backend | a valid token only | identity, MFA, role, tenant, ownership, business rules |
| Database | the application role | constraints and row-level security |

## 20. Free and open-source dependency policy

**Current:** installed packages are under MIT, Apache-2.0, ISC, BSD-3-Clause, BlueOak-1.0.0, MPL-2.0 (`lightningcss`), CC-BY-4.0 (`caniuse-lite` data) and, on Windows, `Apache-2.0 AND LGPL-3.0-or-later` (the `sharp` image library pulled in by Next.js). `pnpm audit` found no known vulnerabilities on 2026-12-13.

**Intended stack:** FastAPI, PostgreSQL and PostGIS are open source. PostGIS is GPL-licensed; using it as a database server does not impose the GPL on the application, but distributing modified PostGIS would.

**Proposed policy:**

1. Runtime and build dependencies must use an OSI-approved licence. Data packages may use an open data licence.
2. Permissive licences are accepted by default; weak copyleft (MPL, LGPL) is accepted unmodified; GPL or AGPL libraries need explicit approval.
3. No paid SDK or per-seat tool is required to build or run the product.
4. Paid external services (payments, SMS, email delivery, map tiles) need approval and sit behind an adapter.
5. Commit lockfiles, run licence and vulnerability checks in CI, and justify each new dependency.

## 21. Intended versus actual: inconsistencies

| ID | Intended or documented | Actual |
|---|---|---|
| X1 | FastAPI, PostgreSQL and PostGIS backend | None in the repository |
| X2 | Location-based discovery | City text match only |
| X3 | TanStack Query for server state | Provider only, no queries |
| X4 | Zustand for client state | Store defined, never used |
| X5 | React Hook Form for forms | Installed, never imported |
| X6 | Zod validation on forms | Server side only |
| X7 | Multi-tenant product | No tenant concept in any frontend contract |
| X8 | Branch management | Branches used nowhere else: not by staff, hours, booking or calendars |
| X9 | Categories managed by operator and owners | Also fixed to five values in code, and services have no category field in the owner form |
| X10 | Owners publish their salon | Owner forms cannot set several fields the marketplace requires |
| X11 | One service duration field | `duration_minutes` (owner) versus `minutes` (marketplace) |
| X12 | Real-time calendar synchronization | Manual reload |
| X13 | Permission management | No assignment screen; permission names provisional |
| X14 | Separate admin deployment | Separate app, no deployment configuration |
| X15 | Admin code kept out of the public app | No routes or navigation, but unused `SUPER_ADMIN` branches remain in the web management code |
| X16 | Consistent theme | Colours repeated as literals |
| X17 | [README](../README.md) says no cookies are issued and login, booking and calendars are next | The code issues session cookies and has those screens; README is stale. PHASE2 and PHASE3 notes are likewise superseded |
| X18 | Consistent API paths | `/public/salons` lacks the `/api/v1` prefix |

## 22. Architecture decisions still TBD

1. Existing backend or new build.
2. ORM and migration tool.
3. Tenant isolation model (shared tables with row-level security is proposed).
4. MFA method, session lifetime and refresh.
5. Real-time transport and freshness target.
6. CSP approach versus static rendering.
7. Hosting, secret store and monitoring tools.
8. Payment and notification providers.
9. When to create `backend/` (`frontend/` is done).
