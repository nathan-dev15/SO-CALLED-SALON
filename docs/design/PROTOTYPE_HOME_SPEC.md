# Customer home page — extracted from the prototype

**Source:** `SoCalledSalon/SO-CALLED-SALON-Prototype-v4.7.html`
(553 227 bytes; title "Design Prototype V4.4 — Observability preview")

This document is the brief for task **S09-04** (rebuild
`frontend/apps/web/app/page.tsx` + `features/marketing/**`). It records what
the prototype actually contains, extracted mechanically from the file, so the
rebuild is faithful rather than an interpretation. Where the rebuild has to
diverge, the reason is stated under "Divergences we must make".

The prototype carries **207 inline `style="…"` attributes**. Our production CSP
is `style-src 'self'` with no `unsafe-inline`, so every one of them has to
become a class. That is a mechanical translation, not a design change.

---

## 1. Screens the prototype defines

`PAGES = {customer, salon, barber, admin}`, labelled
`Customer / Salon owner / Stylist / Super Admin`.

| Portal | Screens assigned in `PAGES` |
|---|---|
| customer | `home`, `search` |
| salon | `overview`, `appointments`, `services`, `staff`, `inventory45`, `marketing45`, `calendar46` |
| barber | `overview`, `appointments` |
| admin | `tenant_activity`, `customer_activity`, `request_logs`, `audit_logs`, `application_secrets` |

Fifty render functions exist in total (the `PAGES` map only wires up the ones
above; the rest are reached by `go('…')`):

```
activityCustomersPage  activityDetailPage   activityListPage    activityPage
apCalPage              auditPage            bookingPage         cancelPage
confirmedPage          customerHome         customerOfferPage   feesPage
growthPage             hholdPage            holdPage            homeEntry
homeSettingsPage       locationsPage        loginPage           membershipPage
menusPage              n38Page              notificationsPage   onboardingPage
otpPage                ow45StaffPage        ownerApPage         ownerCal46Page
permissionPage         plansPage            queueLivePage       quickPage
referralPage           reportPage           reportSalonPage     rewardsPage
salonPage              sc47Page             schedulePage        settingsPage
shopPage               state39Home          state39Page         stylistPage
svc40Page              templatesPage        tenantEditorPage    tenantReportsPage
termsPage              verificationPage
```

---

## 2. `customerHome()` — the page, in order

Extracted verbatim and unrolled. Each row is one block to build.

| # | Block | Content |
|---|---|---|
| 1 | Location bar | `pin` icon · eyebrow `YOUR LOCATION` · `{locality}, {city}` · outline button **Change** (opens a location modal) |
| 2 | `cgControl()` | The grid/consent control strip (prototype-internal; not part of the marketing page) |
| 3 | `featuredOffers()` | Featured offer cards |
| 4 | **Hero** | eyebrow `A BETTER WAY TO BOOK` in lime · `h1` "Good style.<br><span>Less waiting.</span>" (the `<span>` is lime) · `p` "Discover the right salon, find your favourite stylist and reserve time that works for you." · primary button **Find your next look** with `arrow` icon → `search` · `heroArt()` panel |
| 5 | **Search bar** | `search` icon · input placeholder "Search salons, stylists or services" · submit button **Search**. Enter submits. |
| 6 | **Categories** | section head "Make it your style" / "Explore by service" · `grid g4` of category cards: 44×44 rounded square holding the category icon, then the name |
| 7 | **Salons near you** | section head "Available near you" / "Live availability · straight-line distance" + outline **View all →** · `grid g3 salon-grid` of `salonCard`s · empty state "No eligible salons nearby." |
| 8 | **Two promo cards** (`grid g2`) | **a.** lime card: `wallet` icon + eyebrow `SO REWARDS` · stat "{points} points" · "Your welcome bonus is ready. Keep it for eligible future bookings." · button **Explore rewards**<br>**b.** dark card: `star` icon + eyebrow `THE ANNUAL PASS` · stat "{price} / year" · muted "{credits} platform fee credits. Coming after our pilot." · primary button **View membership** |

### `salonCard(s)`

```
art(s.art, s.type)                      ← illustrated header
body:
  row between:  h3 {name}  ·  {ratingLabel(s)}  (no-wrap)
  muted:        {area} · {distance} km
  row between:  pill (warn when waiting) with a dot + {availability.label}
                strong "From {money(price)}"
```

### `heroArt()`

An inline 420×350 SVG on a lime ground: concentric rings, two thick rounded
strokes forming a lock of hair, three dots, a four-point sparkle, and corner
crop marks — plus a pill label **THE ART OF YOUR TIME** bottom-right.
It is pure SVG with no external asset, so it ports as-is.

### `homeEntry()` — the mode chooser

Not called from `customerHome()`; it is the V3.4 doorstep entry.

```
section.home-mode
  copy:    eyebrow BOOK YOUR WAY
           h2 "Your style. Your place."
           p  "Choose an in-salon appointment or a scheduled home visit."
  options: button.home-choice            → search    [store] Visit salon
                                                     "Find a nearby salon"   →
           button.home-choice.home-selected → at_home [house] At your home
                                                     "Verified salon partners" →
```

---

## 3. Tokens

```css
--ink:    #171C19   --lime:  #D6ED94   --ivory: #F4F3ED   --white: #fff
--sage:   #748477   --line:  #DFE2D9   --muted: #58665B
--green:  #18754D   --danger:#AD3838
--radius: 20px
--font-display: Manrope, Inter   --font-body: Inter
weights: heading 800 · eyebrow/label 750 · data 780
```

Locale is `en-IN` throughout; money is rupees (`₹10 off`).

Fonts must be self-hosted — `font-src 'self'` blocks Google Fonts.

## 4. The classes the home page needs

```css
.eyebrow      font-size:10px; font-weight:750; letter-spacing:.12em; uppercase
.row          flex; align-items:center; gap:12px
.muted,small  color:var(--muted); font-size:12px
.no-wrap      white-space:nowrap

.card         background:#fff; border:1px solid var(--line);
              border-radius:var(--radius); padding:20px; min-width:0
.card.dark    background:var(--ink); color:#fff; border-color:var(--ink)
.card.dark .muted  color:#C2CCBE
.card.lime    background:var(--lime); border-color:var(--lime)

.btn          background:var(--ink); color:#fff; min-height:44px;
              border-radius:12px; padding:11px 16px; font-weight:700;
              inline-flex; gap:8px; white-space:nowrap
.btn.primary  background:var(--lime); color:var(--ink)
.btn.outline  transparent; border:1px solid var(--line); color:var(--ink)
.btn.danger   background:#FCE9E7; color:var(--danger)

.hero         grid 1.2fr .8fr; min-height:350px; background:var(--ink);
              color:#fff; border-radius:28px; overflow:hidden
.hero-copy    padding:42px; flex column; justify-content:center;
              align-items:flex-start; gap:22px
.hero h1      clamp(46px,6vw,88px); line-height:.99; letter-spacing:-.055em;
              text-wrap:balance
.hero h1 span color:var(--lime); font-weight:850
.hero p       color:#C8D0C6; max-width:420px; font-size:15px; line-height:1.6
.hero-art     background:var(--lime); grid; place-items:center; min-height:240px
.hero-label   absolute right:22px bottom:20px; border:1px solid var(--ink);
              radius:99px; padding:7px 12px; 10px/800; letter-spacing:.1em

.searchbar    flex; gap:10px; background:#fff; border:1px solid var(--line);
              border-radius:16px; padding:9px 10px 9px 16px; margin-top:20px
.searchbar input  flex:1; min-width:0; border:0; outline:0; padding:10px 0

.section      margin-top:32px
.section-head flex; align-items:end; justify-content:space-between;
              gap:12px; margin-bottom:16px
.section-head h2  clamp(22px,2.1vw,28px); weight 800; letter-spacing:-.035em
.section-head p   color:var(--muted); margin-top:4px; line-height:1.55

.grid         grid; gap:16px
.g2 .g3 .g4   repeat(2|3|4, minmax(0,1fr))

.category     flex; gap:12px; align-items:center; text-align:left
.square       44×44; border-radius:13px; grid place-items:center;
              background:#E9EFDD; flex:none   (svg 23×23)

.salon-card       padding:0; overflow:hidden; display:block; width:100%
.salon-card .body padding:16px; grid; gap:9px

.stat         clamp(27px,2.6vw,38px); weight 780; letter-spacing:-.035em;
              font-variant-numeric: tabular-nums lining-nums
.pill         inline-flex; gap:6px; padding:4px 10px; radius:99px;
              11px/700; background:#E7ECD9; color:#34513C
.pill.warn    #F6EACD / #785417      .pill.off #E9EAE5 / #535C52
.pill.danger  #FBE5E4 / #9F3030
.dot          7×7 circle #2C9862
.empty        padding:35px; centred; 1px dashed #B8C4B1; radius:18px

.home-mode    padding:20px; background:#F4F3ED; border:1px solid #DDE2D8;
              radius:22px; grid minmax(0,1fr) minmax(0,1.7fr); gap:15px
.home-mode-options  grid repeat(2,minmax(0,1fr)); gap:10px
.home-choice  flex; gap:10px; text-align:left; radius:16px;
              border:1px solid #DCE1D6; background:#fff; padding:14px
.home-selected background:#D6ED94; border-color:#BDCE91
```

## 5. Responsive behaviour (as the prototype has it)

The prototype is desktop-first with `max-width` queries. Our mandate is
mobile-first, so these invert into `min-width` queries over a mobile base.
The values stay.

**≤1000px**
`.g4`→2 cols · `.g3`→2 cols · `.hero-copy` padding 30px ·
`.hero h1` → `clamp(40px,6.8vw,66px)` · header padding 24px · main padding 24px

**≤760px** (`.home-mode`)
single column; padding 14px; `.home-choice` padding 10px, wraps, trailing arrow
hidden, square 30×30, strong 13px, small 10px

**≤650px**
nav hidden, bottom tab bar shown · header 62px, padding 15px ·
main padding `16px 15px 96px` (the 96px clears the tab bar) ·
`.hero` single column, radius 22px, `min-height:0` ·
`.hero-copy` padding 25px gap 15px · `.hero h1` → `clamp(38px,11.8vw,56px)` ·
`.hero p` 14px · `.hero-art` height locked to 145px ·
`.hero-label` 10px from each edge · `.searchbar` margin-top 14px, padding 6px 8px ·
`.section` margin-top 24px · `h2` 22px · `.section-head p` 12px ·
`.g3`→1 · `.g4`→2 · `.g2`→1 · `.card` padding 16px radius 17px ·
footer stacks

**≤360px** `.hero h1` → 36px

Reduced motion is respected throughout (`prefers-reduced-motion`), and hover
affordances are gated behind `@media (hover:hover) and (pointer:fine)`.

---

## 6. Divergences we must make

1. **Inline styles → classes.** All 207. Non-negotiable under our CSP; the
   `home.test.tsx` suite already asserts `container.querySelector('[style]')`
   is null.
2. **Fonts self-hosted.** Manrope and Inter ship as local woff2 under
   `font-src 'self'`. No Google Fonts link.
3. **No `onclick="…"` strings.** React handlers and `next/link`.
4. **Mobile-first queries.** Same breakpoints, inverted, per the PO's
   mobile-first mandate.
5. **The sample data is sample data.** `DB.points`, `DB.membership`,
   `nearbyShops()`, `featuredOffers()` and `ratingLabel()` have no backend
   behind them yet:
   - `rating` is hard-coded `None` in `salons/public.py:105`
   - there are **no** tables for points, rewards, referrals, offers,
     promotions, memberships or queue
   **Decided by the Product Owner, 2026-12-25: ship blocks 4–7 only.**
   Blocks 1, 3 and 8 are out of scope for this pass. Do not render them as
   previews, placeholders or hard-coded values — leave them out entirely and
   bring them back when there is an endpoint behind each:
   - block 3 (featured offers) ← the offers schema, S09-03
   - block 8a (SO REWARDS) ← a points/rewards schema, not yet planned
   - block 8b (ANNUAL PASS) ← a membership schema, not yet planned
   - block 1 (location bar) ← needs the "change location" flow, which is a
     screen of its own, not a home-page block

   Do not let the omission show. Blocks 4–7 must read as a finished page, not
   a page with gaps in it: no empty rails, no stranded whitespace where a
   removed block sat, and §5's spacing values re-checked end to end once the
   four blocks sit next to each other.
6. **`cgControl()`** is prototype plumbing, not product. Drop it.

---

## 7. What S09-04 delivers

**Scope: blocks 4–7 of §2.** Nothing else from §2 ships in this pass.

- `features/marketing/hero.tsx` — block 4: hero + the `heroArt` SVG
- `features/marketing/search-bar.tsx` — block 5
- `features/marketing/categories.tsx` — block 6, `g4` grid
- `features/marketing/nearby.tsx` — block 7, `g3` grid + `salonCard`
- `app/page.tsx` composes the four in that order, keeping the three sign-in
  doors already shipped in `3e1db97`
- all visual primitives consumed from `packages/ui` (S09-01, Priya) — this
  task adds **no** new classes of its own
- existing `home.test.tsx` assertions kept green, including the no-`[style]`
  check and the absent-"new" check

### Endpoints each block needs

Probed against the running API on 2026-12-25. **Do not take these from the
contract doc — two of them are not what it implies.**

| Block | Data | Endpoint | Verified |
|---|---|---|---|
| 4 hero | none — static copy | — | n/a |
| 5 search | submits to the marketplace | existing `/search` route | n/a |
| 6 categories | category list | **none exists** | `/api/v1/categories` → 404 · `/public/categories` → 404 |
| 7 nearby | salon list + distance | `GET /public/salons` — note the prefix is `/public`, **not** `/api/v1` | 200, body `[]` |

**Block 6 is blocked.** The only categories route is
`GET /api/v1/partner/categories`, which is owner-scoped and returns 401
unauthenticated (`app/modules/catalog/router.py:23`). The home page is public,
so it cannot call it. A public read-only `GET /public/categories` has to be
added first — queued as **S09-04a** in `REQUIREMENTS_AND_ASSIGNMENTS.md`.
Build the grid against that contract; do not reach for the partner route and
do not hard-code the five category names.

**Block 7 returns an empty list today.** `GET /public/salons` is healthy but
`[]`, because a branch is only listed when it has a city, ≥1 stylist and ≥1
service in an active category, and the single seeded tenant has 0 branches, 0
services and 0 working-hours rows. The `.empty` state ("No eligible salons
nearby.") is therefore the state you will see on a fresh database — build it
properly, it is not an edge case here.

Block 7's card shows a rating. `rating` is hard-coded `None` in
`salons/public.py:105`, so the rating line has to be omitted per card when it
is null — not rendered as "—" or as zero stars. Same for the availability
pill if the salon has no published working hours (`salon.working_hours` has
0 rows today).

### Deferred, with their blockers

| Block | Needs | Tracked as |
|---|---|---|
| 1 location bar | a "change location" screen | not yet scheduled |
| 3 featured offers | offers schema | S09-03 (Karthik, running) |
| 8a SO REWARDS | points/rewards schema | not yet scheduled |
| 8b ANNUAL PASS | membership schema | not yet scheduled |
