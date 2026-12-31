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

## Stages 2 and 3 contract (frozen 2026-12-31)
The Product Owner asked for all stages in one release. Stage 1 rules (locks, versions, logs, limits,
tenant 404, no repeated writes) apply to every new write. Reference: `features/availability`.

### Decisions (Team Lead)
- Slot interval is one value per stylist, not per weekday or date (the reference sets it per day).
- "Accept scheduled appointments" is `accepts_bookings`. "Accept instant bookings" is left out:
  there is no live queue.
- A closed date is full-day leave. "Open" off with a date, week or month scope saves leave.
- Changing rules never cancels or blocks on confirmed appointments.

### Migrations (Karthik; forward only)
- `0042`: `salon.stylist_date_hours(tenant_id, stylist_id, on_date, start_minute, end_minute)`;
  `salon.stylist_time_blocks(... same, group_id uuid, reason varchar(80))`. No overlaps per
  stylist and date. Customers never read a leave or block reason.
- `0043`: `salon.tenants.stylists_can_edit` (default true);
  `salon.stylist_booking_rules(tenant_id, stylist_id, slot_interval_minutes 5|10|15|20|30|60
  default 15, advance_notice_minutes 0|5|10|15|30|60|120 default 60, accepts_bookings default true)`;
  `salon.stylist_service_exclusions(tenant_id, stylist_id, service_id)`. Switch off blocks
  salon_stylist writes to hours and days off in row security.

### Routes (added under `/api/v1/partner/availability`)
- `GET` adds: top level `stylists_can_edit`; per stylist
  `date_hours[{date,start_minute,end_minute}]`,
  `blocks[{group_id,date,start_minute,end_minute,reason}]`,
  `rules{slot_interval_minutes,advance_notice_minutes,accepts_bookings,excluded_service_ids[],version}`.
- `version` of a stylist now hashes weekly rows and date rows.
- `PUT /{id}/date-hours {version, dates[1..31], hours:[{start_minute,end_minute}]|null}`; null
  returns those dates to the weekly schedule; an empty list is 422 -> `{version, changed}`.
- `POST /{id}/blocks {from,to,start_minute,end_minute,reason}` (today..+366, at most 62 days; an
  overlap with another block is 409 `block_overlap`; the same block again adds nothing)
  -> `{added, group_id}`. `DELETE /{id}/blocks/{group_id}` -> `{removed}`.
- `POST /{id}/check` also takes `{date_hours:{dates,hours}}` or
  `{block:{from,to,start_minute,end_minute}}`. Both saves refuse with 409 `booking_conflict`.
- `POST /{id}/preview` uses saved date hours, blocks and rules; its `hours` override replaces that
  date's hours. New `closed_reason` `not_accepting`; blocked slots have `reason` `blocked`;
  an excluded service gives `closed_reason` `service_not_offered`.
- `PUT /{id}/rules {version, slot_interval_minutes, advance_notice_minutes, accepts_bookings,
  excluded_service_ids[]}` -> `{version, changed}`; all services excluded while accepting is 422.
- `PUT /settings {stylists_can_edit}` -> `{changed}`. Stylist portal writes then answer 403.
- Audit: `stylist_date_hours.replaced`, `stylist_block.created` / `.deleted` (no reason),
  `stylist_rules.updated`, `salon.stylists_can_edit_changed`.

### Booking (Surya, Priya)
Customer availability, hold and confirm obey date hours, blocks, interval, notice,
`accepts_bookings` and excluded services; "any stylist" considers only stylists who do the service.
With no new rows, slots are identical to before.

### Correctness rules for every stage (Product Owner, 2026-12-31)
The screen helps; the server decides; the database is the last guard. Each rule needs a test.

**No duplicates, no double clicks**
1. Screen: a ref set synchronously on the first press (not only React state) stops a second press,
   Enter key or phone-sheet press before the next render. The button stays disabled with progress
   text until the answer arrives. One save at a time per stylist; one at a time for the switch.
2. Server: every write takes the stylist lock first (`/settings`: a lock on the salon), then compares
   with what is stored. Same as stored: 200, `changed: false` or `added: 0`, no log entry. This is
   checked before `version`, so a retry of a save that succeeded is not an error.
3. Changed by someone else: 409 `stale_version`. The screen keeps the typed values and says so.
4. Removing something already gone answers 200 with `removed: 0`.
5. A block is the same block when its dates and times match and the reason matches after trimming.
   A block over several dates is saved for all of them or none.
6. Database: keys and exclusion constraints make overlapping date hours, overlapping blocks, a second
   rules row and a repeated exclusion impossible. A violation becomes a 409, never a 500.
7. After a timeout or lost connection the screen reloads the data before offering another save.

**Validation (same rule and same meaning on screen and server)**
8. Times: whole minutes, 0 <= start < end <= 1440. Periods of one day do not overlap.
   A date has at most 4 periods; breaks may not leave the day without open time.
9. Dates: real dates, no repeats, today to today+366. Hours: 1 to 31 dates. Leave, blocks: 62 days.
   For week and month the screen sends only today and later dates.
10. A block for today must end after the present time. A block that touches no open time is allowed.
11. Interval and notice: only the listed values. Services: unique, active, of this salon.
    Accepting appointments needs at least one service offered.
12. Reason: optional, trimmed, at most 80 characters, no NUL. Unknown fields are refused.
13. Another salon's stylist, service or block is 404, never 403 or a hint that it exists.

**Order of precedence on one date**
14. Salon holiday, then full-day leave, then date hours, else own weekly hours, else salon hours.
    Blocks and confirmed bookings are then taken out. `accepts_bookings` off closes every date.
15. A weekly change never alters a date with its own hours; the conflict check follows rule 14.
    Resetting a date is checked against the weekly hours it returns to.
16. Booking uses one shared function for availability, hold and confirm, so all three agree. Confirm
    takes the stylist lock (shared) and rechecks leave, holidays, hours and blocks. An existing hold
    survives a change to hours, interval, notice, `accepts_bookings` or services, as decided on
    2026-12-30; leave, holidays and blocks stop it with a clear message.

**Required race tests (real database, two connections)**
17. Two identical saves together: one change, one log entry. Two different saves with one version:
    one succeeds, one gets 409. Leave or block saved while a customer confirms: either the save
    reports the booking or the confirm is refused, never both succeeding.

### Contract answers (Team Lead, 2026-12-31)
One press of Save is one request and one transaction. These replace earlier text where they differ.
1. `POST /{id}/preview`: `hours` keeps the weekly shape; only the ranges of that date's weekday count
   and they replace the date's hours. Unsaved rules are not previewed.
2. A stylist write refused because editing is off is 403 with code `stylist_editing_off`. Any other
   403 keeps the general message.
3. `POST /{id}/leave` (and `check` with `leave`) takes `{from,to}` or `{dates[1..62]}`, never both.
   All dates are saved or none. Closing a week or month sends one request with `dates`.
4. `PUT /{id}/hours` and `PUT /{id}/date-hours` take an optional `slot_interval_minutes`, saved in the
   same transaction. Both answer `{version, changed, rules_version}`. `changed` is true if either
   part changed; each changed part has its own log entry.
5. `added` and `removed` count days. Repeating a block answers `added: 0` with the existing `group_id`.
6. `GET` returns every date of a block that touches the asked range, also those outside it.
7. `excluded_service_ids` in `GET` lists active services only. `PUT /{id}/rules` replaces exclusions of
   active services and keeps those of inactive ones.
8. 409 codes are `stale_version`, `booking_conflict` and `block_overlap`.
