# Sprint 3 Claude-to-Codex handoff

2026-12-14. Arjun resumed from `integration/S3-trial` at `13a28eb`. The backend for D-017 was in `dd23a5f`. The owner and admin frontend branches each had uncommitted Claude work on top of RESP-1 at `dbe64f6`. Codex preserved those edits and assigned the two tasks to separate worktrees.

## Read-only reassessment

The original Sprint 1 plan and Phase 0 project audit cover the checkout before backend recovery. D-009 and D-013 approved a replacement and its design. The Sprint 3 trial has a FastAPI application, six PostgreSQL/PostGIS migrations and separate Next.js web and admin apps.

| Area | Evidence on `13a28eb` | Status |
| --- | --- | --- |
| FastAPI and persistence | [Application entry](../../../backend/app/main.py), [database package](../../../backend/app/db), [migrations](../../../backend/migrations/versions) | Backend source present. Startup verifies that routes declare access rules. |
| Identity and tenancy | [Identity module](../../../backend/app/modules/identity), [API access](../../../backend/app/api/access.py), [invitation acceptance migration](../../../backend/migrations/versions/0005_invitation_acceptance.py) | Sign-in, sessions, MFA, password reset, invitations and scoped roles are implemented. Sprint 2 QA evidence is on `development`; Sprint 3 live exit verification is open. |
| Salons and catalogue | [Tenant module](../../../backend/app/modules/tenants), [staff module](../../../backend/app/modules/staff), [Sprint 3 contract](SPRINT_PLAN.md) | The trial contains tenant onboarding, catalogue, availability, stylist management and public discovery. The real browser journey from invitation to public listing remains open. |
| Email | [Outbox worker](../../../backend/app/jobs/email_worker.py), [email plan](EMAIL_PREP.md) | Local file delivery is supported. Compose has no worker service. Provider delivery and SPF/DKIM verification require provider configuration. |
| Booking and later features | [Sprint plan](SPRINT_PLAN.md), [requirements](../../REQUIREMENTS.md) | Live customer booking, appointment calendars, billing and booking notifications remain later-phase work. |

The approved backend boundaries correspond to the current folders. `app/api` handles transport and authorization, `app/core` holds shared configuration and policy, `app/modules` owns domain operations, `app/db` and `migrations` own persistence, and `app/jobs` runs the outbox worker. Continue within that structure.

Static review found a possible transient lock conflict if invitation acceptance overlaps with deactivation or owner email correction. Acceptance locks the invitation token before the membership, and the two mutations update the membership before withdrawing its token. Existing sequential tests do not establish how concurrent requests resolve. Track this for focused real-database verification before release.

## D-017 evidence

| Task | Verification |
| --- | --- |
| Backend | The pinned Python environment passed all 406 unit tests on the trial. The first run passed 403 and hit three setup errors because the shared Windows temporary folder was inaccessible. A checkout-local `--basetemp` resolved those errors. The existing Starlette test-client deprecation warning remained. |
| Owner frontend | 225 focused Vitest tests passed. Web type checking and mock syntax checking passed. |
| Admin frontend | 87 focused Vitest tests passed. Admin type checking, the browser spec type check and mock syntax checking passed. |
| Codex team | All eight role definitions and the project concurrency setting parsed with Python's TOML parser. |
| Combined trial at `0a29147` | `corepack pnpm test --pool threads --maxWorkers 2` passed 608 tests in 31 files. `corepack pnpm typecheck` and `corepack pnpm build` passed for both apps; the shared UI type check passed too. |

The owner change was committed at `580eae7` and the admin change at `04095d6`. Arjun reviewed both and integrated them into `integration/S3-trial`. The trial is ready for the remaining integration review. Browser and real-database tests were outside these developer checks.

## Remaining Sprint 3 verification

FE3-05 requires a disposable local backend, both apps, the local file email worker and a provisioned test Super Admin with MFA. The mock Playwright suite cannot verify database onboarding or delivery. The integration check must cover a pending salon absent from discovery, an owner accepting their emailed invite, setup of an active branch and categorized service with an assigned stylist, and appearance in discovery after approval. Allow for the public catalogue cache. Use isolated test accounts and avoid recording invitation links, MFA secrets or the private admin entry. The existing Sprint 3 plan reserves Compose, dev servers and browser execution for integration QA.

The trial contains the two Sprint 2 fix commits individually. The `development` merge commit `071e5ac` is outside the trial's ancestry. Review that history when preparing the sprint merge under [the branch approval rules](../../BRANCHING.md).
