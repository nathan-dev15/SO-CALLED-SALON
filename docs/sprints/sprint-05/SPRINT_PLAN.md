# Sprint 5 — Daily Operations

**Phase:** 5 — Daily Operations
**Branch:** `sprint/05-daily-ops` (off `development`)
**Started:** 2026-12-20
**Status:** Planning — awaiting Product Owner approval to begin
**Frontend modules:** F8 (appointment status), F9 (owner calendars/lists), F10 (stylist portal)

---

## Goal

Every owner and stylist screen works with real data. Owners can view their salon's
appointments, mark them completed or no-show, see the full calendar, and browse the
customer list. Stylists see their own appointments and calendar. Dashboards show live
metrics for owners, stylists and the platform admin.

---

## Pre-sprint findings (Arjun, 2026-12-20)

### What's already done
- DB: `booking.appointments` already has `confirmed / completed / cancelled / no_show` in
  the `appointments_status` CHECK constraint (migration 0007).
- DB grants: `salon_tenant` (owner role) has `SELECT` on all appointments within their
  tenant + `UPDATE (status)` — no new migration needed for status changes.
- DB grants: `salon_stylist` has `SELECT` on their own appointments + appointment_items.
- Frontend: all screens exist (`/partner/dashboard`, `/partner/appointments`,
  `/partner/calendar`, `/partner/stylist-calendar`, `/partner/customers`,
  `/stylist/dashboard`, `/stylist/appointments`, `/stylist/calendar`) — on placeholder
  data, need wiring to real APIs.

### One code gap (no migration required)
- Python `AppointmentStatus` enum (`backend/app/db/models/booking.py`) has
  `CONFIRMED`, `COMPLETED`, `CANCELLED` — missing `NO_SHOW = "no_show"`. Karthik adds
  this before backend tasks begin.

---

## Acceptance criteria

| # | Criterion |
|---|---|
| AC-1 | Owner dashboard shows live counts: today's appointments, next 7 days, monthly completed / cancelled / no-show and booked value |
| AC-2 | Owner appointment list shows all salon appointments with customer name, services, stylist, status, total |
| AC-3 | Owner can mark an appointment as completed or no-show |
| AC-4 | Owner calendar shows all appointments as events (title: customer name + services) |
| AC-5 | Owner stylist-calendar shows appointments per stylist with an optional stylist filter |
| AC-6 | Owner customers list shows all customers who have booked at the salon |
| AC-7 | Stylist dashboard shows today's and next-7-day appointment counts |
| AC-8 | Stylist appointment list shows own appointments (customer first name only, no contact details) |
| AC-9 | Stylist calendar shows own appointments as events |
| AC-10 | Admin dashboard shows platform metrics: salons by status, total customers, bookings in last 30 days |
| AC-11 | All routes enforce tenant isolation and role-scoped access |
| AC-12 | Build, lint, typecheck, and affected tests pass |

---

## D-018 rules that apply to status changes

| Rule | Implication |
|---|---|
| Status values | `confirmed`, `completed`, `cancelled`, `no_show` only |
| Owner can mark `completed` or `no_show` | Appointment must be `confirmed` and in the past |
| Stylist cannot change status | Read-only access; only the owner can update |

---

## Tasks

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| S5-DB1 | Add `NO_SHOW = "no_show"` to `AppointmentStatus` enum (`backend/app/db/models/booking.py`); no migration needed | Karthik | none | Open |
| S5-T1 | Owner + stylist appointment lists and calendars: `GET /api/v1/owner/appointments`, `/owner/calendar`, `/owner/stylist-calendar`, `/stylist/appointments`, `/stylist/calendar` | Surya | S5-DB1 | Open |
| S5-T2 | Dashboards + status update + customers: `GET /api/v1/owner/dashboard`, `/stylist/dashboard`, `/admin/dashboard`; `PATCH /api/v1/owner/appointments/{id}/status`; `GET /api/v1/owner/customers` | Vikram | S5-DB1 | Open |
| S5-T3 | Wire owner portal frontend: `/partner/dashboard`, `/partner/appointments` (with status actions), `/partner/calendar`, `/partner/stylist-calendar`, `/partner/customers` | Meera | S5-T1, S5-T2 | Open |
| S5-T4 | Wire stylist portal frontend: `/stylist/dashboard`, `/stylist/appointments`, `/stylist/calendar`; wire admin dashboard in `apps/admin` | Ananya | S5-T1, S5-T2 | Open |

---

## API contracts (freeze before parallel implementation)

### Owner

| Route | Method | Role | Returns |
|---|---|---|---|
| `/api/v1/owner/dashboard` | GET | TENANT_ADMIN | `today_count`, `next_7_days_count`, `month_completed`, `month_cancelled`, `month_no_show`, `month_booked_value` |
| `/api/v1/owner/appointments` | GET | TENANT_ADMIN | list of `{id, date, time, customer_name, customer_email, services, stylist_name, status, total}` |
| `/api/v1/owner/appointments/{id}/status` | PATCH | TENANT_ADMIN | body: `{status: "completed"\|"no_show"}`; returns updated appointment |
| `/api/v1/owner/calendar` | GET | TENANT_ADMIN | list of `{id, title, starts_at, ends_at, stylist_name, status}` |
| `/api/v1/owner/stylist-calendar` | GET | TENANT_ADMIN | same as calendar; optional `?stylist_id=` filter |
| `/api/v1/owner/customers` | GET | TENANT_ADMIN | list of `{id, name, email, appointment_count, last_appointment_at}` |

### Stylist

| Route | Method | Role | Returns |
|---|---|---|---|
| `/api/v1/stylist/dashboard` | GET | STYLIST | `today_count`, `next_7_days_count` |
| `/api/v1/stylist/appointments` | GET | STYLIST | list of `{id, date, time, customer_first_name, services, status}` (no contact details) |
| `/api/v1/stylist/calendar` | GET | STYLIST | list of `{id, title, starts_at, ends_at, status}` |

### Admin

| Route | Method | Role | Returns |
|---|---|---|---|
| `/api/v1/admin/dashboard` | GET | SUPER_ADMIN | `salons_by_status: {pending, active, suspended}`, `total_customers`, `bookings_last_30_days` |

---

## Branch rules

Task branches off `development` (not `sprint/05-daily-ops` — same pattern as Phase 4).
Branch naming: `feat/S5-{task-id}-{short-name}`.
Never commit to `development`, `uat` or `main` without Product Owner approval.

---

## Open questions

| # | Item | Owner |
|---|---|---|
| Q1 | Should stylists see the customer's full name or first name only on the calendar event title? (Design says first name only for appointment list; calendar TBD) | Shanmuga |
| Q2 | Pagination on appointment list / customers list, or return all? | Shanmuga |
| Q3 | Admin dashboard — 30-day window is from migration 0007 (confirmed), or configurable? | Arjun can decide |
