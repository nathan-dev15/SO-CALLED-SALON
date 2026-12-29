# Backend API design

**Task:** S1-01. **Author:** Vikram. **Date:** 2026-12-13. **Status:** draft for Product Owner approval. No backend code exists or has been written.

Inputs: [API_CONTRACT.md](API_CONTRACT.md) (request and response shapes are not repeated here), [BUSINESS_RULES_PROPOSED.md](BUSINESS_RULES_PROPOSED.md) (not yet approved), [BACKEND_PROPOSAL.md](BACKEND_PROPOSAL.md) option B, [BUG_REPORT.md](BUG_REPORT.md). Tables, constraints and row-level security policies belong to `DATABASE_DESIGN.md`; this document only names the data needed.

Numbers marked "proposed" are defaults that can be changed by configuration. **TBD** means undecided.

## 1. Decisions to approve

| No. | Decision | Recommendation | Why |
|---|---|---|---|
| A1 | Token type | Opaque random token with a server-side session. No JWT, no refresh token | Logout, deactivation and permission removal must act on the next request, so a lookup is needed anyway. The frontend treats the token as a string |
| A2 | Marketplace "salon" | One listing per branch; `salon_id` is the branch id | Branches without changing the booking contract |
| A3 | Permissions | Fixed role-to-permission map in code. No custom roles, no permission tables | Four fixed roles |
| A4 | Multi-salon staff | Data model allows it; the API allows one active staff membership per person until a salon switcher exists | The login and session contract cannot say which salon (conflict C1) |
| A5 | Trusted client IP | The Next.js servers send it with a shared key (frontend change F1) | Without it every user has the same IP (SEC-02) |
| A6 | Rate limit storage | PostgreSQL. No Redis | Enough for 100 salons and 50 concurrent bookers |
| A7 | Email verification | Required before first sign-in | Otherwise anyone can register another person's address |

## 2. Module layout

```
backend/app/
  main.py          app factory, routers, redirect_slashes=False
  cli.py           create or reset Super Admin, anonymise a person
  core/            config, logging, errors, security, rate limit, shared schemas
  api/             dependencies: session, current user, tenant scope, permission
  modules/
    identity/      login, session, logout, TOTP, registration, reset, invitations, profiles
    tenants/       onboarding, approval
    salons/        profile, branches, public marketplace
    catalog/       global categories, services
    staff/         stylists
    availability/  working hours, holidays, stylist availability
    billing/       plans, subscriptions
    admin/         users, audit, reports, settings, dashboards
  booking/         slots, holds, appointments, calendars, customer lists   (Surya)
  integrations/    email behind an interface                               (Surya)
  jobs/            email outbox, hold and token clean-up                   (Surya)
  db/              session, SQLAlchemy models                              (Karthik)
backend/migrations/                                                        (Karthik)
backend/tests/     unit, integration, db
```

| Rule | Detail |
|---|---|
| Module files | `router.py`, `schemas.py`, `service.py`, `repository.py`; only the ones needed |
| Layers | Router: HTTP and dependencies only. Service: business rules and the transaction. Repository: SQL only, no HTTP |
| Cross-module | Call the other module's service, never its repository |
| Screens | Explicit routes and Pydantic models per screen. No generic table engine |
| Injection | FastAPI `Depends` for database session, clock, email sender and caller scope |
| Ownership | Vikram: `core`, `api`, `modules`, `cli.py`. Others as marked above |
| Proposed packages | FastAPI, Uvicorn, Pydantic, SQLAlchemy 2, Alembic, psycopg, argon2-cffi, pyotp, cryptography, pytest, httpx. Versions pinned and licences checked when added |

## 3. API conventions

| Topic | Rule |
|---|---|
| Base | Mounted at the origin root; paths exactly as in the contract, no trailing slash. `/public/salons` keeps its unprefixed path |
| Input | Unknown fields rejected. Strings trimmed; management fields up to 500 characters |
| Output | "Optional" fields omitted, never `null`. Money and rating as JSON numbers. Datetimes with offset. Ids are UUID strings |
| Time | Stored as UTC; `date` means the Asia/Kolkata calendar date |
| CORS, CSRF | None: bearer token, server to server, no backend cookies |
| Caching | `Cache-Control: no-store` on everything except `/public/salons` |
| Errors | `{"error": {"code", "message", "request_id"}}`. No stack traces; validation errors never echo input values |
| Production | OpenAPI and docs pages off; startup fails if a required secret is missing; HTTPS only |
| Logging | Structured, with request id, user, tenant, route, status, duration. Never passwords, tokens, codes or keys |

| Status | Meaning (not repeated in the endpoint tables) |
|---|---|
| 401 | No session, or token unknown, expired or revoked |
| 403 | Wrong role or audience, or missing permission |
| 404 | Not found, or belongs to someone else (existence is not revealed) |
| 409 | Conflict with current state. In booking the frontend shows "Availability changed" |
| 422 | Invalid body or query, or a business rule refusal |
| 429 | Rate limit, with `Retry-After` |
| 503 | Dependency unavailable |

## 4. Authentication and sessions

### 4.1 Accounts and sessions

| Topic | Design |
|---|---|
| Identity | One account per person, keyed by lower-cased email. Super Admin accounts are dedicated and hold no other role |
| Password | 12 to 128 characters, Argon2id |
| Token | 256 random bits, base64url; only its hash is stored |
| Session data | Token hash, account, role, audience (`app` or `admin`), membership and tenant, created, expires, revoked, MFA verified |
| Lifetime | 3600 s absolute, matching the cookie (`expires_in: 3600`). Idle timeout TBD (proposed 15 minutes for admin only) |
| Role at login | The request's `role` is only a request; the server checks the account really holds it |
| Failure | Unknown email, wrong password, wrong code, wrong role, unverified or disabled account: the same 401 body and comparable timing |
| Per request | Session, account status, membership and tenant are loaded from the database, so deactivation takes effect at once |

| Role | May sign in when |
|---|---|
| `CUSTOMER` | Verified, active, not a Super Admin account |
| `TENANT_ADMIN` | Active owner membership. A salon awaiting approval may still be set up |
| `STYLIST` | Active stylist membership |
| `SUPER_ADMIN` | Super Admin account with a valid TOTP code |

### 4.2 Revocation (SEC-13)

| Event | Sessions revoked |
|---|---|
| Logout | The presented one |
| Password set by reset or invitation | All of the account |
| Account or membership deactivated | All affected |
| Sign-in | Super Admin: all earlier ones. Others: oldest beyond 5 (proposed) |

The frontend sends no old token at sign-in and ignores a failed logout, so the backend alone cannot fully close SEC-13. Frontend change F7 does; the 1-hour expiry is the limit until then.

### 4.3 Super Admin MFA (SEC-06)

| Topic | Design |
|---|---|
| Method | TOTP (RFC 6238), six digits, 30 s, one step of clock drift. A used step cannot be used again |
| Enforcement | No token is issued without a valid `otp`; missing or non-numeric is a 401. There is no half-signed-in state |
| Audience | `/api/v1/admin/*` accepts only `admin` sessions; all other protected routes refuse them, except session and logout |
| Enrolment | `cli.py` on the server creates the account, prints the `otpauth` URI once. No HTTP endpoint |
| Recovery | Another operator re-runs the CLI, which resets password and secret and revokes sessions. No recovery codes |
| Secret storage | Encrypted with a key from the environment |
| Origin | After F1, Super Admin login and admin routes also require the admin app's key |

### 4.4 One-time links

All tokens are 256-bit, stored hashed, single use, and replaced by a newer one of the same kind. Links point to the web app (configured URL); those pages must send `Referrer-Policy: no-referrer`.

| Kind | Lifetime (proposed) | Effect |
|---|---|---|
| Email verification | 24 h | Verifies the account. Registering again while unverified replaces the password and the old link |
| Password reset | 30 min | Sets a new password, verifies the email, revokes sessions. Not for Super Admin |
| Invitation (owner, stylist) | 72 h | Sets the password (even on an existing account), verifies the email, activates the membership, revokes sessions |

No SMS or mobile OTP: TBD (REQUIREMENTS AUTH-7). The `otp` field is used only for Super Admin.

### 4.5 Trusted caller (SEC-02)

| Header | From | Rule |
|---|---|---|
| `X-BFF-Key` | Each Next.js server, one key per app | Compared in constant time |
| `X-Client-IP` | Same | Used only with a valid key; otherwise the peer address is used and per-IP limits are skipped for authentication calls |
| `X-Request-ID` | Same | Logged; generated if absent |

Requiring the key on every non-health request is a proposed second step once both apps send it. How the hosting platform gives Next.js the real client IP is TBD (hosting not chosen).

## 5. Roles and permissions

Names are the frontend's (`config.ts`). The session returns the list for the role; the frontend builds its menu from it, so a permission not granted hides the screen. Customers have an empty list and are authorised by role.

| Screen | `tenant_admin.` owner | Note |
|---|---|---|
| `dashboard` | read | |
| `salon`, `branches`, `services`, `stylists`, `working-hours`, `holidays` | read, write | |
| `categories` | read | Global list (business rule 4) |
| `staff` | not granted | No assignable role exists (conflict C2) |
| `customers`, `subscriptions`, `calendar`, `stylist-calendar` | read | |
| `appointments` | read, write | Write is for completed and no-show (needs F8) |

| Screen | `stylist.` |
|---|---|
| `dashboard`, `appointments`, `calendar` | read |
| `availability`, `profile` | read, write |

| Screen | `super_admin.` |
|---|---|
| `tenants`, `plans`, `subscriptions`, `categories` | read, write |
| `dashboard`, `users`, `audit`, `reports`, `settings` | read |

Every route declares its allowed role and permission through one dependency. A test fails if any route other than the listed public ones has no declaration (default deny).

## 6. Tenant isolation rules

| No. | Rule |
|---|---|
| T1 | Tenant, branch and stylist scope come from the session. No request field selects a tenant |
| T2 | Every tenant-data repository method requires a scope object; there is no unscoped variant for owner or stylist use |
| T3 | Every id in a request (`id`, `hold_id`, `appointment_id`, `reschedule_id`, `slot_id`, `stylist_id`, `service_ids`, `salon_id`) is looked up inside the caller's scope or the chosen salon. Failure is 404 (SEC-05) |
| T4 | Row-level security is the backstop: the API sets account and tenant for each transaction and uses a least-privilege role without bypass |
| T5 | A stylist sees only their own appointments, availability and profile |
| T6 | A customer sees only their own holds, appointments and profile |
| T7 | A salon sees a customer only through bookings with it, and only that history |
| T8 | Public data: approved, not suspended, active records only, through an explicit field list |
| T9 | Super Admin cross-tenant access uses separate admin services; every admin write is audited |
| T10 | Jobs set the tenant context for each item |
| T11 | An owner cannot assign platform or owner roles (SEC-04), change a person's login email after they accept, or change their account name; the salon keeps its own display name per membership |
| T12 | No shared cache of tenant or user data |

## 7. Endpoints the frontend already calls

### 7.1 Authentication and public

| Method and path | Who | Request, response | Specific behaviour and errors | Data needed |
|---|---|---|---|---|
| `POST /api/v1/auth/login` | Public | Contract | 401 for every failure; 429 | Account, password hash, TOTP secret, memberships |
| `GET /api/v1/session` | Any session | `role`, `permissions`, `display_name` if set, `mfa_verified` for Super Admin | 401. Must be cheap: called several times per page | Session, account, membership |
| `POST /api/v1/auth/logout` | Any session | None; 204 | 204 also for an already invalid token | Session |
| `GET /public/salons` | Public | `Salon[]` | Listed only if tenant approved, not suspended, branch active with a city and at least one stylist, and at least one active service. `rating` null; missing text `""`. Cached 60 s | Salon name, branch city, area, description, services with category, price, minutes, stylists with specialty, bio |

### 7.2 Customer

All need a `CUSTOMER` session except registration. Request and response shapes are the contract's.

| Method and path | Behaviour | Specific errors | Data needed |
|---|---|---|---|
| `POST /api/v1/customer/register` | Always `{accepted: true}`, also for a known email (that person gets an email instead) | 422, 429 | Account, phone, verification token |
| `GET /api/v1/customer/profile` | Own profile; `phone` `""` if unset | | Name, email, phone |
| `PATCH /api/v1/customer/profile` | Updates name and phone | 422 if email differs (changing it needs re-verification: TBD) | Same |
| `POST /api/v1/booking/availability` | Slots for one date; empty list if none or salon not taking bookings. Past times excluded | 404 salon, service or stylist; 422 past or impossible date (SEC-16) | Durations, hours, stylist availability, holidays, appointments, live holds |
| `POST /api/v1/booking/holds` | 120 s exclusive hold; assigns a stylist if none chosen; price fixed here. One live hold per customer, a new one replaces it (proposed) | 409 slot taken or salon not taking bookings; 422 `request_id` reused with a different body, or reschedule not allowed; 404 | Hold, owner, stylist, services and prices, `request_id` |
| `POST /api/v1/booking/confirm` | Turns the hold into an appointment in one transaction. Repeats return the same appointment. A reschedule moves the existing appointment and keeps its id | 409 hold expired, released or slot lost; 404 | Hold, appointment, history, email outbox |
| `POST /api/v1/booking/release` | `released: true` when no longer held, `false` if already confirmed | 404 | Hold |
| `POST /api/v1/booking/cancel` | Returns the appointment as `cancelled`; repeating is harmless | 422 less than 2 h before start, or status not cancellable; 404 | Appointment, history, email outbox |
| `GET /api/v1/customer/appointments` | Newest first, capped at 200 (proposed; contract has no paging) | | Appointment, salon name, total |

Booking rules behind these:

| Topic | Rule |
|---|---|
| Flags | `can_cancel`: confirmed and at least 2 h before start. `can_reschedule`: the same and the salon takes new bookings |
| Slot | Branch working hours intersected with stylist availability (no rows means branch hours), minus holidays, appointments and live holds. Duration is the sum of the services |
| Slot id | Opaque start identifier; the server recomputes and rechecks everything at hold time |
| Slot step, minimum notice, furthest date, buffer | TBD. Proposed: 15 min, 60 min, 60 days, none |
| Stylist and services | Every active stylist of a branch performs every active service (no assignment screen exists). Assignment is TBD |
| Overlap | Refused by the database, per person, for 50 simultaneous requests: one succeeds, the rest get 409 |

### 7.3 Management: common rules

| Topic | Rule |
|---|---|
| Who | `GET` needs the screen's `.read`, `POST` and `PATCH` its `.write`, on the matching role |
| Lists | `limit` 1 to 100 (default 50), opaque `cursor` of at most 500 characters |
| Calendars | `from`, `days` 1 to 31; all events in range, no paging |
| Response | `ModuleData`; each row's `values` includes every writable field |
| Writes | `POST {values}` returns 201; `PATCH {id, values}` returns 200. Allow-listed fields only |
| Common errors | 404 unknown or foreign `id`; 409 duplicate or overlap; 422 bad value |
| No version field | Last write wins; duplicates are stopped by uniqueness rules (SEC-09) |

### 7.4 Owner: `/api/v1/partner/` (role `TENANT_ADMIN`)

| Path | Methods | Writable values | Returns (row values or other) | Specific behaviour |
|---|---|---|---|---|
| `dashboard` | GET | | Metrics: appointments today, next 7 days; completed, cancelled, no-show and booked value this month. Definitions TBD | |
| `salon` | GET, POST, PATCH | `name`, `address`, `phone`; optional `city`, `area`, `description` | Same | One row. POST is 409 |
| `branches` | GET, POST, PATCH | As `salon` | Same | New branch is listed only once it has a city and a stylist |
| `categories` | GET | | `name`, `description` | POST and PATCH are 403 |
| `services` | GET, POST, PATCH | `name`, `price` (0 or more), `duration_minutes` (whole, above 0), `category` | Same | `category` required on create (F3) |
| `stylists` | GET, POST, PATCH | `name`, `email`; optional `branch`, `specialty`, `bio` | Same plus `status` (invited, active) | POST sends an invitation; default branch is the first. Email editable only while invited (re-issues the link), else 422 |
| `working-hours` | GET, POST, PATCH | `day`, `start`, `end` | Same | `day` must be a weekday name; `end` after `start`; overlap 409. Applies to all branches |
| `holidays` | GET, POST, PATCH | `name`, `date` | Same | All branches. 409 if confirmed appointments exist that day (handling TBD) |
| `customers` | GET | | `name`, `email`, `phone`, `visits`, `last_visit` | Only this salon's bookings |
| `subscriptions` | GET | | `plan`, `price`, `billing_interval`, `status` | |
| `appointments` | GET | | `date`, `time`, `customer`, `services`, `stylist`, `status`, `total` | Upcoming first |
| `calendar`, `stylist-calendar` | GET | | `events`; title is customer name and services | All statuses shown |
| `staff` | none | | Not built in release 1 | Conflict C2 |

### 7.5 Stylist: `/api/v1/stylist/` (role `STYLIST`, own data only)

| Path | Methods | Writable values | Returns | Specific behaviour |
|---|---|---|---|---|
| `dashboard` | GET | | Metrics: appointments today, next 7 days (TBD) | |
| `appointments` | GET | | `date`, `time`, `customer`, `services`, `status` | Customer first name only; no contact details (TBD) |
| `calendar` | GET | | `events` | Same detail as above |
| `availability` | GET, POST, PATCH | `day`, `start`, `end` | Same | Validation as working hours. Existing appointments are kept |
| `profile` | GET, POST, PATCH | `name`, `phone` | Same | One row. POST is 409. Changes this salon's record only |

### 7.6 Super Admin: `/api/v1/admin/` (role `SUPER_ADMIN`, admin audience)

| Path | Methods | Writable values | Returns | Specific behaviour |
|---|---|---|---|---|
| `dashboard` | GET | | Metrics: salons by status, customers, bookings in 30 days (TBD) | |
| `tenants` | GET | | `name`, `owner_name`, `owner_email`, `city`, `area`, `status` | Writes are new (section 8) |
| `users` | GET | | `name`, `email`, `roles`, `status` | |
| `plans` | GET, POST, PATCH | `name`, `price`, `billing_interval` | Same | Interval `monthly` or `yearly` (proposed) |
| `subscriptions` | GET | | `tenant`, `plan`, `status` | Writes are new (section 8) |
| `categories` | GET, POST, PATCH | `name`, `description` | Same | Until F11, names are limited to the five the marketplace accepts; others are 422 |
| `audit` | GET | | `time`, `actor`, `action`, `target` | Read only, append only |
| `reports` | GET | | Metrics and rows (content TBD) | |
| `settings` | GET | | Rows: hold seconds, cancel window and other effective values | Read only; set by configuration |

## 8. New endpoints

None is called today. Each needs the frontend change shown, except health checks.

| Method and path | Who | Request | Response | Specific errors | Data needed | Change |
|---|---|---|---|---|---|---|
| `POST /api/v1/auth/email/verify` | Public | `{token}` | 204 | 422 bad or expired token | Verification token | F6 |
| `POST /api/v1/auth/email/resend` | Public | `{email}` | 202 `{accepted: true}` always | 429 | Account | F6 |
| `POST /api/v1/auth/password/forgot` | Public | `{email}` | 202 `{accepted: true}` always | 429 | Account, reset token, outbox | F2 |
| `POST /api/v1/auth/password/reset` | Public | `{token, password}` | 204 | 422 | Reset token, sessions | F2 |
| `POST /api/v1/auth/invitations/accept` | Public | `{token, password}` | 204 | 422; 409 already active staff elsewhere (A4) | Invitation, account, membership | F2 |
| `POST /api/v1/admin/tenants` | `super_admin.tenants.write` | `{values: {name, owner_name, owner_email, city, area}}` | 201 `{id}`; status `pending`, subscription `trial`, invitation sent | 409 duplicate | Tenant, first branch, subscription, invitation | F4 |
| `PATCH /api/v1/admin/tenants` | Same | `{id, values: {name?, city?, area?, status?}}`, status `approved` or `pending` | 200 | 404; 422 | Tenant, audit | F4 |
| `POST /api/v1/admin/tenants/{id}/invite` | Same | none | 202; resends the owner invitation | 409 already accepted | Invitation | F4 |
| `PATCH /api/v1/admin/subscriptions` | `super_admin.subscriptions.write` | `{id, values: {plan?, status?}}`, status `trial`, `active`, `suspended` | 200 | 404; 422 | Subscription, history, audit | F5 |
| `POST /api/v1/partner/appointments/{id}/status` | `tenant_admin.appointments.write` | `{status: "completed" or "no_show"}` | 200 | 404; 422 before start time or from `cancelled` | Appointment, history | F8 |
| `DELETE /api/v1/partner/{working-hours or holidays}/{id}` | Matching `.write` | none | 204 | 404 | The row | F9 |
| `DELETE /api/v1/stylist/availability/{id}` | `stylist.availability.write` | none | 204 | 404 | The row | F9 |
| `DELETE /api/v1/partner/{branches, services or stylists}/{id}` | Matching `.write` | none | 204; deactivates, history kept | 404; 409 future appointments or last branch | Active flag, sessions | F9 |
| `GET /api/v1/session/memberships`, `POST /api/v1/session/tenant` | Staff session | `{membership_id}` | List; switched session | 404 | Memberships | F12, later |
| `GET /health/live`, `GET /health/ready` | Infrastructure | none | 200 | 503 | Database ping | none |

## 9. Rate limiting (SEC-02)

All numbers are proposed and configurable. Limits are checked before password hashing. There is no permanent lock-out.

| Call | Limit | Key |
|---|---|---|
| Login failures | 5 per 15 min | Account and IP |
| Login failures | 20 per 15 min | Account, any IP |
| Login failures | 30 per 15 min | IP |
| Super Admin login failures | 5 per 15 min | Account |
| Registration | 5 per hour; 3 per hour; 100 per hour | IP; email; all |
| Resend, forgot password | 3 per hour; 10 per hour | Email; IP |
| Verify, reset, accept | 10 per hour | IP |
| Availability | 60 per min | Account |
| Hold | 10 per min | Account |
| Confirm, release, cancel | 20 per min | Account |
| Other writes; other reads | 60; 300 per min | Account |
| Public marketplace | 120 per min; one salon 600 per min, counted apart | Client IP, only after F1; before it rely on the cache. The web server reads one salon for every logo and banner it serves |
| Invitations | 20 per hour | Tenant |

Data needed: hashed key, time window, count. A gateway limit in front of the API is still recommended (deployment TBD).

## 10. Frontend changes

**Forced:** release 1 cannot meet its purpose or close the named defect without these.

| ID | App | Change | Why |
|---|---|---|---|
| F1 | both | `lib/backend.ts` sends `X-BFF-Key`, `X-Client-IP`, `X-Request-ID` | Per-IP limits (SEC-02) |
| F2 | web | Pages to accept an invitation, request and complete a password reset | No owner or stylist could ever sign in |
| F3 | web | `category` option list on the services screen | Marketplace needs a category per service |
| F4 | admin | Create salon with owner details, approve, resend invitation | Screen is read only; rule 10 |
| F5 | admin | Edit subscription plan and status | Screen is read only; rule 6 |
| F6 | web | Email verification page and resend | Only if A7 is approved |
| F7 | both | Sign-in logs out the old token first; sign-out reports a failed revocation | SEC-13 |

**Needed for a rule or feature**, can follow:

| ID | App | Change | Until then |
|---|---|---|---|
| F8 | web | Mark completed or no-show | Statuses stay `confirmed` |
| F9 | web | Delete and deactivate buttons | Nothing can be removed, including a wrong holiday |
| F10 | web | `city`, `area`, `description` on salon and branches; `branch`, `specialty`, `bio` on stylists | Extra branches cannot be listed; stylists stay in the first branch |
| F11 | web | Accept any category name, not a fixed five | Super Admin cannot add categories |
| F12 | web | Salon switcher | One salon per staff member |
| F13 | web | Show the assigned stylist (the new field is ignored by the current schema); send `reschedule_id` with availability | Customer is not told the stylist; cannot shift a booking to an overlapping time |

Existing Sprint 1 work fits: S1-06 (six-digit admin code, SEC-06) and S1-05 (SEC-04, SEC-05). For SEC-04 the server side is: no staff route and no role field in any request. SEC-03 is closed by building the contract paths.

## 11. Conflicts with the proposed business rules

| ID | Rule | Conflict | Proposed handling |
|---|---|---|---|
| C1 | 2: a person can be staff at several businesses | Login and session carry no business; scope must come from the token | A4: one active membership until F12 |
| C2 | 3: four roles only | The staff screen asks for a free-text `role`; the only assignable one is stylist, which has its own screen | Do not grant `tenant_admin.staff.*`. Alternative: staff as job-title records with no sign-in (TBD) |
| C3 | 4: global categories | Owner screen can write categories; services screen has none; marketplace fixes five names | Read only for owners; F3; F11 |
| C4 | 6: Super Admin records subscriptions | Admin screen is read only | F5 |
| C5 | 7: owner marks no-show; 8: `completed` | No action exists, and no rule says who completes | Owner marks both (F8). Automatic completion: TBD |
| C6 | 9: email for confirmed, rescheduled, cancelled only | Invitations, verification and reset also need email | Read rule 9 as booking notices; account emails are additional |
| C7 | 10: invite and approve | Admin screen is read only; no invitation page | F2, F4 |
| C8 | 14: deletion anonymises bookings | No screen or route | `cli.py` command in release 1 |
| C9 | 2: one or more branches | Booking, working hours and holidays have no branch | A2; hours and holidays apply to all branches |

## 12. Delivery order

Each sprint ends with unit and integration tests, then one QA run. Sprint 1 is this design.

| Sprint | Backend | Frontend | Exit check |
|---|---|---|---|
| 2: foundation and identity | Skeleton, config, errors, health; login, session, logout, TOTP and CLI; permission and tenant scope; rate limits; two-tenant isolation test harness | F1, F7 | Every role signs in; admin refused without a code; every route has a declared permission |
| 3: salons and catalogue | Tenant onboarding, invitations, reset, email sending; salon, branches, categories, services, stylists, hours, holidays, availability, stylist profile; public marketplace | F2, F3, F4 | An invited owner sets up a salon that appears publicly after approval; cross-tenant tests pass |
| 4: booking | Registration and verification, customer profile, slots, holds, confirm, release, cancel, reschedule, booking emails, clean-up jobs | F6, F13 | 50 concurrent holds give one success; expiry and idempotency tests pass |
| 5: operations | Calendars, appointment and customer lists, dashboards, status changes, delete and deactivate | F8, F9, F10 | Every owner and stylist screen loads with real data |
| 6: platform and hardening | Plans, subscriptions, users, audit, reports, settings, anonymise; security review | F5, F11, F12 | No open Critical or High security defect |

F5 can move earlier if suspension is needed at first launch. Audit events are written from Sprint 2, even though the screen arrives in Sprint 6.

| Test level | Must cover |
|---|---|
| Unit | Slot rules, cancellation window, permission map, validators, token and TOTP handling |
| Integration (PostgreSQL) | Every route: success, 401, 403, other tenant's id |
| Contract | Responses checked against the frontend's shapes: no `null` optionals, numeric money, offsets |
| Concurrency | Same slot, confirm replay, reschedule against a competing hold |

## 13. Open questions (TBD)

| No. | Question | Proposed answer |
|---|---|---|
| Q1 | Approve A1 to A7? | Yes |
| Q2 | Approve the business rules, with the handling in section 11? | Yes |
| Q3 | Staff screen: hide, or job-title records without sign-in? | Hide |
| Q4 | Who marks `completed`: owner, or automatically after the end time? | Owner first |
| Q5 | Is a suspended salon hidden from the marketplace, or listed but not bookable? | Hidden |
| Q6 | Slot step, minimum notice, furthest date, buffer | 15 min, 60 min, 60 days, none |
| Q7 | May a stylist be booked before accepting the invitation? | Yes |
| Q8 | What customer details may a stylist see? | First name only |
| Q9 | Closure or deactivation over existing appointments | Refuse with 409 |
| Q10 | Email provider and sender domain | TBD |
| Q11 | Hosting: gateway, client IP source, TLS | TBD |
| Q12 | Dashboard and report definitions | As listed in section 7 |
| Q13 | Trial length and what ends it | TBD; changed by hand |
| Q14 | Admin idle timeout; sessions per account | 15 min; 5 (admin 1) |

## 14. Review amendments (Team Lead, 2026-12-13)

From the cross-check with [DATABASE_DESIGN.md](DATABASE_DESIGN.md). Where these differ from the sections above, these apply.

1. **Admin database access:** Super Admin sign-in and admin routes use a second database connection pool, so the public-facing database role cannot read MFA secrets or create admin sessions.
2. **Sign-in limits:** count the attempt before checking the password and give it back on success, so parallel guesses cannot slip through. Rate limit keys are keyed hashes (HMAC).
3. **One active business per staff member** (A4): an owner may also be a stylist in their own salon.
4. **Availability:** ignore the caller's own live hold. Add an optional `reschedule_id` so the appointment being moved does not show its own time as taken (frontend change).
5. **One-time link tokens** are generated by the email worker; the API never stores or holds the raw value.
