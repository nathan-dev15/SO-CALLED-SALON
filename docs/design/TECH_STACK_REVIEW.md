# Technology stack review — for approval

Answers the dependency-approval process for every package proposed in the open-source mandate, and
flags paid dependencies and recurring costs. **No package is installed until this is approved.**

Written 2026-12-25. Reviewed against the codebase at `development`, not from memory, except where
marked unverified.

---

## 0. The constraint that decides most of this

Production Content-Security-Policy, set in `frontend/packages/ui/csp.ts`:

```
style-src 'self'          ← no 'unsafe-inline'
font-src  'self'          ← no remote fonts
script-src 'self' 'nonce-…' 'strict-dynamic'
```

`'unsafe-inline'` for styles is added **in development only**. In production, **any library that
writes a `style` attribute or injects a `<style>` tag at runtime is blocked by the browser** — the
component silently renders unstyled or not at all. Existing tests also assert
`container.querySelector('[style]')` is null.

This is not a preference. It is the reason several packages in the proposed stack cannot be used as
written. Each is addressed below with a working free alternative — the mandate is satisfied either
way; only the package choice changes.

---

## 1. Verdict table

| Proposed | License | Verdict | Why |
|---|---|---|---|
| Python + FastAPI | MIT | ✅ **in use** | Already the backend |
| Next.js + React + TypeScript | MIT | ✅ **in use** | 16.5.1 |
| React Native + Expo | MIT | ✅ agreed | Mobile branch already uses it |
| Tailwind CSS | MIT | ✅ **in use** | v4 |
| PostgreSQL + PostGIS | PostgreSQL / LGPL-ish | ✅ **in use** | PostGIS is GPLv2 — server-side, not linked into our code |
| SQLAlchemy + Alembic | MIT | ✅ **in use** | 2.1.10 / 1.20.1 |
| Zod | MIT | ✅ **in use** | Already validating every boundary |
| Pytest / Vitest / Playwright | MIT / Apache-2.0 | ✅ **in use** | 862 + 1163 tests |
| OpenAPI + Swagger UI | Apache-2.0 | ✅ **in use** | FastAPI serves it |
| Docker Engine + Compose | Apache-2.0 | ✅ **in use** | Dev stack |
| GitHub Actions | free tier | ⚠️ see §4 | Free minutes are finite on private repos |
| **TanStack Table** | MIT | ✅ **approve** | Headless — ships no CSS and no inline styles. The one proposed UI package that is CSP-clean |
| **React Hook Form** | MIT | ◐ **defer** | Our forms are server actions with progressive enhancement; RHF is client-side. Adds 9 kB to solve a problem we do not yet have |
| **TanStack Query** | MIT | ◐ **defer** | The admin app is server components with `cache: 'no-store'`. Query would duplicate what the server already does |
| **Lucide** | ISC | ◐ **conditional** | Fine as `lucide-react` *if* tree-shaken per icon. ~20 icons hand-copied as inline SVG costs 0 kB. Recommend copying, not installing |
| **shadcn/ui** | MIT | ◐ **partial** | Not a dependency — it copies source into your repo, which suits us. But its primitives are Radix underneath; see below |
| **Radix UI** | MIT | ⚠️ **partial** | Popper-positioned primitives (Popover, Tooltip, Select, DropdownMenu) set **inline styles** for position, and scroll-lock sets `style` on `<body>`. **Blocked in production.** Non-positioned primitives are fine |
| **Motion for React** | MIT | ❌ **reject** | Animates by writing inline styles every frame. Entirely blocked. Tailwind `transition-*` + `motion-safe:` gives us what §4 of the brief asks for, at 0 kB |
| **Recharts** | MIT | ❌ **reject** | `ResponsiveContainer` and `Tooltip` set inline styles. Hand-rolled inline SVG with Tailwind classes instead |
| **Three.js + React Three Fiber** | MIT | ❌ **reject for admin** | R3F sets inline styles on its canvas host; ~600 kB; and an operator using this screen for hours does not benefit from 3D. The marketing site's depth is CSS-only already |
| **FullCalendar** | MIT **standard only** | ❌ **reject** | See §2 — this one is a paid trap |
| **Google Fonts** | OFL fonts | ◐ **self-host only** | `font-src 'self'` blocks fonts.gstatic.com. Use `next/font/local` with the font files in the repo. Also better for privacy and for India latency |
| **FastAPI WebSockets** | MIT | ◐ **needs design** | Free in code, but a persistent connection changes hosting shape and cost. Do not adopt for "live queue" before the queue subsystem is designed |
| **Redux** | MIT | ❌ not proposed, not needed | Correctly excluded by the mandate |

---

## 2. FullCalendar is a paid dependency in disguise

**Verified against the vendor's own pages.** Standard plugins are MIT and free. **Timeline and
Resource views are Premium: from $480, licensed per developer seat and purchased separately per
client**, with renewal pricing thereafter. The free non-commercial key is for registered non-profits,
and the free open-source route requires the whole frontend *and* backend to be AGPLv3 — which would
force us to publish this platform's source.

The problem: **a salon calendar is exactly a resource view** — stylists down one axis, time across.
That is the Premium feature. The free tier gives month/week/day grids, which is not the view a salon
owner needs.

**Recommendation: do not adopt FullCalendar.** We already render a working week calendar in
`apps/admin/features/management/calendar.tsx` with no dependency. Extend that. It is CSS Grid and
server-rendered data, it costs nothing, and it has no license to renew per client.

---

## 3. Dynamic theme management — the one genuinely new requirement

The brief requires Super Admin to publish a theme that every surface consumes, with no separate
mobile and desktop themes. **Nothing like this exists today**, and the obvious implementation is
blocked: injecting CSS custom properties via a `style` attribute is inline style.

The CSP-clean design, and the one I recommend:

1. Theme values live in a `platform.theme` row (new column on `platform.settings`, or a small table).
2. The app serves **`GET /theme.css`** from its own origin — a real stylesheet route that prints
   `:root{--ink:#20231f;--lime:#d9f76e;…}`. Served from `'self'`, so the CSP allows it, with an
   ETag so it caches.
3. Tailwind tokens reference the variables (`bg-[color:var(--ink)]`), so **one token set drives web,
   admin and React Native** via the same JSON.
4. React Native cannot use CSS variables — it reads the same values from a JSON endpoint and feeds
   its own token object.

This needs its own brainstorm and plan. It is Tier C in the master plan: a subsystem, not a screen.
Flagging it now because it changes how every component below is written — tokens must be
variable-backed from the first component, or everything gets rewritten later.

---

## 4. Recurring costs — free software is not free infrastructure

| Item | Software | Infrastructure / usage cost |
|---|---|---|
| Postgres + PostGIS | free | **Paid hosting.** Supabase free tier pauses on inactivity; production needs a paid plan |
| S3 uploads | free SDK | **Paid storage + egress.** Already decided that `SCPRO/*` is anonymously readable, so egress is uncapped by design — a cost risk worth a budget alarm |
| Email (invitations, verification, booking) | free outbox code | **Paid sending** past any provider's free tier |
| SMS / WhatsApp | — | **Always paid, per message.** Nothing in the codebase sends either yet |
| GitHub Actions | free | Free minutes are limited on private repos; a full matrix on every push consumes them fast |
| Hosting (Next.js × 2 + FastAPI) | free | **Paid.** Three services |
| Monitoring / error log (M19) | free agents exist | A hosted log platform is a subscription; self-hosting is server cost |
| Payments (Tier C) | free SDKs | **Per-transaction fee, always** |

**Nothing here is a software licence.** Every line is hosting or per-use. The honest summary: the
stack can be 100 % free-licensed, and the platform will still have a monthly bill.

---

## 5. What I recommend approving

**Install now: nothing.** Phases 1–4 and 6 of the master plan need no new package at all — they are
Tailwind classes, inline SVG and server components.

**Approve for later, on need:**
- `@tanstack/react-table` (MIT) — when a table genuinely needs client-side sort and column control.
  Headless, CSP-clean. Until then, server-side sorting via URL params is simpler and faster.
- `lucide-react` (ISC) — or copy ~20 icons as inline SVG and install nothing. I recommend copying.

**Reject, with a free replacement:** Motion → Tailwind transitions · Recharts → inline SVG ·
FullCalendar → the existing calendar component · Three.js → CSS depth · Radix positioned primitives →
`<dialog>` and `<details>`, which are native, free, accessible and CSP-clean · Google Fonts CDN →
`next/font/local`.

**Needs your decision before any component is written:** the dynamic theme architecture (§3), because
it determines whether tokens are hard-coded or variable-backed.

---

## 6. Documents still to write, on approval

`TECH_STACK.md` · `DEPENDENCIES.md` · `LICENSES.md` · `DESIGN_SYSTEM.md` ·
`DYNAMIC_THEME_ARCHITECTURE.md` · `RESPONSIVE_UI_GUIDELINES.md` · `INFRASTRUCTURE_COSTS.md`.

This review is the input to all seven; writing them before the stack is settled would mean writing
them twice.

---

## 7. Unverified

- **Inline-style behaviour of Motion, Recharts, Radix and R3F** is from their documented rendering
  approach, not from a test build against our CSP. The conclusion is high-confidence but if you want
  certainty, a 30-minute spike building one page with `NODE_ENV=production` would settle it. I did
  not install anything to find out, per the mandate.
- **Licence strings** for packages already in use were not re-audited from their `LICENSE` files this
  session; `LICENSES.md` should do that properly with `pnpm licenses list` and `pip-licenses`.
- FullCalendar pricing and terms are as the vendor's pages state today; verify before any purchase.
