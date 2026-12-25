# API Contract (as the frontend expects it)

**Status: the sections below were written from the frontend in the 2026-12-13 audit; the backend now exists and implements them, but only unit tests have run against it (no database tests have run in the QA gate).** The Sprint 6 endpoints below are written from the merged backend. This file records what the frontend sends and accepts, so that a backend can be checked against it. Audit date: 2026-12-13. The method and path of every endpoint in this file are checked against the app by `backend/tests/unit/test_api_contract.py` (see [Keeping this file true](#keeping-this-file-true)). A route marked **not implemented** is documented, used by a frontend screen, and missing from the backend.

Paths are the defaults from [frontend/apps/web/.env.example](../frontend/apps/web/.env.example) and [frontend/apps/admin/.env.example](../frontend/apps/admin/.env.example). Each is set by the environment variable shown, so paths can change without code edits; methods and shapes cannot.

## Transport rules

Source: [backend.ts](../frontend/apps/web/lib/backend.ts) (identical in both apps).

- Server to server only. The browser does not call the API, so CORS is not needed for these calls.
- Authentication: `Authorization: Bearer <token>`.
- Request bodies are JSON.
- Timeout 10 s. No caching. **Any redirect is an error**, so trailing slashes must match the route exactly (FastAPI redirects a mismatch by default).
- The path must start with `/`. It is resolved against the **origin** of `API_BASE_URL`, so a prefix such as `/api/v1` in the base URL is dropped.
- `API_BASE_URL` must be HTTPS when `NODE_ENV=production`.
- No client IP, user agent or request id is forwarded.

## Response rules that commonly break

The frontend validates responses with Zod. One invalid field fails the whole response.

| Rule | FastAPI consequence |
|---|---|
| "optional" fields reject `null` (`display_name`, `mfa_verified`) | Omit them, for example `response_model_exclude_none=True` |
| Marketplace prices and ratings must be JSON numbers | Pydantic v2 serializes `Decimal` as a string; the marketplace uses `float` |
| Booking and dashboard amounts may be decimal strings | `Hold.total`, `Appointment.total`, the owner's appointment `total` and `month_booked_value` leave the API as strings such as `"500.00"`. The booking schemas coerce them to numbers; the dashboard and the appointment list show the text as sent |
| Datetimes need an offset (`Z` or `+05:30`) | Use timezone-aware datetimes |
| Required strings reject `null` (`phone`, `description`, `area`, `stylist_id`) | Return `""`, or change the frontend schema |
| Ids are strings | Serialize integer ids as strings |
| Salon and stylist ids match `^[a-zA-Z0-9_-]+$` | UUIDs are fine |

## Authentication

### `POST /api/v1/auth/login` (`LOGIN_ENDPOINT`)

```json
{ "email": "string", "password": "string", "otp": "string, optional, max 12", "role": "CUSTOMER | TENANT_ADMIN | STYLIST | SUPER_ADMIN" }
```

The web app sends the first three roles, the admin app only `SUPER_ADMIN`. Response:

```json
{ "access_token": "string, 1-3800 chars", "expires_in": 3600 }
```

`expires_in` is a positive integer up to 86400; the cookie lasts at most 3600 s. Every non-2xx shows "Sign in failed". There is no refresh token and no separate MFA challenge step.

### `GET /api/v1/session` (`SESSION_ENDPOINT`)

```json
{ "role": "SUPER_ADMIN | TENANT_ADMIN | STYLIST | CUSTOMER", "permissions": ["string"], "display_name": "string, optional", "mfa_verified": "boolean, optional", "salon_status": "active | suspended, optional" }
```

Admin requires `mfa_verified: true`. Called on every protected page, usually twice.

`salon_status` is the status of a stylist's own salon and is sent to a STYLIST only. Every other role gets none, and so does a stylist whose salon cannot be read; send nothing rather than `null`, though the web app accepts `null` too. The stylist portal shows its suspended-salon banner when it is `suspended`. A value the web app does not know is dropped, so it never ends the session.

### `POST /api/v1/auth/logout` (`LOGOUT_ENDPOINT`)

Bearer token, no body. The response is ignored. The backend must revoke the token. The answer is `204`, also for a token that is already invalid.

### Password reset, invitations and email verification

No sign-in is needed: the one-time token in the body is the proof. Source: [account-actions.ts](../frontend/apps/web/lib/account-actions.ts). Passwords are 12 to 128 characters.

| Endpoint | Variable | Body | Answer and errors |
|---|---|---|---|
| `POST /api/v1/auth/password/forgot` (no auth) | `PASSWORD_FORGOT_ENDPOINT` | `{"email"}` | `202 {"accepted": true}`, whether or not the address has an account |
| `POST /api/v1/auth/password/reset` (no auth) | `PASSWORD_RESET_ENDPOINT` | `{"token", "password"}` | `204`; `422` with `error.code` `invalid_link` for a bad, used or expired token |
| `POST /api/v1/auth/invitations/accept` (no auth) | `INVITATION_ACCEPT_ENDPOINT` | `{"token", "password"}` | `204`; `422` `invalid_link`; `409` when the person is already active at another salon |
| `POST /api/v1/auth/email/verify` (no auth) | `EMAIL_VERIFY_ENDPOINT` | `{"token"}` | `204`; `422` `invalid_link` |
| `POST /api/v1/auth/email/resend` (no auth) | `EMAIL_RESEND_ENDPOINT` | `{"email"}` | `202 {"accepted": true}`, always |

## Public marketplace

### `GET /public/salons` (`API_MARKETPLACE_PATH`), no auth

Returns the listed salons as an array. **Paging is opt-in:** a request with neither parameter below returns the whole catalogue, exactly as before.

| Query | Rule |
|---|---|
| `limit` | 1 to 100, default 50 once paging is asked for. Out of range is `422` |
| `cursor` | The opaque value of the previous page's `X-Next-Cursor` header, at most 500 characters. Malformed is `422` |

Sending either parameter turns paging on. The body is the bare array (no envelope), so the cursor for the next page is the response header `X-Next-Cursor`; it is absent on the last page and on an unpaged request. A cursor pointing past the end gives `[]`.

The web marketplace sends no query and reads no headers, so it keeps receiving every salon; a client that wants pages (the mobile app) asks for them.

```ts
type Salon = {
  id: string; name: string; city: string; area: string; address: string; phone: string; description: string;
  rating: number | null;            // 0-5
  services: { id: string; name: string; category: 'Hair'|'Skin'|'Nails'|'Spa'|'Grooming'; price: number; minutes: number }[];
  stylists: { id: string; name: string; specialty: string; bio: string }[];
};
```

Note: the path lacks the `/api/v1` prefix used elsewhere.

The backend always sends every key (`rating` is `null`, missing text is `""`), caches the list for 60 seconds, and lists a branch only when its business is approved and not suspended, the branch has a city, and there is at least one stylist and one service. `id` is a branch id: the booking calls take it as `salon_id`.

### `GET /public/salons/{salon_id}` (`API_MARKETPLACE_PATH` with the id appended), no auth

One listed salon, so a client showing a single salon does not download the catalogue. The response is one `Salon` object — the same shape, the same values and the same `Cache-Control: public, max-age=60` as the entry in the list.

`salon_id` is the branch id from the list. `404` for an id that is not listed, whatever the reason: unknown, awaiting approval, suspended or inactive all answer the same `not_found`, so the existence of a salon that is not public is never revealed. A `salon_id` that is not a UUID is `422`.

## Customer booking

All need a `CUSTOMER` bearer token except registration. Schemas: [model.ts](../frontend/apps/web/features/booking/model.ts). HTTP 409 shows "Availability changed"; other errors are generic. Ids are 1-128 characters.

| Method and path | Variable | Request | Response |
|---|---|---|---|
| `POST /api/v1/booking/availability` | `BOOKING_AVAILABILITY_PATH` | `Selection` (the reschedule wizard also sends `reschedule_id`; the backend ignores it here) | `Slot[]` |
| `POST /api/v1/booking/holds` | `BOOKING_HOLD_PATH` | `Selection` + `slot_id`, `request_id` (UUID), `reschedule_id?` | `Hold` |
| `POST /api/v1/booking/confirm` | `BOOKING_CONFIRM_PATH` | `{hold_id, request_id}` | `Appointment` |
| `POST /api/v1/booking/release` | `BOOKING_RELEASE_PATH` | `{hold_id}` | `{released: boolean}` |
| `POST /api/v1/booking/cancel` | `BOOKING_CANCEL_PATH` | `{appointment_id}` | `Appointment` |
| `GET /api/v1/customer/appointments` | `BOOKING_LIST_PATH` | none | `Appointment[]` |
| `GET /api/v1/customer/profile` | `CUSTOMER_PROFILE_PATH` | none | `Profile` |
| `PATCH /api/v1/customer/profile` | `CUSTOMER_PROFILE_PATH` | `Profile` | `Profile` |
| `POST /api/v1/customer/register` (no auth) | `CUSTOMER_REGISTER_PATH` | `Profile` + `password` (12-128) | `{accepted: true}` |

```ts
type Selection   = { salon_id: string; service_ids: string[] /* 1-20, unique */; stylist_id?: string; date: 'YYYY-MM-DD' };
type Slot        = { id: string; start: DateTime; end: DateTime };
type Hold        = { id: string; expires_at: DateTime; total: string /* decimal, "500.00"; a number is also accepted */; currency: 'INR' };
type Appointment = { id: string; salon_id: string; salon_name: string; start: DateTime; status: string; total: string /* decimal */; can_cancel: boolean; can_reschedule: boolean;
                     stylist_name?: string | null; services?: string[] | null /* names */ };
type Profile     = { name: string /* 1-120 */; email: string; phone: string /* max 30 */ };
```

The frontend also reads `Appointment.end` and `Appointment.stylist_id`; the backend does not send them.

**Backend obligations** (from [PHASE4.md](../PHASE4.md)): transactional availability with exclusive holds, 120 s expiry, authoritative price, idempotency on `request_id`, ownership checks, cancellation rules, atomic reschedule, rate limits, and a defined meaning of `date` in India time.

## Owner, stylist and admin screens

One generic contract serves all of them. Source: [repository.ts](../frontend/apps/web/features/management/repository.ts).

**Read**

- Lists: `GET <path>?limit=50[&cursor=<string>]`
- Calendars: `GET <path>?from=YYYY-MM-DD&days=7`

```ts
type ModuleData = {
  rows?:    { id: string; values: Record<string, string | number | boolean | null> }[];
  metrics?: { label: string; value: string | number }[];
  events?:  { id: string; title: string; start: DateTime; end: DateTime; stylist_id: string; stylist_name: string; status: string }[];
  next_cursor?: string | null;   // ignored by calendars
};
```

**Write**

- Create: `POST <path>` with `{ "values": { ... } }`
- Update: `PATCH <path>` with `{ "id": "...", "values": { ... } }`. The id is in the body, not the URL.
- Any 2xx shows "Saved."; the body is ignored. All listed fields are sent every time, strings trimmed, maximum 500 characters.
- There is no delete.

To edit a row, `values` must include every editable field name, or the form opens empty for that field.

### Salon owner (role `TENANT_ADMIN`, permission prefix `tenant_admin.`)

| Screen | Path under `/api/v1/partner/` | Variable suffix (`TENANT_ADMIN_..._PATH`) | Writable fields |
|---|---|---|---|
| dashboard | `dashboard` | `DASHBOARD` | read only |
| salon | `salon` | `SALON` | `name`, `address`, `phone` |
| branches | `branches` | `BRANCHES` | `name`, `address`, `phone` |
| categories | `categories` | `CATEGORIES` | read only; `POST` and `PATCH` always answer `403`, because the global list belongs to the Super Admin |
| services | `services` | `SERVICES` | `name`, `price` (number), `duration_minutes` (positive integer), `category` (the name of a global category; required) |
| stylists | `stylists` | `STYLISTS` | `name`, `email` |
| working-hours | `working-hours` | `WORKING_HOURS` | `day` (free text), `start`, `end` (`HH:MM`) |
| holidays | `holidays` | `HOLIDAYS` | `name`, `date` |
| customers | `customers` | `CUSTOMERS` | read only |
| subscriptions | `subscriptions` | `SUBSCRIPTIONS` | read only |
| appointments | `appointments` | `APPOINTMENTS` | read only |
| calendar | `calendar` | `CALENDAR` | read only, `events` |
| stylist-calendar | `stylist-calendar` | `STYLIST_CALENDAR` | read only, `events` |

### Stylist (role `STYLIST`, permission prefix `stylist.`)

| Screen | Path under `/api/v1/stylist/` | Variable | Writable fields |
|---|---|---|---|
| dashboard | `dashboard` | `STYLIST_DASHBOARD_PATH` | read only |
| appointments | `appointments` | `STYLIST_APPOINTMENTS_PATH` | read only |
| calendar | `calendar` | `STYLIST_CALENDAR_PATH` | read only, `events` |
| availability | `availability` | `STYLIST_AVAILABILITY_PATH` | `day`, `start`, `end` |
| profile | `profile` | `STYLIST_PROFILE_PATH` | `name`, `phone` |

### Super admin (role `SUPER_ADMIN`, permission prefix `super_admin.`, admin app only)

| Screen | Path under `/api/v1/admin/` | Variable suffix (`SUPER_ADMIN_..._PATH`) | Writable fields |
|---|---|---|---|
| dashboard | `dashboard` | `DASHBOARD` | read only |
| tenants | `tenants` | `TENANTS` | create: `name`, `owner_name`, `owner_email`, `city`, `area`; update: `name`, `city`, `area`, `status` (`approved` or `pending`), `owner_email` (until the owner accepts); see [Salon onboarding](#salon-onboarding-and-invitations) |
| users | `users` | `USERS` | read only |
| plans | `plans` | `PLANS` | `name`, `price` (number), `billing_interval` (`monthly` or `yearly`: a select, default `monthly`) |
| subscriptions | `subscriptions` | `SUBSCRIPTIONS` | assign only: `tenant_id`, `plan_id` (UUIDs), `POST`; see [Sprint 6 endpoints](#sprint-6-endpoints) |
| categories | `categories` | `CATEGORIES` | `name`, `description`; **not implemented**: the screen is released but the backend has no route |
| audit | `audit` | `AUDIT` | read only |
| reports | `reports` | `REPORTS` | read only; one row per day for the last 30 days |
| settings | `settings` | `SETTINGS` | `booking_hold_minutes` (1 to 60), `max_sessions` (1 to 20); one row, id `platform`, so only `PATCH` |

Permission names are `<prefix><screen>.read` and `<prefix><screen>.write`, for example `tenant_admin.working-hours.write`. The backend grants them in `backend/app/core/permissions.py`; a screen whose permission is not granted is hidden and answers not found. Not granted today: `stylist.day-off.*` and `tenant_admin.stylist-day-off.*`, so the two day-off screens stay hidden.

## Sprint 6 endpoints

Added after the audit; the backend implements and tests them (unit level).

| Endpoint | Role | Body | Answer and errors |
|---|---|---|---|
| `PATCH /api/v1/admin/tenants/{id}/status` | SUPER_ADMIN | `{"status": "active" \| "suspended" \| "rejected"}` | `200 {"status"}`. Allowed moves: pending to active or rejected, active to suspended, suspended to active. Anything else is `422`. A salon its owner closed has no way back. Approving a salon queues one "approved" email to its owner (kind `salon_approved`) and rejecting it queues one "not approved" email (kind `salon_rejected`). Both are sent by the email worker and carry no link; suspending or reinstating sends none. |
| `GET /api/v1/admin/tenants` | SUPER_ADMIN | | Each row's `status` is one of `pending`, `approved`, `suspended`, `rejected`, `closed`. |
| `POST /api/v1/admin/subscriptions` | SUPER_ADMIN | `{"values": {"tenant_id", "plan_id"}}` | `200`; `404` unknown salon or plan; `409` if the salon is suspended, closed or rejected. A trial becomes active. |
| `GET /api/v1/admin/settings`, `PATCH` | SUPER_ADMIN | `{"id": "platform", "values": {...}}` | The one settings row. |
| `PATCH /api/v1/partner/appointments/{id}/status` | TENANT_ADMIN | `{"status": "completed" \| "no_show"}` | `200 {"status"}`; `409` when the appointment is not found, not yet finished or not confirmed. |
| `DELETE /api/v1/account` | CUSTOMER | `{"confirm": true, "password": "..."}` | `204`. `403` wrong password; `409` while the person still has an active salon membership (close the salon or leave first); `429` after 5 wrong tries in 15 minutes. |
| `DELETE /api/v1/partner/account` | TENANT_ADMIN | same | `204`. Suspends and closes the salon for good, ends every membership in it, cancels future bookings and emails those customers. |
| `DELETE /api/v1/stylist/account` | STYLIST | same | `204`. Ends the stylist's record, cancels their future bookings and emails those customers. `409` for an owner who also works as a stylist: close the salon from the owner screens first. |

An account deletion always acts on the session's own account: the request carries no id.
It signs the person out everywhere and anonymises them. The body accepts nothing else.

## Answers that are not `ModuleData`

The three dashboards and the appointment, customer and calendar lists answer with a flat object or a plain array, not with `rows`, `metrics` and `events`. The web app maps them ([adapt.ts](../frontend/apps/web/features/management/adapt.ts)). Source: [dashboard_schemas.py](../backend/app/modules/booking/dashboard_schemas.py) and [owner_schemas.py](../backend/app/modules/booking/owner_schemas.py).

| Route | Answer |
|---|---|
| `GET /api/v1/partner/dashboard` | `{today_count, next_7_days_count, month_completed, month_cancelled, month_no_show, month_booked_value, currency}`. The counts are integers, `month_booked_value` is a decimal string |
| `GET /api/v1/stylist/dashboard` | `{today_count, next_7_days_count}` |
| `GET /api/v1/admin/dashboard` | `{salons_pending, salons_active, salons_suspended, total_customers, bookings_last_30_days}`, all integers |
| `GET /api/v1/partner/appointments` | Array of `{id, starts_at, ends_at, status, total, currency, stylist_name, customer_name, customer_email, services}`. `total` is a decimal string, `customer_email` can be `null`, `services` is an array of names. Every appointment of the salon, newest first; `limit` and `cursor` are ignored |
| `GET /api/v1/partner/customers` | Array of `{id, name, email, appointment_count, last_appointment_at}`; `email` can be `null`. Takes `limit` (1 to 200, default 50) and `offset`; there is no cursor |
| `GET /api/v1/partner/calendar` | Array of `{id, title, starts_at, ends_at, stylist_id, stylist_name, status}`: every appointment. `from` and `days` are ignored; the screen picks the week |
| `GET /api/v1/partner/stylist-calendar` | The same, with an optional `stylist_id` filter |
| `GET /api/v1/stylist/appointments` | Array of `{id, starts_at, ends_at, status, customer_first_name, services}` for the stylist's own appointments |
| `GET /api/v1/stylist/calendar` | Array of `{id, title, starts_at, ends_at, status}` |

## Salon onboarding and invitations

| Endpoint | Role | Body | Answer and errors |
|---|---|---|---|
| `POST /api/v1/admin/tenants` | SUPER_ADMIN | `{"values": {"name", "owner_name", "owner_email", "city", "area"}}` | `201 {"id"}`; `409` when the owner email cannot be used for a new salon |
| `PATCH /api/v1/admin/tenants` | SUPER_ADMIN | `{"id", "values": {...}}` with any of `name`, `city`, `area`, `status` (`approved` or `pending`), `owner_email` | `200`; `409` when the owner has already accepted or the email already works at a business; `422` when the email cannot be invited. Suspending and rejecting use `PATCH /api/v1/admin/tenants/{id}/status` |
| `POST /api/v1/admin/tenants/{id}/invite` | SUPER_ADMIN | none | `202 {"accepted": true}`; `404` unknown salon; `409` when the owner has already accepted |
| `POST /api/v1/partner/stylists/{id}/invite` | TENANT_ADMIN | none | `202 {"accepted": true}`; `404`; `409` when the stylist is not waiting for an invitation |

## Stylist day off (not implemented)

**Not implemented in the backend.** The two frontend screens and their mock exist ([DAY_OFF_API.md](sprints/sprint-04/DAY_OFF_API.md), rule 6 of D-018), but there is no route and no day-off permission is granted, so a real session hides both screens. When the routes are built, the rules of that file apply: one calendar date in India time per row, the upcoming days only (at most 366 rows), and `409` with `error.code` `day_off_has_bookings` or `day_off_exists`.

| Endpoint | Role | Permission | Body | Answer |
|---|---|---|---|---|
| `GET /api/v1/stylist/day-off` | STYLIST | `stylist.day-off.read` | none | `{"rows": [{"id", "date", "note"}]}` |
| `POST /api/v1/stylist/day-off` | STYLIST | `stylist.day-off.write` | `{"date", "note"}`; `note` is optional, 120 characters at most | `201` with the new row |
| `DELETE /api/v1/stylist/day-off/{id}` | STYLIST | `stylist.day-off.write` | none | `204`; `404` for an unknown or past id |
| `GET /api/v1/partner/stylists/{stylist_id}/day-off` | TENANT_ADMIN | `tenant_admin.stylist-day-off.read` | none | `{"rows": [{"id", "date", "note"}]}` |
| `POST /api/v1/partner/stylists/{stylist_id}/day-off` | TENANT_ADMIN | `tenant_admin.stylist-day-off.write` | `{"date", "note"}`; `note` is optional, 120 characters at most | `201` with the new row |
| `DELETE /api/v1/partner/stylists/{stylist_id}/day-off/{id}` | TENANT_ADMIN | `tenant_admin.stylist-day-off.write` | none | `204`; `404` for an unknown or past id, or another salon's stylist |

## Required server-side checks

The client controls every id and can edit the role and screen arguments of a server action. The backend must:

1. Derive tenant, branch and stylist scope from the token, never from the request.
2. Check ownership of every `id`, `hold_id`, `appointment_id`, `reschedule_id`, `salon_id`, `stylist_id` and `service_ids` value.
3. Allow-list assignable staff roles.
4. Require MFA and a separate token audience for `SUPER_ADMIN`.
5. Rate limit sign-in and registration.

## Uploads (images and PDFs)

A signed-in customer or salon partner uploads an image (JPEG/PNG) or PDF, ≤5 MiB. The browser gets a presigned POST and uploads straight to a private S3 bucket; the server then reads the bytes, validates the real content (not the name or declared type), and promotes the file. Every file is owned by the session account: another account's id, or a file not yet `ready`, is a 404. Allowed to `CUSTOMER`, `TENANT_ADMIN` and `STYLIST`. Setup: [docs/uploads/AWS_SETUP.md](uploads/AWS_SETUP.md).

| Method and path | Request | Response |
|---|---|---|
| `POST /api/v1/uploads/presign` | `{filename, content_type, size}` | `{upload_id, url, fields, key}` (a presigned POST) |
| `POST /api/v1/uploads/{id}/complete` | none | `UploadSummary`, or 422 with a code (`content_type_mismatch`, `file_too_large`, `corrupt_image`, …) |
| `GET /api/v1/uploads` | none | `{items: UploadSummary[]}` (the caller's ready files) |
| `GET /api/v1/uploads/{id}` | none | `{url}` (1-hour presigned GET, inline) |
| `GET /api/v1/uploads/{id}/download` | none | `{url}` (1-hour presigned GET, attachment) |
| `GET /api/v1/public/uploads/{id}` (no auth) | none | `{url}` — the file's permanent public URL; 404 unless ready |

```ts
type UploadSummary = { id: string; original_name: string; content_type: string; size: number; created_at: DateTime; public_url: string };
```

Finished files are anonymously readable in S3, so `public_url` never expires and
needs no session. Listing stays owner-only: no route enumerates another account's
files. See `docs/uploads/PUBLIC_FILES.md`.

## Keeping this file true

`backend/tests/unit/test_api_contract.py` reads this file and compares it with the routes of the app, in both directions. It needs no database. An endpoint is a code span `METHOD /path` in a heading or in the first cell of a table row, and a bare `PATCH` after a path in the same cell shares that path; prose is ignored. In the screen tables the last column decides the methods: `read only` is `GET`; code spans naming methods list exactly those, plus `GET`; anything else lists writable fields and means `GET`, `POST` and `PATCH`. A role in a heading, in a `Role` column or `(no auth)` is compared with the role the route declares. Parameter names do not matter. A new route needs a line here. A documented route the code lacks fails the test unless it is in `KNOWN_GAPS` in that file, with its reason.

## Not yet defined

No contract exists for: deleting records other than a person's own account, staff-created bookings, permissions assignment, owner sign-up, MFA enrollment, payments, notifications, reviews, report export, or location search.
