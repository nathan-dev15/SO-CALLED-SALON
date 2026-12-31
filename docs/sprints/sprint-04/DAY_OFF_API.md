# Stylist day off: API contract (P4-T8, rule 6 of D-018)

Status (2026-12-31): the stylist routes are built. The owner routes are not: owners manage leave on the Availability screen (`/api/v1/partner/availability`). Notes are at most 80 characters, as for the owner's leave. While the owner has switched stylist editing off, `POST` and `DELETE` answer 403 `stylist_editing_off`.

Originally proposed by Meera (frontend). Karthik (table, slot filter, P4-DB-OFF) and Vikram (routes) implement it; tell Meera of any change. The frontend is built and tested against a mock of exactly this contract.

A day off is one calendar date, in India time (Asia/Kolkata), on which one stylist takes no bookings. It is one row per stylist and date. Weekly hours and salon-wide holidays are separate and unchanged. Slot computation (T3) must treat the whole date as unavailable for that stylist.

The browser never calls these routes. The Next.js server calls them with the session token as `Authorization: Bearer <token>`, like the other portal routes.

## Routes

| Who | Method and path | Env variable (frontend) | Permission |
|---|---|---|---|
| Stylist, own days | `GET /api/v1/stylist/day-off` | `STYLIST_DAY_OFF_PATH` | `stylist.day-off.read` |
| | `POST /api/v1/stylist/day-off` | | `stylist.day-off.write` |
| | `DELETE /api/v1/stylist/day-off/{id}` | | `stylist.day-off.write` |
| Owner, one stylist | `GET /api/v1/partner/stylists/{stylist_id}/day-off` | `TENANT_ADMIN_STYLISTS_PATH` + `/{stylist_id}/day-off` | `tenant_admin.stylist-day-off.read` |
| | `POST /api/v1/partner/stylists/{stylist_id}/day-off` | | `tenant_admin.stylist-day-off.write` |
| | `DELETE /api/v1/partner/stylists/{stylist_id}/day-off/{id}` | | `tenant_admin.stylist-day-off.write` |

Permission names follow the existing rule `<prefix><screen>.read|write` and are proposed. The stylist id and day-off id are UUIDs. The tenant comes from the session, never from the request. A stylist may only reach their own rows; an owner only stylists of their own salon (otherwise 404, so that ids of other salons are not confirmed).

## Read

`GET` returns upcoming days off (today or later, India time), oldest first, at most 366 rows. No paging.

```json
{"rows": [{"id": "5f0c...", "date": "2027-01-14", "note": "Family function"}]}
```

`date` is `YYYY-MM-DD`. `note` is a string of at most 80 characters, `""` when none (null is also accepted).

## Add

`POST` body:

```json
{"date": "2027-01-14", "note": "Family function"}
```

- `date`: required, a real date, today or later in India time, at most 366 days ahead.
- `note`: optional, trimmed, at most 80 characters (counted as characters).
- Success: `201` with the new row `{"id": "...", "date": "...", "note": "..."}`. The frontend only needs the status.
- The day off is refused with 409 `day_off_has_bookings` when the stylist has any confirmed appointment that starts on that date (India time). Nothing is saved. The add and the booking check run in one transaction, with the stylist's booking claims locked, so a booking cannot slip in between.
- A second day off for the same stylist and date is 409 `day_off_exists` (unique on tenant, stylist, date).

## Remove

`DELETE .../{id}`: `204`, no body. Removing a day off frees the date at once. A past or unknown id, or another stylist's id, is 404. The frontend treats 404 as already removed.

## Errors

JSON body for every refusal:

```json
{"error": {"code": "day_off_has_bookings", "upcoming_bookings": 2}}
```

| Status | `error.code` | Meaning | Frontend message |
|---|---|---|---|
| 409 | `day_off_has_bookings` | Confirmed bookings on that date. `upcoming_bookings` (integer, optional) is their count | "This day has 2 upcoming bookings, so it cannot be a day off. Cancel or move them first..." (stylist: "Ask the salon owner to cancel or move them...") |
| 409 | `day_off_exists` | Date already a day off | "A day off is already saved for this date." |
| 409 | anything else | Other conflict | "This conflicts with a saved day off. Reload the page." |
| 400 or 422 | `validation_error` | Bad, past or too distant date; note too long | "The server did not accept this date..." |
| 401 | | No or ended session | "Your session has ended." |
| 403 | | Wrong role or missing permission | "You do not have permission..." |
| 404 | | Unknown stylist or day off | Remove: treated as done. |
| 429 | | Rate limit | "Too many requests..." |
| 5xx or no answer | | | "Service unavailable." |

The frontend never shows backend text; it picks its own message by status and `code`. Do not put personal data (customer names) in the error body.

## Rules for the backend and database

1. Unique `(tenant_id, stylist_id, day_off_date)`; composite tenant foreign key to the stylist; row security on and forced, like the other booking tables.
2. Slot queries (T3) exclude any day with a row, for that stylist only. "Any available stylist" skips that stylist on that day. Reschedule availability behaves the same.
3. The days-with-bookings check ignores cancelled and no-show appointments and counts only appointments not yet ended.
4. Adding or removing writes an audit entry (actor, stylist, date). Rate limit: 30 writes per minute per user.
5. Deactivating a stylist keeps their days off but they have no effect; the owner screen lists non-deactivated stylists only.

## Frontend files (for reference)

`frontend/apps/web/features/management/day-off*.ts(x)`; routes `/stylist/day-off` and `/partner/stylist-day-off`; mock in `frontend/e2e/mock-backend.mjs`.
