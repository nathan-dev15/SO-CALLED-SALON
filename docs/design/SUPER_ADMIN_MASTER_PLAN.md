# Super Admin — master UI/UX plan

For review and approval. **No pages are implemented from this document until it is approved.**

Written 2026-12-25, branch `development`, worktree `wt-integrate`. Supersedes the narrower
[SUPER_ADMIN_UX_PLAN.md](SUPER_ADMIN_UX_PLAN.md), whose gap table (G1–G26) is still the detailed
reference and is cited by gap id below. Companion: [LOGIN_API_RESPONSES.md](LOGIN_API_RESPONSES.md).

---

## 0. Read this first: what the platform can actually show

The brief names 23 modules. Each was checked against the ORM (`backend/app/db/models/`), every
migration (`backend/migrations/versions/`) and the whole of `backend/app`. The result decides what
can be designed and what would be fiction.

**Tables that exist, in full:** `audit.events` · `booking.appointments`, `appointment_items`,
`holds`, `hold_items`, `stylist_claims` · `files.uploads` · `identity.users`, `credentials`,
`sessions`, `mfa_factors`, `one_time_tokens`, `platform_admins`, `rate_limits` ·
`messaging.email_outbox` · `platform.categories`, `plans`, `settings` · `salon.tenants`,
`memberships`, `branches`, `services`, `stylists`, `stylist_branches`, `working_hours`,
`stylist_hours`, `closures`, `stylist_days_off`.

**Tables that do not exist — zero hits in models and in every migration:** wallet, points, credits,
referral, reward, offer, promotion, coupon, discount, review, rating, sentiment, notification
(beyond transactional email), role, permission, fee, commission, document, kyc, queue.

Three findings that matter more than the list:

1. **`rating` is a hard-coded `null`.** `app/modules/salons/public_schemas.py:34` declares
   `rating: float | None` and `public.py:105` always sets `rating=None`. There is no review, no
   rating value and no sentiment anywhere. A "Reviews & sentiment" screen has nothing to read.
2. **`booking.holds` is not a queue.** Its docstring: *"Stylist time kept for 120 seconds. One
   active hold per customer."* It is the checkout lock, not a walk-in queue. Live queue monitoring
   needs a subsystem that does not exist.
3. **Permissions are a frozen map in code**, `app/core/permissions.py`, not rows. "Role and
   permission management" is not a CRUD screen over a table; making permissions editable at runtime
   is a security redesign of the authorisation model, not a dashboard feature.

### What the prototype settles

`SoCalledSalon/SO-CALLED-SALON-Prototype-v4.7.html` (553 KB, titled "Design Prototype V4.4 —
Observability preview") is the approved design reference. Read for structure, it answers questions
this plan had left open and adds workflows the backend has never heard of:

| The prototype shows | Effect on this plan |
|---|---|
| `--ink #171C19`, `--lime #D6ED94`, `--ivory #F4F3ED`, `--sage #748477`, `--muted #58665B`, `--line #DFE2D9`, `--green #18754D`, `--danger #AD3838` | **These are the real tokens.** §4 updated; they differ from the marketing site's |
| `en-IN` locale and `₹10 off` | **Currency settled: INR.** Unblocks phase 2 |
| "Verification evidence" → "Super Admin decision", with a required-checks list (`coordinates`, `acceptance`), an outcome choice and a decision history carrying an actor | Document verification is a **designed workflow**, not just a menu item. Still Tier C: no table exists |
| Warning cases — `caseId`, reason, "Response due", "Issued by Super Admin", and a **salon response** field | Tenant warnings (M17) are a two-way case workflow with a right of reply, not a status flag. Raises M17 from Tier B to Tier C |
| Audit columns: Timestamp · Actor · Action · Entity · **Result** | Our `audit.events` has no `result` column. §5.7 keeps four columns until the backend adds it |
| Permission matrix rows like `tenant.manage · Super Admin · Allowed`, role chips for the four roles | Confirms roles/permissions is a **read-only matrix view** first — which our frozen `core/permissions.py` map can render today, with no backend work |
| Line/bar chart toggle; "Daily active customers", "Daily capacity", "Booking activity", "Feedback sentiment" | Charts are expected. Hand-rolled inline SVG (see §4) |
| SO REWARDS · REFER & EARN · AVAILABLE POINTS · WELCOME BONUS · REDEMPTION LIMIT · LIVE QUEUE · THE ANNUAL PASS · DRAFT PACKAGE · offers with city and status | Confirms the Tier C list exactly. **Designed in full, zero backend** |
| 207 inline `style="` attributes | The prototype itself **would be blocked by our production CSP**. Porting means converting every one to a Tailwind class. Budget for it: it is mechanical but not free |

**One read of the prototype changes the shape of the work:** the visual direction is settled and no
longer needs inventing, but it confirms that the modules with no backend are not sketches — they are
fully designed screens the Product Owner expects to see working. That gap is the project's real
critical path, and it is backend work, not design work.

### Tiers

**Tier A — backend exists, build now.** Dashboard · Salons & tenants (incl. registration, approval,
suspension, owner invitation) · Users · Subscription plans · Subscriptions · Audit log · Reports ·
Platform settings.

**Tier B — small additions to tables that already exist. No new schema, no migration except where
noted.** Service categories (`platform.categories`, 5 rows, admin routes missing — G1/G2) ·
Stylist directory (`salon.stylists`) · Appointments (`booking.appointments`) · User actions:
suspend / reactivate / force sign-out (`identity.users` — G3) · Uploaded files review
(`files.uploads`) · Tenant warnings (one new column or a small table) · Sessions (`identity.sessions`).

**Tier C — a whole subsystem each: schema, migrations, services, often a payment provider.** Document
verification · Live queue · Platform fees & commission · Wallet / points / credits · Referrals &
rewards · Offers & promotions · Reviews, ratings & sentiment · Notification management · Editable
roles & permissions · Customer activity logging.

**Tier C is not a design problem.** Each needs a product decision and a backend before a screen can
be honest. The sidebar below reserves their places and the plan sizes them, but §5 specifies only
Tier A and B. Designing a wallet screen over no wallet produces exactly the "dummy buttons" the
brief forbids.

---

## 1. Missing feature analysis

| # | Capability | Tier | Today | Needed |
|---|---|---|---|---|
| M1 | Approve / reject / suspend a salon | A | **Works** (`features/salons/salons.tsx`) | Nothing — do not rebuild |
| M2 | Resend owner invitation, change owner email | A | **Works** | Nothing |
| M3 | Find a salon or user by name/email | A+B | No search anywhere | `search` param on `/admin/tenants`, `/admin/users` (G13) |
| M4 | Filter the pending-approval queue | A | No filters | URL-param filters (G15) |
| M5 | See when a salon joined | B | `created_at` not returned | One field in `tenants/service.py:33` |
| M6 | Suspend / reactivate / sign out a user | B | No route; `users.write` granted to nobody | Routes + the DB-role decision (G3) |
| M7 | Service categories | B | **404 — route does not exist** | `GET/POST/PATCH /admin/categories` (G1, G2) |
| M8 | Retire a plan | B | `Plan.active` exists, `PlanPatch` cannot set it | One field (G4) |
| M9 | Subscription history, period, invoice | C | Only `tenant.plan_id` is stamped | Subscription table (G5) |
| M10 | Payments, refunds, platform fee | C | Nothing; zero payment code | Provider + ledger (G6) |
| M11 | Audit filters and the `changes` payload | B | `limit`/`offset` only; `changes` dropped | Filters + field (G7) |
| M12 | Report date range and export | B | Hard-coded last 29 days UTC | Range + CSV route (G8) |
| M13 | Stylist directory across salons | B | Partner-side only | `GET /admin/stylists` |
| M14 | Appointments across salons | B | Partner/stylist only | `GET /admin/appointments` |
| M15 | Review an uploaded file / take it down | B | `/api/v1/uploads` is caller-scoped | Admin-scoped read + delete |
| M16 | Impersonate an owner to reproduce a fault | C | Zero hits for "impersonat" | Audited impersonation subsystem |
| M17 | Warn a tenant before suspending | B | Suspend is all-or-nothing | A warning state + reason |
| M18 | Active sessions, revoke one | B | `identity.sessions` exists, no admin view | Read + revoke route |
| M19 | Error log view | B/C | Logs are JSON lines to stdout; no store | Decide: log platform, or out of scope |
| M20 | Everything in Tier C above | C | — | See §8 phase 5 |

---

## 2. Final sidebar hierarchy

Five groups, collapsible, with the group containing the open page expanded. Items marked ▣ are
planned but hidden until their backend lands — **hidden, not greyed out**: a disabled menu item is a
dummy interaction. Today's one-line fix is to stop linking Categories until M7 ships (it 404s).

```
OVERVIEW
  Dashboard                     /dashboard

SALONS
  All salons                    /dashboard/tenants
  Awaiting approval             /dashboard/tenants?status=pending
  Stylists                      /dashboard/stylists            ▣ M13
  Uploaded files                /dashboard/files               ▣ M15
  Documents                     /dashboard/documents           ▣ Tier C

PEOPLE
  Users                         /dashboard/users
  Active sessions               /dashboard/sessions            ▣ M18
  Roles & permissions           /dashboard/roles               ▣ Tier C

COMMERCE
  Plans                         /dashboard/plans
  Subscriptions                 /dashboard/subscriptions
  Payments                      /dashboard/payments            ▣ Tier C
  Platform fees                 /dashboard/fees                ▣ Tier C
  Offers & promotions           /dashboard/offers              ▣ Tier C
  Wallet & points               /dashboard/wallet              ▣ Tier C
  Referrals                     /dashboard/referrals           ▣ Tier C

OPERATIONS
  Appointments                  /dashboard/appointments        ▣ M14
  Live queue                    /dashboard/queue               ▣ Tier C
  Reviews & ratings             /dashboard/reviews             ▣ Tier C
  Reports                       /dashboard/reports

PLATFORM
  Service categories            /dashboard/categories          ▣ M7 (404 today)
  Settings                      /dashboard/settings
  Notifications                 /dashboard/notifications       ▣ Tier C
  Audit log                     /dashboard/audit
  Error log                     /dashboard/errors              ▣ M19
```

Nav rules: `next/link`, never `<a>` (today every click is a cold reload — G25); `aria-current="page"`
on the open item; the group label is a `<h2>` inside `<nav>`, not a button that hides a page from
keyboard users; collapsed state is a URL-free client concern and must not break the no-JS render.
On mobile the sidebar becomes a sheet behind a single menu button, with `.tap` 44 px targets, which
`packages/ui/responsive.css` already provides.

---

## 3. Route list

| Route | Page | Tier | Permission |
|---|---|---|---|
| `/<ADMIN_ENTRY_TOKEN>` | Sign in (secret path; `/` is 404) | A | public |
| `/dashboard` | Dashboard | A | `super_admin.dashboard.read` |
| `/dashboard/tenants` | All salons | A | `…tenants.read` |
| `/dashboard/tenants/[id]` | Salon detail drawer route | A | `…tenants.read` |
| `/dashboard/users` | Users | A | `…users.read` |
| `/dashboard/users/[id]` | User detail | B | `…users.read` |
| `/dashboard/plans` | Plans | A | `…plans.read` |
| `/dashboard/subscriptions` | Subscriptions | A | `…subscriptions.read` |
| `/dashboard/audit` | Audit log | A | `…audit.read` |
| `/dashboard/reports` | Reports | A | `…reports.read` |
| `/dashboard/settings` | Settings | A | `…settings.read` |
| `/dashboard/categories` | Service categories | B | `…categories.read` |
| `/dashboard/stylists` | Stylists | B | `…tenants.read` (new perm preferred) |
| `/dashboard/appointments` | Appointments | B | new permission |
| `/dashboard/files` | Uploaded files | B | new permission |
| `/dashboard/sessions` | Active sessions | B | `…users.read` |

Every `▣ Tier C` route in §2 is reserved, not built. A route with no page must 404 from the app's own
not-found page, never from an error banner.

---

## 4. Design system

Obsidian / Lime / Ivory, as already written in `frontend/apps/web/features/marketing/home-sections.tsx`.
Tailwind arbitrary values, matching house style (`bg-[#d9f76e]`). **No new dependency.**

**Tokens are taken from the approved prototype** (`SoCalledSalon/SO-CALLED-SALON-Prototype-v4.7.html`),
not from the marketing site. The two differ, and the prototype wins — it is what the Product Owner
approved. Where the admin portal currently uses the marketing values, they change.

| Token | Prototype value | Marketing site uses | Use |
|---|---|---|---|
| `ink` | **`#171C19`** | `#20231f` | Sidebar, headings, primary button fill |
| `lime` | **`#D6ED94`** | `#d9f76e` | One accent per view: primary action, the metric needing attention |
| `ivory` | **`#F4F3ED`** | `#faf9f2` | Page background |
| `sage` | **`#748477`** | `#e9eccf` | **A muted green for text and strokes, not a pale fill** — the biggest difference |
| `muted` | **`#58665B`** | `#4b4e46` | Secondary text |
| `line` | **`#DFE2D9`** | — | Table rules, card borders, dividers |
| `green` | **`#18754D`** | — | Success / approved / active |
| `danger` | **`#AD3838`** | — | Destructive / suspended / failed |
| `white` | `#fff` | — | Card surface on ivory |

Locale is **`en-IN`** throughout the prototype, and prices appear as **`₹10 off`** — so the currency
question (G12) is settled: **Indian rupees**. `money()` still takes a currency argument, because the
backend sends none and a hard-coded symbol would hide that gap, but its default is `INR`.

Contrast to re-check before phase 2: `sage #748477` on `ivory #F4F3ED` is roughly 3.4:1 — **fine for
large text, borders and icons, not for body copy.** Body text uses `muted #58665B`. The prototype
uses `sage` decoratively; the admin portal must not promote it to body text.

**Type scale.** Page `h1` 30px/700; section `h2` 20px/700; table header 12px/600 tracking 0.08em
uppercase; body 15px/400; numeric cells `tabular-nums` 15px/500; helper 13px. One `h1` per page,
owned by the shell — asserted by existing tests.

**Spacing.** A 4px base; sections 32px apart; card padding 20px; table cells 12px/16px.

**Depth, used sparingly.** One shadow for raised surfaces (`shadow-[0_1px_2px_rgba(32,35,31,0.06),0_8px_24px_-12px_rgba(32,35,31,0.18)]`),
one for overlays. The marketing site's 3D scenes do **not** come to the admin: an operator uses this
screen for hours, and motion there is cost, not delight. Gradient is permitted in exactly one place —
the dashboard's attention card — and nowhere else.

**Motion.** 150 ms ease-out on hover and focus; 200 ms on drawer and modal entry; nothing else.
Every animation sits inside `motion-safe:`, so `prefers-reduced-motion` removes all of it.

**Hard rules.** No `style` attribute anywhere — production CSP is `style-src 'self'` with no
`unsafe-inline` (`packages/ui/csp.ts`), and tests assert `querySelector('[style]')` is null. No icon
font (`font-src 'self'`); icons are inline SVG with `currentColor`. **No chart library**: Recharts,
Chart.js, Nivo and ApexCharts all write inline styles and would be blocked in production — charts are
hand-rolled inline SVG. Colour never carries meaning alone; every badge also carries its word.

---

## 5. Page-by-page

Format: purpose · layout · data · filters · actions · states. Dates `Intl.DateTimeFormat('en-IN',
{timeZone:'Asia/Kolkata'})`. Money through `money(amount, currency)` — **the platform currency is
unresolved (G12) and this plan will not hard-code `₹`.**

### 5.1 Dashboard · `/dashboard` · Tier A
**Purpose** — in five seconds, is anything waiting for me.
**Desktop** — a 5-card KPI row (3-up at `md`, 1-up on mobile), then a two-column band: "Needs
attention" list left, 30-day booking sparkline right.
**Data** — `GET /api/v1/admin/dashboard`: `salons_pending`, `salons_active`, `salons_suspended`,
`total_customers`, `bookings_last_30_days`. Sparkline reuses `GET /admin/reports` (already fetched by
`adapt.ts`).
**Actions** — the pending card is a link to `/dashboard/tenants?status=pending`; it takes the lime
accent and the one permitted gradient only when its count is non-zero. Suspended takes the warn tint
when non-zero.
**States** — zero is a value: render `0`, never `—`. Backend down: each card shows a skeleton bar,
and one `role="alert"` above the row, not five broken cards.
**Missing API** — none. **Note:** this is the only admin route with no `permission=` check (G11).

### 5.2 All salons · `/dashboard/tenants` · Tier A
**Purpose** — the salon lifecycle: approve, chase, suspend, fix.
**Layout** — keep the existing card grid; a row cannot hold five actions. Above it: a segmented
status filter (All · Pending · Approved · Suspended · Rejected · Closed) and a search box, both GET
params so a view is linkable and survives reload. Pending first by default.
**Data** — `GET /admin/tenants` → `name`, `owner_name`, `owner_email`, `city`, `area`, `status`,
`owner_status`. **Add `created_at`** (M5).
**Actions** — approve · reject · suspend · reactivate · withdraw approval · resend invitation · edit
details · change owner email. **All eight already work** — extract the existing confirm-with-focus-restore
wrapper, do not rewrite it. Add: warn (M17).
**Modal** — a salon detail drawer at `/dashboard/tenants/[id]`: owner, branches, services count,
subscription, last 10 audit entries. A route, not client state, so it is linkable and shareable.
**States** — no salons → "No salons yet. Create the first one to invite its owner." Filtered empty →
"No salons are waiting for approval." + Clear filters.
**Missing API** — `search`, `created_at`, warning state.

### 5.3 Users · `/dashboard/users` · Tier A read, B write
**Purpose** — find one account and see what it is.
**Columns** — Name · Email (`break-all`) · Role badge · Status badge · Joined (IST).
**Filters** — role, status, email/name search (needs M3).
**Actions** — today read-only. After M6: suspend · reactivate · force sign-out · send password reset,
each behind a confirm naming the person and the effect. **Not** delete — anonymisation already exists
as a separate path (`anonymised_at`).
**States** — "No accounts match this search." / "No accounts yet."
**Missing API** — M6 and the unresolved question of which DB role may `UPDATE identity.users`.

### 5.4 Plans · `/dashboard/plans` · Tier A
**Purpose** — define what a salon can buy.
**Columns** — Plan · Price (right-aligned, tabular) · Billing badge · Salons on this plan (needs a
count) · Edit.
**Fix** — today one `RecordEditor` renders per row (G18). Replace with one Edit button per row opening
a single drawer.
**States** — "No plans yet. Add one before assigning a subscription." — the live dev state, and the
reason Subscriptions can show no plan name.
**Missing API** — plan retirement (M8), salons-per-plan count.

### 5.5 Subscriptions · `/dashboard/subscriptions` · Tier A
**Purpose** — what every salon is on, and change it.
**Columns** — Salon · Plan (or "— no plan") · Status badge · Change plan.
**Fix** — the assign form is two free-text UUID boxes today (G17), for UUIDs the portal never shows.
Replace with two `<select>`s fed by `/admin/tenants` and `/admin/plans`. The row `id` **is** the
tenant id, so per-row "Change plan" needs no extra request.
**Missing API** — history, period, unassign (M9, Tier C).

### 5.6 Service categories · `/dashboard/categories` · Tier B — **broken today**
`SUPER_ADMIN_CATEGORIES_PATH=/api/v1/admin/categories` matches no route; only
`/api/v1/partner/categories` exists, read-only for `TENANT_ADMIN`. The nav links it, so it shows an
error banner. **Immediate action: stop linking it** (`config.ts:126`) until M7 lands.
**When built** — Name · Description · Active badge · Services using it · Edit. Retire, never delete,
while services reference it. Empty: "No categories yet. Salons cannot group their services until you
add one."

### 5.7 Audit log · `/dashboard/audit` · Tier A
**Purpose** — who did this, and when.
**Columns** — When (IST date + time) · Who · Action, humanised from an **explicit map**, never a
regex · Target · a disclosure row for `changes`.
**Filters** — date range, action, actor (needs M11).
**Note** — `target` reads `"tenant 0f3c…"`: a type word plus a raw UUID (G23). Until the backend
joins a name, link the id to its detail route rather than printing it bare.

### 5.8 Reports · `/dashboard/reports` · Tier A
**Purpose** — is the platform growing.
**Layout** — three summary cards (already derived by `adapt.ts`), a 30-bar inline-SVG chart, then the
table: Date · Revenue · Bookings · New salons, newest first.
**States** — 30 rows always exist; all-zero happens. Say "No bookings in the last 30 days." above the
table rather than thirty bare `0.00` rows.
**Missing API** — date range and CSV export (M12), currency (G12).

### 5.9 Settings · `/dashboard/settings` · Tier A
**Purpose** — the two platform-wide defaults.
**Layout** — not a table: a form, one described field each. "Booking hold (minutes) — how long a
customer's slot is held during checkout. 1–60." · "Maximum sessions per account — how many devices one
person can stay signed in on. 1–20." Show `updated_at`.
**States** — a 404 means the `platform` row is missing: "Platform settings have not been initialised.
This needs a database fix." — not "No records found."

### 5.10–5.13 Stylists · Appointments · Uploaded files · Sessions · Tier B
Each is a `DataTable` over a table that exists but has no admin route yet.
- **Stylists** — Name · Salon · Branches · Active · Joined. Filter by salon, by active.
- **Appointments** — When (IST) · Salon · Stylist · Customer · Services · Total · Status badge.
  Filter by date range, salon, status. Read-only: an admin cancelling a customer's booking is a
  product decision, not a default.
- **Uploaded files** — Thumbnail · Owner · Size · Uploaded · Status · Take down. **Note:** final
  objects are anonymously readable by decision (`docs/uploads/PUBLIC_FILES.md`), so take-down must
  delete the object, not just the row.
- **Sessions** — Account · Role · Started · Expires · Revoke.

---

## 6. Component inventory

All in **`frontend/packages/ui`** — the partner portal has 15 screens and stylist 7 on the same shell
and the same table. Building these in `apps/admin` guarantees a second rewrite.

| Component | File | Notes |
|---|---|---|
| `format.ts` | `format.ts` | `money(amount, currency)`, `istDate`, `istDateTime`, `relativeDays`. Pure, no React |
| `StatusBadge` | `badge.tsx` | `tone: ok\|warn\|bad\|muted`; text is a label, never the raw enum |
| `EmptyState` | `empty.tsx` | `{title, body, action?}`; renders `<p>`, never an `<h1>` |
| `DataTable` | `table.tsx` | Explicit `columns: {key,label,align?,render?}[]` instead of deriving from row keys. **Keeps `className="records"` and `data-label` per cell** so `responsive.css` still makes mobile cards. `RecordsTable` stays exported as a wrapper so partner/stylist are untouched |
| `TableToolbar` | `toolbar.tsx` | Search + filter chips, all as GET params |
| `Pagination` | `paging.tsx` | Next **and** Back; cursors are opaque base64 offsets, so Back needs a cursor stack in the URL |
| `ConfirmAction` | `confirm.tsx` | **Extract verbatim** from `StatusActions` in `apps/admin/features/salons/salons.tsx` — it already does confirm + focus restore + `role="status"` correctly |
| `Drawer` | `drawer.tsx` | Right sheet for detail views; `<dialog>` element, focus trap, Escape, no library |
| `Metric` | `metric.tsx` | Lift the inline card out of `features/management/page.tsx`; optional `href`, `tone` |
| `Sparkline` / `BarChart` | `chart.tsx` | Inline SVG, Tailwind classes, `role="img"` with a text summary. **No chart library** — see §4 |
| `Skeleton` | `skeleton.tsx` | `motion-safe:animate-pulse` only |
| `Icon` set | `icons.tsx` | ~20 inline SVGs, `aria-hidden`, `currentColor` |
| `DashboardShell` rework | `index.tsx` | Grouped collapsible nav, `next/link`, `aria-current`, real header. The shell is in a package and cannot call `usePathname` without becoming a client component — pass `current` from `page.tsx`, which knows the slug |

---

## 7. Backend API mapping

| Screen | Route today | Missing |
|---|---|---|
| Dashboard | `GET /admin/dashboard` | `permission=` check (G11) |
| Salons | `GET/POST/PATCH /admin/tenants`, `POST /{id}/invite`, `PATCH /{id}/status` | `search`, `created_at`, warning |
| Users | `GET /admin/users` | `search`; suspend/reactivate/sign-out; **DB role for `UPDATE identity.users` unresolved** |
| Plans | `GET/POST/PATCH /admin/plans` | `active` in `PlanPatch`; salons-per-plan |
| Subscriptions | `GET/POST /admin/subscriptions` | history, period, unassign |
| Categories | **none** | `GET/POST/PATCH /admin/categories` |
| Audit | `GET /admin/audit` | filters; `changes`; target name |
| Reports | `GET /admin/reports` | date range; CSV; currency |
| Settings | `GET/PATCH /admin/settings` | `updated_at` |
| Stylists · Appointments · Files · Sessions | **none** | one read route each, `salon_platform` |
| Every Tier C module | **none** | schema + migrations + services |

Data-access role is `salon_platform` (`DbRole.PLATFORM`) throughout — already used by
`admin/repository.py` and present in `ADMIN_API_ROLES`. The single exception is writes to
`identity.users`, which must be settled by the backend owner.

---

## 8. Phases

Each phase leaves the portal working and hand-checkable. **B** = backend agent. Hours are build time.

| Phase | Contents | h | Needs |
|---|---|---|---|
| 0 | Stop linking Categories; remove the temporary `defaultValue="000000"` from the sign-in form | 0.5 | — |
| 1 | `format.ts`, `StatusBadge`, `EmptyState`, `Icon`, `Skeleton` — no screen changes | 4 | — |
| 2 | `DataTable` + `RecordsTable` wrapper; real columns, IST dates, money, badges and empty states on Users, Audit, Plans, Subscriptions | 10 | currency decision |
| 3 | Shell rework: grouped collapsible nav, `next/link`, `aria-current`, header, mobile sheet | 6 | — |
| 4 | `ConfirmAction` + `Drawer` extracted; salon detail route; fixed subscriptions selects; Plans single editor | 8 | — |
| 5 | `TableToolbar` + `Pagination`; tenants and users filters and search | 7 | B (`search`, `created_at`) |
| 6 | Dashboard rebuild; Reports chart and formatted table | 7 | — |
| 7 | Tier B screens: Categories, Stylists, Appointments, Files, Sessions | 14 | B (one route each) |
| 8 | User actions (suspend / reactivate / sign-out), tenant warnings | 6 | B + the DB-role decision |
| — | **Tier C** — each a separate project with its own brainstorm, schema and plan | — | product decisions |

**Tier A+B total ≈ 62 hours.** Phases 1–4 and 6 need nobody but us.

---

## 9. Quality checklist

Applied to every page before it is called done.

**Correctness** — no dummy button; no link to a route that 404s; no field the API does not return;
money never printed without a currency.
**States** — loading (skeleton, not a spinner over stale data) · empty, worded for *that* screen ·
error with the backend's `request_id` as a reference · success as a `role="status"` message, not a
silent reload.
**Tables** — explicit column labels, never raw field names · dates IST · numerals `tabular-nums` and
right-aligned · `data-label` on every cell so the mobile card layout works · a designed empty row.
**Destructive actions** — confirm naming the subject and the effect · focus returns to the trigger ·
the result announced in `role="status"`.
**Accessibility** — one `<main>` and one `<h1>` · `aria-current` on the open nav item · 44 px targets ·
AA contrast (muted `#4b4e46` on ivory is 7.4:1) · visible focus · badge meaning never colour alone ·
keyboard path through every drawer and dialog.
**Performance and CSP** — no `style` attribute · no icon font · no chart library · server components
by default, `'use client'` only where interaction needs it · no new runtime dependency.
**Responsive** — 1280 desktop, 768 tablet, 390 mobile; sidebar becomes a sheet; tables become cards.
**Motion** — everything inside `motion-safe:`.

---

## 10. Where I am not sure

- ~~**Platform currency (G12).**~~ **Settled by the prototype: INR, `en-IN`, `₹`.** The backend still
  sends no currency code on plans or reports, so `money()` keeps the argument and defaults to `INR`;
  adding the column stays on the backend list.
- **Contrast of `sage #748477` for body text** — roughly 3.4:1 on ivory by my calculation, which is
  below AA for body copy. I have not measured it with a tool. Treat `sage` as decorative until
  checked; use `muted #58665B` for text.
- **Which DB role may write `identity.users`.** Reads go via `salon_platform`; `tenants/service.py`
  does user writes under `DbRole.AUTH`. The backend owner must settle it.
- **Error log (M19).** Logs are JSON lines to stdout with no store. Whether to add a log platform or
  drop the module is a decision, not a design.
- **Chart libraries under this CSP.** Recharts, Chart.js, Nivo and ApexCharts are *expected* to be
  blocked because they set inline styles; I reasoned from the CSP and their known behaviour and did
  **not** test one. Inline SVG avoids the question entirely, which is why the plan chooses it.
- Figma and Canva MCP need authentication unavailable in this session, so no design file was produced
  and none was consulted; the system above is derived from the code's existing palette and type.
