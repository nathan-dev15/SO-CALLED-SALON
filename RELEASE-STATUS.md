# V2.0 RC1 — release status and acceptance gates

| Area | Implemented in this candidate | Still required |
|---|---|---|
| Authentication | Password sessions, JWT, refresh rotation API, RBAC helper, existing verified-account manual invitation | Customer registration/mobile OTP, Super Admin MFA enrollment and verification, password recovery, distributed rate limiting, real invitation delivery; live session/refresh concurrency tests |
| Super Admin / tenants | Directory, tenant and user status, verification review, plans, overview, activity reports | Verified owner onboarding and tenant provisioning API, complete paginated directories/detail views, MFA, policy provisioning |
| Shop / media | Profile and location writes, upload metadata intent/status, verification submission/review | Private S3 uploads, malware scanning, signed downloads, public discovery, shop and staff list/detail API views |
| Billing | Plans, versioning, trial identity linking, activation/renewal, histories | Payment provider, expiry worker scheduling, trial identity deduplication review |
| Staff / catalogue | Staff, attendance, shifts, resource and commission configuration, service CRUD, bundle drafts, XLSX generation/parse/preview/import | Live scheduling tests, complete list/detail APIs and recurring worker, additional bundle functionality |
| Customer / bookings | Profile, addresses, favourites, hold, queue, walk-in, at-home, check-in, service status, reschedule, calendar routine adapters | Customer OTP, marketplace, guest walk-ins, PIN delivery, customer-approved replacement, travel lifecycle/incident reports, live concurrency and stale hold tests |
| Commerce / loyalty | Offer and fee quotes, priced confirmation, manual collection/refund, earnings estimate and tip events, pilot summary | All-mode pricing integration, combo/happy-hour/birthday offers, online payments, grants/redemption, referral fraud and membership purchases, final payouts |
| Inventory | Products/categories/suppliers, receipts, movements, stock/batch/history reports | Automatic service consumption, stock alerts, purchase orders, barcode/images, accounting valuation |
| Marketing | Drafts, audience segments, consent, estimate | Real WhatsApp/Meta/Google providers, attribution, campaign delivery and privacy validation |
| Operations | Notifications, complaints, warnings, reviews, report adapters; inherited observability | Real delivery worker scheduler, dead-letter recovery, public review publication, retention, authenticated activity capture in all business paths |
| Validation | Python tests, API contract binding, mocked HTTP, workbook validation, OpenAPI generation | Fresh/upgrade migration, live RLS and identity checks, concurrent booking/refund/refresh/inventory tests, query benchmarks, backup restore, provider sandbox and full end-to-end tests |

## Design decisions
- Development-only release with production startup blocked, authentication/business gates disabled by default and readiness permanently 503 pending integration sign-off.
- Fixed POST JSON routes for complex reads and commands. Frontend-friendly response models, GET resource routes, complete list/detail views and fine-grained API-level authorization review are follow-up work. SQL authorization is the main runtime boundary, not a substitute for security testing.
- Contracts were generated from a curated routine allowlist and the V2.3 definitions. They are fixed at build time, not runtime-discovered. The API does not accept arbitrary SQL or routine names. No SQL-only changes or new grants are bundled.
- Existing-account manual invitations are a test workflow, not an email integration or customer signup bypass. OTP/MFA must not be simulated in production. OTP sessions in particular require a review of role/method isolation before rollout; no OTP endpoints are exposed.
- Excel templates use dynamic labels with server-side DB revalidation, not cryptographic signing. Only the Services sheet is imported. A production gateway must enforce a request size limit and request rate limits.
- All database and business adapters require live authorization verification. Do not disable gates to make a failing test pass. Global booking transaction lock remains a known scalability limitation.
- API tests mock SQL execution and cannot demonstrate true result types, grants, correct SQL logic, idempotency, concurrency or performance. Every endpoint needs real database fixtures and expected result assertions before production.
