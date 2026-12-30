# Owner calendar

Status: approved by the Product Owner on 2026-12-30. The contract below is frozen.

## Goal
The owner's Calendar screen looks and behaves like the reference package
`so-called-salon-calendar-ui` (kept in the main working tree, untracked, read only),
inside the existing portal frame and side menu.

## What the screen does
- Month, Week and Day views, previous / next / Today.
- Branch picker (at least one stays selected) and a chip for each stylist.
- Month: booking count per date, past dates hatched, leave days marked, hover pop-up.
- Week and Day: time grid, overlapping bookings side by side, closed time and breaks shaded.
- Side panel: the chosen day's bookings, open one for details, next busy day when empty.
- "Manage appointments" opens the existing Appointments screen.
- View only. Cancelled bookings are left out.

## Where real data differs from the reference
| Reference | This product |
|---|---|
| Hours 9-8, lunch 1-2, Sunday closed, fixed | From `working_hours`; a gap between two ranges is a break |
| No holidays | `closures` shown as closed days |
| A stylist belongs to one branch | A stylist may serve several; a booking is filtered by its own branch |
| Stylist role and colour | `specialty`; colour assigned on screen |
| Booking reference `SCS-...` | None stored; show a short form of the id |
| "Salon" / "At home" | Not stored; row left out |

## Backend
One new read route, no migration.

`GET /api/v1/partner/calendar-board?from=YYYY-MM-DD&to=YYYY-MM-DD`, owner only, at most 62 days,
dates in Asia/Kolkata, both inclusive. Row-level security scopes every query.

```json
{
  "salon_name": "",
  "branches": [{"id": "", "name": ""}],
  "stylists": [{"id": "", "name": "", "specialty": "", "branch_ids": [""]}],
  "bookings": [{"id": "", "stylist_id": "", "branch_id": "", "customer_name": "",
                "services": [""], "starts_at": "", "ends_at": "", "total": "0.00",
                "status": "confirmed|completed|no_show"}],
  "leave": [{"stylist_id": "", "date": ""}],
  "closures": [{"date": "", "name": ""}],
  "working_hours": [{"weekday": 1, "start_minute": 540, "end_minute": 1200}]
}
```

Tests: success, 401, 403, another salon's rows absent, range limits, cancelled left out.

Approach not taken: building the screen from the existing list routes. They carry no branch and
load every appointment ever made.

## Tasks
| # | Who | Work | Depends on |
|---|---|---|---|
| 0 | Arjun | Freeze the contract above | approval |
| 1 | Vikram | Backend route and tests | 0 |
| 2 | Meera | Owner screen: port the components, connect data, component tests | 0 (works on fixtures) |
| 3 | Arjun | Join both, run everything, try it in a browser | 1, 2 |
| 4 | Priya | Compare with the reference on desktop and phone; keyboard use | 3 |
| 5 | Rahul | Security and privacy check | 3 |

One branch and worktree each, at most three agents at once. Karthik is not needed: no database
change. Merging into `development` needs the Product Owner's approval.

## Decisions
1. "At home" is left out.
2. "Stylist calendar" leaves the side menu; `/partner/stylist-calendar` redirects to `/partner/calendar`.

## Contract details
- Web setting: `TENANT_ADMIN_CALENDAR_BOARD_PATH=/api/v1/partner/calendar-board` in `apps/web/.env.example`.
- `salon_name`, ids and names are strings; `starts_at` / `ends_at` carry an offset; `total` is a
  decimal string; `weekday` is ISO (1 Monday, 7 Sunday).
- `branches`: active ones, primary first. `stylists`: active ones, plus any with a booking in range.
- A missing or wrong `from` / `to`, `to` before `from`, or a range over 62 days answers 422.
- The screen asks for the whole weeks around what it shows, never more than 62 days.
- The old `/calendar` and `/stylist-calendar` backend routes stay as they are.

## Added after the first release (2026-12-30)
- `later`: `[{stylist_id, branch_id, date}]`, the first non-cancelled booking after `to` for each
  stylist and branch. "Next booking" uses it for dates beyond those loaded.
- The hover pop-up names a holiday.
- Coming back to the page (at most every 30 seconds) reads the shown dates again.
