# API Contract (as the frontend expects it)

**Status: the sections below were written from the frontend in the 2026-12-13 audit; the backend now exists and implements them, but only unit tests have run against it (no database tests have run in the QA gate).** The Sprint 6 endpoints below are written from the merged backend. This file records what the frontend sends and accepts, so that a backend can be checked against it. Audit date: 2026-12-13.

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
| Money and ratings must be JSON numbers | Pydantic v2 serializes `Decimal` as a string; convert or serialize as a number |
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

Bearer token, no body. The response is ignored. The backend must revoke the token.

## Public marketplace

### `GET /public/salons` (`API_MARKETPLACE_PATH`), no auth

Returns the whole catalogue as an array. No query parameters or pagination.

```ts
type Salon = {
  id: string; name: string; city: string; area: string; description: string;
  rating: number | null;            // 0-5
  services: { id: string; name: string; category: 'Hair'|'Skin'|'Nails'|'Spa'|'Grooming'; price: number; minutes: number }[];
  stylists: { id: string; name: string; specialty: string; bio: string }[];
};
```

Note: the path lacks the `/api/v1` prefix used elsewhere.

## Customer booking

All need a `CUSTOMER` bearer token except registration. Schemas: [model.ts](../frontend/apps/web/features/booking/model.ts). HTTP 409 shows "Availability changed"; other errors are generic. Ids are 1-128 characters.

| Method and path | Variable | Request | Response |
|---|---|---|---|
| `POST /api/v1/booking/availability` | `BOOKING_AVAILABILITY_PATH` | `Selection` | `Slot[]` |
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
type Hold        = { id: string; expires_at: DateTime; total: number; currency: 'INR' };
type Appointment = { id: string; salon_id: string; salon_name: string; start: DateTime; status: string; total: number; can_cancel: boolean; can_reschedule: boolean };
type Profile     = { name: string /* 1-120 */; email: string; phone: string /* max 30 */ };
```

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
| categories | `categories` | `CATEGORIES` | `name`, `description` |
| services | `services` | `SERVICES` | `name`, `price` (number), `duration_minutes` (positive integer) |
| stylists | `stylists` | `STYLISTS` | `name`, `email` |
| staff | `staff` | `STAFF` | `name`, `email`, `role` (free text) |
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
| tenants | `tenants` | `TENANTS` | read only |
| users | `users` | `USERS` | read only |
| plans | `plans` | `PLANS` | `name`, `price` (number), `billing_interval` (free text) |
| subscriptions | `subscriptions` | `SUBSCRIPTIONS` | assign only: `tenant_id`, `plan_id` (UUIDs), `POST`; see [Sprint 6 endpoints](#sprint-6-endpoints) |
| categories | `categories` | `CATEGORIES` | `name`, `description` |
| audit | `audit` | `AUDIT` | read only |
| reports | `reports` | `REPORTS` | read only; one row per day for the last 30 days |
| settings | `settings` | `SETTINGS` | `booking_hold_minutes` (1 to 60), `max_sessions` (1 to 20); one row, id `platform` |

Permission names are `<prefix><screen>.read` and `<prefix><screen>.write`, for example `tenant_admin.working-hours.write`. They were chosen by the frontend and are not confirmed.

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

## Required server-side checks

The client controls every id and can edit the role and screen arguments of a server action. The backend must:

1. Derive tenant, branch and stylist scope from the token, never from the request.
2. Check ownership of every `id`, `hold_id`, `appointment_id`, `reschedule_id`, `salon_id`, `stylist_id` and `service_ids` value.
3. Allow-list assignable staff roles.
4. Require MFA and a separate token audience for `SUPER_ADMIN`.
5. Rate limit sign-in and registration.

## Not yet defined

No contract exists for: deleting records other than a person's own account, staff-created bookings, permissions assignment, owner sign-up, password reset, email verification, MFA enrollment, payments, notifications, reviews, report export, image upload, or location search.
