# Salon SaaS — Product Requirements

> Provided by the Product Owner on 2026-12-13. Read together with [REQUIREMENTS.md](REQUIREMENTS.md); see its section 9 for how the two differ.

Status: Working baseline. Requirements marked Proposed require confirmation. Implementation status is unverified. Existing approved specifications override this draft.

## 1. Product goal
Provide a web-based salon management and appointment-booking SaaS with distinct customer, salon owner, stylist and platform Super Admin experiences.

## 2. Roles
| Role | Access |
|---|---|
| Visitor/customer | Public pages, authorized salon discovery and booking; own bookings subject to confirmed authentication rules |
| Salon owner | Own salon operations, staff, services, salon calendar and separate stylist calendar |
| Stylist | Own authorized schedule and appointments, with management permissions explicitly granted |
| Super Admin | Separate login and application entry point; authorized platform operations only |

## 3. Functional requirements
| ID | Requirement | Acceptance criteria | Scope |
|---|---|---|---|
| FR-01 | Public homepage | Responsive public landing page; use dasalon.com as inspiration only, not copied assets; no admin navigation | Requested |
| FR-02 | Role access | Unauthorized requests rejected server-side, including direct URL/API access | Baseline |
| FR-03 | Tenant isolation | Owner/stylist cannot read or mutate another tenant's private resources, even with guessed IDs | Baseline |
| FR-04 | Owner dashboard | Owner can access own salon management features | Baseline |
| FR-05 | Salon calendar | Owner has dedicated salon calendar displaying authorized bookings | Requested |
| FR-06 | Owner stylist calendar | Separate menu from salon calendar; owner can view authorized stylist schedules and filter by stylist | Requested |
| FR-07 | Stylist calendar | Stylist has separate calendar menu displaying own authorized schedule | Requested |
| FR-08 | Services | Owner can configure service details and duration; invalid durations rejected | Proposed |
| FR-09 | Staff availability | Eligible stylists and available periods determine bookable times | Proposed |
| FR-10 | Booking | Customer selects salon/service/stylist or approved alternative and available time; confirmation only after server commit | Proposed |
| FR-11 | Conflict prevention | Concurrent requests cannot exceed approved capacity or double-book exclusive resources | Baseline |
| FR-12 | Booking lifecycle | Authorized cancellation/rescheduling obey approved policies and update calendars | Proposed |
| FR-13 | Super Admin isolation | Separate login/entry point with opaque URL if desired; public, owner and stylist users cannot access admin resources even if URL is known | Requested |
| FR-14 | Platform management | Super Admin manages tenants and approved platform settings with audit trail | Proposed |

## 4. Calendar acceptance details
Salon calendar and stylist calendar must remain distinct navigation items. Display consistent timezone and appointment status. Loading, empty and error states are required. Proposed views: day/week/month, date navigation and relevant filters. Confirm edit permissions, drag/drop and view modes before implementing. Do not expose customer information beyond role requirements.

## 5. Non-functional requirements
- Fast page rendering, appropriate caching, lazy loading of heavy interactive components and responsive layouts.
- Reusable components, pragmatic SOLID principles, maintainable feature boundaries.
- Prefer maintained free/open-source packages with acceptable commercial licenses.
- Keyboard accessibility, accessible form labels and error messages; target WCAG 2.2 AA as proposed baseline.
- Secure server-side validation, least privilege, tenant isolation, safe session management and redacted logs.
- Mandatory unit tests for changed rules; API/database integration tests and critical end-to-end tests.
- Use measured performance baselines before setting final numerical targets.

## 6. Decisions pending
Confirm actual backend stack, schema, endpoints and existing implementations; authentication provider and customer guest/login flow; single/multiple salon locations; working hours, time off, buffers, service/stylist assignment, capacity and booking status rules; payment/deposit/refund rules; subscriptions, notifications, integrations, currencies, languages and launch regions. These are not commitments to build every feature. No invented business rules.

## 7. Suggested delivery sequence
Phase 0: audit and contract inventory. Phase 1: identity/tenant isolation and app shells. Phase 2: salon/staff/services and availability. Phase 3: booking and concurrency. Phase 4: owner salon/stylist calendars and stylist portal. Phase 5: public booking experience. Phase 6: separate Super Admin. Phase 7: security, accessibility, performance and regression. Phase 8: deployment readiness and human acceptance. Reorder against existing code and dependencies.

## 8. Definition of done
Each requirement is linked to task, implementation and tests. Team Lead reviews; independent QA records actual commands, results and unresolved issues. Product Owner accepts scope and merge. Never label an untested or unimplemented feature complete.
