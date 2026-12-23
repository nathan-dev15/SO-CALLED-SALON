# API parity: frontend, mock backend and the real API

Written 2026-12-24 on branch `test/S6-api-contract-parity` (from `origin/development` at `5c3a9b3`).
Every statement below was checked against the code of that branch. Nothing was run against a
database, a deployed server or a browser. Section 11 lists what was not verified.

Severity: HIGH = a released screen or flow fails on the real API; MEDIUM = degraded behaviour;
LOW and INFO = edge cases, worth knowing.

## 1. Verdict

The two frontends make 83 distinct method and path calls (61 in web, 22 in admin; session, login
and logout are in both). 74 exist in the real OpenAPI with the right method and 9 do not exist.
No call has the wrong method. Past the route list, the response-field check found two screens that
fail with data the real backend sends.

| # | Severity | What fails on the real API | Why the e2e suite is green |
|---|----------|----------------------------|----------------------------|
| F1 | HIGH | Owner "Appointments" screen shows "Service unavailable or invalid response" as soon as the salon has one appointment | The mock answers `{rows: []}`; the adapter test fixture has no `services` |
| F2 | HIGH | Owner "Customers" screen fails as a whole once one customer who deleted their account has an appointment there | The mock never sends a customer with a null email |
| F3 | HIGH if in release scope | Stylist day off: 6 routes do not exist; both screens are hidden on the real backend | The mock serves the 6 routes and grants the permissions |
| F4 | MEDIUM | Super Admin "Global categories": 3 routes do not exist; the nav item is shown and the page is an error banner | The mock's catch-all answers 200 |
| F5 | MEDIUM | Calendars and lists ignore `from`, `days`, `limit` and `cursor`: unbounded answers; owner customers beyond the first 50 cannot be reached | The mock answers empty lists |
| F6 | LOW/MEDIUM | Booking: hold has no `stylist_name`/`services`; appointment has no `end`/`stylist_id`; `reschedule_id` is ignored by availability | The mock sends the fields the real API omits |
| F7 | LOW/MEDIUM | Admin plan form takes free text for `billing_interval`; the API accepts only `monthly` or `yearly` | The mock accepts any value and seeds `month` |

F1 to F4 are for the Product Owner to decide before release (section 12). I changed no application
code; each finding gives the file and line.

## 2. How this was checked

- Routes: the live app (`create_app` in the test environment, no database): 77 operations on 52
  paths, including two health operations.
- Frontend calls: every `backend(...)` call site in `frontend/apps/web` and `frontend/apps/admin`.
  Paths are never written in the source; each call names an environment variable whose default is in
  `frontend/apps/web/.env.example` or `frontend/apps/admin/.env.example`. There are no BFF route
  handlers (no `route.ts` in either app), `frontend/packages/ui` makes no backend call, and the only
  `fetch(` is in `apps/*/lib/backend.ts`.
- Guard: `backend/tests/unit/test_api_contract.py` compares `docs/API_CONTRACT.md` with the app in
  both directions, checks the roles, and checks that every path in the two `.env.example` files
  exists. It is green because `KNOWN_GAPS` lists the 9 operations of F3 and F4, each with a reason.
  Emptying `KNOWN_GAPS` makes it fail with the 9 operations named; an entry that becomes implemented
  fails the test too, so the list can only shrink.
- Response fields: a throwaway harness (not committed) called the real FastAPI routes with the data
  layer replaced by fake rows in the Python types SQL returns (Decimal, timezone-aware datetime,
  date, list for `array_agg`, None for NULL). The JSON it saved was fed through the real frontend
  code (`readModule`, `validateToken`, `signIn`, `registerCustomer`, `getMarketplace` and the booking
  actions) with the repository's own vitest and `test/stub-backend.ts`: 33 web and 10 admin cases.
  The real session of each role was used, so the permission check was the real one too.

## 3. Routes the frontend calls and the API does not have

| Method | Path | Frontend | What a user sees on the real API | Mock |
|--------|------|----------|----------------------------------|------|
| GET | `/api/v1/stylist/day-off` | `features/management/day-off.ts` `listDayOff` | Screen hidden (permission not granted); direct URL is a 404 page | Served |
| POST | `/api/v1/stylist/day-off` | `addDayOff`, body `{date, note}` | as above | Served |
| DELETE | `/api/v1/stylist/day-off/{id}` | `removeDayOff` | as above | Served |
| GET | `/api/v1/partner/stylists/{id}/day-off` | `listDayOff` (owner, one stylist) | as above | Served |
| POST | `/api/v1/partner/stylists/{id}/day-off` | `addDayOff` | as above | Served |
| DELETE | `/api/v1/partner/stylists/{id}/day-off/{id}` | `removeDayOff` | as above | Served |
| GET | `/api/v1/admin/categories` | admin `readModule` (`SUPER_ADMIN_CATEGORIES_PATH`) | Nav item shown; page says "Service unavailable or invalid response. No live data displayed." | Catch-all, 200 |
| POST | `/api/v1/admin/categories` | admin `saveModule` | The form is not shown (no data loaded), so it is not reachable | Catch-all, 200 |
| PATCH | `/api/v1/admin/categories` | admin `saveModule` | as above | Catch-all, 200 |

### F3 Stylist day off (HIGH if it is in the release scope)

- Released in the frontend: `frontend/apps/web/features/management/config.ts:317-318` lists
  `stylist-day-off` (owner) and `day-off` (stylist); pages `app/stylist/day-off` and
  `app/partner/stylist-day-off`; client `features/management/day-off.ts`.
- Backend has only the table and the booking filter: `backend/app/db/models/salon.py:282`
  (`StylistDayOff`), `backend/app/db/days_off.py:33` (`is_day_off`), migration 0009. There is no
  router, in no branch (`git log --all -S"stylist/day-off" -- backend` is empty).
- `backend/app/core/permissions.py:26-60` grants neither `tenant_admin.stylist-day-off.*` nor
  `stylist.day-off.*`. Verified with the real sessions: the only two released screens whose
  permission is missing are `TENANT_ADMIN stylist-day-off` and `STYLIST day-off`. The screens are
  therefore hidden, not broken: `authorize()` ends in `notFound()` (`repository.ts:27`).
- Contract for the missing routes: `docs/sprints/sprint-04/DAY_OFF_API.md`. The frontend also reads
  error codes `day_off_has_bookings` (with `upcoming_bookings`) and `day_off_exists` that no backend
  code emits yet.
- The e2e test `frontend/e2e/day-off.spec.ts` passes only because the mock serves the routes
  (`mock-backend.mjs:146-177`) and grants the permissions (`:118-126`).

### F4 Super Admin "Global categories" (MEDIUM)

- Released: `frontend/apps/admin/features/management/config.ts:122` lists `categories`.
- Permissions are granted: `backend/app/core/permissions.py:56` and `:63`
  (`super_admin.categories.read` and `.write`), so the nav item is shown.
- No router: the owner stub says "The global list belongs to the Super Admin (design 7.4)"
  (`backend/app/modules/catalog/router.py:29`). `docs/sprints/sprint-06/SPRINT_PLAN.md:28` says it
  has been editable since Sprint 3: it has not.
- Effect: the page is an error banner. Nothing breaks elsewhere. The marketplace list and the owner
  service form use the five seeded categories, so no data depends on this screen.

## 4. Screens that fail on real response data

Both reproduced with real FastAPI output through the real `readModule`.

### F1 Owner Appointments (HIGH)

- Backend: `GET /api/v1/partner/appointments` returns a bare array of `OwnerAppointmentRow`
  (`backend/app/modules/booking/owner_schemas.py:10-20`), among them `services: list[str]`
  (`:20`) and `customer_email: str | None` (`:19`). Route: `owner_router.py:38`.
- Frontend: `features/management/adapt.ts:46-52` moves every field into `values`, arrays included;
  `repository.ts:3` allows only string, number, boolean or null in `values`.
- Result: `rows.0.values.services: invalid_union`, so `readModule` returns null and the page shows
  "Service unavailable or invalid response. No live data displayed." An empty list works, a list
  with one appointment does not. The stylist adapter already joins `services` into a string
  (`adapt-stylist.ts`); the owner adapter does not.
- Fix (not made, frontend file): join `services` in the owner branch of `adapt.ts`, as the stylist
  adapter does. Add `services` to the fixture in `adapt.test.ts`, which now omits it.

### F2 Owner Customers (HIGH)

- Backend: `CustomerRow.email: str | None` (`dashboard_schemas.py:40`). A customer who deletes the
  account is anonymised with `email=None` and their appointments stay
  (`backend/app/modules/account/repository.py:47`). The owner may read `identity.users` for the
  customers of the salon (migration `0008_booking_access.py`, rule 3).
- Frontend: the `customers` screen declares column `email` as text (`config.ts:172-`), which
  `valueSchema` turns into `z.string()` (`repository.ts:7-14`); `parseData` checks every row, so
  one null email fails the whole list: `email: invalid_type, expected string, received null`.
- Fix (not made): `email ?? ''` in the owner adapter, or the backend sends `""`.
- Same anonymised customer on the Appointments screen sends `customer_email: null`, which the
  scalar check accepts; F1 stops that screen first.

## 5. Other mismatches

| # | Severity | Finding | Evidence |
|---|----------|---------|----------|
| F5a | MEDIUM | `from` and `days=7` are sent for the three calendars; no backend route has them. Each returns every appointment of the salon or stylist, with no `WHERE` on the date and no `LIMIT`, so the answer grows without bound; the frontend cuts one week client-side | `owner_router.py:68,85,144`; `owner_repository.py` SQL; `page.tsx` sends `{from, days:'7'}` |
| F5b | MEDIUM | `/partner/customers` takes `limit` (1 to 200) and `offset`; the frontend sends `limit=50` and, for a next page, `cursor`. The answer is a bare array with no `next_cursor`, so the "Next page" link never appears and customers 51 and later are unreachable | `dashboard_router.py:72`, `adapt.ts:46` |
| F5c | LOW | `limit` is ignored by single-record and unpaged routes (`/partner/salon`, `/partner/subscriptions`, `/partner/dashboard`, `/partner/appointments`, `/stylist/{dashboard,appointments,calendar,profile}`, `/admin/{plans,subscriptions,reports,settings,dashboard}`). Unknown query names never cause a 422, so nothing fails | FastAPI ignores undeclared query names |
| F6a | LOW/MEDIUM | `HoldResponse` has `id, expires_at, total, currency` only (`booking/schemas.py:42`). The "3. Review reservation" panel reads `hold.stylist_name` and `hold.services` (`wizard.tsx`, `AppointmentDetails`) and shows neither | Real hold answer through `createHold`: `stylist_name` and `services` are null |
| F6b | LOW/MEDIUM | `AppointmentResponse` has no `end` and no `stylist_id` (`booking/schemas.py:59-69`). The reschedule wizard starts its stylist select from `current?.stylist_id ?? ''` (`wizard.tsx:4`), so a reschedule always starts with "Any stylist" | Real confirm answer through `confirmHold`: `end` and `stylist_id` absent |
| F6c | LOW | The frontend sends `reschedule_id` to `/booking/availability`, to leave the appointment's own time free. `AvailabilityRequest` has no such field (`schemas.py:14`) and silently drops it. `/booking/holds` does use it | `schemas.py:14-19` |
| F7 | LOW/MEDIUM | Admin plan form: `billing_interval` is free text (`apps/admin/features/management/config.ts`, plans), the API accepts `Literal["monthly","yearly"]` (`billing/schemas.py:13`). "month" (the mock's seed value and the unit-test value) is a 422, shown as "Request rejected by backend." Admin settings accept 1 to 60 and 1 to 20; the form checks only "positive whole number" | `billing/schemas.py:13-21`, `admin/schemas.py` |
| F8 | INFO | Error codes: the frontend text table knows `own_booking_overlap` and `email_change_not_supported`, which the backend never emits (BOOKING_API_PREP.md lists the first). A changed email is a plain 422 and shows the generic 422 text. The backend emits `reschedule_conflict`, unknown to the frontend (falls back to the 409 text) | `features/booking/errors.ts`; `customer/service.py:164`; `booking/service.py:575` |
| F9 | INFO | `TENANT_ADMIN_STAFF_PATH=/api/v1/partner/staff` (`frontend/apps/web/.env.example:39`) names a route that does not exist. Nothing reads it (the staff screen was removed in Sprint 1; `app/partner/staff/page.tsx` renders a 404). The contract test lists it in `UNUSED_FRONTEND_PATHS` | grep: one hit |
| F10 | INFO | Registration: `registerCustomer` checks the password with `z.string().min(12).max(128)`, which counts UTF-16 units; the backend counts characters. A password of 6 emoji passes the form and is a 422. The reset form counts characters correctly (`account-actions.ts`) | `booking/actions.ts:13` |
| F11 | INFO | The marketplace accepts only five category names (`marketplace/model.ts`). The API sends any active category. A sixth category, once the admin screen exists, would hide every salon that has a service in it (the record is skipped and logged) | `public_repository.py` joins `Category` |
| F12 | INFO | `PATCH /partner/appointments/{id}/status` answers 409 for an unknown appointment, not 404 (QA D-7); the frontend text for 409 fits both | `dashboard_router.py` |

## 6. Query names and path parameters

| Query | Sent by | Accepted by | Effect |
|-------|---------|-------------|--------|
| `limit=50` | every list read (web and admin) | `page()` on `/partner/{branches,categories,services,stylists,working-hours,holidays}`, `/stylist/availability`, `/admin/{tenants,users,audit}` (1 to 100); `/partner/customers` (1 to 200) | Works |
| `cursor` | "Next page" link, from `next_cursor` | `page()` routes only | Works there; ignored by customers (F5b) |
| `from`, `days=7` | the three calendars | nothing | Ignored (F5a) |
| `stylist_id` | never | `/partner/stylist-calendar` | Unused |
| `offset` | never | `/partner/customers` | Unused |

Path parameters the frontend builds: `/partner/stylists/{id}/invite`, `/partner/appointments/{id}/status`,
`/admin/tenants/{id}/status`, `/admin/tenants/{id}/invite` (the backend names them `stylist_id`,
`appointment_id`, `tenant_id`; the names do not matter). The frontend accepts ids matching
`[A-Za-z0-9_-]{1,64}` or a GUID; the backend types them as UUID, so a crafted non-UUID id is a 422.
Real ids are UUIDs, so this cannot happen in normal use.

## 7. Every call the frontends make, against the real OpenAPI

Present means the same method and path exist. "Sends" is the body or query of the call.
The 9 missing calls are in section 3.

### Web (`frontend/apps/web`)

| Method | Path | Caller | Sends | Status |
|--------|------|--------|-------|--------|
| GET | `/api/v1/session` | `lib/session.ts` | Bearer | present |
| POST | `/api/v1/auth/login` | `lib/actions.ts` | `{email,password,otp?,role}` | present |
| POST | `/api/v1/auth/logout` | `lib/actions.ts` | Bearer | present (204) |
| POST | `/api/v1/auth/password/forgot` | `lib/account-actions.ts` | `{email}` | present (202) |
| POST | `/api/v1/auth/password/reset` | `lib/account-actions.ts` | `{token,password}` | present (204) |
| POST | `/api/v1/auth/invitations/accept` | `lib/account-actions.ts` | `{token,password}` | present (204) |
| POST | `/api/v1/auth/email/verify` | `lib/account-actions.ts` | `{token}` | present (204) |
| POST | `/api/v1/auth/email/resend` | `lib/account-actions.ts` | `{email}` | present (202) |
| GET | `/public/salons` | `marketplace/repository.ts` | no query | present |
| POST | `/api/v1/booking/availability` | `booking/actions.ts` | `{salon_id,service_ids,stylist_id?,date,reschedule_id?}` | present (F6c) |
| POST | `/api/v1/booking/holds` | `booking/actions.ts` | `{...,slot_id,request_id,reschedule_id?}` | present |
| POST | `/api/v1/booking/confirm` | `booking/actions.ts` | `{hold_id,request_id}` | present |
| POST | `/api/v1/booking/release` | `booking/actions.ts` | `{hold_id}` | present |
| POST | `/api/v1/booking/cancel` | `booking/actions.ts` | `{appointment_id}` | present |
| GET | `/api/v1/customer/appointments` | `app/account/appointments/page.tsx` | none | present |
| GET | `/api/v1/customer/profile` | `app/account/profile/page.tsx` | none | present |
| PATCH | `/api/v1/customer/profile` | `booking/actions.ts` | `{name,email,phone}` | present |
| POST | `/api/v1/customer/register` | `booking/actions.ts` | `{name,email,phone,password}` | present (202) |
| DELETE | `/api/v1/account` | `account/delete-account.ts` | `{confirm:true,password}` | present (204) |
| DELETE | `/api/v1/partner/account` | `account/delete-account.ts` | same | present (204) |
| DELETE | `/api/v1/stylist/account` | `account/delete-account.ts` | same | present (204) |
| GET | `/api/v1/partner/dashboard` | `readModule` | `limit=50` | present |
| GET, PATCH | `/api/v1/partner/salon` | `readModule`, `saveModule` | `{id,values}` | present |
| GET, POST, PATCH | `/api/v1/partner/branches` | same | `{values}`, `{id,values}` | present |
| GET | `/api/v1/partner/categories` | `readModule` | `limit`, `cursor` | present (POST and PATCH answer 403; the screen is read-only) |
| GET, POST, PATCH | `/api/v1/partner/services` | same | | present |
| GET, POST, PATCH | `/api/v1/partner/stylists` | same, `deactivate` | `{values:{name,email}}`, `{id,values:{status:'disabled'}}` | present |
| POST | `/api/v1/partner/stylists/{id}/invite` | `resendInvitation` | none | present (202) |
| GET, POST, PATCH | `/api/v1/partner/working-hours` | same | | present |
| GET, POST, PATCH | `/api/v1/partner/holidays` | same | | present |
| GET | `/api/v1/partner/customers` | `readModule` | `limit`, `cursor` | present (F2, F5b) |
| GET | `/api/v1/partner/subscriptions` | `readModule`, `salonSuspended` | `limit` | present |
| GET | `/api/v1/partner/appointments` | `readModule` | `limit`, `cursor` | present (F1) |
| PATCH | `/api/v1/partner/appointments/{id}/status` | `updateAppointmentStatus` | `{status}` | present |
| GET | `/api/v1/partner/calendar` | `readModule` | `from`, `days=7` | present (F5a) |
| GET | `/api/v1/partner/stylist-calendar` | `readModule` | `from`, `days=7` | present (F5a) |
| GET | `/api/v1/stylist/dashboard`, `/appointments`, `/calendar`, `/profile` | `readModule` | `limit` or `from`,`days` | present |
| GET, POST, PATCH | `/api/v1/stylist/availability` | same | | present |
| PATCH | `/api/v1/stylist/profile` | `saveModule` | `{id,values}` | present |

### Admin (`frontend/apps/admin`)

| Method | Path | Caller | Sends | Status |
|--------|------|--------|-------|--------|
| GET | `/api/v1/session` | `lib/session.ts` | Bearer | present |
| POST | `/api/v1/auth/login` | `lib/actions.ts` | `{email,password,otp (6 digits),role}` | present |
| POST | `/api/v1/auth/logout` | `lib/actions.ts` | Bearer | present |
| GET | `/api/v1/admin/dashboard`, `/users`, `/audit`, `/reports`, `/settings` | `readModule` | `limit` | present |
| PATCH | `/api/v1/admin/settings` | `saveModule` | `{id:'platform',values}` | present |
| GET, POST, PATCH | `/api/v1/admin/tenants` | `readModule`, `salons/actions.ts` | `{values}`, `{id,values}` | present |
| PATCH | `/api/v1/admin/tenants/{id}/status` | `changeStatus` | `{status}` | present |
| POST | `/api/v1/admin/tenants/{id}/invite` | `resendInvitation` | none | present |
| GET, POST, PATCH | `/api/v1/admin/plans` | `readModule`, `saveModule` | `{values}`, `{id,values}` | present (F7) |
| GET, POST | `/api/v1/admin/subscriptions` | `readModule`, `saveModule` | `{values:{tenant_id,plan_id}}` | present |
| GET, POST, PATCH | `/api/v1/admin/categories` | `readModule`, `saveModule` | | MISSING (F4) |

Real operations the frontends never call: `POST` and `PATCH /api/v1/partner/categories` (always 403),
`POST /api/v1/partner/salon` (always 409), `POST /api/v1/stylist/profile` (stub), and the two
`/health/*` routes.

## 8. The mock backend (`frontend/e2e/mock-backend.mjs`)

### 8.1 What it serves, against the real API

| Method | Path | Real API | Note |
|--------|------|----------|------|
| any | `/public/salons` | present (GET) | answers any method |
| POST | `/api/v1/auth/login` | present | |
| POST | `/api/v1/auth/password/forgot`, `/email/verify`, `/email/resend`, `/password/reset`, `/invitations/accept` | present | |
| GET | `/api/v1/session` | present | grants permissions for `staff`, `stylist-day-off`, `day-off` (F3) |
| POST | `/api/v1/auth/logout` | present | answers 200, the API answers 204 |
| POST | `/api/v1/booking/availability`, `/holds`, `/release` | present | any method; hold adds `stylist_name`, `services` |
| POST | `/api/v1/booking/cancel` | present | always 422 `cancel_window_closed` |
| GET | `/api/v1/customer/appointments` | present | rows have `end`, `stylist_id` |
| any | `/api/v1/customer/profile` | present (GET, PATCH) | |
| GET, POST, DELETE | `/api/v1/stylist/day-off`, `/api/v1/stylist/day-off/{id}` | MISSING | mock only |
| GET, POST, DELETE | `/api/v1/partner/stylists/{id}/day-off`, `.../day-off/{id}` | MISSING | mock only |
| GET, PATCH | `/api/v1/partner/stylists` | present | PATCH only for `status: disabled` |
| POST | `/api/v1/partner/stylists/{id}/invite` | present | |
| GET | `/api/v1/partner/subscriptions` | present | |
| GET, PATCH | `/api/v1/admin/settings` | present | |
| GET, POST | `/api/v1/admin/subscriptions` | present | |
| GET | `/api/v1/admin/reports` | present | |
| GET, POST, PATCH | `/api/v1/admin/tenants` | present | |
| PATCH | `/api/v1/admin/tenants/{id}/status` | present | |
| POST | `/api/v1/admin/tenants/{id}/invite` | present | |
| GET | `/__health`, `/__requests` | not API | test only |
| any | every other path under `/api/v1/partner/`, `/stylist/`, `/admin/` | see 8.2 | catch-all |

No method mismatch: the mock never serves a path with a method the API lacks, because it mostly
ignores the method.

### 8.2 Where the mock differs from the real API (why e2e stays green)

1. Catch-all (`mock-backend.mjs:263-276`): any path under the three prefixes answers 200 (`{rows: []}`
   for GET, `{}` otherwise). A renamed or missing route cannot fail a test. This is how
   `/api/v1/admin/categories` (F4) passes.
2. Permissions (`:118-126`): the session grants read and write on every screen in `screens[role]`,
   including `staff`, `stylist-day-off` and `day-off`, which the real session does not (F3).
3. Day-off routes (`:146-177`) are served; the real API has none.
4. `POST /api/v1/booking/confirm` is not served: it falls to a 404 (`:252`). The last step of a booking
   is never run in e2e. `POST /api/v1/customer/register` is not served: without a token it is a 401
   (`:235`), and `customer-forms.spec.ts` tests only the failed registration.
5. Cancel always answers 422 (`:249`); the success answer is never run.
6. Hold answers `stylist_name` and `services` (`:246`); the appointment list answers `end` and
   `stylist_id` (`:109`). The real API sends none of the four (F6).
7. Lists for the owner and stylist screens are `{rows: []}` objects, never the bare arrays the real
   API sends, and the calendars never return `events` (the response has no such key, so the screen
   shows its error text). The array branches of `adapt.ts` and `adapt-stylist.ts` therefore run only
   in unit tests, whose fixtures omit `services`, `currency` and `customer_email` (F1, F2).
8. Account deletion: `DELETE /api/v1/partner/account` and `/stylist/account` answer 200 and
   `DELETE /api/v1/account` a 403, while the frontend counts only 204 as success. The success path is
   never run.
9. Plans: the seed row uses `billing_interval: 'month'`, which the real API refuses (F7).

## 9. The five flows, field by field

All "verified" lines mean: the real FastAPI output went through the real frontend code and was
accepted (or, where stated, rejected).

### 9.1 Session, `GET /api/v1/session`

| Field | Frontend (`lib/session.ts:7`, admin the same) | Backend `SessionInfo` | Result |
|-------|------|------|--------|
| `role` | required enum of four | `Role`, same four strings | match |
| `permissions` | `string[]`, default `[]` | always sent, sorted; `[]` for a customer | match |
| `display_name` | optional string | left out when empty (`response_model_exclude_none`, `identity/router.py:98`) | match |
| `mfa_verified` | optional boolean | only for SUPER_ADMIN, otherwise left out | match |

Verified for four roles and for a customer without a name. The admin app requires
`mfa_verified === true` after sign-in; a SUPER_ADMIN session carries it.

### 9.2 Registration and login

| Call | Frontend | Backend | Result |
|------|----------|---------|--------|
| login request | `{email (<=254), password (1-256), otp? (<=12), role}` | `LoginRequest`, `extra=forbid`, same limits | match |
| login answer | `{access_token: string 1-3800, expires_in: int 1-86400}` | `Token {access_token, expires_in}`; token is 43 characters; `SESSION_SECONDS = 3600` | match; `signIn` set the cookie and redirected for CUSTOMER, TENANT_ADMIN, STYLIST |
| register request | `{name, email, phone (<=30, may be ""), password (12-128)}` | `RegisterRequest`, `extra=forbid`; phone default `""` | match (F10 for the length count) |
| register answer | 202, `{accepted: literal true}` | `Accepted {accepted: true}`, 202 | match |
| profile | `{name, email, phone}` both ways | `Profile` (phone `""`, never null); PATCH refuses a changed email with 422 | match (F8 for the error text) |
| reset, accept, verify, resend | `{token,password}`, `{token}`, `{email}`; 422 with `error.code = invalid_link` | same bodies; `invalid_link` raised in `password_reset.py:23` and `customer/service.py:116` | match |

### 9.3 Salon list, `GET /public/salons`

No query. Search, city, category and sort are applied in the frontend (`filterSalons`) over the whole list; the
backend caches the list for 60 seconds.

| Field | Frontend `salonSchema` | Backend `PublicSalon` | Result |
|-------|------|------|--------|
| `id` | string `[A-Za-z0-9_-]+` | branch UUID | match |
| `name`, `city`, `area`, `description` | string | string, never null (`area` may be `""`) | match |
| `address`, `phone` | optional string, any failure becomes undefined | string, never null | match |
| `rating` | number 0-5 or null, key required | `float \| None`, always sent, `null` today | match |
| `services[]` | `{id, name, category (one of 5), price number >= 0, minutes number > 0}` | `PublicService`; `price` is a float, `minutes` an int | match (F11) |
| `stylists[]` | `{id, name, specialty, bio}` | `PublicStylist`, same | match |

Verified with `getMarketplace`: every record accepted, `error: false`.

### 9.4 Booking

| Call | Frontend sends | Backend accepts | Frontend reads | Backend sends | Result |
|------|----------------|-----------------|----------------|---------------|--------|
| availability | `salon_id, service_ids (1-20), stylist_id?, date, reschedule_id?` | `AvailabilityRequest` (no `reschedule_id`) | list of `{id, start, end}`, ISO with offset | `SlotResponse`, UTC with `Z` | match (F6c) |
| hold | the above plus `slot_id, request_id (uuid)` | `HoldRequest` | `{id, expires_at, total (coerced number), currency 'INR', stylist_name?, services?}` | `{id, expires_at, total "500.50" (string), currency}` | match; two optional fields never sent (F6a) |
| confirm | `{hold_id, request_id}` | `ConfirmRequest` | appointment | `AppointmentResponse` | match; `end`, `stylist_id` never sent (F6b) |
| release | `{hold_id}` | `ReleaseRequest` | `{released: boolean}` | `ReleaseResponse` | match |
| cancel | `{appointment_id}` | `CancelRequest` | appointment | `AppointmentResponse` | match |
| list | none | | array of appointment | `list[AppointmentResponse]` | match |

`total` is a JSON string (a Decimal); the frontend coerces it (`z.coerce.number()`), verified as 500.5.
Error codes the backend emits that the frontend knows: `slot_unavailable, hold_expired,
hold_not_active, salon_not_bookable, request_id_reused, cancel_window_closed, not_cancellable,
reschedule_not_allowed`; see F8 for the others. The release leak recorded in
`features/booking/live-backend.test.ts` is fixed on this branch
(`backend/app/modules/booking/repository.py:663`).

### 9.5 Owner dashboard and the owner screens

Dashboard: `OwnerDashboard` is a flat object (`today_count, next_7_days_count, month_completed,
month_cancelled, month_no_show, month_booked_value` as a decimal string, `currency`). `adapt.ts:38`
maps the six keys to labelled tiles and ignores `currency`. Verified: six tiles, the revenue tile
shows `12850.50`.

| Screen | Columns the frontend requires | Backend values | Result |
|--------|-------------------------------|----------------|--------|
| salon, branches | `name, address, phone` strings | strings, never null (columns default `''`) | match |
| categories | `name, description` | strings | match |
| services | `name`, `price` number, `duration_minutes` number, `category` string or null | `float(price)`, int, `category or ""` | match |
| stylists | `name, email`, `status` in invited, active, disabled | derived from membership and `active` | match |
| working-hours, availability | `day`, `start`, `end` as `HH:MM` | weekday name; `clock()` gives `00:00` to `23:59` | match |
| holidays | `name`, `date` as `YYYY-MM-DD` | `isoformat()` | match |
| profile | `name, phone` | strings | match |
| subscriptions | tiles from `plan_name, price, billing_interval, subscription_status` | strings | match; a 404 is read as empty |
| owner calendar, owner stylist-calendar, stylist calendar | events `{id, title, start, end, stylist_id, stylist_name, status}` | `starts_at`, `ends_at` renamed by the adapter; the stylist adapter fills `stylist_id` and `stylist_name` with `''` | match |
| stylist appointments | `starts_at, ends_at, status, customer_first_name, services` (text) | adapter joins the array | match |
| appointments (owner) | `starts_at, ends_at, status, stylist_name, customer_name, total` (text) | adds `id, currency, customer_email, services[]` | MISMATCH (F1) |
| customers (owner) | `name`, `email` (text), `appointment_count` number, `last_appointment_at` text | `email` may be null | MISMATCH for a null email (F2) |

Admin screens (dashboard, tenants, users, plans, subscriptions, audit, reports, settings): every
answer is accepted by the admin `readModule`, whose only value check is "string, number, boolean or
null" (the backend `Row` type cannot hold anything else). The `reports` adapter builds three totals
from `revenue` (a string), `bookings`, `new_salons`; verified.

## 10. Permissions

Compared the `permission` and `writePermission` names of every released screen with the permissions
the real sessions carry (`backend/app/core/permissions.py`):

| Role | Released screens | Granted | Missing |
|------|------------------|---------|---------|
| TENANT_ADMIN | 14 | 13 | `stylist-day-off` (F3) |
| STYLIST | 6 | 5 | `day-off` (F3) |
| SUPER_ADMIN | 9 | 9 | none (but `categories` has no route, F4) |

The mock grants all of them (8.2, item 2).

## 11. Not verified

- Nothing ran against PostgreSQL. The fake rows are my reading of what the SQL layer returns; a type
  that differs in practice (for example a column that is NULL in real data) would not show here.
  The real SQL was not executed.
- No server was started and no browser or Playwright test ran. The throwaway harness used the
  repository's vitest in node only. Typecheck and build were not run.
- The sign-in flow of the admin app (admin key, one-time code, entry token) was checked field by
  field, not end to end.
- The live-backend booking test (`features/booking/live-backend.test.ts`) needs a seeded backend and
  was not run.
- Response codes other than the ones named above (rate limits, 5xx) were not compared.

## 12. For the Product Owner

1. Day off (F3): build the six routes and the permissions before release, or take the two screens
   out of the `released` lists (`config.ts:317-318`) and out of the e2e suite, or ship as it is
   (hidden on the real backend, no crash)?
2. Global categories (F4): build the three routes, or take `categories` out of the admin `released`
   list and permissions?
3. F1 and F2 break released owner screens with ordinary data. Both fixes are small and in
   `frontend/apps/web/features/management/adapt.ts`. Who makes them, and before release?
4. Is rescheduling with the same stylist and an overlapping own slot (F6b, F6c) required for release?
   It needs `stylist_id` and `end` in the appointment answer and `reschedule_id` in availability.
