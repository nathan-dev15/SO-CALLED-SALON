# Sprint 5 task queue

Rules: Work on task branches off `development`. Commit often, do not merge into development
without Product Owner approval. When a task is done, update status here and take the next
open task for your role.

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| S5-DB1 | Add `NO_SHOW = "no_show"` to `AppointmentStatus` enum in `backend/app/db/models/booking.py`; verify no migration needed; run `pytest tests/unit -q` | Karthik | none | Done (pre-done, enum already present) |
| S5-T1 | Owner + stylist appointment lists and calendars — `GET /api/v1/owner/appointments`, `/owner/calendar`, `/owner/stylist-calendar`, `/stylist/appointments`, `/stylist/calendar`; unit + integration tests per route | Surya | S5-DB1 | Done (branch feat/S5-T1-owner-stylist-calendars, commit on remote) |
| S5-T2 | Dashboards + status update + customer list — `GET /owner/dashboard`, `/stylist/dashboard`, `/admin/dashboard`; `PATCH /owner/appointments/{id}/status`; `GET /owner/customers`; unit + integration tests | Vikram | S5-DB1 | Done (067dfa0, branch feat/S5-T2-dashboards-status pushed) |
| S5-T3 | Wire owner portal frontend — `/partner/dashboard`, `/partner/appointments` (status actions), `/partner/calendar`, `/partner/stylist-calendar`, `/partner/customers`; Vitest + Playwright e2e (mock) | Meera | S5-T1, S5-T2 | Open |
| S5-T4 | Wire stylist portal + admin dashboard — `/stylist/dashboard`, `/stylist/appointments`, `/stylist/calendar`, admin dashboard; Vitest + Playwright e2e (mock) | Ananya | S5-T1, S5-T2 | Open |
