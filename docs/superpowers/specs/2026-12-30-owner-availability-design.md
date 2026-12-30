# Owner availability

Status: approved by the Product Owner on 2026-12-30. Stage 1 contract frozen below.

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

## Stage 1 contract (frozen)

### Screen
Owner screen `/partner/availability`. Stage 1 shows: branch and stylist picker, date strip, day
timeline, weekly hours (morning, evening, lunch, extra break, open toggle, apply to chosen weekdays,
every week only), "use salon hours", full-day leave, holidays, preview. Hidden until later: hours for
a date, week or month, part-day blocks, slot interval, booking rules tab, stylists-can-edit switch.
No "Undo" button: a second save puts hours back.

### Rules
- `stylist_hours` holds ranges; a break is the gap between two ranges. A stylist with no rows uses the
  salon's `working_hours`. A custom week with every day closed is refused (it would mean salon hours).
- The preview and the conflict check use the same window and slot code as customer booking.
- A save is refused if a future confirmed appointment that fits now would stop fitting.
- Permission: the existing `tenant_admin.working-hours.read` / `.write`. No migration.

### Repeated submits and double clicks
- Screen: the pressed button is disabled and shows progress until the answer arrives; other saves for
  that stylist wait too.
- Server: saving hours replaces the week. If the stored week already equals the request, answer 200
  with `changed: false` and log nothing. Otherwise `version` must match the stored week, else 409.
- Adding leave skips days already there; removing skips days already gone. Both answer 200.
- Writes for one stylist are serialised (row lock), so two requests at once cannot both apply.

### Log
`audit.events`, written in the same transaction, only when something changed:
`stylist_hours.replaced` (`before`, `after`), `stylist_day_off.created` / `.deleted` (dates only,
never the reason, which may be personal). No viewing screen for owners in stage 1.

### Routes (all owner only, under `/api/v1/partner/availability`)
- `GET ?from&to` (at most 62 days) ->
  `{today, now_minute, salon_name, branches[{id,name}], services[{id,name,duration_minutes}],
  salon_hours[{weekday,start_minute,end_minute}], closures[{date,name}],
  stylists[{id,name,specialty,branch_ids[], own_hours, version,
  hours[{weekday,start_minute,end_minute}], leave[{date,reason}]}],
  bookings[{id,stylist_id,customer_name,starts_at,ends_at,status}]}`
  `hours` is what applies (own or salon). `weekday` is ISO 1-7. Cancelled bookings are left out.
- `PUT /{stylist_id}/hours` `{version, hours: [...] | null}` (null = salon hours) -> `{version, changed}`
- `POST /{stylist_id}/leave` `{from, to, reason}` (reason up to 80, at most 62 days) -> `{added}`
- `DELETE /{stylist_id}/leave?from&to` -> `{removed}`
- `POST /{stylist_id}/check` `{hours: [...] | null}` or `{leave: {from, to}}` ->
  `{conflicts[{id,customer_name,starts_at,ends_at}]}`
- `POST /{stylist_id}/preview` `{date, service_id, hours?: [...] | null}` ->
  `{slots[{start_minute, reason}], closed_reason}`; `reason` is null when bookable, else
  `past`, `too_soon`, `booked` or `break`; `closed_reason` is null or `past`, `too_far`,
  `holiday`, `leave`, `closed`.

Errors use the usual envelope: 404 unknown stylist or service, 409 stale version or conflict, 422
bad input. Web setting: `TENANT_ADMIN_AVAILABILITY_PATH=/api/v1/partner/availability`.

### Additions from review (Team Lead, 2026-12-30)
These replace the rules above where they differ.

1. Every write of a stylist's hours or leave takes `advisory_lock(session, "stylist", stylist_id)`
   before reading; version check, conflict check and write are one transaction. This replaces the
   row lock. Stylist-portal hour create and update take the same lock.
2. Customer booking (leave, closures, whole-slot fit) is changed separately on `feat/avail-engine`.
   The owner routes use the current slot code plus `db/days_off.py` and closures.
3. `version` is an opaque string: a hash of the stylist's sorted own rows. No rows differs from a
   copy of the salon hours.
4. Leave `POST` and `DELETE`: today <= `from` <= `to` <= today+366, at most 62 days. Hours: at most
   28 ranges, weekday 1-7, 0 <= start < end <= 1440; overlap is 422.
5. Every `{stylist_id}` route looks the stylist up under the owner's salon, else 404. The preview's
   service must be this salon's and active.
6. `GET` and conflicts give the customer's name only.
7. Audit: `entity_type` `stylist`, `entity_id` the stylist; `before`/`after` entries are
   `{day, start "HH:MM", end "HH:MM"}`.
8. Preview and check are POSTs that change nothing; they count against the account read limit.
