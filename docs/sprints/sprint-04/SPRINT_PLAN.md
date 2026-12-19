# Sprint 4 — Online Booking

**Phase:** 4 — Booking  
**Branch:** `sprint/04-booking`  
**Started:** 2026-12-17  
**Status:** In progress  
**Decisions:** D-018 (booking rules), D-019 (start before Sprint 3 QA), D-020 (customer columns)

**Stale document, 2026-12-18:** `sprint/04-booking` itself is no longer where Phase-4 work
lives or lands — it forked before `development`'s migrations were renumbered (its own booking
migration is `0005_booking.py`; `development`'s is `0007_booking.py`), so it can't be merged or
branched from as-is. The task list's branch names below (`feat/P4-...`) and several of its
"Done" statuses predate that — `docs/sprints/sprint-04/TASK_QUEUE.md` is the current,
maintained source for task status; cross-check against it (and against the branches actually
pushed to `origin`) before trusting a row here. The T2 row below is confirmed stale and
corrected; the rest have not all been individually re-verified.

---

## Goal

A customer can register, verify their email, browse available slots, hold and confirm a booking, reschedule, and cancel. Salon owners and stylists see confirmed bookings. The booking engine enforces all rules in D-018.

## Acceptance criteria (phase gate)

- Register, verify email, and sign in as a customer
- Browse available slots for a service and stylist
- Hold a slot (expires in 120 s), confirm it, receive a confirmation email
- Reschedule: same services keep the original price; changed services use current prices; may change stylist
- Cancel at least 2 hours ahead; customer receives cancellation email
- A customer cannot hold overlapping bookings (D-018 rule 1)
- At most 5 upcoming bookings per customer (D-018 rule 4)
- Stylist can add a single day off; that day shows no availability
- 50 concurrent hold attempts give exactly 1 success and 49 × 409
- All routes enforce tenant isolation and customer-scoped access
- No secrets in the repository (Gitleaks)
- `BOOKING_ENABLED=true` end-to-end test passes (T10)

---

## D-018 booking rules

| # | Rule |
|---|---|
| 1 | No overlapping bookings per customer |
| 2 | Reschedule same services → old price; changed services → current prices |
| 3 | Reschedule may change service or stylist |
| 4 | Max 5 upcoming bookings per customer |
| 5 | No walk-in or phone booking entry in release 1 |
| 6 | Single day off for a stylist added before launch |
| 7 | Account deletion cancels future bookings |
| 8 | Bookings kept; sent emails deleted after 90 days |
| 9 | Phone optional |
| 10 | No customer email change in release 1 |

---

## Task list

| ID | Task | Owner | Branch | Status |
|---|---|---|---|---|
| P4-DB1/2 | Migration 0007 — booking tables, constraints, grants, G17 customer-overlap guard | Karthik | feat/P4-db-booking | Done (0a88237) |
| P4-DB3 | Migration 0008 — own-history reads, admin guard, D-020 name+email only | Karthik | feat/P4-db-booking | Done (3caa907) |
| P4-DB-OFF | Migration 0009 — stylist day-off table, slot filter | Karthik | feat/P4-db-booking | Done (bdc6306) |
| T2 | Registration, verify, resend, profile; phone optional; email change 422 | Vikram | feat/S4-t2-registration | In review (`63adb27`) — the previous "Done (3e98458)" here cited a commit that does not exist anywhere in this repository; T2 was genuinely unstarted until 2026-12-18 |
| T3 | Slot availability — 15-min grid, fake-clock tests I1–I10, day off | Surya | feat/P4-t3-availability | Done (e0a92dc); DB integration blocked (auto-mode) |
| T4 | Hold, confirm, release; 50-parallel test; G6 reschedule after cutoff | Surya | sprint/04-booking (a26a31e) | Done |
| T5 | Cancel, reschedule, appointment list, 5-booking limit, account deletion | Vikram | feat/P4-t5-cancel-reschedule | In progress |
| T6 | Booking + verification emails, cleanup worker, 90-day purge | Surya | sprint/04-booking (a26a31e) | Done |
| T7a | Verify/resend pages (F6), error-code messages (M5), read-only email (M6), M7–M9 | Ananya | feat/P4-t7a-verify-errors | Done (c5ed056) |
| T7b | Reschedule wizard preselected+labelled (M3), stylist/services shown (M4), reschedule_id fix (M2) | Priya | feat/P4-t7b-reschedule-wizard | Done (a537c40) |
| T8 | Stylist day-off screen; owner per-stylist view; 409 message | Meera | feat/P4-t8-stylist-day-off | Done (eff6c15) |
| T9 | Schemathesis on booking routes; R11/G6/DB-4.5 doc fixes | Vikram + Surya | feat/P4-t5 / sprint/04-booking | Partly done (Surya R11+M11 done; Vikram Schemathesis in progress) |
| T10 | End-to-end: register → verify → book → reschedule → cancel; BOOKING_ENABLED=true | Ananya | feat/P4-t7a | Waiting on T2–T7 |

**Pending e2e (blocked by port contention at time of build):** T7a, T7b, T8 Playwright specs not yet run. Run after ports are free.

---

## Open questions / blockers

| # | Item | Owner |
|---|---|---|
| B1 | T3/T4 DB integration tests (I1–I10, CB tests) not run — auto-mode blocked tests/db/ | Manual run or CI needed |
| B2 | Email provider and sender domain not chosen — verification email cannot go live without it | Product Owner |
| B3 | Hosting not chosen — real client IP needed for per-IP rate limits | Product Owner |
| B4 | Stylist cannot read own phone via salon_stylist role (D-020 side effect) — check if portal needs it | Meera to confirm |

---

## Notes

- Phase 4 started before Sprint 3 QA under D-019; Sprint 3 QA accepted as PASS 2026-12-17.
- All task branches are off `sprint/04-booking`; nothing is merged into `development` yet.
- Booking is behind `BOOKING_ENABLED` flag; it stays `false` until T10 passes.
- Migrations start at 0007 (0005 and 0006 are Sprint 3).
- Lock order: customer → tenant (shared for booking, exclusive for schedule changes) → stylists ascending.
