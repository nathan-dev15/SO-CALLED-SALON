# Advance booking window and available dates

Status: approved by the Product Owner on 2026-12-31, with the booking check on the salon Working hours
and Holidays screens. Part of the Availability release. Contract frozen below.

## Goal
The owner chooses how far ahead customers can book. New dates open every Monday. Customers see
only dates they can really book.

## Today
Fixed for every salon: 60 days ahead, moving one day each day (`app/booking/slots.py`). The customer
types any date, presses "Find available slots" and may be told there are none.

## Setting (whole salon, owner only)
"How far ahead can customers book?": 1 week, 2 weeks, 3 weeks, 1 month, or 60 days (as today).
Existing salons keep 60 days until the owner changes it. It sits in the Booking rules tab under
"For the whole salon", and shows the result before saving: "Open now until Sun 10 Jan. Next dates
open Mon 4 Jan."

## Rule
- `last_open_date = Monday of the current week + 7 x weeks - 1`, in India time. "1 month" is 4 weeks,
  so every choice ends on a Sunday. "60 days" stays `today + 60`.
- New dates open on Monday at 00:00 India time, also when the salon is closed on Mondays.
- Calculated from the date whenever asked. No scheduled job, so nothing can fail to run.

| Today | 1 week | 2 weeks | 3 weeks | 1 month |
|---|---|---|---|---|
| Thu 31 Dec 2026 | 3 Jan | 10 Jan | 17 Jan | 24 Jan |
| Sun 3 Jan 2027 | 3 Jan | 10 Jan | 17 Jan | 24 Jan |
| Mon 4 Jan 2027 | 10 Jan | 17 Jan | 24 Jan | 31 Jan |

With 1 week, a customer on Sunday can book only that Sunday. The setting says so beside the choice.

## Available date
A date is shown only if it is today or later, inside the window, and at least one stylist who
performs the chosen services has a free start time, after holiday, leave, date hours, weekly hours,
blocks, bookings, notice and `accepts_bookings`. It uses the same shared function as slots, hold and
confirm, so the list cannot disagree with them.

## Edge cases
- Making the window shorter: confirmed bookings stay. A hold already made can still be confirmed.
- Rescheduling: the new date must be inside the window. Cancelling is not affected.
- A date fills up while the customer is choosing: the hold is refused and the dates reload.
- Changing services or stylist reloads the dates and drops a date that is no longer available.
- No date left: "No free dates right now. New dates open on Monday 4 January." With 60 days, the
  second sentence is left out.
- A page left open over Sunday midnight: the server decides, the page reloads its dates on return.
- The owner can set leave, blocks and hours beyond the window, up to a year ahead.

## Build
| Who | Work |
|---|---|
| Karthik | `salon.tenants.advance_booking_weeks smallint NULL CHECK (1..4)`; null is 60 days |
| Surya | One `last_open_date(now, weeks)` used by dates, slots and hold; the shared fit function |
| Vikram | Setting in `PUT /partner/availability/settings` (salon lock, no-op logs nothing, audit entry); `POST /booking/available-dates {salon_id, service_ids, stylist_id}` -> `{dates[], open_until, next_opening}`; loads all data once, not per date; rate limited like availability |
| Meera | Owner setting with the live result; owner preview says "not open yet" beyond the window |
| Priya | Customer date list with only available dates, in place of the free date box |
| Divya, Rahul | Clock tests: Sunday 23:59, Monday 00:00, year end; all choices; full, closed and leave dates; every listed date has a slot and no unlisted date does; speed with 10 stylists over 60 days |

A direct request for a date outside the window returns no slots, and a hold on it is refused.

## Contract (frozen 2026-12-31)
### Window
- Migration `0044`: `salon.tenants.advance_booking_weeks smallint NULL`, `CHECK` 1 to 4, null is
  60 days. The owner may update it; customer booking must be able to read it.
- `last_open_date(now, weeks)` in `app/booking/slots.py` is the only place that knows the rule.
  The owner preview, dates, slots and hold use it. Confirm does not recheck it.
- `GET /partner/availability` adds `advance_booking: {weeks|null, open_until, next_opening|null,
  choices[{weeks|null, open_until, next_opening|null}]}`. `next_opening` is the next Monday.
- `PUT /partner/availability/settings` takes `stylists_can_edit` and/or `advance_booking_weeks`
  (null allowed; at least one field) -> `{changed}`. Lock on the salon, no-op logs nothing, audit
  `salon.advance_booking_changed` with before and after.
- Preview beyond the window: `closed_reason` `too_far`, shown as "Not open for booking yet".

### Available dates
- `POST /api/v1/booking/available-dates {salon_id, service_ids, stylist_id|null}` ->
  `{dates["YYYY-MM-DD"...], open_until, next_opening|null}`. Same access and errors as
  `/booking/availability`. Web setting `BOOKING_AVAILABLE_DATES_PATH`.
- Both `/booking/availability` and `/booking/available-dates` take an optional `reschedule_id`, the
  caller's own appointment being moved, whose time then counts as free. The web app already sends it
  to `/booking/availability`, which ignores it today; hold already honours it.
- Data is read once for the whole window. A date is listed exactly when `/booking/availability`
  returns at least one time for it.

### Booking check on salon Working hours and Holidays
- Applies to adding, changing or removing opening hours, and to adding or moving a holiday. Removing
  a holiday needs no check.
- Refused with 409 `booking_conflict` when a future confirmed appointment that fits now would stop
  fitting. Opening hours affect only stylists without own hours, and not on dates with date hours.
  A holiday affects every stylist. Appointments that already do not fit never block a save.
- The answer lists `conflicts[{id, customer_name, stylist_name, starts_at, ends_at}]`: the first 20,
  with `total`, both inside `error` (as `upcoming_bookings` is for days off). The screen shows them, keeps the typed values and says to reschedule or cancel first.
- The write takes the exclusive stylist lock of every active stylist, in ascending id, before it
  checks. A customer confirming at the same moment cannot slip through.
- The same-tick guard, no-op and one-log-entry rules of the Availability contract apply here too.
