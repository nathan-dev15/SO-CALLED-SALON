# Owner availability

Status: draft plan, waiting for Product Owner approval.

## Reference
`so-called-salon-calendar-ui` (1), in the Product Owner's Downloads folder: `features/availability`.
Per stylist: date strip (day, week, month), day timeline, working hours, leave and blocks, booking
rules, "what customers see" preview, unsaved-change guard, undo, phone layout.

## What exists and what is missing
| Reference feature | Today | Needed |
|---|---|---|
| Weekly hours per stylist, sessions and breaks | `stylist_hours` ranges; only the stylist edits them | Owner routes; a break is the gap between ranges |
| Full-day leave, date range | `stylist_days_off`; stylists add their own, no owner route | Owner routes |
| Salon holidays | `closures` and the Holidays screen | Show them |
| Preview of bookable times | Booking engine | Owner route that uses the engine |
| Confirmed bookings that no longer fit | No check | Server check before saving |
| Hours for one date / week / month | None | New table, engine change |
| Block part of a day | None | New table, engine change |
| Slot interval (5 to 60 min) | Fixed 15 | Setting, engine change |
| Advance notice | Fixed 60 min | Setting, engine change |
| Services each stylist performs | None: every stylist does every service | New table, customer booking change |
| Stylists can edit their own | Always yes | Setting, stylist routes obey it |
| Instant bookings (live queue) | No live queue | Not planned |

## Stages
Each stage ships and is checked on its own. A control appears only once booking obeys it.
1. Weekly hours, leave, holidays, preview, booking conflict check. No migration expected.
2. Own hours for a date, week or month; part-day blocks. Migration, booking engine.
3. Booking rules: interval, notice, services per stylist, stylist editing switch.
   Migration, booking engine, customer booking.

## Tasks
| Stage | Who | Work |
|---|---|---|
| all | Arjun | Freeze the data contract per stage, join, check in a browser |
| 1 | Vikram | Owner availability routes and conflict check |
| 1 | Meera | Screen: date strip, timeline, hours, leave, preview |
| 2, 3 | Karthik | Migrations and row security |
| 2, 3 | Surya | Booking engine honours the new data |
| 2, 3 | Vikram, Meera | Routes and screen parts |
| 3 | Priya | Customer booking follows services per stylist |
| all | Priya, Rahul, Divya | Design match, security, testing |

At most three agents at once, one branch and worktree each. Every merge needs the Product Owner.

## Menu (proposed)
"Availability" replaces the empty "Stylist day off" item. "Working hours" (salon opening hours, the
default for stylists with none of their own) and "Holidays" stay.
