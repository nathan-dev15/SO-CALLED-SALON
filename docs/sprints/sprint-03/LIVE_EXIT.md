# Sprint 3 live exit check

Run this check on the integrated Sprint 3 candidate at the integration gate. It uses a disposable local PostgreSQL database, the real API, both Next.js apps and the local file email worker. [Branch and QA rules](../../BRANCHING.md)

## Start the local stack

Use an isolated checkout with ports 3000, 3001, 8000 and 55433 available. From the repository root, generate local settings and start the named Compose project.

```powershell
python docker/make_env.py
docker compose -p socalled-s3-qa up --build -d --wait
docker compose -p socalled-s3-qa ps
```

Confirm that migrations completed and that the API, web and admin services are healthy. Install the frontend workspace dependencies from the lockfile and ensure Playwright has Chromium available.

## Start the file email worker

Use a separate PowerShell process with the backend Python dependencies installed. Run from the checkout root, then leave the worker running for the browser test. The generated `.env` supplies the worker password. Adjust the port if you configured a different `DB_PORT` for Compose.

```powershell
$workerPassword = (Get-Content -LiteralPath .env | Where-Object { $_ -match '^DB_WORKER_PASSWORD=' }) -replace '^DB_WORKER_PASSWORD=', ''
$env:WORKER_DATABASE_URL = "postgresql+psycopg://salon_worker:${workerPassword}@127.0.0.1:55433/socalled_dev"
$env:APP_ENV = 'development'
$env:EMAIL_SENDER = 'file'
$env:EMAIL_FROM = 'salon@example.test'
$env:WEB_BASE_URL = 'http://localhost:3000'
Set-Location backend
python -m app.jobs.email_worker
```

The worker writes under `backend/.mail`. Its `WEB_BASE_URL` must match the web origin the browser uses.

## Run the journey

Provision a fresh Super Admin through the existing operator command. Use a synthetic address, and keep the password, TOTP provisioning URI and admin entry token in the test process environment.

```powershell
docker compose -p socalled-s3-qa run --rm operator create-super-admin --email s3-admin@example.test --name 'Sprint 3 Test Admin'
```

| Test setting | Value |
| --- | --- |
| `ADMIN_ENTRY_TOKEN` | The disposable stack's admin entry token from the root `.env` |
| `S3_LIVE_ADMIN_EMAIL` | The synthetic Super Admin email |
| `S3_LIVE_ADMIN_PASSWORD` | The fixture password used when provisioning the admin |
| `S3_LIVE_ADMIN_TOTP_URI` | The fixture's `otpauth://` address from the operator |
| `S3_LIVE_WEB_URL`, `S3_LIVE_ADMIN_URL` | Optional loopback origins. Defaults are `http://localhost:3000` and `http://localhost:3001`. |
| `S3_LIVE_MAIL_DIR` | Optional absolute mailbox path. Defaults to the checkout's `backend/.mail`. |
| `S3_LIVE_PYTHON` | Optional path to a Python executable with `pyotp` installed. Defaults to `python`. |

Run Playwright from `frontend/`.

```powershell
corepack pnpm exec playwright test -c playwright.sprint-03-live.config.ts
```

The test creates a new pending salon and uses separate browser contexts for the admin, owner and visitor. It checks the emailed invitation, owner changes to the primary branch, the service and stylist, approval and eventual public listing with contact details. The public catalogue can take up to 60 seconds to refresh. Test traces, videos and screenshots are disabled because the journey handles live fixture credentials. Keep invitation links, the MFA provisioning URI and the admin entry token out of the test report.

Record the tested commit, command and actual result in the sprint QA report. Stop the worker and bring down the named Compose project when finished. The default `docker compose -p socalled-s3-qa down` keeps the disposable volume for follow-up checks.
