# Phase 5 owner daily operations: UI plan

**Author:** Meera. **Date:** 2026-12-17. **Status:** plan only; nothing built. Sources: `docs/BACKEND_API_DESIGN.md` 7.4 and F8, F9, C5; `docs/PHASE_PLAN.md` (Phase 5: calendars, lists, dashboards, status changes, deactivation); the owner and stylist screens in `frontend/apps/web/features/management/`; `docs/sprints/sprint-04/DAY_OFF_API.md`.

## 1. What exists today

- Owner screens released: salon, branches, categories, services, stylists, working hours, holidays (plus stylist day off, T8). The owner menu has no today view; the first screen after sign-in is "Salon profile".
- `dashboard`, `appointments`, `calendar`, `stylist-calendar` exist in `config.ts` but are not in `released` in `moduleFor`, so they are neither linked nor served (the test "screens of later phases" checks it).
- The generic screen shows a table of `rows` and a weekly agenda (`calendar.tsx`) that groups by stylist. The agenda is read only, shows `MM-DD` headings, has no status controls and no empty-day text, and stacks seven day boxes on a phone.
- No appointment endpoint is implemented in the backend yet; Phase 4 creates the `appointments` table with statuses `confirmed`, `completed`, `cancelled`, `no_show` (status changes only from `confirmed`).

## 2. Scope for Phase 5 (owner)

1. **Today** (new landing screen, `/partner/today`): appointments of today in India time, in time order, for the whole salon, with a stylist filter. Each row: start-end time, customer first name and last initial, services, stylist, status badge, total. A confirmed appointment that has started shows two buttons: "Mark completed" and "No-show". Empty state: "No appointments today."
2. **Appointments list** (`/partner/appointments`): date range (default today to +7 days) and status filter, 50 per page with the existing cursor. Same row actions as Today. Cancelled rows are shown dimmed with the cancel time.
3. **Calendar** (`/partner/calendar`, `stylist-calendar`): keep the weekly agenda, add real date headings ("Thu 14 Jan"), status colour plus text (never colour alone), tap to open the same detail panel, and a one-day column view on phones.
4. **Dashboard** (`/partner/dashboard`): the metric tiles already supported (today, next 7 days, completed, cancelled, no-show, booked value), after the definitions are fixed.
5. **Deactivate** (F9): already built for stylists in Sprint 3; later add branches and services if the backend ships them.

Not in Phase 5 (D-018 rule 5): no walk-in or phone booking entry, no owner-made bookings. Cancelling a booking from the owner side is open (section 6).

## 3. Screens and states

| Screen | Loading | Empty | Error | Actions |
|---|---|---|---|---|
| Today | server rendered | "No appointments today." plus link to the calendar | role=alert "Service unavailable or invalid response. No live data displayed." (existing wording) | Mark completed, No-show |
| Appointments | server rendered | "No appointments match." | same | same, filters via GET form so the address can be shared |
| Calendar | server rendered | "No appointments for this period." | same | open detail |

Status buttons are only shown when `status === 'confirmed'` and `start <= now` (the backend refuses earlier with 422; the frontend hides the buttons but never relies on that). After a click: confirm step, then POST, then refresh the page data. The confirm step is inline, as in `StylistActions` (focus moves to "Keep" first, "Yes, mark no-show" second). Marking is final in release 1: a completed or no-show appointment cannot be changed back (the status trigger allows only `confirmed` as the start), so the confirm text says so.

## 4. Contract needed from the backend (for Vikram and Karthik)

From `BACKEND_API_DESIGN.md` 7.4, with the gaps this UI needs:

- `GET /api/v1/partner/appointments?from=&to=&status=&stylist_id=&cursor=&limit=`: rows with `id`, `start`, `end`, `status`, `customer_name` (already reduced to first name and initial server-side), `services` (one string), `stylist_id`, `stylist_name`, `total`, `can_mark` (boolean: confirmed and started). Rows must not contain email or phone.
- `POST /api/v1/partner/appointments/{id}/status` with `{status: "completed"|"no_show"}`: 200 with the changed row; 404 unknown or foreign id; 422 before start or not confirmed; 409 if another action changed it first (frontend: "This appointment was already changed. Reload the page.").
- `calendar` and `stylist-calendar` events: add `customer_name` and `services`; `status` limited to the four values above.
- Dashboard metric definitions (design 7.4 says TBD): count by India-time day; booked value counts confirmed and completed only.
- Permissions: `tenant_admin.appointments.read` and `.write`, `tenant_admin.today.read` (or reuse `appointments.read`; decide with Arjun).
- Rate limit on the status route; audit entry with actor and old and new status.

## 5. Build plan (small tasks, Meera unless noted)

| # | Task | Depends on |
|---|---|---|
| O1 | Release `appointments` and `dashboard` screens through the generic table; add `today` module; update the "screens of later phases" test | contract agreed |
| O2 | `features/management/appointment-actions.tsx` (client) and server action `markAppointment(id, status)`; typed client in the style of `day-off.ts`; message table by status (404, 409, 422, 429, 5xx) | O1 |
| O3 | Mock routes in `e2e/mock-backend.mjs`; Playwright: today list, mark completed, mark no-show, refused early marking | O2 |
| O4 | Calendar upgrade: date headings, status text, one-day column on phones, detail panel | O1 |
| O5 | Responsive (390, 768, 1280) and axe checks added to the existing specs; keyboard path for the confirm step | O2, O4 |
| O6 | Stylist side later: `stylist/appointments` read-only list and "today" (stylists do not mark status in release 1) | O1 |

## 6. Questions for Shanmuga

1. Does the owner cancel an appointment on behalf of a customer in release 1? Without it, the day-off 409 ("cancel or move them first") cannot be resolved from the owner screen, only by the customer. Proposal: allow owner cancel with a reason, which also needs a customer email.
2. Automatic completion (C5, "TBD"): proposal is none; the owner marks completed or no-show, and an unmarked past appointment shows "Needs status" on Today the next day.
3. May the owner undo a wrong status within the same day? The current database trigger forbids it; a fix would be a separate support route. Proposal: no, with the confirm step.
4. Customer name on owner screens: first name and last initial only, or the full name? Proposal: full name (owner needs it at the till), no contact details in lists.

## 7. Risks

- The menu grows to ten owner items; on a phone it is the existing off-canvas menu in `DashboardShell`. Check it at 390 px after O1.
- Time: every date is India time; tests must use a fake clock for "started" (see I1 to I10 in T3).
- Concurrency: two owners marking the same appointment; the 409 above covers it.
