# Sprint 09 — consolidated requirements and task assignments

Prepared by Arjun (Technical Team Lead) for Product Owner approval, 2026-12-25.
Roster and rules: [TEAM.md](../../TEAM.md). **At most three agents run at once. No file has two owners.**

---

## Part 1 — Consolidated requirements

Everything the Product Owner has asked for, gathered in one place. Each has an id used by the task
table in Part 3.

### R1 · Free and open-source only
Every library, framework and tool must be free and OSS with a commercially permissive licence (MIT,
Apache-2.0, BSD). No paid components, no trial licences, no premium tiers for essential function. One
library per problem. Prefer native CSS, browser APIs and existing project components before adding
anything. Before installing: name, purpose, docs, licence, commercial permission, free-vs-paid limits,
bundle impact, alternatives, and the reason. Applies to every surface, backend to CI.
→ Reviewed in [TECH_STACK_REVIEW.md](../../design/TECH_STACK_REVIEW.md). **Findings: Motion, Recharts,
Radix positioned primitives, Three.js and remote Google Fonts are all blocked by our own production
CSP; FullCalendar's resource view — the one a salon needs — is paid, per client.**

### R2 · Complete Super Admin module
All 23 named modules planned page by page before implementation, with business purpose, route,
sidebar location, layouts, components, data and API needs, filters, actions, permissions, modals,
states and navigation. No dummy buttons. No duplication of approved features. Missing APIs named.
→ [SUPER_ADMIN_MASTER_PLAN.md](../../design/SUPER_ADMIN_MASTER_PLAN.md).

### R3 · The prototype is the design reference
`SoCalledSalon/SO-CALLED-SALON-Prototype-v4.7.html` defines the look, the tokens and the workflows.
Follow it and improve on it. It carries every domain.

### R4 · The home page must match it too
The public marketing/marketplace home is in scope, not only the admin portal.

### R5 · Premium UI/UX standards
Consistent type and hierarchy; proper spacing and alignment; grouped collapsible sidebar; interactive
KPI cards and meaningful charts; tables with search, filter, sort and pagination; tooltips, dropdowns,
drawers, detail modals; subtle motion; modern icons; loading, empty, success and error states;
confirmation on destructive actions; accessible contrast; responsive at every size. Subtle depth and
gradient only where it helps. No decorative 3D.

### R6 · Dynamic theme management
Super Admin publishes a theme configuration that every surface consumes. One token set for mobile and
desktop — no separate hardcoded themes.

### R7 · Mobile-first
Mobile, tablet, laptop, desktop. Touch-friendly controls, adaptive navigation, readable type.

### R8 · Standing platform constraints (not negotiable, from `CLAUDE.md` and the codebase)
Production CSP `style-src 'self'` and `font-src 'self'` — no inline styles, no remote fonts, no icon
font. FORCE row-level security on every table; `salon_api` may not take `salon_platform`. Migrations
forward-only after release. Never commit to `development`, `uat` or `main` without Product Owner
approval. Secrets never printed, logged or committed. Ports: backend 8000, web 3000, admin 3001.
Super Admin sign-in stays separate from the public app, behind its secret entry path and TOTP.

### R9 · Already delivered this sprint
S3 upload/download phase 1 (merged `e4f465d`) · home-page sign-in for the three roles (merged
`3e1db97`) · per-role test logins · accurate sign-in error handling with rate-limit countdown
(built, uncommitted).

### R10 · Mobile application
React Native + Expo. Blocked on store accounts, bundle id and the under-18 decision. Not in this sprint.

---

## Part 2 — The honest critical path

**Ten of the twenty-three modules have no database at all.** Verified against the ORM and every
migration: no table exists for wallet, points, credits, referral, reward, offer, promotion, coupon,
review, rating, sentiment, notification, role, permission, fee, commission, document, kyc or queue.
`rating` is a hard-coded `null`. `booking.holds` is a 120-second checkout lock, not a queue.

The prototype designs all of them in full. **No amount of frontend work makes them function.** The
critical path is therefore database and backend, not UI. This sprint plans the frontend to the
prototype for everything that has data, and starts the schema for the highest-value gap.

---

## Part 3 — Task breakdown and assignments

Branch naming: `feat/S09-<id>-<slug>`, one worktree per agent. Every task: unit tests by the owner,
evidence to Arjun, no merge to `development` without Product Owner approval.

### Wave 1 — three agents, start now

| ID | Task | Owner | Files owned | Requires | Done when |
|---|---|---|---|---|---|
| **S09-01** | **Design system from the prototype.** Port tokens and primitives to `packages/ui`: `tokens.css` (done, review it), `format.ts` (`money` INR/`en-IN`, `istDate`, `istDateTime`), `badge.tsx`, `empty.tsx`, `skeleton.tsx`, `icons.tsx` (~20 inline SVG), `table.tsx` (`DataTable` with explicit columns; `RecordsTable` kept as a wrapper), `drawer.tsx` (native `<dialog>`), `confirm.tsx` (extracted verbatim from `apps/admin/features/salons/salons.tsx`), `metric.tsx`, `chart.tsx` (inline-SVG spark/bar). Self-host Manrope + Inter via `next/font/local`. | **Priya** | `frontend/packages/ui/**` | R1, R3, R5, R8 | Every primitive renders in both apps, `querySelector('[style]')` is null, `packages/ui` typechecks, no new runtime dependency |
| **S09-02** | **Tier A/B backend gaps.** Add: `GET/POST/PATCH /api/v1/admin/categories` over `platform.categories` with `active`; `created_at` on tenant rows; `updated_at` on the settings row; `active` in `PlanPatch`; `search` on `/admin/tenants` and `/admin/users`; audit filters (`action`, `actor`, date range) and the `changes` payload; report date range + CSV; `permission=` on `GET /admin/dashboard`; read routes for `/admin/stylists`, `/admin/appointments`, `/admin/files`, `/admin/sessions`. All under `DbRole.PLATFORM`. **Settle and document which DB role may `UPDATE identity.users`** before user suspend/reactivate. | **Vikram** | `backend/app/modules/admin/**`, `billing/router.py`, `tenants/service.py`, `docs/API_CONTRACT.md` | R2, R8 | Each route answers 200 with its contract, `test_access.py` allow-list updated, 862+ unit tests still pass, contract doc updated |
| **S09-03** | **Schema for the top Tier C gap.** Product Owner picks the module (recommend **offers and promotions**: smallest schema, clearest revenue effect, no payment provider needed). Design the tables, write the forward-only migration with FORCE RLS and per-command policies, add ORM models, extend `tests/db/test_migrations.py` with the up/down pair and privilege expectations. **Schema only — no service, no route.** | **Karthik** | `backend/migrations/versions/**`, `backend/app/db/models/**`, `backend/tests/db/**` | R2, R3, R8 | Migration applies and reverses on real PostgreSQL, RLS proven by test, no existing migration edited |

### Wave 2 — starts when Wave 1 lands

| ID | Task | Owner | Requires |
|---|---|---|---|
| **S09-04** | **Home page and marketplace to the prototype.** Rebuild `app/page.tsx` and `features/marketing/**` in the prototype's language: new tokens, Manrope display type, `.ui-card`/`.ui-btn` primitives, the "BOOK YOUR WAY" mode chooser (Visit salon / At your home), salon cards, categories, how-it-works, FAQ. Keep the three sign-in doors already shipped. Mobile, tablet, laptop, desktop. **Scoped by the PO on 2026-12-25 to blocks 4–7 of `PROTOTYPE_HOME_SPEC.md` only** — hero, search bar, category grid, nearby salons. Blocks 1, 3 and 8 (location bar, featured offers, SO REWARDS / ANNUAL PASS) are deferred: they have no backend. | **Priya** | S09-01 · R4, R5, R7 |
| **S09-04a** | **Public categories endpoint.** `GET /public/categories`, read-only, no auth, listing active platform categories (id, name, icon, slug). Needed by home-page block 6; the only categories route today is `GET /api/v1/partner/categories`, which is owner-scoped and 401s for an anonymous caller. Same `/public` prefix and rate limiting as `GET /public/salons`. Tests: 200 shape, inactive categories excluded, no auth required. | **Vikram** (after S09-02) | blocks S09-04 block 6 |
| **S09-05** | **Super Admin shell and Tier A screens.** Grouped collapsible nav with icons and `aria-current`; `next/link` not `<a>`; real header. Then Dashboard (5 KPI cards + sparkline + needs-attention), Users, Plans, Subscriptions (two selects, not typed UUIDs), Audit, Reports (inline-SVG chart), Settings (described form). Remove `'categories'` from `released` until S09-02 lands, and **strip the temporary `defaultValue="000000"` from the sign-in form**. | **Ananya** | S09-01, S09-02 · R2, R5, R7 |
| **S09-06** | **Owner and stylist portals onto the shared components.** Migrate the 15 owner and 7 stylist screens from `RecordsTable` to `DataTable`, adopt badges, empty states and the new shell. No behaviour change. | **Meera** | S09-01 |

### Wave 3

| ID | Task | Owner | Requires |
|---|---|---|---|
| **S09-07** | **Tier B Super Admin screens:** Categories, Stylists, Appointments, Uploaded files, Active sessions. Plus the read-only roles and permissions matrix rendered from `core/permissions.py` — no backend needed. | **Ananya** | S09-02, S09-05 |
| **S09-08** | **Dynamic theme architecture.** Store the theme; serve `GET /theme.css` from our own origin printing `:root{…}` with an ETag; point Tailwind tokens at the variables; expose the same values as JSON for React Native. Write `DYNAMIC_THEME_ARCHITECTURE.md`. | **Vikram** (route) + **Priya** (consumption) | R6, R8 |
| **S09-09** | **Offers service and admin screen**, on Karthik's schema. | **Surya** (service) + **Ananya** (screen) | S09-03 |
| **S09-10** | **Cost and licence documentation:** `TECH_STACK.md`, `DEPENDENCIES.md`, `LICENSES.md` (generated with `pnpm licenses list` and `pip-licenses`, not from memory), `INFRASTRUCTURE_COSTS.md`, `RESPONSIVE_UI_GUIDELINES.md`, `DESIGN_SYSTEM.md`. | **Nisha** (costs, research) + **Arjun** (the rest) | R1 |

### Sprint close

| ID | Task | Owner |
|---|---|---|
| **S09-QA** | Functional and automated QA on the integrated `development` commit. Lead already supplied: the flaky-vitest issue — 11 timeouts across 8 files under full-suite parallel load, clean on re-run. | **Divya** |
| **S09-SEC** | Security and code review of the same commit. Priorities: the publicly-readable uploads decision (`docs/uploads/PUBLIC_FILES.md`), the new admin routes' authorisation, and the sign-in error paths. | **Rahul** |

---

## Part 4 — What I need from the Product Owner

1. **Which Tier C module first?** Recommend offers and promotions. (Wallet/points and referrals need a
   ledger; payments and fees need a provider and carry per-transaction cost.)
2. **Approve the stack verdicts** in `TECH_STACK_REVIEW.md` — in particular rejecting Motion, Recharts,
   FullCalendar and remote Google Fonts, each with a free replacement named.
3. **Approve dynamic theming now or later.** Later means components get rewritten when it lands.
4. **Privacy wording for publicly readable uploads** — still blocking `uat`.
5. **Commit trailer:** `CLAUDE.md` says Sonnet 4.6; this session is told Opus 5. Unresolved.

## Part 5 — Temporary items

### Still live, by Product Owner decision (2026-12-25)

- **MFA code check bypassed on the local API.** Running from
  `scratchpad/start-api-no-mfa.ps1`, which patches
  `app.modules.identity.service.matching_step` in memory so any six digits
  pass. **The PO has asked for this to stay on** while Super Admin work
  proceeds, so it is no longer a pre-merge revert item.
  - **No repository file is changed by it.** The patch exists only in that
    one process's memory, so nothing can reach `development`, `uat` or `main`.
  - **The password is still enforced.** Verified: a wrong password with a
    valid code still returns 401.
  - **It must never run anywhere but a developer's own machine.** Before any
    deploy, close that window and start the API with `start-api.ps1`.
  - Owner: Arjun. Reverted when the PO says so, or before any deployment,
    whichever is first.

### Reverted

- `defaultValue="000000"` on the admin sign-in code field — **removed**,
  commit `6641cdf`.
