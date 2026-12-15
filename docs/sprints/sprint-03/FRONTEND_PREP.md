# Sprint 3 preparation: frontend

**Author:** Meera. **Date:** 2026-12-14. **Status:** proposal for Arjun. No code changed, no tests run.

Based on [BACKEND_API_DESIGN.md](../../BACKEND_API_DESIGN.md) (sections 7, 8, 10) and a reading of `frontend/` and `backend/` on `origin/development` at `f829c93`.

## 1. Starting point

- The backend serves only `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/session` and `/health/*` ([main.py](../../../backend/app/main.py)).
- Owners and stylists can sign in only if a membership row exists. Nothing outside tests creates one, and no customer can be created.
- The tables for tenants, branches, services, stylists, hours, one-time tokens and the email outbox exist (migrations 0001 to 0004). No email worker and no category seed exist.

## 2. Frontend work

### F2: accept invitation, password reset (web)

Nothing exists: no page, action, link or environment variable.

| Page (proposed path) | Calls | States |
|---|---|---|
| `/invitation/accept` | `POST /api/v1/auth/invitations/accept` `{token, password}`, 204 | Success with owner and stylist sign-in links; 422 link invalid or expired; 409 already active at another salon |
| `/password/forgot` | `POST /api/v1/auth/password/forgot` `{email}`, 202 | Same message for any address; 429 |
| `/password/reset` | `POST /api/v1/auth/password/reset` `{token, password}`, 204 | Success with sign-in links; 422 link invalid or expired; 429 |

Also: "Forgot password" link on the three web sign-in forms, password 12 to 128 with a repeat field, three server-only environment variables. `Referrer-Policy: no-referrer` is already sent on every page ([next.config.ts](../../../frontend/apps/web/next.config.ts)).

### F3: service category (web)

**Already done** (commit `7e64b52`): the services form has a required select of the five categories, the server action rejects other values, and unit tests cover both. What is left is a check against the real API: each service row must return `category` as one of the five names, or `null` or `""`.

### F4: admin creates and approves a salon (admin)

The Salons screen is read only ([config.ts](../../../frontend/apps/admin/features/management/config.ts), `tenants`). The generic form cannot do this: create and edit take different fields, and resend is a separate call.

| Action | Call |
|---|---|
| Create | `POST /api/v1/admin/tenants` `{values: {name, owner_name, owner_email, city, area}}`; 409 duplicate |
| Edit, approve, withdraw approval | `PATCH /api/v1/admin/tenants` `{id, values: {name?, city?, area?, status?}}` |
| Resend invitation | `POST /api/v1/admin/tenants/{id}/invite`; 409 already accepted. `lib/backend.ts` cannot add an id to a configured path, so it needs a small change |

## 3. Screens and the API they call

**Today** = works with today's backend. **P3** = needs a Phase 3 endpoint. **Later** = Phase 4 to 6 ([PHASE_PLAN.md](../../PHASE_PLAN.md)). A screen whose endpoint is missing shows "Service unavailable or invalid response".

### Public and customer (web)

| Screen | API | Mark |
|---|---|---|
| `/` | none | Today |
| `/discover`, `/salons/[id]`, `/stylists/[id]` | `GET /public/salons` | P3 |
| `/login`, `/partner/login`, `/stylist/login` | login, session, logout | Today (see section 1) |
| `/login/sign-out-unconfirmed` | none | Today |
| `/register` | `POST /api/v1/customer/register` | Later (4) |
| `/account` | session | Today, but no customer account can exist yet |
| `/account/profile` | `GET`, `PATCH /api/v1/customer/profile` | Later (4) |
| `/account/appointments` | `GET /api/v1/customer/appointments`, `POST /api/v1/booking/cancel` | Later (4) |
| `/book/[id]` | `/public/salons`, `/api/v1/booking/{availability,holds,confirm,release}` | Later (4) |

### Owner, under `/api/v1/partner/`

| Screen | Methods the page uses | Mark |
|---|---|---|
| `salon` | GET, PATCH (one row) | P3 |
| `branches`, `services`, `stylists`, `working-hours`, `holidays` | GET, POST, PATCH | P3 |
| `categories` | GET | P3 |
| `dashboard` (landing page after sign-in) | GET | Later (5) |
| `appointments`, `customers`, `calendar`, `stylist-calendar` | GET | Later (5) |
| `subscriptions` | GET | Later (6) |
| `staff` | none: not in `config.ts`, so the page returns not found | Hidden (design Q3) |

### Stylist, under `/api/v1/stylist/`

| Screen | Methods | Mark |
|---|---|---|
| `availability` | GET, POST, PATCH | P3 |
| `profile` | GET, PATCH (one row) | P3 |
| `dashboard` (landing page), `appointments`, `calendar` | GET | Later (5) |

### Super admin (admin app), under `/api/v1/admin/`

| Screen | Methods | Mark |
|---|---|---|
| `/[entry]` sign-in | login, session, logout | Today |
| `/signed-out`, `/signed-out/unconfirmed` | none | Today |
| `tenants` | GET now; POST, PATCH, invite with F4 | P3 |
| `categories` | GET, POST, PATCH | P3 (confirm, question A3) |
| `dashboard` (landing page), `users`, `audit`, `reports`, `settings` | GET | Later (6) |
| `plans` | GET, POST, PATCH | Later (6) |
| `subscriptions` | GET; editing is F5 | Later (6) |

## 4. Proposed tasks

Every task also needs: typecheck, build and the affected unit tests passing, English text, the existing theme, no admin link in `apps/web`.

| ID | Task | Developer | Depends on | Acceptance criteria | Tests |
|---|---|---|---|---|---|
| FE3-01 | F2 pages | Ananya | Backend invitation and reset endpoints; question A1 | The three pages and states above; calls are server-only; token never logged or shown; forgot gives the same answer for any address | Unit: each status, password rules, missing token. Playwright: forgot, reset, accept against the mock |
| FE3-02 | F4 Salons screen | Ananya | Backend tenant endpoints; A2 | Create, edit, approve, withdraw, resend; 409 has its own message; entered values kept on failure; rows identify the salon | Unit: actions (role, permission, id, validation, each status), screen states. Playwright: create then approve |
| FE3-03 | Owner and stylist screens on the real API | Meera | Backend catalogue endpoints | The P3 owner and stylist screens list, create and edit on the real backend; 409 (duplicate, overlap) and 422 show distinct messages instead of "Request rejected by backend."; empty lists and failed loads stay distinct; F3 confirmed | Unit: status to message, response shapes (no `null` in required strings, numeric price), values kept on failure. Manual run recorded per screen |
| FE3-04 | Public marketplace on the real API | Priya | `/public/salons`; question 1 | Approved salon appears in discover, profile and stylist pages; unapproved does not; empty catalogue is not shown as an error | Unit: schema against a captured backend response. Playwright: discovery |
| FE3-05 | Sprint exit journey | Ananya | FE3-01 to 04, a way to read the invitation link | Admin creates, owner accepts and adds a service and a stylist, admin approves, salon appears publicly | One Playwright journey against the real backend |

## 5. Questions

### For the Product Owner

1. After Phase 3, salon pages show "Book appointment" and the sign-in page shows "Create account", but both fail until Phase 4. Hide them until then? Recommended: yes.
2. Owners and stylists land on a dashboard that arrives in Phase 5, and their menus list other screens that do not work yet. Hide those screens and land on Salon profile (owner) and Availability (stylist) until then? Recommended: yes.
3. If the Super Admin mistypes the owner's email, the design has no way to correct it. Allow changing it until the invitation is accepted? Recommended: yes.
4. Which email provider and sender will deliver invitations (design Q10)? Until chosen, how do testers get the link?

### For Arjun and Vikram (contract, before coding)

- **A1:** Link format for the email worker. Proposed `<web>/invitation/accept#token=...` and `<web>/password/reset#token=...`; a fragment stays out of server logs.
- **A2:** The tenant list returns only the salon's `status`. Add `owner_status` (`invited` or `active`) so Resend shows only when it can work.
- **A3:** Section 7.6 allows the admin to write categories, but the delivery order does not clearly place those routes. Include them in Sprint 3?
- **A4:** `PATCH /partner/stylists` always sends `email`. An unchanged email must be accepted for an active stylist, not refused with 422.
- **A5:** `PATCH /admin/categories` and the other generic forms require every field non-empty, so seeded categories need a description.

[API_CONTRACT.md](../../API_CONTRACT.md) is out of date (services `category` is missing, every endpoint is marked Unverified); it should be updated with the Phase 3 task list.
