# Sprint 3 integration QA

**FE3-05 and the focused invitation checks passed on 2026-12-15.** Tested `integration/S3-trial` at `4958dd087c39efb29c5779e7dbe83c0d81b49d8f`. Independent sprint QA on `development` awaits integration approval and handover.

## Executed checks

| Check | Result |
| --- | --- |
| Fresh Compose startup | `docker compose up --build -d --wait` passed with QA-specific image tags, loopback ports, and a fresh database volume. The migrator exited 0 and the database, API, web and admin services were healthy. The database reported Alembic revision `0006`. |
| Live test discovery | `corepack pnpm exec playwright test -c playwright.sprint-03-live.config.ts --list` collected one Chromium test. |
| FE3-05 live Chromium journey | `corepack pnpm exec playwright test -c playwright.sprint-03-live.config.ts` passed its one test in 3 minutes. The local worker wrote one invitation email. The browser verified Super Admin sign-in, owner invitation acceptance, branch contact edits, service and stylist setup, and a pending salon absent from discovery. After approval, the listing appeared with its address, callable phone, service, and stylist. |
| Invitation concurrency | Three existing pytest cases passed in 24.20 seconds on a separate disposable PostGIS server. They covered two simultaneous acceptances, stylist deactivation during acceptance, and an owner accepting during email correction. The existing Starlette deprecation warning appeared. |

The focused backend cases came from `backend/tests/db/test_invitations.py::test_two_parallel_accepts_give_one_success`, `backend/tests/integration/test_invitations.py::test_stylist_deactivation_and_invitation_acceptance_can_run_together`, and `backend/tests/integration/test_invitations.py::test_an_owner_who_accepts_during_email_correction_keeps_their_membership`.

The live check used synthetic accounts and the local file sender. The standard browser suite, wider backend suite, and provider email delivery fall outside this integration run.

---

## Second run of FE3-05 (Claude developers)


This records developer integration checks. Independent QA of the sprint is still to be run.

### FE3-05 live exit check

2026-12-15, Ananya. **PASS**, one run, no retries.

| Item | Value |
| --- | --- |
| Tested commit | `4958dd0` (`integration/S3-trial`) |
| Command | `corepack pnpm exec playwright test -c playwright.sprint-03-live.config.ts --reporter=list`, from `frontend/` |
| Result | 1 passed (2.9 min), exit 0 |

| Journey step | Result |
| --- | --- |
| Super Admin signs in with MFA and creates a pending salon | Pass |
| Invitation is delivered by the file email worker | Pass |
| Owner accepts the invitation and signs in | Pass |
| Owner sets the branch address and phone, adds a service and adds themself as stylist | Pass |
| The completed pending salon stays out of discovery, also after the cache window | Pass |
| Super Admin approves; the salon appears publicly with contact details, service and stylist | Pass |

### Differences from [LIVE_EXIT.md](LIVE_EXIT.md)

Docker was not running. The stack was a temporary PostgreSQL 18 cluster (PostGIS 3.6) on port 55433 with database `socalled_live`, instead of the Compose PostgreSQL 16 database. Bootstrap, migrations, API, email worker and both apps (`next dev`) ran as local processes with the pinned backend dependencies. `create-super-admin` ran with its password prompt answered by the harness. Everything was removed afterwards.

The Compose images and PostgreSQL 16 are therefore not verified by this run.

### Observations

1. Super Admin sign-in lands on `/dashboard`, whose endpoint is a later phase: the API answers 404 and the page reads "Service unavailable or invalid response".
2. In development only, the admin server log prints the private entry token, in request lines and in the arguments of the `signIn` server action (Next.js 16 logs these by default). The invitation token, admin password and MFA URI were not found in any process log.

## Trial follow-up on 2026-12-15

**Result FAIL for the targeted trial checks.** Backend invitation tests and the redacted history scan passed. The admin accessibility test and Ruff failed. Independent Sprint 3 QA awaits integration into `development`.

| Check | Tested commit | Executed result |
| --- | --- | --- |
| Invitation integration | `c6f7acc` | `python -m pytest -v --tb=short --show-capture=no tests/integration/test_invitations.py` passed all 18 cases in 22.99 seconds on disposable PostgreSQL 16.9 with PostGIS 3.5.2. All four new overlap scenarios passed. The existing Starlette test-client warning appeared. |
| Gitleaks | `de9a302` | `scripts/gitleaks.py` with the existing pinned Gitleaks 8.30.1 binary scanned 183 commits with zero findings. |
| Backend lint | `074c26b` / `de9a302` | Ruff 0.17.7 ran `ruff check --no-cache .` and exited 1 with 16 errors. The admin merge left the backend tree identical. |
| Admin and accessibility browser checks | `de9a302` | `corepack pnpm exec playwright test accessibility.spec.ts admin.spec.ts --workers 2 --reporter=list` reported 12 passed and 1 failed in 1.9 minutes. All eight admin cases and four accessibility groups passed. The admin axe group expected the old landing URL and stopped before scanning. |

See [BUG_REPORT.md](BUG_REPORT.md) for the two open findings.
