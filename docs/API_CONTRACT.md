# API Contract (as the frontend expects it)

**Status: every endpoint here is Unverified.** No backend or OpenAPI document is in the workspace. This file records what the frontend sends and accepts, so that a backend can be checked against it. Audit date: 2026-12-13.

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
{ "role": "SUPER_ADMIN | TENANT_ADMIN | STYLIST | CUSTOMER", "permissions": ["string"], "display_name": "string, optional", "mfa_verified": "boolean, optional" }
```

Admin requires `mfa_verified: true`. Called on every protected page, usually twice.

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
| subscriptions | `subscriptions` | `SUBSCRIPTIONS` | read only |
| categories | `categories` | `CATEGORIES` | `name`, `description` |
| audit | `audit` | `AUDIT` | read only |
| reports | `reports` | `REPORTS` | read only |
| settings | `settings` | `SETTINGS` | read only |

Permission names are `<prefix><screen>.read` and `<prefix><screen>.write`, for example `tenant_admin.working-hours.write`. They were chosen by the frontend and are not confirmed.

## Required server-side checks

The client controls every id and can edit the role and screen arguments of a server action. The backend must:

1. Derive tenant, branch and stylist scope from the token, never from the request.
2. Check ownership of every `id`, `hold_id`, `appointment_id`, `reschedule_id`, `salon_id`, `stylist_id` and `service_ids` value.
3. Allow-list assignable staff roles.
4. Require MFA and a separate token audience for `SUPER_ADMIN`.
5. Rate limit sign-in and registration.

## Not yet defined

No contract exists for: deleting records, appointment status changes, staff-created bookings, permissions assignment, tenant approval or suspension, owner sign-up, password reset, email verification, MFA enrollment, payments, notifications, reviews, report export, image upload, or location search.
