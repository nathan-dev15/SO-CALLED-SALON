# Phase 4 (online booking): database preparation

**Author: Karthik. Date: 2026-12-15. Status: preparation notes.** Documents only: no code or migrations were written and no tests were run. "Exists" comes from reading files on `docs/S4-prep-database`, not from a running database.

Basis: [DATABASE_DESIGN.md](../../DATABASE_DESIGN.md) ("DB") sections 2.3, 3, 4 and 9, and [BOOKING_SCENARIOS.md](../../BOOKING_SCENARIOS.md), including the Team Lead decisions on G1-G19, which override DB where they differ.

## 1. Exists and missing

| Area | Exists (migrations 0001-0006 and `app/`) | Missing |
|---|---|---|
| Schema | Empty `booking` schema; `btree_gist` in bootstrap; context functions | Every booking table, constraint, policy and grant, including schema `USAGE` |
| Catalogue and schedule | Tenants, branches (timezone), services, stylists, stylist branches, working hours, stylist hours, closures | Nothing new for slots |
| Outbox | Booking kinds, `snapshot` check, statuses, `(kind, event_id)` unique, customer insert policy (G13-G15 done) | Foreign key for `appointment_id` |
| Locks | `advisory_lock` with shared mode (`app/db/session.py`) | Booking lock order; exclusive tenant lock on existing schedule and closure writes |
| Customer access | `salon_customer` role; reads of published catalogue | Reads of own-history salons once suspended or deactivated |
| Guards | Platform admins cannot hold memberships | Same for holds and appointments; no closure or deactivation over appointments |
| Code | Outbox queue and worker | No booking, slot, customer registration or verification routes; no booking clean-up |

## 2. Tables, slots, holds, appointments

**Slots are not stored.** They are computed per request on a 15-minute grid from 00:00 IST, at least 60 minutes ahead, up to 60 days, no buffer, both ends inclusive. Free time = working hours, narrowed by stylist hours (a stylist with any rows has a day off on a weekday without one), minus closures, unexpired claims and confirmed or past appointments. The caller's own hold is ignored. `slot_id` is opaque, at most 128 characters; hold and confirm recheck every rule.

All tables are in `booking`, with `tenant_id NOT NULL`, `UNIQUE (tenant_id, id)`, composite tenant foreign keys, indexed foreign keys, and row security enabled and forced.

| Table | Columns | Constraints and indexes |
|---|---|---|
| `holds` | customer, branch, stylist, `starts_at`, `ends_at`, `expires_at`, `total`, `status` (active, confirmed, released), `request_id`, `request_hash`, `confirm_request_id`, `reschedule_id`, `appointment_id` | unique `(customer_id, request_id)`; unique `(customer_id, confirm_request_id)`; unique `(customer_id) WHERE status='active'`; `ends_at > starts_at`; `total >= 0` |
| `hold_items` | hold, service, name, price, duration | PK `(tenant_id, hold_id, service_id)`; price and duration checks |
| `appointments` | customer, branch, stylist, `starts_at`, `ends_at`, `total`, `status` (confirmed, completed, cancelled, no_show), `cancelled_at` | Exclusions below; status trigger (only from confirmed); indexes `(customer_id, starts_at DESC)`, `(tenant_id, starts_at)`, `(tenant_id, stylist_id, starts_at)` |
| `appointment_items` | as `hold_items`, by appointment | Snapshot; later price changes do not alter it |
| `stylist_claims` | stylist, `during tstzrange`, `booking_key`, `hold_id`, `appointment_id`, `expires_at` | See section 3; the one list of occupied stylist time |

A hold lasts `clock_timestamp() + interval '120 seconds'`. Repeating a request does not extend it. One live hold per customer; a new one replaces it in the same transaction, so a failed replacement keeps the old one. A claim past `expires_at` is ignored by reads and deleted by the next hold that needs the time; the worker's clean-up is housekeeping only. Holds are kept 24 hours for replay.

## 3. Preventing double booking

```sql
-- booking.stylist_claims
EXCLUDE USING gist (stylist_id WITH =, during WITH &&, booking_key WITH <>)
CHECK (NOT isempty(during) AND lower_inc(during) AND NOT upper_inc(during)
       AND NOT lower_inf(during) AND NOT upper_inf(during))
CHECK (num_nonnulls(hold_id, appointment_id) = 1)
CHECK ((hold_id IS NULL) = (expires_at IS NULL))
UNIQUE (booking_key) WHERE hold_id IS NOT NULL
UNIQUE (appointment_id)
-- booking.appointments: second guard for the stylist
EXCLUDE USING gist (stylist_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)
  WHERE (status <> 'cancelled')
-- booking.appointments: G17, not yet in DB section 4.1
EXCLUDE USING gist (customer_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)
  WHERE (status <> 'cancelled')
```

- The constraints are the guarantee, whatever the application does. A concurrent overlapping insert waits, then fails with `23P01`, or deadlocks with `40P01`.
- `booking_key` is the hold id for a new booking and the appointment id for an appointment or reschedule hold, so a reschedule may overlap only itself.
- Lock order (`pg_advisory_xact_lock`): customer; tenant (shared for booking, exclusive for schedule, closure, assignment and suspension changes); stylists by ascending id. `READ COMMITTED`, so reads after the lock are current.
- Expiry is compared with `clock_timestamp()`, never `now()`. Confirm is one conditional update on the hold, then converts the claim in place, so the time is never free in between.
- A deferred constraint trigger rejects a confirmed appointment without a matching claim.
- Reschedule confirm: lock the appointment `FOR UPDATE`, delete its old claim, convert the hold claim, all in one transaction. Cancel locks the same row first.
- Timeouts: lock 3 s, statement 5 s, one retry on deadlock (G16).
- `23P01` maps by constraint name. The customer overlap must not name the other salon.
- The customer overlap guard covers appointments; a hold over the customer's own appointment is refused by a query under the customer lock, and confirm is the backstop.

## 4. Migration plan

Forward-only after release; each file creates tables with row security, policies and grants together. 0005 and 0006 are taken, so booking starts at 0007.

| Migration | Content |
|---|---|
| 0007 booking | Five tables, constraints, indexes, `updated_at` and status triggers, deferred claim check; policies and grants for customer, stylist, tenant, platform (read only) and worker (expired rows); outbox `(tenant_id, appointment_id)` foreign key |
| 0008 booking access | Customer reads of salon, branch, service and stylist rows linked to own appointments; owner and stylist reads of their customers in `identity.users`; platform-admin guard for holds and appointments |

No new roles or extensions are needed.

**Trap in 0008:** permissive policies combine with `OR`. Once history makes a suspended salon visible to a customer, row security no longer means "bookable". Slot, hold and confirm queries must test approval, suspension and `active` explicitly (tables with `EXISTS` visibility inherit this widening).

## 5. Tasks

Tests run on real PostgreSQL from `alembic upgrade head`; concurrency tests release separate connections together, 20 runs each.

| Task | Work | Acceptance criteria | Tests |
|---|---|---|---|
| P4-DB1 | Migration 0007 and models | Upgrade, downgrade and re-upgrade on an empty database; no model drift; invalid and overlapping rows refused | DI-1 to DI-5, DI-7; new: customer overlap across two salons gives `23P01` |
| P4-DB2 | Booking row security and grants | No cross-tenant or cross-customer access; live claims cannot be deleted by others; outbox insert works as `salon_customer` | IS-1 to IS-6, M1, M2 |
| P4-DB3 | Migration 0008 | Cancelled or past bookings stay readable at a suspended salon; that salon still cannot be booked; admins cannot book | S1-S3, S6, S7, IS-7, DI-13 |
| P4-DB4 | Hold, release, availability queries | 50 holds give 1 success and 49 "taken"; "any available" gives exactly N; expiry frees the time without the worker | CB-1 to CB-5, CB-8, CB-9, CB-16, CB-17, E4, I1-I10 |
| P4-DB5 | Confirm, cancel, reschedule | Replays give one appointment and one email row; a failed reschedule leaves the original unchanged | CB-6, CB-7, CB-10 to CB-13, CB-15, R1-R11 |
| P4-DB6 | Exclusive lock on schedule, closure, hours, assignment and suspension writes; refuse closure or deactivation over upcoming appointments | No booking accepted after the change commits; 409 when appointments exist | CB-14, H7-H9 |
| P4-DB7 | Worker clean-up of expired claims and old holds | Only expired rows deletable; safe beside confirm | CB-9; new: worker cannot delete a live claim |

Order: DB1, DB2, DB3, then DB4 to DB7. DB1 and DB2 ship in the same migration.

## 6. Questions for the Product Owner

| No. | Question | Recommendation |
|---|---|---|
| 1 | May one customer hold overlapping appointments, for example at two salons? Team Lead default: no | Keep "no". Loosening later is easy; adding it later means cleaning existing overlaps |
| 2 | Which price applies on reschedule? Team Lead default: same services keep the original price, changed services use current prices | Keep the default and show the total before confirming |
| 3 | Do salons need to enter walk-in or phone bookings? There is no screen or route, and an appointment needs a customer account | Not in release 1. Note that the app will then offer times already taken offline, unless the salon narrows stylist hours |
| 4 | Is a one-off day off or break for one stylist needed? Only weekly hours and salon-wide closures exist | Add dated stylist time off before launch if salons expect it; it is a small table and one more slot filter |
| 5 | Should a customer be limited in upcoming appointments, to stop slot hoarding? | Limit to 5 upcoming, checked under the customer lock |
| 6 | What happens to future appointments when a customer asks for deletion? | Cancel them first and email the salon nothing beyond the screen update (rule 9) |
| 7 | How long are cancelled and past appointments and sent email rows kept? | Appointments indefinitely (anonymised on request); sent email rows 90 days. Legal duties are unchecked |

Technical choice needing no decision unless objected to: "any available" takes the free stylist with the lowest id.
