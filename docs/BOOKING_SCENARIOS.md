# Booking and failure scenarios

**Task S1-03. Author: Surya. Date: 2026-12-13. Status: submitted for review.** Documents only: no booking code or tests exist, and nothing here has been run.

Based on [BACKEND_API_DESIGN.md](BACKEND_API_DESIGN.md) ("API"), [DATABASE_DESIGN.md](DATABASE_DESIGN.md) ("DB"), [BUSINESS_RULES_PROPOSED.md](BUSINESS_RULES_PROPOSED.md) (approved) and [API_CONTRACT.md](API_CONTRACT.md).

## Reading the tables

| Mark | Meaning |
|---|---|
| U | Unit: rules with a fake clock and fake email sender |
| I | API integration on real PostgreSQL |
| C | Concurrency: separate connections released together, repeated |
| F | Frontend unit or end-to-end |
| DI-, CB-, IS- | Database test already listed in DB section 9 |
| G1 to G19 | Not settled by the designs. The behaviour shown is a **proposal**, see [Gaps](#gaps-and-contradictions) |

- "now" is the database clock. "Today" and every `date` are Asia/Kolkata.
- Booking successes are shown as 200 (G19). Every error uses the body in API section 3.
- 401 (no or expired session), 403 (not a customer), 404 (someone else's id) and 422 (invalid body, unknown field) apply to every booking call and are tested on each route (I).
- The frontend shows "Availability changed" for 409 and a generic message for any other error. It gives up after 10 s.

## 1. Timeouts and retries

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| T1 | Hold saved, response lost, same `request_id` sent again while live | Same hold, same `expires_at` (not extended), no second claim | 200 | I, CB-5 |
| T2 | Same, but that hold has since expired, been released, replaced or confirmed | No new hold. A new `request_id` is needed (G7) | 409 | I |
| T3 | Hold attempt failed (slot taken), same key sent again | Key was not used up; evaluated afresh | 200 or 409 | I |
| T4 | Confirm saved, response lost, confirm repeated (same or new `request_id`), even after `expires_at` | Same appointment in its current state; no second appointment or email row | 200 | I, CB-6 |
| T5 | Confirm repeated after the hold row was purged (kept 24 h) | Nothing changes; the appointment is in the list | 404 | I |
| T6 | Cancel response lost, repeated, also when now inside 2 hours | Already `cancelled` is checked before the cutoff: same result, one email row | 200 | U, I |
| T7 | Release response lost, repeated | Harmless | 200 `released: true` | I |
| T8 | Request aborted before commit (crash, dropped connection) | Full rollback: no half hold, appointment, audit or email row | none or 503 | I, CB-11 |
| T9 | Client disconnects after 10 s but the server commits | State stands; T1, T4, T6 and T7 make the retry safe | n/a | I |
| T10 | Database deadlock (`40P01`) | Retried internally, bounded; then give up (G16) | 200, 409 or 503 | C, CB-2 |
| T11 | Lock or statement wait too long | Abort and roll back within the client's 10 s (G16) | 503 | I |
| T12 | Database unreachable | No partial state | 503 | I |
| T13 | Email provider slow or down | Booking unaffected: email is queued, not sent in the request | 200 | U, I |
| T14 | Retries exceed limits (hold 10, confirm/release/cancel 20, availability 60 per minute per account) | Refused with `Retry-After`; nothing changes | 429 | I, CB-18 |
| T15 | Session expires while a hold is live | Confirm refused; the hold lapses at its expiry | 401 | I |

## 2. Hold expiry and release

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| E1 | Confirm just before `expires_at` | Appointment created | 200 | CB-7 |
| E2 | Confirm at or after `expires_at` | Nothing written | 409 | U, CB-7 |
| E3 | Expiry passes while confirm waits for a lock | Refused: expiry is compared with the current time, not the transaction start | 409 | CB-7 |
| E4 | Availability after expiry, worker not yet run | Slot offered again | 200 | I |
| E5 | Another customer holds an expired, uncleaned slot | Succeeds; the expired claim is removed in the same transaction | 200 | CB-8 |
| E6 | Old owner confirms after E5 | Refused | 409 | CB-8 |
| E7 | Release of a live hold | Slot free at once | 200 `released: true` | I |
| E8 | Release of an expired or replaced hold | Nothing left to free | 200 `released: true` | I |
| E9 | Release of a confirmed hold | Appointment untouched | 200 `released: false` | I |
| E10 | Release racing confirm; clean-up job racing confirm | Exactly one outcome, consistent with the stored state | 200 or 409 | CB-9 |

## 3. Double submit

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| D1 | Two parallel holds, same `request_id` and body | One hold, returned to both | 200, 200 | C, CB-5 |
| D2 | `request_id` reused with a different body (G8) | Refused; the first hold stays | 422 | I, CB-5 |
| D3 | Two tabs, different keys, different slots | The later replaces the earlier: one live hold per customer | 200, 200 | CB-16 |
| D4 | Replacement hold asks for a taken slot | Refused; the earlier hold survives | 409 | CB-17 |
| D5 | Confirm clicked twice in parallel | One appointment, one email row, same result | 200, 200 | C, CB-6 |
| D6 | Confirm with a `request_id` already used for another hold (G2) | Refused | 422 | I |
| D7 | Cancel clicked twice in parallel | One transition, one email row | 200, 200 | C |
| D8 | Confirm on a released or replaced hold | Refused | 409 | I |

## 4. Concurrent holds

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| H1 | 50 customers, same stylist and time | Exactly 1 success, 49 refusals, no 500 | 200 x1, 409 x49 | C, CB-1 |
| H2 | 50 "any available" with N free stylists | N successes on N different stylists, rest refused | 200 xN, 409 | CB-3 |
| H3 | Partly overlapping ranges of different lengths | No overlap stored | 200 or 409 | CB-4 |
| H4 | Back-to-back ranges (10:00-10:30, 10:30-11:00) | Both accepted | 200, 200 | DI-2 |
| H5 | Hold against a confirmed appointment | Refused | 409 | I |
| H6 | Customer's own live hold in availability | Ignored, so its time is still listed | 200 | I |
| H7 | Closure or suspension added while holds and confirms run | Nothing is accepted after that change commits | 409 | CB-14 |
| H8 | Closure added over a live hold (no appointment yet) | Closure succeeds; the confirm is refused | 409 | I |
| H9 | Service or branch deactivated between hold and confirm (G10) | Confirm refused | 409 | I |
| H10 | Price or duration changed between hold and confirm | The held snapshot applies | 200 | DI-7 |
| H11 | Cancelled slot requested again | Bookable | 200 | CB-15 |

## 5. Reschedule

The appointment keeps its id and stays `confirmed` until the new time is confirmed.

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| R1 | New time overlaps the appointment's own time | Allowed; others stay blocked from both ranges | 200 | CB-10 |
| R2 | A competitor already holds or booked the wanted time | Refused; original unchanged | 409 | C, CB-11 |
| R3 | Competitor asks for the old time while the reschedule is only held | Refused: the old time is freed by confirm, not by the hold | 409 | C |
| R4 | Competitor asks for the new time while it is held | Refused until the hold expires or is released | 409 | C |
| R5 | Reschedule confirmed | New time taken and old time freed in one transaction; new items and total; one `booking_rescheduled` row | 200 | I |
| R6 | Reschedule hold expires, is released or replaced; competitor then takes the new time | Original unchanged; late confirm refused | 409 | CB-11 |
| R7 | Crash between freeing the old claim and commit | Rollback: original and its claim intact | 503 | CB-11 |
| R8 | Cancel racing reschedule confirm | One winner. Cancel first: hold released, confirm refused (G6). Confirm first: the moved appointment is then cancelled if the new start is still 2 h away | 200/409, or 200/200, or 200/422 | CB-12 |
| R9 | Two reschedules of one appointment | Second hold replaces the first; one consistent result | 200 / 409 | CB-12 |
| R10 | Appointment not `confirmed`, or starts in less than 2 h, at hold time | Refused | 422 | U, I |
| R11 | 2-hour cutoff passes between hold and confirm (G6) | **Allowed** — a reschedule hold created before the cutoff may still be confirmed (G6 decision); new time taken and old time freed | 200 | U, I |
| R12 | `reschedule_id` of another customer | Not revealed | 404 | I, IS-6 |
| R13 | Another branch in `salon_id` (G11) | Refused | 422 | I |
| R14 | Availability with `reschedule_id` (frontend change F13) | The appointment's own time is listed | 200 | I |
| R15 | Availability without it (today's frontend) | Own time looks taken; other times work | 200 | I |

## 6. Cancel window

Allowed while `confirmed` and `now <= start - 2 hours`. The same test sets `can_cancel`; `can_reschedule` also needs the salon to be taking bookings.

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| W1 | 2 h 0 min 1 s before start | Cancelled; claim freed; one `booking_cancelled` row | 200 | U, CB-13 |
| W2 | Exactly 2 h before | Allowed (inclusive). Needs a fake clock (G1) | 200 | U |
| W3 | 1 h 59 min 59 s before, or after the start | Refused, unchanged | 422 | U, CB-13 |
| W4 | `completed` or `no_show` | Refused | 422 | U, I |
| W5 | List said `can_cancel: true`, the window closed before the click | Server decides at the time of the call | 422 | I |
| W6 | Cancel while a reschedule hold is live | Appointment cancelled and the hold released | 200 | I |
| W7 | Start 00:30 IST: cutoff is 22:30 IST the previous day | Instant arithmetic; the date change has no effect | 200 then 422 | U |
| W8 | Owner repeats or changes `completed` / `no_show` (G3) | Same status: no change. Different status: refused | 200 / 422 | I, DI-5 |

## 7. Suspended salon

Suspended: hidden, takes no bookings, cancellation still works. The public list is cached for 60 s, so it can lag.

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| S1 | Availability (G4) | Empty list | 200 `[]` | I |
| S2 | New hold | Refused | 409 | I, IS-7 |
| S3 | Confirm a hold made before suspension | Refused; nothing written | 409 | I, CB-14 |
| S4 | Repeat of a confirm that succeeded before suspension | Existing appointment returned | 200 | I |
| S5 | Reschedule hold or confirm (G5) | Refused; original unchanged | 409 | I |
| S6 | Cancel, outside 2 h | Works; email queued | 200 | I |
| S7 | Customer appointment list | Shown with salon name; `can_reschedule: false` | 200 | I |
| S8 | Suspension lifted | Listed and bookable again; no data change needed | 200 | I |
| S9 | Salon never approved (G4) | Not revealed | 404 | I, IS-7 |

## 8. India day boundaries

A day is `d 00:00 IST` up to, not including, `d+1 00:00 IST`: 18:30 UTC on `d-1` to 18:30 UTC on `d`.

| ID | Scenario | Expected behaviour | HTTP | Test |
|---|---|---|---|---|
| I1 | 18:30-23:59 UTC, when India is already on the next date | India date is "today"; the UTC date is past | 200 / 422 | U |
| I2 | Past or impossible date (`2027-02-30`), availability or hold | Refused | 422 | U, I |
| I3 | Today, after the last possible start | Empty list | 200 `[]` | U |
| I4 | 60 minutes' notice (G9): at exactly now + 60 min | Offered; anything earlier is not listed and cannot be held | 200 / 409 | U, I |
| I5 | Notice across midnight: at 23:30 IST, tomorrow's earliest is 00:30 | Applied to instants, not dates | 200 | U |
| I6 | Today + 60 days, and + 61 days (G9) | Listed; empty, and a hold is refused | 200 / 200 `[]` / 409 | U, I |
| I7 | `slot_id` that cannot be read (API T3); readable but off the 15-minute grid (G9) | Refused | 404; 409 | I |
| I8 | Weekday and closure selection | Taken from the India date; a closure on `d` does not affect 00:00 IST on `d+1` | 200 | U, DI-8 |
| I9 | Service would run past closing or midnight | Start not offered; ranges do not cross midnight | 200 | U |
| I10 | Database session or server zone is not UTC | Same instants and dates | 200 | DI-8 |
| I11 | Response datetimes | Always carry an offset | 200 | I |

## 9. Email outbox

The request only writes a row; a worker sends it. No address or body is stored.

| ID | Scenario | Expected behaviour | Request HTTP | Test |
|---|---|---|---|---|
| M1 | Confirm, reschedule, cancel | One row of the matching kind, in the same transaction | 200 | I |
| M2 | Any of those rolls back | No row | 409, 422 or 503 | I |
| M3 | Replay or double click | No extra row: rows are written only on a real state change | 200 | I, CB-6 |
| M4 | Hold, release, expiry, abandoned reschedule | No email | 200 | I |
| M5 | Cancel that also releases a reschedule hold | One `booking_cancelled` row only | 200 | I |
| M6 | Owner marks completed or no-show; salon suspended | No customer email (rule 9) | 200 | I |
| M7 | Two workers | A row is taken by one (`SKIP LOCKED`) | n/a | C |
| M8 | Provider error or timeout (G13) | Attempts counted, retried with backoff, then marked failed and logged without address or body | n/a | U, I |
| M9 | Worker dies after the provider accepted, before marking sent (G13) | Sent again at least once; the row id is the provider idempotency key if supported | n/a | I |
| M10 | Worker down for a while | Rows wait and are sent later; bookings unaffected | 200 | I |
| M11 | Appointment changed again before the earlier email left (G14) | No out-of-date or contradictory message; each outbox row carries its own `snapshot` (starts_at, ends_at, services, total) written at booking time, so the email always reflects the state at the time of the change even if the appointment moves again | n/a | U, I |
| M12 | Recipient anonymised (no email) | Row skipped, not retried | n/a | I |

## Frontend behaviour to note

For Ananya; no change to either design.

| Case | Today |
|---|---|
| Confirm times out and the countdown reaches 0 | The confirm button is disabled, so T4 cannot be used. "Release / restart" gets `released: false` and clears the screen without saying the booking exists |
| `released: false` while time remains | Shows "Unable to release hold. Retry." although the booking is confirmed |
| Hold replay refused (T2) | The same `request_id` is reused until the customer picks a slot again |

## Gaps and contradictions

Neither design was edited. "Proposed" needs approval by the owner of the design.

### Contradictions

| ID | What disagrees | Proposed |
|---|---|---|
| G1 | API section 2 injects a clock into services; DB 4.2 says only the database clock is used | A clock interface whose real implementation reads the database time; SQL conditions keep `clock_timestamp()` |
| G2 | Reused `request_id`: hold is 422 (API 7.2); confirm is only "a conflict" (DB 4.4) and API lists no code for it | 422 for both, since 409 reads as "Availability changed" |
| G3 | API section 8 refuses a status change only before the start or from `cancelled`; DB 4.5 allows changes only from `confirmed`. `completed` to `no_show` passes the first and fails in the database | 422 unless `confirmed`; repeating the same status is a 200 |
| G4 | API 7.2 availability gives both "empty list if the salon is not taking bookings" and 404 for a salon; a suspended salon is also "hidden" | Suspended: `[]` and 409. Never approved: 404 |
| G5 | Reschedule at a suspended salon matches both "409 salon not taking bookings" and "422 reschedule not allowed" | 409 |

### Gaps

| ID | Missing | Proposed |
|---|---|---|
| G6 | No result for a reschedule confirm after the cutoff passed or the appointment changed | 409 |
| G7 | DB 4.3 returns 409 for a replayed hold that is no longer live; API 7.2 does not list it | Add it to the API design; frontend drops the key after a 409 |
| G8 | Fields in `request_hash` are not defined | `salon_id`, sorted `service_ids`, `stylist_id` as sent, `date`, `slot_id`, `reschedule_id` |
| G9 | 15-minute slots, 60 minutes and 60 days are approved, but API 7.2 and DB 10.2 still say TBD, and DB 4.3 rechecks only "in the future". Boundaries and grid origin are undefined | Hold rechecks all three; both ends inclusive; grid from 00:00 IST |
| G10 | DB 4.4 confirm rechecks salon, stylist and closures only | Also branch and service active. A change to working or stylist hours within the 120 s does not cancel the hold |
| G11 | DB 4.5 says reschedule stays in the "same business"; `salon_id` is a branch, and updating the branch is not mentioned | Same branch only |
| G12 | A reschedule takes current prices, even when only the time changes; no business rule covers this. **Question for Shanmuga** | Current price, shown in the hold total before confirming |
| G13 | Outbox has no statuses, attempt limit, backoff, duplicate protection or worker schedule | `pending`, `sent`, `failed`, `skipped`; 5 attempts, exponential backoff; at-least-once |
| G14 | Outbox keeps only `appointment_id`: a late email is built from newer data, and a reschedule email cannot state the old time (the worker does not read audit) | Store start time and total on the row (Karthik), or skip superseded rows and send the new time only |
| G15 | DB 3.1 and 3.2 do not list outbox insert rights for `salon_customer`. The worker is listed as reading users, appointments and branches, so an email could not name services or the stylist | Karthik to state the grants |
| G16 | No lock or statement timeout, pool size, deadlock retry count, or response when retries run out, against a 10 s client timeout | Lock 3 s, statement 5 s, 3 retries, then 503 with `Retry-After` |
| G17 | Nothing stops one customer having overlapping appointments with different stylists or salons. **Question for Shanmuga** | Allow in release 1 |
| G18 | "Stylist availability, no rows means branch hours" does not say whether that is per stylist or per weekday, so a day off may be impossible | No rows at all means branch hours; otherwise a weekday without rows is a day off |
| G19 | Success status of booking POSTs is not stated | 200 |

## Team Lead decisions on the gaps (2026-12-13)

| Gap | Decision |
|---|---|
| G1 to G5 | Accept the proposed fixes |
| G6 | A reschedule hold created before the cutoff may still be confirmed |
| G7 | 409 |
| G8 | `request_hash` covers salon, sorted service ids, stylist, slot id and reschedule id |
| G9, G10 | Hold and confirm both recheck slot rules and that branch and services are still active |
| G11 | A reschedule stays in the same branch |
| G12 | **Default until Shanmuga changes it:** same services keep the original price; changed services use current prices |
| G13 | Outbox status pending, sent or failed; 5 attempts with increasing delay; one row per event |
| G14 | The outbox row stores a snapshot of non-personal values (times, service names, price) |
| G15 | Grant the missing outbox insert and worker reads |
| G16 | Statement timeout 5 s, lock timeout 3 s, one retry on deadlock |
| G17 | **Default until Shanmuga changes it:** refuse overlapping bookings by one customer |
| G18 | If a stylist has any availability rows, a weekday without one is a day off |
| G19 | 200 |

G13 to G15 affect the tables, so Karthik applies them in the database work.
