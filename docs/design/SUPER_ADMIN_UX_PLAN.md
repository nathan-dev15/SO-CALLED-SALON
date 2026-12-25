# Super Admin portal — audit and UX plan

Written 2026-12-25 on branch `development`, worktree `wt-integrate`. Read against the code only; no
tests were run and no application code was changed. Companion docs, not repeated here:
[SUPER_ADMIN_SETUP.md](../SUPER_ADMIN_SETUP.md) (account creation, TOTP),
[API_CONTRACT.md](../API_CONTRACT.md) §"Super admin" (the documented contract),
[RELEASE_CONFIG.md](../RELEASE_CONFIG.md) §10 and
[sprints/sprint-06/API_PARITY.md](../sprints/sprint-06/API_PARITY.md) F4 (the categories defect, already logged).

## 0. Four corrections to the brief I was given

1. **`tenants` is not a generic table.** `features/management/page.tsx` branches on the slug and
   renders `features/salons/salons.tsx` (`<Salons>`) — a card grid with approve / reject / suspend /
   reactivate / withdraw-approval, each destructive move behind a confirm form with focus restore,
   plus resend-invitation, edit details and change-owner-email. Approving, suspending and resending
   an invitation therefore **already work end to end**. Only the other eight slugs are generic.
2. The dashboard key is **`salons_suspended`** (`backend/app/modules/booking/dashboard_schemas.py:28`),
   not `salones_suspended`.
3. The admin app's `app/globals.css` has **no `home-*` rules** — those live in
   `frontend/apps/web/app/globals.css`. Admin imports `packages/ui/responsive.css`, which already
   gives `.records` a one-card-per-row mobile layout (via `data-label`) and 44 px tap targets (`.tap`).
   Build on those two class hooks; do not reinvent them.
4. Pagination is not absent: `page.tsx` renders a one-way `Next page` link whenever the response
   carries `next_cursor`. There is no Back link and no page position.

## 1. What exists today

Nine slugs in `frontend/apps/admin/features/management/config.ts`, all nine in `released`. Paths come
from env vars resolved in `apps/admin/lib/backend.ts`; defaults in `apps/admin/.env.example`.

| Slug | Backing route | Defined in | Row fields actually returned | Writes that exist | Permission |
|---|---|---|---|---|---|
| `dashboard` | `GET /api/v1/admin/dashboard` | `booking/dashboard_router.py:101` | flat object: `salons_pending`, `salons_active`, `salons_suspended`, `total_customers`, `bookings_last_30_days` (ints) | — | **role only, no `permission=`** |
| `tenants` | `GET`/`POST`/`PATCH /api/v1/admin/tenants`, `POST /{id}/invite`, `PATCH /{id}/status` | `tenants/router.py`, `admin/router.py:55` | `name`, `owner_name`, `owner_email`, `city`, `area`, `status`, `owner_status` (`tenants/service.py:33`) | create, update (`name`,`city`,`area`,`status`,`owner_email`), invite, status transitions | `super_admin.tenants.read/write` |
| `users` | `GET /api/v1/admin/users` | `admin/router.py:25` | `name`, `email`, `role`, `status`, `created_at` (`admin/service.py:29`) | none | `…users.read`; **`users.write` granted to nobody** (`core/permissions.py:63`) |
| `plans` | `GET`/`POST`/`PATCH /api/v1/admin/plans` | `billing/router.py:26` | `name`, `price`, `billing_interval` | create, patch those three | `…plans.read/write` |
| `subscriptions` | `GET`/`POST /api/v1/admin/subscriptions` | `billing/router.py:56` | `tenant_name`, `plan_name`, `subscription_status`, `plan_id`; **row `id` is the tenant id** | assign only (`tenant_id` + `plan_id`) | `…subscriptions.read/write` |
| `categories` | **none** | — | — | — | granted but unreachable |
| `audit` | `GET /api/v1/admin/audit` | `admin/router.py:30` | `actor`, `action`, `target`, `created_at` (`admin/service.py:48`) | none | `…audit.read` |
| `reports` | `GET /api/v1/admin/reports` | `admin/router.py:35` | 30 rows of `period`, `revenue`, `bookings`, `new_salons` (`admin/repository.py:65`) | none | `…reports.read`, rate-limited `ADMIN_REPORTS` |
| `settings` | `GET`/`PATCH /api/v1/admin/settings` | `admin/router.py:43` | one row `platform`: `booking_hold_minutes`, `max_sessions` | patch (1–60, 1–20) | `…settings.read/write` |

Paging: `tenants`, `users`, `audit` take `limit`/`cursor` and return `next_cursor`
(`core/paging.py`). `plans`, `subscriptions`, `reports`, `settings` return everything, always.

Rendering: `RecordsTable` (`packages/ui/management.tsx`) builds columns from the union of row keys,
labels them `key.replaceAll('_',' ')`, and prints every cell as `String(v ?? '—')`. `RecordEditor`
is a `label > input` stack with one lime button. `DashboardShell` (`packages/ui/index.tsx`) is a dark
sidebar of plain `<a>` links — no icons, no `aria-current`, full reload per click; the page header is
`{name||title}` in a bare `<header>`.

`adapt.ts` already turns the dashboard object into labelled `metrics` and sums the 30 report rows
into three `metrics`. Both are server-side and correct; keep them.

## 2. Gap table

Marks: **(a)** backend missing · **(b)** frontend missing · **(c)** wired but broken · **(d)** present
but unusable because of the UI.

| # | Gap | Mark | What the operator cannot do today |
|---|---|---|---|
| G1 | `SUPER_ADMIN_CATEGORIES_PATH=/api/v1/admin/categories` matches no route; only `/api/v1/partner/categories` exists (read-only, `TENANT_ADMIN`) | c | Opens "Global categories" from the nav and gets "Service unavailable or invalid response." The 5 rows in `platform.categories` are invisible |
| G2 | No admin create / rename / deactivate for `platform.categories` | a | Cannot add a service category, fix a typo in one, or retire one. Every salon's service list is pinned to whatever was seeded |
| G3 | No user actions at all; `super_admin.users.write` is granted to no role | a | Cannot suspend a fraudulent account, reactivate one, force sign-out, or start a password reset. MFA reset is CLI-only (`python -m app.cli reset-super-admin`) |
| G4 | `Plan.active` exists but `PlanPatch` cannot set it and `list_plans` filters `active.is_(True)` | a | A plan created with a wrong price is permanent and stays sellable forever |
| G5 | `assign_subscription` only stamps `tenant.plan_id`; there is no subscription record, period, invoice or unassign | a | Cannot see when a salon started paying, move it back to trial, or answer "what is this salon on and since when" |
| G6 | No payments or refunds anywhere (`grep -i refund app` → 0 hits; backlog PB-21) | a | Cannot see a payment, issue a refund, or reconcile revenue against a plan |
| G7 | `audit_events` takes only `limit`/`offset`; `AuditEvent.changes` is dropped by `admin/service.py:48` | a | Cannot answer "who suspended this salon and what changed" — 18 rows today, unsearchable at 18 000 |
| G8 | `_REPORT` hard-codes `now() - 29 days` in UTC; no date range, no CSV/XLSX route | a | Cannot report on last month, a quarter, or hand finance a file |
| G9 | No impersonation (`grep -i impersonat app docs` → 0 hits) | a | Cannot reproduce an owner's complaint from the owner's own screens |
| G10 | No admin view of `files.uploads` (4 rows); `/api/v1/uploads` is caller-scoped | a | Cannot see or take down an uploaded salon photo |
| G11 | `GET /admin/dashboard` uses `allow(Role.SUPER_ADMIN)` with no `permission=`, unlike every other admin route | a | Inconsistent authorisation; the frontend checks `super_admin.dashboard.read` that the backend never enforces |
| G12 | Report `revenue` has no currency field (`partner/dashboard` has one; `platform.plans` has no currency column) | a | The number on screen has no unit. **I could not establish the platform's currency from the code — do not assume rupees without confirming** |
| G13 | No search parameter on any admin list route, and no search box | a+b | Cannot find one salon or one user by name or email; must page through |
| G14 | No sort, server or client | b | Cannot see newest users, largest plan, or suspended salons first |
| G15 | No filter controls (tenant status, user role, audit action, subscription status) | b | Cannot isolate the pending-approval queue — the single most common daily task |
| G16 | One-way `Next page` link only | b | Cannot go back; loses position on every save (`revalidatePath('/dashboard','layout')`) |
| G17 | Subscriptions "Add record" is two free-text UUID boxes (`config.ts:52-61`, `type:"uuid"`) | b | Must copy a tenant UUID and a plan UUID from somewhere the portal never shows them. In practice: cannot assign a plan |
| G18 | `page.tsx` renders one `RecordEditor` per row under the table when `mod.edit !== false` | b | With 20 plans the page is 20 stacked forms; unusable past a handful of rows (invisible today: `platform.plans` has 0 rows) |
| G19 | Column headers are raw field names | d | Reads "billing interval", "created at", "subscription status", "owner status" |
| G20 | Every cell is `String(v ?? '—')` | d | Dates read `2026-12-24T18:41:02.391827+00:00`; a price reads `499.00` with no symbol; `bookings` and ids sit in the same visual weight |
| G21 | No status badge; `status`, `owner_status`, `subscription_status` are plain words (the `<Salons>` cards are the one exception, via `approvalLabels`) | d | Cannot scan a list for trouble |
| G22 | One empty state for all nine screens: "No records found." | d | On a fresh platform the operator cannot tell "no data yet" from "load failed" — and five tables are genuinely empty in dev (`platform.plans` 0 rows) |
| G23 | Audit `target` is `"tenant 0f3c…"` — type word plus raw UUID, not a name or a link | d | Cannot tell which salon an event refers to |
| G24 | Reports is 30 raw rows plus three cards; no chart, no trend, `revenue` is a string | d | Cannot see whether the platform is growing |
| G25 | Nav has no icons, no `aria-current`, no grouping; plain `<a>` reloads the app each click | d | Cannot tell which screen is open; every click is a cold render |
| G26 | `RecordEditor` labels are raw field names, all controls identical, result in a `<p role="status">` below the button | d | Forms read as a debug harness, not a product |

**Counts: (a) 10 · (b) 5 · (c) 1 · (d) 8 · (a+b) 1 = 25 gaps.**

Already supported by the backend and therefore *not* gaps: approving a pending salon, rejecting it,
suspending, reactivating, withdrawing approval, resending an owner invitation, changing an
unaccepted owner's email, creating a salon. All eight are wired in `features/salons/salons.tsx`.

## 3. Per-screen specs

Dates: `Intl.DateTimeFormat('en-IN', {timeZone:'Asia/Kolkata', …})` — the precedent is `page.tsx`,
which already formats the calendar's `from` with `timeZone:'Asia/Kolkata'`. Money: a single
`money()` helper, symbol driven by a currency code, **not** a hard-coded `₹`, until G12 is settled.

### 3.1 `dashboard` — `/dashboard`
Job: tell the operator in five seconds whether anything needs attention today.
Primary action: click through to the pending-approval queue.
Layout: five `Metric` cards (3-up on `md`), then a "Needs attention" panel.
Cards: Salons pending approval · Active salons · Suspended salons · Total customers · Bookings (last
30 days). The pending card is a link to `/dashboard/tenants?status=pending` and shows the lime accent
when its count is non-zero; the suspended card shows a warning tint when non-zero.
Empty state: a count of zero is a legitimate value — render `0`, never a dash.
Filters: none.

### 3.2 `tenants` — `/dashboard/tenants`
Job: the salon lifecycle — approve, suspend, fix, chase the owner.
Primary action: approve a pending salon.
Keep the card grid (it holds five actions per salon; a table row cannot). Add above it: a status
filter (All / Pending / Approved / Suspended / Rejected / Closed) and a name-or-owner-email search,
both as GET query params on the page, so they survive a reload and are linkable. Pending first by
default. Badge `status` with `approvalLabels` wording already in `salons.tsx`, and `owner_status` as
Invited / Active. Add `Created` (IST date) — **requires a backend change: `tenants/service.py:33`
does not return `created_at`** even though `repository.tenants` orders by it.
Empty states: no salons at all → "No salons yet. Create the first one to invite its owner."; filtered
to nothing → "No salons are waiting for approval." with a Clear filters link.

### 3.3 `users` — `/dashboard/users`
Job: find one account and see what it is.
Primary action: today, read-only — look an account up. After G3, suspend or reactivate.
Columns: Name · Email (`break-all`) · Role badge (Super admin / Salon owner / Stylist / Customer,
from the derived `role`) · Status badge · Joined (IST date, from `created_at`).
Filters: role, status, and an email/name search (search needs the backend half of G13).
Empty state: "No accounts match this search." / "No accounts yet."

### 3.4 `plans` — `/dashboard/plans`
Job: define what a salon can buy.
Primary action: add a plan.
Columns: Plan · Price (`money(price)` right-aligned, tabular) · Billing (Monthly / Yearly badge) ·
Salons on this plan (**needs a backend change**: a count is not in `_plan_row`) · row action Edit.
Replace the stacked per-row forms (G18) with one Edit button per row that opens a single editor.
Empty state: "No plans yet. Add one before assigning a subscription." — this is the live dev state
(`platform.plans` has 0 rows) and it is also why `subscriptions` can show no plan name.
Filters: none at this scale.

### 3.5 `subscriptions` — `/dashboard/subscriptions`
Job: see what every salon is on, and put a salon on a plan.
Primary action: assign a plan to a salon.
Columns: Salon (`tenant_name`) · Plan (`plan_name`, or "—  no plan") · Status badge
(`subscription_status`: trial / active / suspended) · row action Change plan.
Fix G17: the assign form must be two `<select>`s — salons from `GET /admin/tenants`, plans from
`GET /admin/plans` — never typed UUIDs. The row's `id` **is** the tenant id, so a per-row "Change
plan" can prefill `tenant_id` with no extra request.
Filters: status; search by salon name.
Empty state: "No salons yet." (the list is one row per tenant, so it is empty only when `tenants` is).

### 3.6 `categories` — `/dashboard/categories`
Job: the global service taxonomy every salon picks from.
Primary action: add a category.
**Blocked on G1/G2 (backend).** Until the route exists, the honest move is to hide the nav item
rather than link a broken page — remove `'categories'` from `released` in `config.ts:126`. That is a
one-line change that makes the portal correct today, and it is reversible in the same line.
When the route lands: columns Name · Description · Active badge · Services using it (if cheap) ·
Edit. Empty state: "No categories yet. Salons cannot group their services until you add one."

### 3.7 `audit` — `/dashboard/audit`
Job: answer "who did this, and when".
Primary action: find the event behind a complaint.
Columns: When (IST date + time, `created_at`) · Who (`actor`) · Action (humanised: `tenant.status_changed`
→ "Salon status changed", from an explicit map — never a regex) · Target (`target`; show the salon
name instead of the UUID once the backend joins it, G23) · a disclosure row showing `changes` (G7).
Filters: date range, action, actor — all need the backend half of G7.
Empty state: "No activity recorded yet."

### 3.8 `reports` — `/dashboard/reports`
Job: is the platform growing.
Primary action: read the 30-day totals; later, export.
Keep the three summary cards from `adapt.ts`. Add a bar/line chart of the 30 daily rows, drawn as
**inline SVG with Tailwind classes only** (no chart library, no inline `style`, so the CSP holds).
Table below: Date (IST) · Revenue (`money`) · Bookings · New salons, newest first.
Filters: a date range and an export button, both blocked on G8 (backend).
Empty state: zero rows never happens (the SQL generates 30 days); all-zero values do — say
"No bookings in the last 30 days." above the table rather than showing thirty `0.00` rows unexplained.

### 3.9 `settings` — `/dashboard/settings`
Job: the two platform-wide defaults.
Primary action: change the booking hold.
Not a table at all — a single form with a helper line per field: "Booking hold (minutes) — how long a
customer's slot is held during checkout. 1–60." and "Maximum sessions per account — how many devices
one person can stay signed in on. 1–20." Show the current value as the default and the
`updated_at` of the row (**needs a backend change**: `_settings_data` does not return it).
Empty state: a 404 from the backend means the `platform` row is missing — say "Platform settings have
not been initialised. This needs a database fix.", not "No records found."

## 4. Shared components

Everything below goes in **`frontend/packages/ui`** unless marked otherwise, because the partner (15
screens) and stylist (7 screens) portals use the same `DashboardShell` and the same
`RecordsTable`/`RecordEditor` pair. Building them in `apps/admin` would guarantee a second rewrite.

| Component | File | Notes |
|---|---|---|
| `format.ts` — `money(amount, currency)`, `istDate(iso)`, `istDateTime(iso)` | `packages/ui/format.ts` | Pure, no React, unit-testable without a DOM. `Intl` with `timeZone:'Asia/Kolkata'` |
| `StatusBadge` | `packages/ui/badge.tsx` | `tone: 'ok'|'warn'|'bad'|'muted'`, Tailwind classes only. Text is a label, never the raw enum |
| `EmptyState` | `packages/ui/empty.tsx` | `{title, body, action?}` — renders `<p>`, never an `<h1>` (one `<h1>` per page is asserted by existing tests) |
| `DataTable` | `packages/ui/table.tsx` | Replaces `RecordsTable`. Takes `columns: {key, label, align?, render?}[]` instead of deriving from row keys. **Keeps `className="records"` and `data-label` on every `<td>`** so `responsive.css` still produces mobile cards. Keep `RecordsTable` exported as a thin wrapper over it so the partner/stylist screens are untouched until they are migrated |
| `ConfirmAction` | `packages/ui/confirm.tsx` | Extracted verbatim from `StatusActions` in `apps/admin/features/salons/salons.tsx` — it already does confirm-form + focus restore + `role="status"` correctly. Extract, do not rewrite |
| `Pagination` | `packages/ui/paging.tsx` | Next + Back. Back needs the cursor stack kept in the URL (`?cursor=…&back=…`), since `core/paging.py` cursors are opaque base64 offsets and there is no previous cursor |
| `Metric` | `packages/ui/metric.tsx` | Lift the inline card markup out of `page.tsx`; optional `href` and `tone` |
| `Icon` set | `packages/ui/icons.tsx` | Nine inline SVG components, `aria-hidden`, `currentColor`, sized by Tailwind. No icon font (`font-src 'self'`), no inline `style` |
| `DashboardShell` rework | `packages/ui/index.tsx` | Grouped nav (Overview · Salons / Users · Plans / Subscriptions / Categories · Audit / Reports / Settings), `next/link` instead of `<a>`, `aria-current="page"` on the active item driven by a new `current` prop (the shell is in a package and cannot call `usePathname` without becoming a client component — pass it from `page.tsx`, which already knows the slug). Header becomes the portal title plus the signed-in name and role |
| Form controls | `packages/ui/management.tsx` | `Field` gains `label`, `help`, `suffix`, `options` already exists. `RecordEditor` keeps its `onSubmit`-not-`action` trick and its reset-only-on-`'Saved.'` effect — both are deliberate (see its comments) |

Palette, as Tailwind arbitrary values (the repo already writes them this way, e.g. `bg-[#d9f76e]`):
ink `#20231f`, lime `#d9f76e`, sage `#e9eccf`, paper `#faf9f2`, olive `#63752b`, muted `#4b4e46`.
Badge tones must not rely on colour alone — each carries its own word.

Hard rules for every component: no `style` attribute (`style-src 'self'`, and tests assert
`container.querySelector('[style]')` is null); exactly one `<main>` and one `<h1>` per page, both
already owned by `DashboardShell` and `page.tsx`; terse house style — one dense line per small
component, as in `packages/ui/index.tsx`.

## 5. Sequenced steps

Each step leaves the portal working and is checkable by hand. Hours are one engineer's build time,
excluding the Product Owner's testing. **B** = needs a backend agent. **M** = needs a migration.

| # | Step | h | Needs | How to see it working |
|---|---|---|---|---|
| 1 | Stop linking the broken screen: drop `'categories'` from `released` (`config.ts:126`) | 0.5 | — | Open `http://localhost:3001/dashboard` — the sidebar has eight items, no "Global categories"; `/dashboard/categories` is the app's own 404 page, not an error banner |
| 2 | `packages/ui/format.ts` + `badge.tsx` + `empty.tsx`, unused by any screen yet | 2 | — | Nothing visible; the package still builds and the existing `packages/ui` tests still pass |
| 3 | `DataTable` with explicit columns; `RecordsTable` becomes a wrapper so partner/stylist are untouched | 3 | — | `http://localhost:3001/dashboard/users` — same nine rows, same mobile cards on a narrow window; nothing has changed yet |
| 4 | Per-screen column specs for `users`, `audit`, `plans`, `subscriptions`: real labels, IST dates, money, badges, empty states (§3.3–3.5, 3.7) | 6 | — | `/dashboard/users` shows "Joined 24 Dec 2026" and a role badge, not an ISO string; `/dashboard/audit` shows "25 Dec 2026, 10:05" and readable actions; `/dashboard/plans` shows an empty state naming plans, not "No records found." |
| 5 | Nav shell: icons, grouping, `aria-current`, `next/link`, real header (§4) | 4 | — | Click between `/dashboard/users` and `/dashboard/audit` — the open item is highlighted, the page does not fully reload, and the header reads the portal name with the signed-in account |
| 6 | Fix the subscriptions assign form: two selects fed by `/admin/tenants` and `/admin/plans`, plus per-row "Change plan" (§3.5) | 4 | — | `/dashboard/subscriptions` — pick a salon and a plan from dropdowns and save. **Needs at least one row in `platform.plans`, which is empty today: create a plan at `/dashboard/plans` first** |
| 7 | `tenants` status filter + search as URL params; `Created` column once the backend sends it (§3.2) | 4 | B (`created_at` in `tenants/service.py:33`) | `/dashboard/tenants?status=pending` lists only salons awaiting approval; the dashboard's pending card links straight to it |
| 8 | `ConfirmAction` extracted from `salons.tsx`; `Pagination` with a Back link; `Metric` lifted out of `page.tsx` | 4 | — | `/dashboard/users` — page forward then back and land on the same nine rows; the salon approve/suspend confirms behave exactly as before |
| 9 | Reports: inline-SVG trend chart, formatted table, zero-state line (§3.8) | 5 | — | `/dashboard/reports` — a 30-bar chart above the table; with no bookings in dev it shows the zero-state line instead of thirty bare `0.00` rows |
| 10 | Settings as a described form rather than a table (§3.9) | 3 | B (`updated_at` in `_settings_data`) | `/dashboard/settings` — two labelled fields with helper text and ranges; change the hold to 20 and reload to see it persist |

Backend work to commission separately, in the order it unblocks the above. Data-access role for each
is `salon_platform` (`DbRole.PLATFORM`) unless noted — that is what `admin/repository.py` already uses
and it is in `ADMIN_API_ROLES` for the `salon_admin_api` login.

| Ask | Gap | Role | Migration |
|---|---|---|---|
| `created_at` on tenant rows; `updated_at` on the settings row; salon counts per plan | §3.2, 3.4, 3.9 (no gap id: these are missing columns in existing responses, not missing capability) | `salon_platform` | no |
| `GET`/`POST`/`PATCH /api/v1/admin/categories` over `platform.categories`, with an `active` flag for retirement | G1, G2 | `salon_platform` (the table is already written by Super Admin only per `db/models/catalogue.py:1`) | no — `Category.active` already exists |
| `active` in `PlanPatch` and an `include_inactive` read | G4 | `salon_platform` | no — `Plan.active` already exists |
| Audit filters (`action`, `actor`, date range) and the `changes` payload in the row | G7 | `salon_platform` (`audit.events`) | no |
| Report date range, and a CSV export route | G8, G12 | `salon_platform` | no |
| `search` parameter on `/admin/tenants` and `/admin/users` | G13 | `salon_platform` | likely yes, for a trigram index on `identity.users.email` and `salon.tenants.name` at scale |
| User suspend / reactivate / force sign-out | G3 | **unverified** — reads of `identity.users` go through `salon_platform`, but writes there are done under `DbRole.AUTH` elsewhere (`tenants/service.py` uses `switch_role(session, DbRole.AUTH)`). The backend owner must settle which role holds `UPDATE` on `identity.users` | unknown |
| Subscription history, payments, refunds, impersonation, uploads moderation | G5, G6, G9, G10 | out of scope here — these are products, not screens. Backlog PB-21 covers subscriptions and payments | yes |

## 6. Where I am not sure

- **Currency (G12).** Nothing in `platform.plans` or the admin report carries a currency code.
  `partner/dashboard` returns one. I did not find the platform's currency in code or migrations, so
  §3 deliberately routes everything through `money(amount, currency)` rather than printing `₹`.
  Settle this before step 4.
- **Which DB role may write `identity.users`** (G3), as noted above.
- I did not run the app, the API or any test suite, and I did not query the database. Row counts,
  the 404 on `categories`, and the five 200s are the team lead's live check, not mine; everything
  else above is read from the code at `development`.
- `uploads`, `impersonation` and `refund` were searched for across `backend/app` and returned no
  hits at all, so I am treating them as genuinely absent rather than as something I failed to find.
