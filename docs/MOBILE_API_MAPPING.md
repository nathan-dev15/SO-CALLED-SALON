# Mobile API mapping

**Status:** Phase 0 audit complete — 2026-12-24
**Audited by:** Team Lead (Arjun), reading `backend/app/` on `development` @ `2b49dac`
**Rule:** nothing below is marked available unless it was read in the repository. Anything
not found is recorded as a gap, not invented.

This document answers one question for every screen the mobile blueprint asks for: **is
there an endpoint for it today?**

---

## 1. How the API expects to be called

| Fact | Value | Where it was read |
|---|---|---|
| Auth scheme | `Authorization: Bearer <token>` | `app/api/access.py:24-30` |
| Session lifetime | **3600 s absolute** | `app/modules/identity/service.py:40` |
| Refresh endpoint | **none exists** | no route matched `refresh` in `app/modules/identity/` |
| Sessions per account | 5 app, 1 admin | `app/modules/identity/service.py:41-42` |
| Caller identity headers | `X-BFF-Key`, `X-Client-IP`, `X-Request-ID` (optional) | `app/api/services.py:139-148` |
| Unknown/absent BFF key | accepted; caller is simply "not a known app" | `app/core/caller.py:44-56` |
| Max token length | 512 bytes | `app/api/access.py:22` |
| Access rule per route | every route declares one role or `public`, default deny | `app/api/access.py` docstring |

### The BFF assumption — the single most important finding

The web app never calls the API from the browser. `frontend/apps/web/lib/backend.ts` is
`server-only`, imports `node:crypto`, `node:net` and `next/headers`, and attaches
`X-BFF-Key` plus a proxy-supplied `X-Client-IP`. **The API was designed to be called by a
trusted server, not by an untrusted device.**

A phone cannot hold a BFF key: anything shipped in the bundle can be extracted. So the app
calls the API with no key, which is accepted — but the rate limiter then buckets by peer IP
rather than by the forwarded client IP. Everyone behind one mobile carrier's NAT shares a
bucket. This needs a decision before Phase 2 (see gap **B4**).

---

## 2. Endpoints that exist and the mobile screens they serve

### Authentication and session — `/api/v1`

| Mobile need | Endpoint | Method | Status |
|---|---|---|---|
| Sign in (customer, owner, stylist) | `/auth/login` | POST | Available |
| Sign out | `/auth/logout` | POST | Available |
| Who am I / restore session | `/session` | GET | Available |
| Customer sign-up | `/customer/register` | POST | Available |
| Verify email | `/auth/email/verify` | POST | Available |
| Resend verification | `/auth/email/resend` | POST | Available |
| Forgot password | `/auth/password/forgot` | POST | Available |
| Reset password | `/auth/password/reset` | POST | Available |
| Staff accept invitation | `/auth/invitations/accept` | POST | Available |
| Keep a session alive | — | — | **Gap B3** |

Salon owners and stylists cannot self-register: a Super Admin creates the salon and an
invitation, the owner accepts it. The mobile app must not offer partner sign-up.

### Customer

| Mobile need | Endpoint | Method | Status |
|---|---|---|---|
| Browse salons | `GET /public/salons` | GET | Available, **see B1/B2** |
| One salon's detail | — | — | **Gap B1** |
| Nearby / location search | — | — | **Gap B5** |
| Slots for a service | `POST /api/v1/booking/availability` | POST | Available |
| Hold a slot | `POST /api/v1/booking/holds` | POST | Available (hold = 120 s fixed) |
| Confirm a booking | `POST /api/v1/booking/confirm` | POST | Available |
| Release a hold | `POST /api/v1/booking/release` | POST | Available |
| Cancel a booking | `POST /api/v1/booking/cancel` | POST | Available |
| Reschedule | — | — | **Gap B6** (cancel + rebook today) |
| My appointments | `GET /api/v1/customer/appointments` | GET | Available |
| Profile read / edit | `GET`/`PATCH /api/v1/customer/profile` | GET/PATCH | Available |
| Delete account | `DELETE /api/v1/account` | DELETE | Available |
| Wallet, referral, offers | — | — | **Gap B8** |
| Live queue | — | — | **Gap B9** |
| Push notifications | — | — | **Gap B7** |

`GET /public/salons` returns **every approved salon with all of its services and stylists
embedded**, with `Cache-Control: public`. There are no query parameters: no page, no city
filter, no search, no sort. Fields are `id, name, city, area, address, phone, description,
rating, services[], stylists[]` (`app/modules/salons/public_schemas.py`). There are **no
coordinates and no image fields**.

### Salon Partner — `/api/v1/partner`

| Mobile need | Endpoint | Method | Status |
|---|---|---|---|
| Salon profile | `/salon` | GET/POST/PATCH | Available |
| **Dashboard figures** | `/dashboard` | GET | **Available** — today's count, next 7 days, month completed / cancelled / no-show, and `month_booked_value` with `currency: "INR"` |
| **Mark an appointment completed or no-show** | `/appointments/{appointment_id}/status` | PATCH | **Available** — `TENANT_ADMIN` only; `completed` and `no_show` are the only accepted values, anything else is 422 |
| **The salon's customers** | `/customers` | GET | **Available** — id, name, email, appointment count, last appointment |
| Today's bookings | `/appointments` | GET | Available |
| Calendar | `/calendar` | GET | Available |
| Per-stylist calendar | `/stylist-calendar` | GET | Available |
| Opening hours | `/working-hours` | GET/POST/PATCH | Available |
| Holidays / closures | `/holidays` | GET/POST/PATCH | Available |
| Stylists | `/stylists` | GET/POST/PATCH | Available |
| Invite a stylist | `/stylists/{stylist_id}/invite` | POST | Available |
| Services | `/services` | GET/POST/PATCH | Available |
| Categories | `/categories` | GET/POST/PATCH | Available |
| Subscription / plan | billing partner router | GET | Available |
| Delete salon account | `DELETE /api/v1/partner/account` | DELETE | Available |
| Queue / walk-ins | — | — | **Gap B9** |
| Offers and promotions | — | — | **Gap B8** |
| Earnings summary | `/dashboard` (partly) | GET | **Mostly available** — see gap B10 |

### Stylist — `/api/v1/stylist`

| Mobile need | Endpoint | Method | Status |
|---|---|---|---|
| **My dashboard** | `/dashboard` | GET | **Available** — today's count and the next 7 days |
| My appointments | `/appointments` | GET | Available |
| My calendar | `/calendar` | GET | Available |
| My availability | `/availability` | GET/POST/PATCH | Available |
| My profile | `/profile` | GET/POST/PATCH | Available |
| Delete my account | `DELETE /api/v1/stylist/account` | DELETE | Available |

### Platform admin — `/api/v1/admin`

Tenants, users, audit, reports, settings, branches and billing exist. **Out of scope for
mobile v1**; the admin app stays on the web.

---

> **Correction, 2026-12-24.** The first pass of this audit extracted routes one module file at
> a time and skipped `app/modules/booking/dashboard_router.py`, so it under-reported the
> partner side. Deepak found it while planning the work split. Three endpoints were added
> above — `GET /partner/dashboard`, `PATCH /partner/appointments/{id}/status` and
> `GET /partner/customers` — along with `GET /stylist/dashboard`, and gap B10 was downgraded
> as a result. `GET /api/v1/admin/dashboard` also exists and stays out of mobile scope. The
> mistake is recorded rather than quietly fixed: a route list built by pattern-matching file
> by file can miss a whole file, and this is the document everything else rests on.

## 3. Gaps — backend work the mobile app cannot do for itself

Ordered by what blocks the most screens. B1–B4 are small; B5–B10 are features that do not
exist at all.

| # | Gap | Blocks | Why mobile cannot solve it alone | Size |
|---|---|---|---|---|
| **B1** | No `GET /public/salons/{id}` | Salon detail | The app would download every salon to show one | Small |
| **B2** | `GET /public/salons` has no paging, filter or search | Discovery, search, city filter | The whole catalogue crosses the network on every cold open; it only gets worse as salons are added | Small |
| **B3** | No session refresh; 3600 s absolute | Every signed-in screen | A phone session dies after an hour mid-use. The web accepts this; an app cannot | Small |
| **B4** | Rate limiting assumes a trusted proxy forwards `X-Client-IP` | Every call from a device | A device cannot hold the BFF key, so users share a per-IP bucket behind carrier NAT | Small, needs security review |
| **B5** | No coordinates in the public contract | Nearby salons, map, distance sort | `salons.location` is `geography(Point,4326)` but **nullable** and never exposed. Needs a radius endpoint *and* a data backfill | Medium |
| **B6** | No reschedule route | Reschedule | Only cancel + rebook exists | Medium |
| **B7** | No device-token endpoint | All push notifications | Tokens must be stored against an account server-side | Medium |
| **B8** | No wallet, referral or offers module | Wallet, points, referrals, promotions | Nothing in `app/modules/` touches these | Large |
| **B9** | No queue or walk-in module | Live queue (customer and partner) | Nothing in `app/modules/` touches these | Large |
| **B10** | No earnings *history*; the dashboard covers this month only | A revenue trend, or a per-stylist or per-service breakdown | `GET /api/v1/partner/dashboard` already returns the current month's booked value in INR, so only longer ranges and breakdowns are missing | Small–Medium |

Verified absent by searching `backend/app/` for each term: `wallet`, `referral`,
`walk_in`, `device_token`, `push`, `image`, `photo`, `latitude`, `longitude`. The only
matches for `queue` and `notification` are the **email outbox** and mail templates, not
salon queues or push.

### No images anywhere

There is no image, photo or avatar field in any schema, and no upload endpoint. Salon
photos, service pictures and stylist avatars in the blueprint have **no data source**.
Mobile v1 must be designed to look finished without photography, or an upload and storage
decision has to be made first (which is also the first thing in this project that would
cost money every month).

---

## 4. What can be reused from the web monorepo

The blueprint assumes shared packages. In this repository that is only partly true.

| Asset | Reusable on mobile? | Why |
|---|---|---|
| `packages/ui` | **No** | React DOM components plus a CSP helper; `react-dom` is a dependency |
| `apps/web/lib/backend.ts` | **No** | `server-only`, uses `node:crypto`, `node:net`, `next/headers` |
| `apps/web/features/*/repository.ts` | **No** | Import `next/*` |
| `apps/web/features/*/model.ts` | **Yes** | Plain Zod schemas, no Next imports — the real reuse surface |
| Tailwind theme / `globals.css` | **No**, but as reference | Tailwind utilities do not apply to React Native |
| Brand tokens (obsidian / lime / ivory) | **Yes**, as values | Must be re-expressed as a native theme object |

So "reuse the API client" is not available: mobile needs **its own typed client**. The
honest shared surface is the Zod schemas, and they would first have to be lifted out of
`apps/web/features/*` into a package both apps can import. That is a web refactor with its
own regression risk, and it should not be attempted before the 25 Dec release.

---

## 5. Open questions for the backend owner (Vikram)

1. B3 — add `POST /auth/session/refresh`, lengthen mobile sessions, or accept hourly re-login?
2. B4 — how should an untrusted device be rate-limited: per device id, per session, or trusted peer IP?
3. B1/B2 — confirm the shape of a paged `GET /public/salons` and a single-salon route before any mobile screen is built against it. **Follow the convention that already exists**: `app/core/paging.py` gives `limit` (default 50, between 1 and 100) and an opaque base64 `cursor`, used by the management lists. Two paging styles in one API would be a defect.
4. Does the booking hold need to be longer than 120 s on a phone, where a user may lose signal mid-flow?
