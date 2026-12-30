# Advance booking window and available dates

Status: draft, awaiting the Product Owner. Part of the Availability release if approved.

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
