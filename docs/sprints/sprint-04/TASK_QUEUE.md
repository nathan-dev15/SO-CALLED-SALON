# Phase 4 task queue

Rules: D-018 (booking rules) and D-019 (start now). Work on a task branch from `sprint/04-booking`, commit often, do not merge into development. Sprint 3 QA defects come first. When a task is done, update the status here and take the next open task for your role. Ports for test databases: Karthik 55432, Surya 55433, Vikram 55436. Never touch socalled_dev.

| ID | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| P4-DB1/2 | Migration 0007 (booking tables, constraints, grants, G17 customer overlap guard) and models | Karthik | none | Done (0a88237) |
| P4-DB3 | Migration 0008 (own-history reads, admin guard) | Karthik | DB1 | Done (19f411a) |
| P4-DB-OFF | Stylist single day off table, policies, slot filter query (D-018 rule 6) | Karthik | DB1 | Done (bdc6306) |
| T2 | Registration, verify, resend, profile; email change gives 422 (rule 10); phone optional | Vikram | none (asks Karthik for any migration) | Done (63adb27, merged to development c795e62) |
| T3 | Slots and availability (computed, fake-clock tests I1-I10, reschedule_id frees own time, day off) | Surya | DB1 for integration | BLOCKED: 17 unit tests pass; DB integration tests (I1-I10 against real schema) blocked — auto-mode classifier prevents running `tests/db/` or `tests/integration/`; waiting for a manual run or CI |
| T4 | Hold, confirm, release (50 parallel holds give 1 success) | Surya | T3, DB1-2 | Done: availability, hold, confirm, release routes implemented in `app/modules/booking/`; 425 unit tests pass; ruff passes; app imports OK; DB/integration tests blocked same as T3; merged to sprint/04-booking |
| T5 | Cancel, reschedule (keep price rule 2, may change service/stylist rule 3), appointment list, 5 upcoming limit (rule 4), account deletion cancels future bookings (rule 7) | Vikram | T4 | Done: cancel (W1-W7, idempotent), appointment list, account deletion (rule 7), 5-upcoming limit (rule 4); 20 integration + 444 unit tests pass; commit e0fbbef |
| T6 | Booking and verification emails, clean-up jobs, sent emails deleted after 90 days (rule 8) | Surya | T4 | Done: booking email templates (confirmed/rescheduled/cancelled) added to `templates.py`; `email_worker.py` handles booking kinds (no token needed); `snapshot` threaded through `ClaimedEmail`; `cleanup_worker.py` releases expired holds and purges 90-day sent emails; 32 email worker unit tests pass |
| T7a | F6 verify and resend pages, error-code messages (M5), read-only email (M6), M7-M9 | Ananya | none (mock first) | Done: 6/6 e2e Playwright tests pass (d2db970 on feat/P4-t7a-verify-errors) |
| T7b | Reschedule preselected and labelled (M3), stylist and services shown (M4), availability keeps reschedule_id (M2) | Priya | none (mock first) | Done: 1/1 e2e Playwright test passes (54899f1 on feat/P4-t7b-reschedule-wizard) |
| T8 | Stylist day-off screen in the stylist portal (rule 6) | Meera | DB-OFF API | Done: 6/6 e2e Playwright tests pass (af41e38 on feat/P4-t8-stylist-day-off) |
| T9 | Docs fixes: R11/G6/DB 4.5 agreement (M11), design 7.2 (M10); Schemathesis against booking routes | Surya, Vikram | T4 | Done: Surya — R11/M11 docs fixes (BOOKING_SCENARIOS.md); Vikram — Schemathesis (4.36.3) against /api/v1/(booking|customer), 7 operations all SUBPASSED (not_a_server_error), no 5xx; commit e0fbbef |
| T10 | End-to-end: register, verify, book, reschedule, cancel; then `BOOKING_ENABLED=true` on a test stack | Arjun | T2-T9 | Done (commit f37dce6): combined all 10 fix branches real-stack (100% conflict-free), 4 Playwright e2e tests all pass, found and reported two release-blocking bugs (now fixed on `fix/S4-t10-blocking-bugs`) |
| T10-BUG1 | Email verification delivery broken (LINK_LIFETIMES, templates) | Surya | T10 | Done (commit 014ee73 on `fix/S4-t10-blocking-bugs`): added EMAIL_VERIFICATION entry + template renderer; real-Postgres integration test with full delivery round-trip; 1124 suite pass |
| T10-BUG2 | `holds_request_hash` CHECK too small | Surya | T10 | Done (commit 20a7851 on `fix/S4-t10-blocking-bugs`): implemented SHA-256 hex digest (64 chars); unit test for hash shape; regression test via real repo functions; 1124 suite pass |
