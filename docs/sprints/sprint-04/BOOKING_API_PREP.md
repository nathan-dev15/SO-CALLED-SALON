# Phase 4 booking API: preparation notes

**Author:** Vikram. **Date:** 2026-12-15. **Status:** preparation only. No code written, nothing run or tested.

Sources: [API design](../../BACKEND_API_DESIGN.md) (7.2, 9), [scenarios](../../BOOKING_SCENARIOS.md) (with Team Lead decisions G1 to G19), [database design](../../DATABASE_DESIGN.md) (2.3, 4), [rules](../../BUSINESS_RULES_PROPOSED.md), and the frontend code in this branch. Where the Team Lead decisions differ from the design, the decisions are used here.

## 1. Endpoints the frontend expects

All paths come from `frontend/apps/web/.env.example`. All need a `CUSTOMER` bearer token except registration. JSON in and out, ids of 1 to 128 characters, datetimes with offset, money as a number, optional fields omitted. The client gives up after 10 s.

| Call | Request | 200 response | Errors besides 401, 403, 422, 429, 503 |
|---|---|---|---|
| `POST /api/v1/customer/register` (public) | `{name, email, phone, password}`; name 1-120, phone 0-30, password 12-128 | `{accepted: true}`, same for a known email | none |
| `GET /api/v1/customer/profile` | none | `{name, email, phone}`; `phone` `""` if unset | |
| `PATCH /api/v1/customer/profile` | `{name, email, phone}` | Same shape | 422 if email differs |
| `POST /api/v1/booking/availability` | `{salon_id, service_ids[1-20, unique], stylist_id?, date}` | `[{id, start, end}]`, `[]` if none or salon suspended | 404 salon never approved, service, stylist; 422 past or impossible date |
| `POST /api/v1/booking/holds` | Availability fields + `{slot_id, request_id: uuid, reschedule_id?}` | `{id, expires_at, total, currency: "INR"}`; 120 s | 404; 409 taken, not bookable, outside slot rules, own overlap, dead replay; 422 `request_id` reused with another body, reschedule not allowed |
| `POST /api/v1/booking/confirm` | `{hold_id, request_id: uuid}` | `Appointment` | 404; 409 expired, released, replaced, salon/branch/service no longer active; 422 `request_id` used for another hold |
| `POST /api/v1/booking/release` | `{hold_id}` | `{released: boolean}`; `false` only if confirmed | 404 |
| `POST /api/v1/booking/cancel` | `{appointment_id}` | `Appointment` with `status: "cancelled"`; repeat is harmless | 404; 422 under 2 h or not cancellable |
| `GET /api/v1/customer/appointments` | none | `Appointment[]`, newest first, at most 200 | |

`Appointment` = `{id, salon_id, salon_name, start, status, total, can_cancel, can_reschedule}`. `salon_id` is the branch id.

**Reschedule** has no endpoint of its own: hold with `reschedule_id`, then confirm. Same branch, same appointment id. A hold made before the 2-hour cutoff may still be confirmed (G6).

**Not called yet, but needed (F6):** `POST /api/v1/auth/email/verify {token}` gives 204, or 422 for a bad or expired token. `POST /api/v1/auth/email/resend {email}` always gives 202 `{accepted: true}`, or 429.

### Error codes

Body: `{"error": {"code", "message", "request_id"}}`. `backend/app/core/errors.py` already gives a default code per status (`conflict`, `validation_error`, `not_found`, `rate_limited`, ...). Proposed specific codes, for logs, tests and later UI text:

| Status | Codes |
|---|---|
| 409 | `slot_unavailable`, `hold_expired`, `hold_not_active`, `salon_not_bookable`, `own_booking_overlap` |
| 422 | `request_id_reused`, `cancel_window_closed`, `not_cancellable`, `reschedule_not_allowed`, `email_change_not_supported` |

## 2. Mismatches between frontend and design

| No. | Mismatch | Effect | Proposed |
|---|---|---|---|
| M1 | No email verification or resend page | A new customer can never sign in (A7) | F6 is a release blocker |
| M2 | Availability drops `reschedule_id` (the zod schema strips it) | The appointment's own time looks taken | F13 |
| M3 | Reschedule opens an empty wizard: nothing preselected, no "rescheduling" text | Customer may change services or stylist by accident | Preselect and label. Needs services and stylist on `Appointment` |
| M4 | Assigned stylist and services are in no schema | Customer is not told who was booked with "any available" | Add `stylist_name` and `services` to hold and appointment; frontend reads them (F13) |
| M5 | Every error except 409 shows "Request could not be completed" | 422 cutoff, 429 and email change are unexplained | Frontend maps `error.code` |
| M6 | Profile form lets email be edited | Always 422 | Make email read only |
| M7 | Confirm button is disabled at 0 s, so a timed-out confirm cannot be retried; release then gets `released: false` and clears silently | Customer may not know the booking exists | Frontend links to the appointment list |
| M8 | `released: false` with time left shows "Unable to release hold" | Wrong message for a confirmed booking | Frontend says it is booked |
| M9 | A replayed dead hold (409) keeps the same `request_id` | Retry fails until a slot is picked again | Frontend drops the key on 409 |
| M10 | Design 7.2 says 404 when a salon is missing and also `[]` when not bookable; 409 replay not listed | Ambiguous text | Apply G4 and G7 in the design |
| M11 | Scenario R11 refuses a reschedule confirm after the cutoff; decision G6 allows it; database 4.5 rechecks the cutoff at confirm | Three documents disagree | Follow G6; Surya updates R11, Karthik 4.5 |
| M12 | G8 `request_hash` omits `date` | Safe only if `slot_id` identifies the date | `slot_id` encodes the start instant |
| M13 | Scenarios M11, M12 use outbox status `skipped`; G13 lists three statuses. The code already has four | Text only | Keep `skipped` |

## 3. Authorization and rate limits

| Rule | Detail |
|---|---|
| Access | Every booking and profile route declares `allow(Role.CUSTOMER)`; registration, verify and resend declare `public` |
| Scope | Customer id comes only from the session. Another customer's hold, appointment or `reschedule_id` is 404 |
| Request ids | `salon_id`, `service_ids`, `stylist_id`, `slot_id` are checked against the chosen, listed branch |
| Database | Transactions run as `salon_customer` with row-level security. Busy time is visible without revealing who booked |
| Sign-in | Unverified customer gets the same 401 as a wrong password |
| Privacy | Registration and resend answer the same for known and unknown emails, with comparable timing |

| Call | Limit (proposed, design 9) | Key |
|---|---|---|
| Registration | 5 per hour; 3 per hour; 100 per hour | IP; email; all |
| Resend | 3 per hour; 10 per hour | Email; IP |
| Verify | 10 per hour | IP |
| Availability | 60 per min | Account |
| Hold | 10 per min | Account |
| Confirm, release, cancel | 20 per min | Account |
| Profile write; reads | 60; 300 per min | Account |

429 carries `Retry-After`. `core/rate_limit.py` has the general account limits but none of the booking or registration ones. Availability is a POST, so it must not also be counted as a general write. Per-IP limits need the web server's `BFF_KEY` and `CLIENT_IP_HEADER` (hosting TBD).

## 4. Needed from the database (for Karthik)

| No. | Need |
|---|---|
| D1 | `booking` tables `holds`, `hold_items`, `appointments`, `appointment_items`, `stylist_claims` with the constraints of design 4.1 (only the empty schema exists) |
| D2 | A guard for G17: no overlapping live hold or non-cancelled appointment per customer, across businesses. Design 2.3 has none. The moved appointment must be excluded during reschedule |
| D3 | `salon_customer` grants and policies to read listed services, stylists, hours, stylist availability and holidays, and to write its own holds, appointments and claims |
| D4 | A privacy-safe way to read busy ranges, and to delete expired claims of other customers inside a hold |
| D5 | Registration path: which role creates the user, credential, verification token and outbox row, and marks the email verified |
| D6 | Outbox: confirm the `snapshot` keys (times, service names, price, stylist name), insert rights per G15, and worker reads for booking emails |
| D7 | Tenant advisory lock usable by `salon_customer`; lock timeout 3 s, statement timeout 5 s (G16) |
| D8 | Exclusive tenant lock and future-booking checks in the Sprint 3 closure, hours, deactivation and suspension writes (design 4.5) |
| D9 | Purge grants for holds after 24 h, expired claims, rate limit rows and tokens |

## 5. Tasks and acceptance criteria

Order: T1, then T2 and T3, then T4 to T7. Frontend tasks are for Ananya; T3 to T5 ownership follows design section 2 (Surya), to be confirmed by the Team Lead.

| No. | Task (owner) | Accepted when |
|---|---|---|
| T1 | Booking migration and models (Karthik) | DI and isolation tests for D1 to D4 pass on real PostgreSQL |
| T2 | Registration, verify, resend, profile (Vikram) | New account cannot sign in before verifying and can after; a known email gives the same response and queues `account_exists`; email change is 422; limits give 429 |
| T3 | Slots and availability (Surya) | Fake-clock tests for I1 to I10 pass; own live hold ignored; `reschedule_id` frees own time; suspended gives `[]` |
| T4 | Hold, confirm, release (Surya) | 50 parallel holds give exactly one 200 and 49 times 409 (H1); T1 to T7, D1 to D8 and E1 to E10 pass |
| T5 | Cancel, reschedule, appointment list (Surya) | W1 to W7 and R1 to R14 pass with R11 as decided in G6; flags match what the server then allows |
| T6 | Booking and verification emails, clean-up jobs (Surya) | One outbox row per real state change, none on replay or rollback (M1 to M5); provider failure does not fail a booking; expired slots reopen without the job |
| T7 | F6, F13, M3, M5 to M9, then `BOOKING_ENABLED=true` (Ananya) | Register, verify, book, reschedule and cancel pass end to end against the real backend |

Every route in T2 to T5 also has tests for success, 401, 403 and another customer's id, and its response is checked against the frontend's zod shapes.

## 6. Open questions for the Product Owner

| No. | Question | Recommendation |
|---|---|---|
| P1 | G12: on reschedule with the same services, keep the original price? | Yes (current default) |
| P2 | G17: refuse two overlapping bookings by one customer? | Yes (current default) |
| P3 | May a reschedule change services or stylist, or only date and time? | Allow all, preselected; changed services use current prices |
| P4 | Limit upcoming appointments per customer, since there is no online payment? | Yes, 5, configurable. Not in any design yet |
| P5 | Must customers give a phone number? | Keep optional |
| P6 | Which email provider and sender domain? Verification cannot go live without them | Decide before T7 |
| P7 | Customer email change in release 1? | No; show it read only |
| P8 | Where will it be hosted? Needed for the real client IP | Decide before launch; do not enable booking without it |
