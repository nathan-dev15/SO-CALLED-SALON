# Sprint 3 QA report

This records developer integration checks. Independent QA of the sprint is still to be run.

## FE3-05 live exit check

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
