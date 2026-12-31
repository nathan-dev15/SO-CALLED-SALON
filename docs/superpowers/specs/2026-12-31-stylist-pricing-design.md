# Stylist pricing & capacity (contract, frozen 2026-12-31)

Requested by the Product Owner with a screenshot: owner menu, Catalogue -> "Stylist pricing & capacity".
A table of stylist x service with price, duration and preparation buffer, and a daily limit per stylist.
"Existing holds keep their snapshot." Built on `feat/owner-services`. Only the Team Lead changes this file.

## Meaning
- **Terms** of a stylist for a service: price, duration, buffer. With nothing saved: the service's own
  price and duration, and no buffer. So nothing changes for any salon until an owner saves something.
- A saved price or duration of NULL follows the service. A later change of the service's price then
  reaches every stylist who follows it, and nobody who has their own.
- **Buffer**: minutes the stylist is kept free AFTER the appointment. It is not part of the
  appointment: the customer's end time, emails and calendars do not show it.
  - It must not overlap another booking or live hold of the stylist, in either direction.
  - It may run past closing time, and into a break or blocked time.
  - Several services in one booking: durations and prices add up; the buffer is the longest one, once.
- **Daily limit**: the most appointments a stylist takes on one India date, by start time. No row means
  unlimited. Counted: every appointment not cancelled, and other customers' live holds. Not counted: the
  caller's own live hold (it is replaced) and the appointment being moved.
- Services a stylist does not perform (`stylist_service_exclusions`) have no row in the table. Saved terms
  survive being excluded and come back with the service.

## Database, migration 0046 (Karthik)
- `salon.stylist_service_terms(tenant_id, stylist_id, service_id, price numeric(10,2) NULL, duration_minutes
  int NULL, buffer_minutes int NOT NULL DEFAULT 0, created_at, updated_at)`; key `(tenant_id, stylist_id,
  service_id)`; tenant-composite foreign keys; CHECK price >= 0, duration 1..1440, buffer 0..120.
- `salon.stylist_daily_limits(tenant_id, stylist_id, daily_limit int NOT NULL, created_at, updated_at)`; key
  `(tenant_id, stylist_id)`; CHECK 1..100.
- `buffer_minutes int NOT NULL DEFAULT 0`, CHECK 0..120, on `booking.holds` and `booking.appointments`.
- `booking.stylist_claims.during` becomes `[starts_at, ends_at + buffer)`. `stylist_claims_no_overlap_excl` then
  enforces the buffer by itself. `booking.check_appointment_claim()` compares with
  `ends_at + buffer_minutes`. Rows of today have 0, so nothing is rewritten.
- FORCE row security and the 0043 pattern: the owner writes own-salon rows (no more than needed: terms and
  limits INSERT, UPDATE of the value columns, DELETE); customers, stylists and the platform read as they do in
  0043. `salon_public` may read `stylist_service_terms` and exclusions of listed salons if the public price
  needs it. Customers may insert and, for a reschedule, update `buffer_minutes`.

## Engine (Surya), `app/modules/booking`
- `Schedule` gains `terms` and `limits`, read by `load_schedule` in the same single pass (no query per stylist or
  date). `Schedule.quote(stylist_id, services) -> Quote(items, total, duration_minutes, buffer_minutes)` is the ONE place
  that works out terms; availability, dates, hold and the owner preview all use it.
- Free starts: `[start, end)` lies in the opening hours and off the blocks; `[start, end + buffer)` is off every claim.
  `closed_reason` `fully_booked` when the limit is reached (after the existing reasons).
- `POST /booking/availability` slots gain `total` (decimal string). `end` and `total` are those of the stylist the
  hold would pick: with "any stylist", the first free one in ascending id order. One time is listed once.
- `hold`: items, `total`, `ends_at` and `buffer_minutes` come from the chosen stylist's quote and are the snapshot.
  A later change of price, duration, buffer or limit never touches a live hold or an appointment: confirm copies
  the hold. A reschedule that keeps the same services keeps the appointment's total (D-018 rule 2).
- The limit is race-safe. Bookers take the stylist lock shared, so when a limit is set they also take
  `advisory_lock("stylist_capacity", stylist_id)` exclusive, right after that stylist's shared lock, and count after it.
  `confirm` takes it too and reads the clock after it, so a hold cannot expire, be counted out and still be confirmed.
  Ascending stylist id throughout.
- Refusal at the limit: 409 `slot_unavailable`, as for any other taken time.
- Owner preview and "booked" times in `availability/owner_*`: the owner cannot read claims, so busy is
  `[starts_at, ends_at + buffer_minutes)` of the appointments. Vikram owns those files until he reports; do this after.

## Owner API `/api/v1/partner/stylist-pricing` (Karthik), module `app/modules/pricing`
Permissions `tenant_admin.stylist-pricing.read` and `.write`.
- `GET ?search&stylist_id&sort&desc&limit&cursor` -> `{rows, next_cursor?, total, all_total, options{stylist_id}}`.
  One row per active stylist and active service they perform. `search`: stylist or service. `sort`: `stylist`
  (default, then service), `service`, `price`, `duration`, `buffer`. Row id `"<stylist_id>:<service_id>"`; values
  `stylist_id, service_id, stylist, service, price, duration_minutes, buffer_minutes` (what applies now),
  `service_price, service_duration_minutes` (the service's own), `own_price, own_duration` (booleans), `version`.
- `PUT /{stylist_id}/{service_id}` `{version, price|null, duration_minutes|null, buffer_minutes}` -> the row. null follows
  the service.
- `DELETE /{stylist_id}/{service_id}?version=` -> the row: back to the service's price and duration, no buffer.
- `GET /capacity` -> `{stylists: [{id, name, daily_limit|null}]}`: every active stylist, by name.
- `PUT /capacity/{stylist_id}` `{daily_limit: 1..100 | null, previous: the value the form was opened with}` -> that item.
- 404: unknown, inactive or another salon's stylist or service, or one they do not perform. 409 `stale_version`: changed
  since it was read. 422: out of range, more than two decimals, unknown field. Saving what is stored succeeds and
  logs nothing. Every write takes the stylist lock exclusive before it reads.
- Log (`audit.events`): `stylist_terms.updated`, `stylist_terms.reset`, `stylist_limit.updated`, each `{before, after}`.
- Public salon answer: `services[].price` becomes the lowest price among active stylists who perform it (the
  service's own when nobody does), with `price_varies: bool`. So the marketplace never shows a price nobody charges.

## Screens (Meera)
- Menu: a new group "Catalogue" with Categories, Services, Stylist pricing & capacity (moved out of "Salon").
- `/partner/stylist-pricing` in the redesigned look: the shared `@salon/ui/list` (search, stylist filter by name, sorting, rows
  per page, cards on phones), Edit in the shared drawer, then a "Daily capacity" card: name, "Unlimited" or "8 a day", Set limit.
- Edit: price, duration, buffer, prefilled with what applies. A value equal to the service's own is sent as null. The form says
  what the service's own price and duration are, and has "Use the service's price and duration" (the reset) when anything is own.
- One save at a time (`useOneAtATime` in `partner/services/service-form.tsx`), typed text kept on failure, fields marked, sign-out
  handled, as `partner/services`. Note on the page: bookings and holds already made keep their price and time.
- Customer side: marketplace shows "From ₹200" when `price_varies`; the booking wizard shows each time's `total` and the
  hold's total before confirming.

## Tests that must exist
Red first. Races on two connections: last place of the day taken once; owner saves while a customer holds and confirms;
back-to-back bookings with a buffer. Other-salon isolation for every route and table. Old data: 0046 applied to a database
with holds and appointments keeps every one of them valid. No terms saved: every existing booking test passes unchanged,
apart from the new `total` of a slot.
