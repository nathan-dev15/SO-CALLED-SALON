# Phase 4 task queue

Rules: D-018 (booking rules) and D-019 (start now). Work on a task branch from `sprint/04-booking`, commit often, do not merge into development. Sprint 3 QA defects come first. When a task is done, update the status here and take the next open task for your role. Ports for test databases: Karthik 55432, Surya 55433, Vikram 55436. Never touch socalled_dev.

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| P4-DB1/2 | Migration 0007 (booking tables, constraints, grants, G17 customer overlap guard) and models | Karthik | none | Open |
| P4-DB3 | Migration 0008 (own-history reads, admin guard) | Karthik | DB1 | Open |
| P4-DB-OFF | Stylist single day off table, policies, slot filter query (D-018 rule 6) | Karthik | DB1 | Open |
| T2 | Registration, verify, resend, profile; email change gives 422 (rule 10); phone optional | Vikram | none (asks Karthik for any migration) | Open |
| T3 | Slots and availability (computed, fake-clock tests I1-I10, reschedule_id frees own time, day off) | Surya | DB1 for integration | Open |
| T4 | Hold, confirm, release (50 parallel holds give 1 success) | Surya | T3, DB1-2 | Open |
| T5 | Cancel, reschedule (keep price rule 2, may change service/stylist rule 3), appointment list, 5 upcoming limit (rule 4), account deletion cancels future bookings (rule 7) | Vikram | T4 | Open |
| T6 | Booking and verification emails, clean-up jobs, sent emails deleted after 90 days (rule 8) | Surya | T4 | Open |
| T7a | F6 verify and resend pages, error-code messages (M5), read-only email (M6), M7-M9 | Ananya | none (mock first) | Review pending (commit below). Done: F6 pages, M5, M6, rules in `hold-flow.ts` for M7-M9. Open: wizard wiring of M7-M9 (Priya owns wizard.tsx); Playwright not run, ports 3000/3001/8100 held by another process |
| T7b | Reschedule preselected and labelled (M3), stylist and services shown (M4), availability keeps reschedule_id (M2) | Priya | none (mock first) | Done (c41e365; e2e not run, ports 3000/3001/8100 held by another worktree) |
| T8 | Stylist day-off screen in the stylist portal (rule 6) | Meera | DB-OFF API | Open |
| T9 | Docs fixes: R11/G6/DB 4.5 agreement (M11), design 7.2 (M10); Schemathesis against booking routes | Surya, Vikram | T4 | Open |
| T10 | End-to-end: register, verify, book, reschedule, cancel; then `BOOKING_ENABLED=true` on a test stack | Ananya | T2-T7 | Open |
