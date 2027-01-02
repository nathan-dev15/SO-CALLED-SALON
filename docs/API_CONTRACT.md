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

### `POST /api/v1/auth/password/change`

For a signed-in person replacing a password, including an owner who signed in with a temporary one. Bearer token; every role except `SUPER_ADMIN`. Body `{"current_password", "new_password"}`, the new one 12 to 128 characters. `204` on success, and every session of the person is revoked. `422` with `error.code` `wrong_credentials` or `same_password`; `429` after 5 tries in 15 minutes.

While the password in use is temporary, `GET /api/v1/session` carries `"must_change_password": true` and every other signed-in route answers `403` with `error.code` `password_change_required`.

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
  logo_url: string | null; banner_url: string | null;   // permanent public URLs of the business's images
  services: { id: string; name: string; category: 'Hair'|'Skin'|'Nails'|'Spa'|'Grooming'; price: number; price_varies: boolean; minutes: number }[];
  stylists: { id: string; name: string; specialty: string; bio: string }[];
};
```

`price` is the lowest price any active stylist of the business charges for the service (the service's own when nobody performs it), and `price_varies` is true when they charge differently, so a client shows "From". The exact price of a time comes from the booking answers.

Note: the path lacks the `/api/v1` prefix used elsewhere.

The backend always sends every key (`rating` is `null`, missing text is `""`, and `logo_url` and `banner_url` are `null` when there is no image or it cannot be read, which never fails the list), caches the list for 60 seconds, and lists a branch only when its business is approved and not suspended, the branch has a city, and there is at least one stylist and one service. `id` is a branch id: the booking calls take it as `salon_id`.

### `GET /public/salons/{salon_id}` (`API_MARKETPLACE_PATH` with the id appended), no auth

One listed salon, so a client showing a single salon does not download the catalogue. The response is one `Salon` object — the same shape, the same values and the same `Cache-Control: public, max-age=60` as the entry in the list.

`salon_id` is the branch id from the list. `404` for an id that is not listed, whatever the reason: unknown, awaiting approval, suspended or inactive all answer the same `not_found`, so the existence of a salon that is not public is never revealed. A `salon_id` that is not a UUID is `422`.

### `GET /public/tenant-categories` (`API_TENANT_CATEGORIES_PATH`), no auth

The first five active tenant categories that have a picture, in the Super Admin's order. `{"items": [{"id", "name", "image_url"}]}`, `Cache-Control: public, max-age=60`.

### `GET /public/home-config` (`API_HOME_CONFIG_PATH`), no auth

The home page's Super-Admin-managed configuration, readable with no session. Cacheable: `Cache-Control: public, max-age=60`. The Super Admin edits these values through `PATCH /api/v1/admin/settings`.

Response:

```ts
type HomeConfig = {
  snow_enabled: boolean;                 // whether the home page shows the snow effect
  theme: { accent: string;               // a CSS hex colour with a leading '#', e.g. #d9f76e
           hero_style: 'light' | 'dark' };
  promo_banner_url: string | null;       // the promo banner image's permanent public URL,
};                                        // null when none is set or it cannot be resolved
```

`promo_banner_url` is the public URL of the upload referenced by `home_promo_banner_upload_id`, resolved through `GET /public/uploads/{id}` only when that upload is a ready, publicly readable image; otherwise it is `null`. `PATCH /admin/settings` accepts an id only for a ready image uploaded by a Super Admin account, and answers 422 `invalid_banner` for any other; `""` clears the banner. There is no Super Admin upload route yet.

## Customer booking

All need a `CUSTOMER` bearer token except registration. Schemas: [model.ts](../frontend/apps/web/features/booking/model.ts). HTTP 409 shows "Availability changed"; other errors are generic. Ids are 1-128 characters.

| Method and path | Variable | Request | Response |
|---|---|---|---|
| `POST /api/v1/booking/availability` | `BOOKING_AVAILABILITY_PATH` | `Selection` (the reschedule wizard also sends `reschedule_id`, whose own time counts as free) | `Slot[]` |
| `POST /api/v1/booking/available-dates` | `BOOKING_AVAILABLE_DATES_PATH` | `salon_id`, `service_ids`, `stylist_id?`, `reschedule_id?` | `{dates[], open_until, next_opening}`; a date is listed when it has at least one free time |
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
| salon | `salon` | `SALON` | see [Shop profile](#shop-profile-role-tenant_admin); `POST` always answers `409`, `PATCH` updates |
| categories | `categories` | `CATEGORIES` | read only; `POST` and `PATCH` always answer `403`, because the global list belongs to the Super Admin |
| services | `services` | `SERVICES` | see [Services](#services-role-tenant_admin) |
| stylist-pricing | `stylist-pricing` | `STYLIST_PRICING` | read only at this path; saving is per stylist and service, see [Stylist pricing and capacity](#stylist-pricing-and-capacity-role-tenant_admin) |
| working-hours | `working-hours` | `WORKING_HOURS` | `day` (free text), `start`, `end` (`HH:MM`) |
| holidays | `holidays` | `HOLIDAYS` | `name`, `date` |
| customers | `customers` | `CUSTOMERS` | read only |
| subscriptions | `subscriptions` | `SUBSCRIPTIONS` | read only |
| appointments | `appointments` | `APPOINTMENTS` | read only |
| calendar | `calendar` | `CALENDAR` | read only, `events` |
| stylist-calendar | `stylist-calendar` | `STYLIST_CALENDAR` | read only, `events` |

### Services (role `TENANT_ADMIN`)

Permissions `tenant_admin.services.read` and `.write`. There is no delete: bookings point at a service, so it is deactivated.

| Endpoint | Body or query | Answer and errors |
|---|---|---|
| `GET /api/v1/partner/services` | `search` (name or category), `status` (`active`, `inactive`), `category`, `customer_group` (`everyone`, `men`, `women`, `kids`), `sort` (`name`, `category`, `price`, `duration`, `customer_group`, `stylists`, `status`, `recent`), `desc`, `limit`, `cursor` | Rows with `name`, `price` (number), `duration_minutes`, `category` (`""` when none), `customer_group`, `active`, `stylists` (names, comma separated) and `stylist_ids` (joined with `,`); then `total`, `all_total` and `options` for `status`, `category` and `customer_group`. Deactivated services are listed too |
| `GET /api/v1/partner/services/choices` | | `{categories: [name], stylists: [{id, name}]}`: what the form offers |
| `POST /api/v1/partner/services` | `{"values"}`: `name`, `price` (0 or more, two decimals), `duration_minutes` (1 to 1440), `category` (the name of an active global category), and optionally `customer_group` (default `everyone`) and `stylist_ids` (left out: every stylist; empty: nobody yet) | `201` with the row; `409` `service_name_taken`, or `service_name_inactive` when a deactivated service has the name; `422` for a bad value, an unknown category, or a repeated or unknown stylist |
| `PATCH /api/v1/partner/services` | `{"id", "values"}` with any of the above and `active` | `200` with the row; `404` for another salon's service; otherwise as `POST` |

**Excel template and bulk upload** (permission `tenant_admin.services.write`; add-only — a row whose name matches an existing service, active or deactivated, is a problem, not an update):

| Endpoint | Body or query | Answer and errors |
|---|---|---|
| `GET /api/v1/partner/services/template` | | An `.xlsx` (attachment) with the columns `Service name, Price, Duration (minutes), Category, Customer group, Stylists`, the salon's categories and the four customer groups as dropdowns |
| `POST /api/v1/partner/services/import/preview` | multipart `file` (`.xlsx`) | `{total, valid, invalid, adding: [{row, name, price, duration_minutes, category, customer_group, stylists}], problems: [{row, messages: [...]}]}`. Adds nothing; `row` is the 1-based spreadsheet row. `422` `import_not_xlsx`, `import_empty`, `import_too_large` (2 MiB), `import_too_many_rows` (500), `import_wrong_header`, `import_unreadable` |
| `POST /api/v1/partner/services/import` | multipart `file` (`.xlsx`) | `201 {added}` when every row is clean; otherwise `422` `import_has_problems`. All-or-nothing under the salon's lock, so a second submit of the same file adds nothing; every added service is one `service.created` audit event |

### Stylist pricing and capacity (role `TENANT_ADMIN`)

A stylist's own price, duration and buffer for a service, and the most appointments they take in a day. Nothing saved means the service's price and duration, no buffer and no limit. The buffer is minutes kept free after an appointment. Bookings and holds already made keep their price and time.

| Endpoint | Body or query | Answer and errors |
|---|---|---|
| `GET /api/v1/partner/stylist-pricing` | `search` (stylist or service name), `stylist_id`, `sort` (`stylist`, the default, then service; `service`, `price`, `duration`, `buffer`), `desc`, `limit`, `cursor` | One row for each active stylist and active service they perform. The row `id` is `<stylist_id>:<service_id>`; `values`: `stylist_id`, `service_id`, `stylist`, `service`, `price` (number), `duration_minutes`, `buffer_minutes` (what applies now), `service_price`, `service_duration_minutes` (the service's own), `own_price`, `own_duration` (booleans), `version`; then `total`, `all_total` and `options.stylist_id` (value is a stylist id) |
| `PUT /api/v1/partner/stylist-pricing/{stylist_id}/{service_id}` | `{version, price, duration_minutes, buffer_minutes}`, all four required. `price` (0 or more, two decimals) and `duration_minutes` (1 to 1440) may be `null`, which follows the service; `buffer_minutes` 0 to 120 | `200` with `{"rows": [row]}`; `404` for an unknown, inactive or another salon's stylist or service, or one the stylist does not perform; `409` `stale_version` when changed since it was read; `422` for a bad value or an unknown field. Sending what is stored succeeds and changes nothing |
| `DELETE /api/v1/partner/stylist-pricing/{stylist_id}/{service_id}` | `?version=` | `200` with `{"rows": [row]}`: the service's price and duration again, no buffer; `404` and `409` as above. With nothing saved it succeeds and changes nothing |
| `GET /api/v1/partner/stylist-pricing/capacity` | | `{stylists: [{id, name, daily_limit}]}`: every active stylist, by name; `daily_limit` is `null` when unlimited |
| `PUT /api/v1/partner/stylist-pricing/capacity/{stylist_id}` | `{daily_limit, previous}`, both required: 1 to 100, or `null` for unlimited. `previous` is the value the form was opened with | `200` with `{id, name, daily_limit}`; `404` for an unknown, inactive or another salon's stylist; `409` `stale_version` when the limit is no longer `previous`; `422` for a bad value. Sending what is stored succeeds and changes nothing |

### Shop profile (role `TENANT_ADMIN`)

The owner's `salon` screen. Permissions `tenant_admin.salon.read` and `.write`.

| Endpoint | Body | Answer and errors |
|---|---|---|
| `GET /api/v1/partner/salon` | | One row, whose `id` is the salon. Every key is always present: `name`, `address`, `phone`, `city`, `area`, `state`, `postal_code`, `description` (text, `""` when empty), `chairs` (integer, 0 when not stated), `category_id` and `category` (its name), `logo_upload_id`, `banner_upload_id` and `listing_id` (the primary branch, which is the id in the public list); each id is `""` when there is none |
| `PATCH /api/v1/partner/salon` | `{"id", "values"}` with any of the text fields; `postal_code` (`""` or six digits not starting with 0); `chairs` (whole number, 0 to 200); `category_id` (a UUID); `logo_upload_id`, `banner_upload_id` (a UUID, or `""` to remove the image) | `200` with the row; `404` for another salon's id; `422` `category_not_available` when the category is unknown, or retired and not the one the salon already has; `422` `image_not_available` unless the file is the caller's own, ready, and an image, with the same answer for every reason; `422` `validation_error` for anything else |
| `GET /api/v1/partner/salon/categories` | | Rows `{"id", "values": {"name"}}`: the active business categories, by position and then name. Not paged (`TENANT_ADMIN_SALON_CATEGORIES_PATH`) |

`city`, `area`, `state` and `postal_code` are stored on the primary branch, which is created when there is none; everything else belongs to the business. Nothing is saved when any value is refused. Branches keep their own six fields: `name`, `address`, `phone`, `city`, `area`, `description`.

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
| plans | `plans` | `PLANS` | `name`, `price` (number), `description` (up to 500 characters, may be empty), `billing_interval` (`monthly`, `quarterly`, `half_yearly` or `yearly`: 1, 3, 6 or 12 months), `active` (update only: `false` retires the plan) |
| subscriptions | `subscriptions` | `SUBSCRIPTIONS` | assign only: `tenant_id`, `plan_id` (UUIDs), `POST`; see [Sprint 6 endpoints](#sprint-6-endpoints) |
| categories | `categories` | `CATEGORIES` | `name`, `description`, `active` (update only: `false` retires the category) |
| audit | `audit` | `AUDIT` | read only |
| reports | `reports` | `REPORTS` | read only; one row per India day, the last 30 days by default |
| settings | `settings` | `SETTINGS` | `booking_hold_minutes` (1 to 60), `max_sessions` (1 to 20); one row, id `platform`, so only `PATCH` |

Permission names are `<prefix><screen>.read` and `<prefix><screen>.write`, for example `tenant_admin.working-hours.write`. The backend grants them in `backend/app/core/permissions.py`; a screen whose permission is not granted is hidden and answers not found. Not granted today: `stylist.day-off.*` and `tenant_admin.stylist-day-off.*`, so the two day-off screens stay hidden.

#### Row fields the Super Admin screens receive

Every value is a string unless marked otherwise. `ModuleData.values` holds no objects, so a JSON payload is sent as JSON **text**.

| Screen | `values` |
|---|---|
| tenants | `name`, `owner_name`, `owner_email`, `city`, `area`, `status`, `owner_status`, `created_at` (the list is ordered by it, newest first) |
| users | `name`, `email`, `role`, `status`, `created_at` |
| plans | `name`, `price` (decimal string), `billing_interval`, `description`, `active` (boolean), `salons` (integer: how many salons are on the plan) |
| subscriptions | `tenant_name`, `plan_name`, `subscription_status`, `plan_id` |
| categories | `name`, `description`, `active` (boolean), `created_at`, `services` (integer: how many services are filed under it) |
| audit | `actor`, `action`, `target`, `created_at`, `changes` (compact JSON text of the stored payload, `""` when there is none) |
| reports | `period` (an India date), `revenue` (decimal string), `bookings` (integer), `new_salons` (integer) |
| settings | `booking_hold_minutes` (integer), `max_sessions` (integer), `updated_at`. **Known defect:** no trigger and no column grant keep `updated_at` current (migrations 0011 and 0012), so it shows when the row was created and does not move when the settings change. Fixing it needs a migration |

#### Query parameters of the Super Admin lists

A `search` term is at most 80 characters, matched case-insensitively as "contains"; `%` and `_` in it are literal characters, not wildcards. Sending none leaves the list whole.

| Route | Parameters |
|---|---|
| `GET /api/v1/admin/tenants` | `limit`, `cursor`, `search` (salon name, owner email, area, city, or the start of the salon id), `status` and `city` (may repeat), `plan` (a plan name; empty for no plan), `invite` (`accepted`, `pending`), `pin` (`added`, `pending`), `sort` (`recent`, `name`, `email`, `plan`, `status`, `id`), `desc` |
| `GET /api/v1/admin/users` | `limit`, `cursor`, `search` (the name or the email), `role` (`SUPER_ADMIN`, `TENANT_ADMIN`, `STYLIST`, `CUSTOMER`), `status` (`invited`, `active`, `disabled`, `anonymised`), `sort` (`recent`, `name`, `email`, `role`, `status`), `desc`. The answer carries `total`, `all_total` and `options` for `role` and `status` |
| `GET /api/v1/admin/categories` | `limit`, `cursor`, `search` (name or description), `status` (`active`, `retired`), `usage` (`used`, `unused`: whether any service is filed under it), `sort` (`name`, `services`, `status`, `recent`), `desc`. Retired categories are listed too, each with its `active` flag: only the Super Admin can bring one back. The answer carries `total`, `all_total` and `options` for `status` and `usage` |
| `GET /api/v1/admin/plans` | `include_inactive` (default `false`: active plans only) |
| `GET /api/v1/admin/audit` | `limit`, `cursor`, `action` and `actor` ("contains" matches, 80 characters at most; `actor` matches the actor's name or role), `from` and `to` (India dates, `YYYY-MM-DD`, both ends included), `salon` (a salon id: that salon's events only). Answers `total`, the number of events matching the filters, for numbered pages |
| `GET /api/v1/admin/reports` | `from`, `to` (India dates, both ends included). Without them, the 30 days ending today in India time. `422` when `from` is after `to`, or when the range covers more than 366 days |
| `GET /api/v1/admin/appointments` | `limit`, `cursor`, `from`, `to` (India dates), `salon` (a salon id), `status` (`confirmed`, `completed`, `cancelled` or `no_show`) |
| `GET /api/v1/admin/stylists` | `limit`, `cursor`, `search` (the stylist's or the salon's name), `status` (`active`, `inactive`), `salon` (a salon's name), `sort` (`recent`, `name`, `salon`, `branches`, `status`), `desc`. The answer carries `total`, `all_total` and `options` for `status` and `salon` |
| `GET /api/v1/admin/files`, `/sessions` | `limit`, `cursor` |

#### Super Admin platform lists (read only)

Four cross-tenant lists. All are `SUPER_ADMIN`, paged with `limit` and `cursor`, and answer `ModuleData`. They reuse the permissions of the screens whose data they are rather than introducing new permission names: `backend/tests/unit/test_permissions.py` requires every granted name to exist in the admin app's `features/management/config.ts`, which this task does not own.

| Endpoint | Role | Permission | `values` |
|---|---|---|---|
| `GET /api/v1/admin/stylists` | SUPER_ADMIN | `super_admin.tenants.read` | `name`, `salon_name`, `branch_count` (integer), `active` (boolean), `created_at` |
| `GET /api/v1/admin/appointments` | SUPER_ADMIN | `super_admin.tenants.read` | `starts_at` (India time, with the `+05:30` offset), `salon_name`, `stylist_name`, `customer_name`, `services` (the booked service names, comma separated), `total` (decimal string), `status` |
| `GET /api/v1/admin/files` | SUPER_ADMIN | `super_admin.users.read` | `owner_name`, `owner_email`, `original_name`, `size` (integer, bytes), `status`, `created_at`, `key` (the S3 object key) |
| `GET /api/v1/admin/sessions` | SUPER_ADMIN | `super_admin.users.read` | `account_name`, `account_email`, `role`, `audience`, `started_at`, `expires_at`, `revoked` (boolean). **No token hash is ever selected or sent** |

`GET /api/v1/admin/files` is read only on purpose. A finished object is anonymously readable in S3 ([PUBLIC_FILES.md](uploads/PUBLIC_FILES.md)), so a take-down has to delete the object as well as the row: deleting the row alone would hide the file from this list and leave its URL working. Neither exists yet.

#### `GET /api/v1/admin/reports/export`

`SUPER_ADMIN`, permission `super_admin.reports.read`, the same `from` and `to` as `/reports` and the same rate limit (6 a minute per admin). Answers `text/csv; charset=utf-8` as an attachment named `reports-<from>-to-<to>.csv`, with CRLF line endings (RFC 4180) and the header row `period,revenue,bookings,new_salons`. The rows are those of `/reports`, newest day first.

#### Global categories (`/api/v1/admin/categories`)

| Endpoint | Role | Body | Answer and errors |
|---|---|---|---|
| `POST /api/v1/admin/categories` | SUPER_ADMIN | `{"values": {"name", "description"}}` | `201` with the new row. `name` is 1 to 120 characters and unique ignoring case, **retired rows included**: a clash is `409`. `description` is at most 500 characters and defaults to `""` |
| `PATCH /api/v1/admin/categories` | SUPER_ADMIN | `{"id", "values": {...}}` with any of `name`, `description`, `active` | `200` with the row; `404` for an unknown id; `409` when the name is taken |

There is no delete, and none is possible: `salon_platform` holds no `DELETE` on `platform.categories` (migration 0003), and `salon.services.category_id` points at the row. Retire a category with `active: false`; the owner-facing `GET /api/v1/partner/categories` then stops offering it, while services already filed under it keep it. Writes are audited as `category.created` and `category.updated`.

## Sprint 6 endpoints

Added after the audit; the backend implements and tests them (unit level).

| Endpoint | Role | Body | Answer and errors |
|---|---|---|---|
| `PATCH /api/v1/admin/tenants/{id}/status` | SUPER_ADMIN | `{"status": "active" \| "suspended" \| "rejected"}` | `200 {"status"}`. Allowed moves: pending to active or rejected, active to suspended, suspended to active. Anything else is `422`. A salon its owner closed has no way back. Approving a salon queues one "approved" email to its owner (kind `salon_approved`) and rejecting it queues one "not approved" email (kind `salon_rejected`). Both are sent by the email worker and carry no link; suspending or reinstating sends none. |
| `GET /api/v1/admin/tenants` | SUPER_ADMIN | | Each row carries `category` and `category_id` (empty for a salon made before categories), and `owner_status` is `invited`, `temporary` (has not replaced the temporary password) or `active`. Each row's `status` is one of `pending`, `approved`, `suspended`, `rejected`, `closed`. The answer also carries `total` (salons matching the search and filters across all pages), `all_total` (all salons) and `options`: for each of `status`, `city`, `plan`, `invite`, `pin` a list of `{value, count}`, counted under the search and the other filters. |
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
| `GET /api/v1/partner/calendar-board?from=YYYY-MM-DD&to=YYYY-MM-DD` | TENANT_ADMIN. `{salon_name, branches: [{id, name}], stylists: [{id, name, specialty, branch_ids}], bookings: [{id, stylist_id, branch_id, customer_name, services, starts_at, ends_at, total, status}], leave: [{stylist_id, date}], closures: [{date, name}], working_hours: [{weekday, start_minute, end_minute}]}`. Both dates are India dates, inclusive, at most 62 days; otherwise `422`. Cancelled bookings are left out. `branches` and `branch_ids` hold active branches only (primary first); a booking's `branch_id` may be a branch closed since. `total` is a decimal string, `weekday` is 1 (Monday) to 7 (Sunday) |
| `GET /api/v1/stylist/appointments` | Array of `{id, starts_at, ends_at, status, customer_first_name, services}` for the stylist's own appointments |
| `GET /api/v1/stylist/calendar` | Array of `{id, title, starts_at, ends_at, status}` |

## Owner availability

TENANT_ADMIN, `tenant_admin.working-hours.read` / `.write`. Source: [owner_schemas.py](../backend/app/modules/availability/owner_schemas.py). `weekday` is 1 (Monday) to 7 (Sunday), minutes count from midnight in India, dates are `YYYY-MM-DD`. `{hours}` is `[{weekday, start_minute, end_minute}]`: 1 to 28 ranges with 0 <= start < end <= 1440 and no overlap on a day; `null` means the salon's hours. An id that is not an active stylist of the salon is `404`. Preview and check change nothing and count against the account read limit.

| Endpoint | Request and answer |
|---|---|
| `GET /api/v1/partner/availability?from=&to=` | At most 62 days. `{today, now_minute, salon_name, branches: [{id, name}], services: [{id, name, duration_minutes}], salon_hours, closures: [{date, name}], stylists: [{id, name, specialty, branch_ids, own_hours, version, hours, leave: [{date, reason}]}], bookings: [{id, stylist_id, customer_name, starts_at, ends_at, status}]}`. `hours` is what applies (own or salon); `version` is an opaque string. The top level also has `stylists_can_edit` and `advance_booking: {weeks, open_until, next_opening, choices[]}`, each stylist `rules: {slot_interval_minutes, advance_notice_minutes, accepts_bookings, excluded_service_ids[], version}`. Both `PUT` routes of hours take an optional `slot_interval_minutes` and answer `{version, changed, rules_version}`. Each stylist also has `date_hours: [{date, start_minute, end_minute}]` and `blocks: [{group_id, date, start_minute, end_minute, reason}]` (every day of a block that touches the range). Cancelled bookings are left out |
| `PUT /api/v1/partner/availability/{stylist_id}/hours` | `{version, hours}` -> `{version, changed}`. A week equal to the stored one is `200` with `changed: false`, whatever the version. Otherwise `409 stale_version` or `409 booking_conflict` |
| `PUT /api/v1/partner/availability/{stylist_id}/date-hours` | `{version, dates[1..31], hours: [{start_minute, end_minute}] or null}` (1 to 4 periods; `null` returns the dates to the weekly schedule) -> `{version, changed}`. `409 stale_version` or `409 booking_conflict` |
| `POST /api/v1/partner/availability/{stylist_id}/blocks` | `{from, to, start_minute, end_minute, reason}` -> `{added, group_id}`, `added` counting days. Today to 366 days ahead, at most 62 days, all saved or none; a block for today must end later than now. The same block again adds nothing. `409 block_overlap` or `409 booking_conflict` |
| `DELETE /api/v1/partner/availability/{stylist_id}/blocks/{group_id}` | `{removed}` days |
| `PUT /api/v1/partner/availability/{stylist_id}/rules` | `{version, slot_interval_minutes: 5,10,15,20,30,60, advance_notice_minutes: 0,5,10,15,30,60,120, accepts_bookings, excluded_service_ids[]}` -> `{version, changed}`. Excluded services are active services of the salon (`404` otherwise); exclusions of inactive services are kept. All excluded while accepting is `422`; `409 stale_version`. Never refused because of bookings |
| `PUT /api/v1/partner/availability/settings` | `{stylists_can_edit, advance_booking_weeks: 1 to 4 or null}`, at least one -> `{changed}`. With editing off, the stylist's own hours and days off answer `403 stylist_editing_off` |
| `POST /api/v1/partner/availability/{stylist_id}/leave` | `{from, to, reason}` or `{dates[1..62], reason}` (reason optional, up to 80) -> `{added}`. today <= `from` <= `to` <= today+366, at most 62 days; days already there are skipped. `409 booking_conflict` |
| `DELETE /api/v1/partner/availability/{stylist_id}/leave?from=&to=` | Same date limits -> `{removed}` |
| `POST /api/v1/partner/availability/{stylist_id}/check` | One of `{hours}`, `{leave: {from, to} or {dates}}`, `{date_hours: {dates, hours}}`, `{block: {from, to, start_minute, end_minute}}` -> `{conflicts: [{id, customer_name, starts_at, ends_at}]}`: future confirmed bookings that fit now and would not |
| `POST /api/v1/partner/availability/{stylist_id}/preview` | `{date, service_id, hours?}` (without `hours`, the stored ones) -> `{slots: [{start_minute, reason}], closed_reason}`. Saved date hours, blocks and booking rules apply; `hours` replaces the date's hours with the ranges of its weekday. `reason` is `null` (bookable), `past`, `too_soon`, `booked`, `break` or `blocked`; `closed_reason` is `null`, `past`, `too_far`, `holiday`, `leave`, `not_accepting`, `service_not_offered` or `closed`. `404` for a service that is not an active one of the salon |

## Owner email codes (Super Admin)

Admin audience, permission `super_admin.tenants.write`.

| Endpoint | Body | Answer and errors |
|---|---|---|
| `POST /api/v1/admin/tenants/email-code` | `{"values": {"owner_email", "owner_name"}}` | `201 {"id"}`; `409` when the address already works at a business; `422` for an address that cannot be invited; `429` after 3 sends to one address in an hour |
| `POST /api/v1/admin/tenants/email-code/{code_id}/verify` | `{"values": {"code"}}` | `204`; `422` wrong or expired; `429` after 5 wrong tries; `404` for another administrator's id |

The code has six digits and lasts 10 minutes from when the email worker sends it. A new send ends the earlier one.

## Super Admin: Tenant categories

Admin audience, permissions `super_admin.tenant_categories.read` and `.write`. A row's values are `name`, `position`, `active`, `image_upload_id` (an uploaded image, or `""`) and `tenants` (how many businesses use it).

| Endpoint | Body or query | Answer and errors |
|---|---|---|
| `GET /api/v1/admin/tenant-categories` | `search`, `status=active` or `inactive`, `sort=order`, `name`, `tenants` or `status`, `desc` | The usual filtered list |
| `POST /api/v1/admin/tenant-categories` | `{"values": {"name", "position", "active"}}`; only `name` is required | `201`; `409` when the name is taken |
| `PATCH /api/v1/admin/tenant-categories` | `{"id", "values"}` | `200`; `404`; `409` |
| `DELETE /api/v1/admin/tenant-categories/{category_id}` | | `204`; `404`; `409` while a business uses it |

## Salon onboarding and invitations

| Endpoint | Role | Body | Answer and errors |
|---|---|---|---|
| `POST /api/v1/admin/tenants` | SUPER_ADMIN | `{"values": {"name", "owner_name", "owner_email", "city", "category_id", "email_code_id"}}`, optionally with `area`, `address`, `phone` (public), `state`, `postal_code` (6 digits or empty), `plan_id` and `status` (`pending`, the default, or `approved`). `email_code_id` is a code this administrator verified for `owner_email` in the last 30 minutes | `201 {"id", "login_url", "temporary_password"}` with `Cache-Control: no-store`. The password is shown only here, must be replaced at first sign-in and dies unused after 72 hours; `null` when the owner already has a password. `409` when the owner email cannot be used for a new salon; `422` for an unverified address, an unknown or retired plan, or an unknown or inactive category; `503` without `WEB_BASE_URL` |
| `POST /api/v1/admin/tenants/{id}/temporary-password` | SUPER_ADMIN | none | The same shape, with a new password that ends the earlier one; `404` unknown salon; `409` once the owner has set their own; `429` after 20 in an hour |
| `PATCH /api/v1/admin/tenants` | SUPER_ADMIN | `{"id", "values": {...}}` with any of `name`, `address`, `phone`, `city`, `area`, `state`, `postal_code`, `status` (`approved` or `pending`), `owner_email`, `category_id` | `200`; `409` when the owner has already accepted or the email already works at a business; `422` when the email cannot be invited. Suspending and rejecting use `PATCH /api/v1/admin/tenants/{id}/status` |
| `POST /api/v1/admin/tenants/{id}/invite` | SUPER_ADMIN | none | `202 {"accepted": true}`; `404` unknown salon; `409` when the owner has already accepted |
| `POST /api/v1/partner/stylists/{id}/invite` | TENANT_ADMIN or BRANCH | none | `202 {"accepted": true}`; `404`; `409` when the stylist is not waiting for an invitation |

## Branches and branch sign-in

A branch is the role `BRANCH`. It signs in at `POST /api/v1/auth/login` with its User ID in the
`email` field and `"role": "BRANCH"`, and sees its own branch and stylists only.

| Endpoint | Role | Body | Answer and errors |
|---|---|---|---|
| `GET /api/v1/partner/branches` | TENANT_ADMIN or BRANCH | none; `limit`, `cursor`, `search` (name or User ID), `city`, `status` (`active`, `inactive`) | `rows`, `next_cursor`, `total`, `all_total`, `options.city`. A row holds `name`, `address`, `city`, `area`, `state`, `postal_code`, `phone`, `description`, `status`, `login_id`, `logo_upload_id`, `logo_url`, `stylists` (integer), `created_at`, `is_main` (boolean) |
| `GET /api/v1/partner/branches/{id}` | TENANT_ADMIN or BRANCH | none | One row; `404` |
| `POST /api/v1/partner/branches` | TENANT_ADMIN | `{"values": {"name", ...}}`; optionally the row's text fields, `status`, `logo_upload_id` (JPEG or PNG, 2 MB), and `login_id` with `password` (given together) | `201` with the row; `409` `branch_name_taken` or `login_id_taken`; `422` |
| `PATCH /api/v1/partner/branches` | TENANT_ADMIN | `{"id", "values": {...}}`; `password` sets or resets it and is never returned | `200`; `404`; `409` `main_branch`, `branch_name_taken` or `login_id_taken`; `422` |
| `DELETE /api/v1/partner/branches/{id}` | TENANT_ADMIN | none | `204`; `404`; `409` `main_branch`, `branch_has_stylists` or `branch_has_bookings`. Soft delete |
| `GET /api/v1/partner/stylists` | TENANT_ADMIN or BRANCH | none; `limit`, `cursor`, `branch_id` | Stylists; a branch sees its own |
| `POST /api/v1/partner/stylists` | TENANT_ADMIN or BRANCH | `{"values": {"name", "email"}}`, optionally `branch`, `specialty`, `bio` | `201`; `409`; `422` unknown or inactive branch |
| `PATCH /api/v1/partner/stylists` | TENANT_ADMIN or BRANCH | `{"id", "values": {...}}` | `200`; `404`; `422` |

## Stylist day off (not implemented)

**The stylist's routes are built; the owner's are not.** Owners manage leave on the Availability screen (`/api/v1/partner/availability`), so no owner day-off permission is granted and the old owner screen stays hidden. `POST` answers `409` `day_off_exists` or `day_off_has_bookings`. While the owner has switched stylist editing off, `POST` and `DELETE` answer `403` `stylist_editing_off`. Contract: [DAY_OFF_API.md](sprints/sprint-04/DAY_OFF_API.md).

| Endpoint | Role | Permission | Body | Answer |
|---|---|---|---|---|
| `GET /api/v1/stylist/day-off` | STYLIST | `stylist.day-off.read` | none | `{"rows": [{"id", "date", "note"}]}` |
| `POST /api/v1/stylist/day-off` | STYLIST | `stylist.day-off.write` | `{"date", "note"}`; `note` is optional, 80 characters at most | `201` with the new row |
| `DELETE /api/v1/stylist/day-off/{id}` | STYLIST | `stylist.day-off.write` | none | `204`; `404` for an unknown or past id |
| `GET /api/v1/partner/stylists/{stylist_id}/day-off` | TENANT_ADMIN | `tenant_admin.stylist-day-off.read` | none | `{"rows": [{"id", "date", "note"}]}` |
| `POST /api/v1/partner/stylists/{stylist_id}/day-off` | TENANT_ADMIN | `tenant_admin.stylist-day-off.write` | `{"date", "note"}`; `note` is optional, 80 characters at most | `201` with the new row |
| `DELETE /api/v1/partner/stylists/{stylist_id}/day-off/{id}` | TENANT_ADMIN | `tenant_admin.stylist-day-off.write` | none | `204`; `404` for an unknown or past id, or another salon's stylist |

## Which database role may write `identity.users` (settled for S09-08)

Super Admin user management (suspend, reactivate, force sign-out) is not built yet. The question of which login role may perform the write is settled, from the migrations:

- **Reads stay on `salon_platform`.** It has a `SELECT` policy on `identity.users` with `USING (true)` and a `SELECT` grant (migration 0002, `POLICIES` and `GRANTS`). It has **no `UPDATE` policy and no `UPDATE` column grant** on that table in any migration up to 0021, so an update under `DbRole.PLATFORM` fails on privileges before row security is even consulted.
- **Writes must run as `salon_auth` (`DbRole.AUTH`).** It holds the policy `UPDATE USING (status <> 'anonymised') WITH CHECK (status <> 'anonymised')` and the grant `UPDATE (email, name, phone, status, email_verified_at)` (migration 0002). Suspending and reactivating write `status`, so both are possible; an anonymised account can never be touched again.
- This is the pattern `backend/app/modules/tenants/service.py` already uses: read as `salon_platform`, then `switch_role(session, DbRole.AUTH)` for the write and straight back. `salon_admin_api` may take both roles (`ADMIN_API_ROLES` in `backend/app/db/roles.py`), so no new login role and no migration are needed.
- **A Super Admin's own account cannot be suspended through the API at all.** A restrictive `UPDATE` policy on `identity.users` for `salon_auth` adds `NOT identity.is_platform_admin(id)` to both `USING` and `WITH CHECK` (migration 0002, `RESTRICTIONS`). Only `salon_operator` can change such a row, and the API does not have that login. If a Super Admin must be able to suspend another Super Admin, that needs a decision and a migration.
- **Force sign-out:** `salon_platform` may update `identity.sessions` only where `audience = 'admin'`, so it can revoke admin sessions and nothing else. Revoking a customer, owner or stylist session needs `salon_auth`, which has `UPDATE USING (true)` plus `GRANT UPDATE (revoked_at, last_seen_at)`. Its restrictive rule allows setting `revoked_at` on any session, a Super Admin's included, but never un-revoking one or creating one for an admin account.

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
| `POST /api/v1/admin/uploads/presign` (SUPER_ADMIN) | as `/uploads/presign` | the same; for the home-page banner |
| `POST /api/v1/admin/uploads/{id}/complete` (SUPER_ADMIN) | none | `UploadSummary`; the caller's own file only |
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

## Super Admin account

The signed-in Super Admin's own row only. A password change needs the current password and a fresh
authenticator code, is limited to 5 tries in 15 minutes, and ends every other session.

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/account` | SUPER_ADMIN | none | `{email, name, phone, picture_upload_id}` |
| `PATCH /api/v1/admin/account` | SUPER_ADMIN | `{name, phone}` | 204 |
| `PUT /api/v1/admin/account/picture` | SUPER_ADMIN | `{upload_id}` or `{upload_id: null}` | 204; 422 `invalid_picture` |
| `POST /api/v1/admin/account/password` | SUPER_ADMIN | `{current_password, new_password, otp}` | 204; 422 `wrong_credentials`, `same_password` |

## Super Admin: Platform fees

Permissions `super_admin.fees.read` and `super_admin.fees.write`. Configuration only: nothing is charged. A slab applies from its `from_amount` up to the next slab's, so only the lower bound is stored. Amounts are decimal text with up to 2 places, 0 or more. Every change is written to the audit log.

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/fees` | SUPER_ADMIN | none | `ModuleData` rows `{from_amount, fee}`, lowest first, plus `launch_waiver` (boolean) |
| `POST /api/v1/admin/fees` | SUPER_ADMIN | `{values: {from_amount, fee}}` | 201 `{id}`; 409 when a slab already starts there |
| `PATCH /api/v1/admin/fees` | SUPER_ADMIN | `{id, values: {from_amount?, fee?}}` | `ModuleData`; 404; 409 when the amount is taken or the 0 slab would move |
| `DELETE /api/v1/admin/fees/{id}` | SUPER_ADMIN | none | 204; 404; 409 for the 0 slab |
| `PATCH /api/v1/admin/fees/waiver` | SUPER_ADMIN | `{values: {launch_waiver}}` | 204 |

## Super Admin: GST codes

Permissions `super_admin.gst_codes.read` and `super_admin.gst_codes.write`. Variable `SUPER_ADMIN_GST_CODES_PATH`. Configuration only: no GST is calculated, charged or shown on bookings, invoices or subscriptions. Each row's values are `code` (exactly six digits, unique), `name`, `description`, `rate` (decimal string, 0 to 100 with up to 2 places), `itc_allowed` (boolean), `used_for` (`salon_service` or `platform_fee`) and `active` (boolean). A service category may point at one active `salon_service` code. Every change is audited.

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/gst-codes` | SUPER_ADMIN | query `used_for` (`salon_service`, `platform_fee`), `active` (boolean) | `ModuleData` rows, active and retired alike unless `active` is given |
| `POST /api/v1/admin/gst-codes` | SUPER_ADMIN | `{"values": {"code", "name", "description"?, "rate", "itc_allowed", "used_for", "active"?}}` | `201` `{id}`; `409` when the code already exists; `422` for a bad code, rate or `used_for` |
| `PATCH /api/v1/admin/gst-codes` | SUPER_ADMIN | `{"id", "values": {...}}` with any of the fields above | `200` with the row; `404` unknown id; `409` on a duplicate code; `409` `gst_code_in_use` when retiring a code, or changing it to `platform_fee`, while a category uses it |
| `DELETE /api/v1/admin/gst-codes/{code_id}` | SUPER_ADMIN | none | `204`; `404` unknown id; `409` while a category uses the code |

## Super Admin: Reward policy

Permissions `super_admin.rewards.read` and `super_admin.rewards.write`. Variable `SUPER_ADMIN_REWARDS_PATH`. Configuration only: no points are granted or redeemed. A version is saved as a `draft`, at most one is `active`, and activating another makes the previous one `retired`. Only drafts can be edited, activated or deleted. Every change is audited. Each answer row is `{"id", "values": {"joining_points", "max_redemption", "point_value" (decimal string), "validity_days", "status"}}`.

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/rewards` | SUPER_ADMIN | none | `200` `ModuleData`: the active version first, then drafts, then retired ones |
| `POST /api/v1/admin/rewards` | SUPER_ADMIN | `{"values": {"joining_points", "max_redemption", "point_value", "validity_days"}}`, all required. Points are whole numbers from 0; `max_redemption` is points per booking; `point_value` is rupees per point, above 0; `validity_days` at least 1 | `201` with the new draft; `422` for a bad value |
| `PATCH /api/v1/admin/rewards` | SUPER_ADMIN | `{"id", "values": {...}}` with any of `joining_points`, `max_redemption`, `point_value`, `validity_days` | `200` with the row; `404` unknown id; `409` not a draft |
| `POST /api/v1/admin/rewards/{id}/activate` | SUPER_ADMIN | none | `200` with the row; `404` unknown id; `409` not a draft |
| `DELETE /api/v1/admin/rewards/{id}` | SUPER_ADMIN | none | `204`; `404` unknown id; `409` not a draft |

## Super Admin: Customer memberships

Permissions `super_admin.memberships.read` and `super_admin.memberships.write`. Variable `SUPER_ADMIN_MEMBERSHIPS_PATH`. Configuration only: nothing is sold and no credit is issued. A version is saved as a `draft`, at most one is `active`, and activating another makes the previous one `retired`. Only drafts can be edited, activated or deleted. Every change is audited. Each answer row is `{"id", "values": {"price" (decimal string), "credit_value" (decimal string), "duration_months", "status"}}`.

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/memberships` | SUPER_ADMIN | none | `200` `ModuleData`: the active version first, then drafts, then retired ones |
| `POST /api/v1/admin/memberships` | SUPER_ADMIN | `{"values": {"price", "credit_value", "duration_months"}}`, all required. Amounts are rupees, 0 or more, at most two decimals; `duration_months` is 1 to 120 | `201` with the new draft; `422` for a bad value |
| `PATCH /api/v1/admin/memberships` | SUPER_ADMIN | `{"id", "values": {...}}` with any of `price`, `credit_value`, `duration_months` | `200` with the row; `404` unknown id; `409` not a draft |
| `POST /api/v1/admin/memberships/{id}/activate` | SUPER_ADMIN | none | `200` with the row; `404` unknown id; `409` not a draft |
| `DELETE /api/v1/admin/memberships/{id}` | SUPER_ADMIN | none | `204`; `404` unknown id; `409` not a draft |

## Super Admin: Offers and promotions

Permissions `super_admin.offers.read` and `super_admin.offers.write`. Platform-funded campaigns only (`marketing.offers` rows with no tenant). Nothing is applied to a booking. Every change is audited (`offer.created`, `offer.updated`, `offer.deleted`).

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/offers` | SUPER_ADMIN | none; query `limit`, `cursor`, `search` (name or eligibility), `status` (`draft`, `active`, `paused`), `sort` (`recent`, `name`, `eligibility`, `benefit`, `status`), `desc` | rows with `total`, `all_total`, `options.status` |
| `POST /api/v1/admin/offers` | SUPER_ADMIN | `{values: {name, eligibility, discount_type, value, starts_on, ends_on, status}}`; `status` is `draft` or `active` | 201, the new row |
| `PATCH /api/v1/admin/offers` | SUPER_ADMIN | `{id, values}`, only the fields to change; `status` also takes `paused` | the row; 404 for an unknown id or a salon's offer; 422 for a move back to `draft` or from `draft` to `paused` |
| `DELETE /api/v1/admin/offers/{offer_id}` | SUPER_ADMIN | none | 204; 404 unknown id; 409 unless the offer is a draft |

Row `values`: `name`, `eligibility`, `discount_type` (`amount`, `percent`, `fixed_price`), `value` (decimal string), `starts_on`, `ends_on` (dates), `status`. `value` is more than 0 (a `fixed_price` may be 0) and a percentage is at most 100.

## Super Admin: Salon service offers

Permissions `super_admin.salon_offers.read` and `super_admin.salon_offers.write`. Salons' own offers: listed, blocked and unblocked, never created, edited or deleted here. Salons have no screen to create one yet. Every change is audited (`salon_offer.blocked`, `salon_offer.unblocked`).

| Method and path | Role | Body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/salon-offers` | SUPER_ADMIN | none; query `limit`, `cursor`, `search` (offer or salon name), `status` (`draft`, `active`, `paused`, `blocked`), `salon` (a salon's name), `validity` (`running`, `upcoming`, `expired`, by India date), `sort` (`recent`, `name`, `salon`, `price`, `validity`, `status`), `desc` | rows with `total`, `all_total`, `options` for `status`, `salon` and `validity` |
| `PATCH /api/v1/admin/salon-offers` | SUPER_ADMIN | `{id, values: {moderation}}`, `blocked` or `approved` | the row; 404 for an unknown id or a platform campaign |

Row `values`: `name`, `salon_name`, `services` (names, comma separated), `discount_type`, `value` (decimal string), `starts_on`, `ends_on`, `status` (the salon's own), `moderation`. A blocked offer counts as `blocked` in the `status` filter whatever its own status.

## Super Admin: Growth and campaigns

Permissions `super_admin.campaigns.read` and `super_admin.campaigns.write`. Drafts only: nothing is
sent, granted, placed or sold. Every write is audited (`campaign.created`, `campaign.updated`,
`campaign.deleted`).

| Method and path | Role | Body or query | Answer |
|---|---|---|---|
| `GET /api/v1/admin/campaigns` | SUPER_ADMIN | `limit`, `cursor`, `search` (name), `kind`, `sort` (`recent`, `name`, `kind`), `desc` | `FilteredList`; `options.kind` |
| `POST /api/v1/admin/campaigns` | SUPER_ADMIN | `{values: {kind, name, config}}` | 201 `ModuleData`; 409 for a second referral draft |
| `PATCH /api/v1/admin/campaigns` | SUPER_ADMIN | `{id, values: {kind, name, config}}`, the whole draft | `ModuleData`; 404; 422 if `kind` differs |
| `DELETE /api/v1/admin/campaigns/{id}` | SUPER_ADMIN | none | 204; 404 |

A row's values are `kind`, `name`, `updated_at` and the keys of its `config`:

| `kind` | `config` |
|---|---|
| `referral` (`name` optional, "Referral policy") | `referrer_points`, `friend_points` (0 to 1000000), `invite_limit` (1 to 10000) |
| `sponsored` | `placement_note` (1 to 500 characters), `starts_on`, `ends_on` (dates, end not before start) |
| `package` | `services` (1 to 500 characters), `visits` (2 to 1000), `price` (decimal string above 0) |

## Super Admin: Review moderation

Permissions `super_admin.reviews.read` and `super_admin.reviews.write`. Super Admin changes a
review's status only. Nothing writes reviews yet. A change is audited against the salon
(`review.hidden`, `review.restored`).

| Method and path | Role | Body or query | Answer |
|---|---|---|---|
| `GET /api/v1/admin/reviews` | SUPER_ADMIN | `limit`, `cursor`, `search` (text, customer or salon), `status` (`visible`, `hidden`), `rating` (1 to 5), `salon` (name), `sort` (`recent`, `rating`, `salon`, `customer`, `status`), `desc` | `FilteredList`; rows carry `body`, `customer_name`, `salon_name`, `rating`, `status`, `created_at` |
| `PATCH /api/v1/admin/reviews` | SUPER_ADMIN | `{id, values: {status}}` | `ModuleData`; 404 |

## Super Admin: Notifications

Nothing is sent. The list is worked out from salons and reviews (newest 200); only the read mark is stored, per admin. Permissions `super_admin.notifications.read` and `.write`.

| Endpoint | Role | Parameters or body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/notifications` | SUPER_ADMIN | `limit`, `cursor`, `state` (`unread`, `read`), `category` (`salons`, `reviews`) | `FilteredList` with `unread`; rows carry `category`, `title`, `body`, `href`, `at`, `read` |
| `POST /api/v1/admin/notifications/read` | SUPER_ADMIN | `{values: {key}}` or `{values: {all: true}}` | 204; 404 for an unknown key |

## Super Admin: Dynamic menus

A record of each portal's menu. **No portal reads it yet.** Permissions `super_admin.menus.read` and `.write`. Every change is audited.

| Endpoint | Role | Parameters or body | Answer |
|---|---|---|---|
| `GET /api/v1/admin/menus` | SUPER_ADMIN | `limit`, `cursor`, `search` (label or route), `portal` (`customer`, `salon`, `stylist`, `admin`), `status` (`active`, `hidden`), `sort` (`order`, `label`, `portal`, `route`), `desc` | `FilteredList`; rows carry `portal`, `label`, `route`, `position`, `active` |
| `POST /api/v1/admin/menus` | SUPER_ADMIN | `{values: {portal, label, route, position?, active?}}` | 201 `ModuleData`; 409 when the portal already has that route |
| `PATCH /api/v1/admin/menus` | SUPER_ADMIN | `{id, values}`, any of the fields above | `ModuleData`; 404, 409 |
| `DELETE /api/v1/admin/menus/{id}` | SUPER_ADMIN | | 204; 404 |

