# Product backlog

Updated 2026-12-14. P0 blocks real use, P1 is needed before launch, P2 follows. Details are in the [bug report](BUG_REPORT.md), [audit](PROJECT_AUDIT.md#14-prioritized-backlog) and [requirements](REQUIREMENTS.md).

| ID | Pri | Item | Source | Sprint | Blocked by |
|---|---|---|---|---|---|
| PB-01 | P0 | Replace the missing backend | D-009, D-013 | Sprint 2 foundation delivered | |
| PB-02 | P0 | Git, ignore rules, lockfile | SEC-10, SEC-18 | Foundation | |
| PB-03 | P0 | Fix the build | SEC-01 | Foundation | |
| PB-04 | P0 | Test foundation | SEC-11 | Foundation, 1 | |
| PB-05 | P0 | Agree API contracts | SEC-03 | 1 | PB-01 to finish |
| PB-06 | P0 | Sign-in and admin hardening | SEC-02, 06, 13, 14 | 1 (part) | PB-01 for limits |
| PB-07 | P0 | Tenant isolation and authorization | SEC-04, 05 | 1 (part) | PB-01 |
| PB-08 | P0 | Booking holds, concurrency, idempotency | HLD, BKG | | PB-01 |
| PB-09 | P1 | Security headers | SEC-07 | 1 | |
| PB-10 | P1 | Marketplace survives bad data | SEC-08 | 1 | |
| PB-11 | P1 | Management validation and form behaviour | SEC-09 | 1 (part) | |
| PB-12 | P1 | Session flows and page guards | SEC-12, 17 | 1 (part) | |
| PB-13 | P1 | Booking date and countdown correctness | SEC-16, audit B7 | 1 (dates) | |
| PB-14 | P1 | Appointment and stylist calendars, complete | CAL | | PB-05 |
| PB-15 | P1 | Branch support | SAL | | PB-05 |
| PB-16 | P1 | Owner data feeds the marketplace | SVC, STF | | PB-05 |
| PB-17 | P1 | Registration OTP, password reset, MFA enrollment | RELEASE-STATUS.md | | PB-01 |
| PB-18 | P1 | Error logging and audit trail | SEC-15 | | PB-01 |
| PB-19 | P2 | Nearby salon search with PostGIS | MKT-3 | | PB-01 |
| PB-20 | P2 | Shared code, request reduction, unused packages | SEC-19, 20 | | |
| PB-21 | P2 | Subscriptions and payments | SUB, PAY | | Business decisions |
| PB-22 | P2 | Notifications | NTF | | Business decisions |
| PB-23 | P2 | Deployment of both apps and the API | ADM-1 | | PB-01 |
| PB-24 | P1 | Nonce-based script policy for the public web app (rest of SEC-07) | S1-08 review | | Done. Scripts: nonce plus `strict-dynamic` since Sprint 3. Styles: no `unsafe-inline` in production since 2026-12-23 |
| PB-25 | P2 | Sign-in form likely clears the typed email after a failure (seen in code, not reproduced) | QA-2 review | | |
| FE3-05 | P0 | Run the prepared browser journey for real onboarding and public listing | [Sprint 3 live check](sprints/sprint-03/LIVE_EXIT.md) | 3 | Disposable integration stack and local file worker |
| D-017 concurrency | P1 | Verify the merged invitation update on PostgreSQL | `56df5af` and [R16](RISK_REGISTER.md) | 3 review | Disposable PostgreSQL |
