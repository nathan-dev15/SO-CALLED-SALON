# Sprint 5 task queue

Rules: Work on task branches off `development`. Commit often, do not merge into development
without Product Owner approval. When a task is done, update status here and take the next
open task for your role.

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| S5-DB1 | Add `NO_SHOW = "no_show"` to `AppointmentStatus` enum in `backend/app/db/models/booking.py`; verify no migration needed; run `pytest tests/unit -q` | Karthik | none | Done — was already present in the enum; 520 unit tests pass |
| S5-T1 | Owner + stylist appointment lists and calendars — `GET /api/v1/partner/appointments`, `/partner/calendar`, `/partner/stylist-calendar`, `/stylist/appointments`, `/stylist/calendar`; unit + integration tests per route | Surya | S5-DB1 | Done (a80157a merged to development 2026-12-20) |
| S5-T2 | Dashboards + status update + customer list — `GET /partner/dashboard`, `/stylist/dashboard`, `/admin/dashboard`; `PATCH /partner/appointments/{id}/status`; `GET /partner/customers`; unit + integration tests | Vikram | S5-DB1 | Done (4cba01a merged to development 2026-12-20) |
| S5-T3 | Wire owner portal frontend — `/partner/dashboard`, `/partner/appointments` (status actions), `/partner/calendar`, `/partner/stylist-calendar`, `/partner/customers`; Vitest + Playwright e2e (mock) | Meera | S5-T1, S5-T2 | Done (ff65457 merged to development 2026-12-20) |
| S5-T4 | Wire stylist portal + admin dashboard — `/stylist/dashboard`, `/stylist/appointments`, `/stylist/calendar`, admin dashboard; Vitest + Playwright e2e (mock) | Ananya | S5-T1, S5-T2 | Done |
