# Email go-live runbook

For the 2026-12-25 release. Written on 2026-12-24 from the code on `origin/development` (commit `5c3a9b3`) by the integrations and emails lead. The Product Owner and whoever deploys can follow it step by step.

How the labels are used:

- **From code**: read in the source, not executed.
- **Verified locally**: reproduced on 2026-12-24 against a throw-away stand-in mail server on 127.0.0.1 with throw-away test certificates. Test values only. The scratch scripts are not in the repository.
- **UNVERIFIED**: the code and the local test cannot confirm it. Check it on the real host or in the provider's own documentation.
- **NOT RUN**: correct by inspection only. No database, mail provider or deployed server was used.

Two decisions this runbook depends on are still open: the email provider and sender domain (Q10) and the hosting (Q11), both TBD in [BACKEND_API_DESIGN.md](BACKEND_API_DESIGN.md). So this document names no provider and quotes no prices, limits or console steps. Everything about a provider is a question to ask it.

Related: [RELEASE_CONFIG.md](RELEASE_CONFIG.md) (every production setting and the release-day order of steps), [SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md) (creating the first Super Admin), and the Sprint 3 notes [EMAIL_PREP.md](sprints/sprint-03/EMAIL_PREP.md) and [LIVE_EXIT.md](sprints/sprint-03/LIVE_EXIT.md). EMAIL_PREP.md compares example providers: its prices and limits were not re-checked and must not be relied on.

## 1. Release-day checklist

1. [ ] A sending domain you own, and an SMTP account for it at the chosen provider (section 6.1).
2. [ ] SPF, DKIM and DMARC records published, and the provider shows the domain as verified (section 6.2).
3. [ ] The email worker's settings stored in the host's secret store, never in git (section 3).
4. [ ] The email worker and the cleanup worker running under something that restarts them (section 4).
5. [ ] The connection test prints `sent`, the mail arrives and is not in spam, and its headers show SPF, DKIM and DMARC as pass (section 5.1).
6. [ ] Every real flow tested with real mailboxes, including the Tamil and Hindi name test (sections 5.2 and 5.3).
7. [ ] The outbox queries show nothing stuck or failed after the tests (section 7.1).
8. [ ] Decisions recorded: whether to open customer booking (`BOOKING_ENABLED`, off until the mail test has passed) and what to do about the unmerged `salon_approved` mail (section 2.2).

## 2. How mail flows and which mails exist

### 2.1 The path of one mail

```text
An action in the app (invite, password reset, booking, ...)
   |  written in the same database transaction as the action itself
   v
A row in messaging.email_outbox
   holds ids and a status only: no address, no token, no mail text
   |
   v   polled every 5 seconds
The email worker   (python -m app.jobs.email_worker)
   1. claims the oldest due row; no other worker can take the same row
   2. link mails: creates a new one-time token and stores only its hash and expiry
   3. looks up the recipient's address and builds the mail from a template
   4. hands it to the sender: the file sender (development) or the SMTP sender (production)
   5. records the result: sent, retry, failed or skipped
```

- The API never sends mail and needs no mail settings. If the worker is down, mail waits in the table and nothing is lost: it goes out when the worker is back. A link mail still gets its full lifetime, because the lifetime starts when the worker claims the row.
- There is no bounce handling and no provider webhook in the code. `sent` means the provider's SMTP server accepted the mail, not that it reached the inbox. Watch the provider's own dashboard for bounces and complaints.
- The mails set no `Reply-To`, so a reply goes to the `EMAIL_FROM` address.

### 2.2 Every kind of mail

| Kind | Triggered by | Content | Link lifetime | On `development` today |
|---|---|---|---|---|
| `owner_email_code` | The Super Admin asks to verify an owner's address before creating a salon (`POST /api/v1/admin/tenants/email-code`) | A six-digit code, no link | 10 minutes, 5 tries, 3 sends per address in an hour | Arrives with release 1 (migration 0037). Creating a salon needs it, so the email worker must be running |
| `invitation` | The Super Admin uses "Resend invitation" (`POST /api/v1/admin/tenants/{id}/invite`) or changes the owner's email before it was accepted (`PATCH /api/v1/admin/tenants`). A salon owner adds a stylist, re-adds a deactivated one or uses "Resend invitation" (`POST /api/v1/partner/stylists`, `POST /api/v1/partner/stylists/{id}/invite`). An owner who adds themself as a stylist is active at once and gets no mail | Link to `WEB_BASE_URL/invitation/accept#token=...` | 72 hours, one use | Yes |
| `password_reset` | Someone submits "Forgot password" (`POST /api/v1/auth/password/forgot`). A mail is queued only for an active account that is not a Super Admin. The page always answers "accepted", so it never reveals whether an account exists | Link to `/password/reset#token=...` | 30 minutes, one use | Yes |
| `email_verification` | A customer registers with a new or still unverified address (`POST /api/v1/customer/register`), or asks for the mail again (`POST /api/v1/auth/email/resend`) | Link to `/verify-email#token=...` | 24 hours, one use | Yes. The page behind the link is a 404 unless `BOOKING_ENABLED=true` |
| `account_exists` | Someone registers with an address that already has an active, verified account | Notice, no link | None | Yes. Reachable only while customer registration is on |
| `booking_confirmed` | A customer confirms a booking (`POST /api/v1/booking/confirm`) | Notice. See 2.3 | None | Yes. Only while booking is on |
| `booking_rescheduled` | A customer confirms a reschedule (same endpoint) | Notice. See 2.3 | None | Yes. Only while booking is on |
| `booking_cancelled` | A customer cancels (`POST /api/v1/booking/cancel`), or an owner closes their salon, or a stylist leaves, which cancels their future bookings. Not sent when a customer deletes their own account (rule D-018 7) | Notice. See 2.3 | None | Yes. Only while booking is on |
| `salon_rejected` | The Super Admin sets a salon to rejected (`PATCH /api/v1/admin/tenants/{id}/status`). One mail to each owner who is not disabled | Notice, no link | None | Yes (migration 0018, already on `development`) |
| `salon_approved` | The Super Admin approves a pending salon | Notice, no link | None | **No. Exists only on the unmerged branch `origin/feat/S6-salon-approved-email` (one commit, `5d9dcff`)** |

All of this is from code. Rules that apply to every kind:

- One mail per event: the pair (kind, event id) is unique in the table, so an event cannot queue the same mail twice.
- Only the newest link of a person and kind works. Asking again, resending an invitation, or a resend after a worker crash creates a new token and the older link stops working.
- The token sits after the `#` in the link, which browsers do not send to any server. The link is `WEB_BASE_URL` plus the path, so `WEB_BASE_URL` must be the public address of the web app.
- A mail is skipped, never sent, when the link was already used or when the account is disabled or anonymised (section 7.2).
- The mail subjects are fixed text plus, for some kinds, the salon name.

**`salon_approved` is a release decision.** The branch adds the kind, its template, the worker branch and the migration `0019_salon_approved_email.py`. The code and the migration must be released together: without 0019 the database refuses the new kind, so approving a salon would fail. A worker that does not know the kind marks such a row `failed` at once (`unsupported_kind`). The other two unmerged branches (`feat/S6-stylist-suspended-banner`, `fix/e2e-verify-token-isolation`) add no mail kind. This was checked by comparing the list of kinds on every unmerged remote branch.

### 2.3 Known defects in the booking mails

Not fixed here: the templates are outside this task. All three matter only once `BOOKING_ENABLED=true`.

| Where | What the reader sees | Severity |
|---|---|---|
| `backend/app/integrations/mail/templates.py` lines 153, 179 and 201 (`url=""`) | A "View your booking" or "Book again" link that goes nowhere: `<a href="">` in the HTML and an empty line in the text version | Medium |
| `templates.py` line 138 and the matching lines in the other two booking templates | The appointment time is the raw UTC value stored in the snapshot, for example `2026-12-20T04:30:00+00:00`, not the salon's local time in a readable form | Medium |
| `templates.py`, `_message` | In the HTML version the Service, When and Total lines run together as one paragraph | Low |

Verified locally by rendering the templates.

## 3. Settings that switch real sending on

Names only. Values go into the host's secret store or environment, never into git, chat or tickets. These are read by the **email worker** only (`backend/app/jobs/settings.py`). The API process needs none of them. The cleanup worker needs only `WORKER_DATABASE_URL` and `LOG_LEVEL`.

| Variable | Required | Default | Secret | Meaning |
|---|---|---|---|---|
| `EMAIL_SENDER` | Yes | None | No | `smtp` sends real mail. `file` writes `.eml` files and is **refused** unless `APP_ENV` is `development` or `test` |
| `EMAIL_FROM` | Yes | None | No | One address, optionally with a display name, for example `SO-CALLED SALON <no-reply@example.com>`. It must belong to the domain you verify with the provider |
| `WEB_BASE_URL` | Yes | None | No | Public address of the **web app** (not the admin app, not the API), for example `https://www.example.com`. `https` only (`http` is accepted only when `APP_ENV=development`). No query, fragment or user name. A trailing `/` is removed. Every link in every mail starts with it |
| `WORKER_DATABASE_URL` | Yes | None | **Yes** | Connection URL that logs in as the database role `salon_worker` |
| `SMTP_HOST` | Yes, with `smtp` | None | No | The exact host name the provider documents. The server's certificate is checked against this name |
| `SMTP_PORT` | No | 587 with `starttls`, 465 with `tls`, 25 with `none` | No | Number from 1 to 65535 |
| `SMTP_SECURITY` | No | `starttls` | No | `starttls` (starts plain, then upgrades), `tls` (encrypted from the first byte) or `none`. `none` is refused unless `APP_ENV` is `development` or `test` |
| `SMTP_USERNAME` and `SMTP_PASSWORD` | Both or neither | None | **Yes** | Provider login. Refused together with `SMTP_SECURITY=none`. The password is not trimmed and must be plain ASCII: a password with other characters fails every send with `UnicodeEncodeError` (verified locally) |
| `APP_ENV` | No | Unset means `production` | No | Leave unset or `production`. A worker started as `development` against the production database would accept the file sender and swallow mail: rows would be marked sent while nothing was delivered |
| `LOG_LEVEL` | No | `INFO` | No | A standard level name |

Example of the shape, with placeholders only (the secret values are never written down in a document):

```text
EMAIL_SENDER=smtp
EMAIL_FROM=SO-CALLED SALON <no-reply@example.com>
WEB_BASE_URL=https://www.example.com
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_SECURITY=starttls
SMTP_USERNAME=<from the provider, kept in the secret store>
SMTP_PASSWORD=<from the provider, kept in the secret store>
WORKER_DATABASE_URL=<URL of the salon_worker login, kept in the secret store>
```

Things that go wrong:

- **Port and mode must be a matching pair.** 587 goes with `starttls`, 465 with `tls`. A mixed pair fails safely and nothing is sent: `starttls` against an implicit-TLS port waits for the 10 second timeout and ends with `SMTPServerDisconnected`, and `tls` against a plain port ends with `SSLError` (both verified locally).
- **No quotes in `backend/.env`.** If the worker finds a file `backend/.env`, it reads it, and a real environment variable wins over the file. The file reader keeps quote characters as part of the value. Verified locally: `EMAIL_FROM`, `WEB_BASE_URL` and `SMTP_SECURITY` written in quotes are refused at start, but `SMTP_HOST` in quotes is accepted and then every send fails because the host name contains quote characters. Write values bare. A production host should use real environment variables, not a file.
- **A configuration error stops the worker at once** with exit code 2 and one line on standard error that names the setting, never its value, for example `email worker: Missing required settings: SMTP_HOST`.
- **Settings are read once at start.** Any change needs a restart of the worker.
- `backend/.env.example` does not list these worker variables (a documentation gap, reported to the team lead). The table above is the full list.

## 4. Running the workers

### 4.1 Commands

From the `backend/` directory of the release, with Python 3.13 and the packages from `backend/requirements.txt` installed:

```text
python -m app.jobs.email_worker
python -m app.jobs.cleanup_worker
```

- **How often:** both are long-running processes, not scheduled jobs. There is no "run once" mode. The email worker looks for due mail every 5 seconds and keeps working without a pause while there is a backlog. The cleanup worker runs a cycle every 60 seconds.
- **Email worker:** sends mail as described above. Needs the settings in section 3, a database connection as `salon_worker`, a network path out to the SMTP host and port (some hosting networks block outbound SMTP: UNVERIFIED for the chosen host, Q11), and an up-to-date CA certificate store on the host (a missing store shows as `SSLCertVerificationError`).
- **Cleanup worker:** frees abandoned booking holds and deletes `sent` outbox rows older than 90 days (`failed` and `skipped` rows are kept). It needs `WORKER_DATABASE_URL` and `LOG_LEVEL`. From code reading (not run), it is required for correctness as soon as `BOOKING_ENABLED=true`: availability ignores an expired hold, but the database rule that forbids overlapping claims (`stylist_claims_no_overlap_excl`) does not, and nothing but this worker removes an expired claim. Until it does, a customer can be refused (HTTP 409) for a slot that looks free. Neither worker is in `docker-compose.yml`.
- **Same version everywhere.** The workers must run the same release as the API. Stop the old email worker before migrating and start the new one after, otherwise an old worker can fail a new kind of mail with `unsupported_kind`. Running two email workers is safe by design (rows are claimed exclusively), but one is enough.
- **Logs** are one JSON object per line on standard output (fields `time`, `level`, `logger`, `message`). Only the `message` matters here:

```text
email worker started
email 5b0c2f1e-... kind=invitation attempt=1 result=sent reason=accepted
email 7e1d9a40-... kind=password_reset attempt=2 result=retry reason=SSLCertVerificationError
email worker cycle failed: OperationalError
```

  `retry` and `failed` lines are at WARNING level. The lines contain the row id and fixed reason codes only: no address, name, link or token (verified locally, section 8).
- **Stopping:** send SIGTERM or SIGINT. The worker finishes the mail it is sending, then exits with code 0. Any other exit means a crash or a configuration error (code 2).
- **The database is down:** the worker logs `email worker cycle failed: <ExceptionType>` every 5 seconds and keeps going. It recovers by itself when the database returns. A changed database password needs a restart.

### 4.2 Keeping them running on a server

Hosting is not decided (Q11), so nothing here is a project setting. Whatever hosts them must:

- restart a worker that exits, after a few seconds;
- supply the settings as environment variables from a secret store;
- keep the standard output of each worker, and keep it long enough to look into a failed mail (the reason of a failed mail is stored only in this log, not in the database);
- send SIGTERM when stopping, and wait for the process to finish.

On a plain Linux server that uses systemd, a unit like this is the usual shape. **UNTESTED example**: paths, user and file names are placeholders. Make a second unit for the cleanup worker with `-m app.jobs.cleanup_worker` and its own settings file.

```text
[Unit]
Description=SO-CALLED SALON email worker
After=network-online.target
Wants=network-online.target

[Service]
User=salon
WorkingDirectory=/srv/salon/backend
EnvironmentFile=/etc/salon/email-worker.env
ExecStart=/srv/salon/venv/bin/python -m app.jobs.email_worker
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

A container platform needs the same three things: a restart policy, the environment from a secret store, and log collection. A hosted platform with a "worker" process type does the same without a unit file.

## 5. Test with a real mailbox before real users arrive

Use mailboxes you control, and test accounts that clearly say they are tests. Do this before any real salon or customer exists. How to remove a test salon or user from a production database is UNVERIFIED: ask the backend team first, or run these tests on a staging copy with the same provider settings if one exists.

### 5.1 Test the provider connection alone

This sends one fixed test message through the same settings loader and sender the worker uses. It does not touch the database (the settings loader only needs `WORKER_DATABASE_URL` to be present). It prints only `sent` or a short reason code, never the message, the address or a secret.

Run it on the host that runs the worker, in `backend/`, with the same environment as the worker. Replace the address with your own mailbox.

```text
cd backend
python - you@example.com <<'PY'
import sys

from app.db.envfile import load_env
from app.integrations.mail.sender import OutgoingEmail, SendError
from app.jobs.settings import WorkerSettings, build_sender

settings = WorkerSettings.from_env(load_env())
message = OutgoingEmail(
    to=sys.argv[1],
    subject="SO-CALLED SALON test message",
    text="This is a test message from the SO-CALLED SALON email settings.",
    html="<p>This is a test message from the SO-CALLED SALON email settings.</p>",
)
try:
    build_sender(settings).send(message)
    print("sent")
except SendError as error:
    print("not sent:", error.reason)
except Exception as error:
    print("not sent:", type(error).__name__)
PY
```

On Windows PowerShell there is no here-document: save the lines between the `PY` markers to a file outside the repository, set the `PYTHONPATH` environment variable to the `backend` folder, and run `python <file> <address>`.

Verified locally against the stand-in server (STARTTLS with a login): a trusted certificate printed `sent` and the server saw EHLO, STARTTLS, EHLO, AUTH, MAIL, RCPT, DATA, QUIT in that order; a self-signed certificate printed `not sent: SSLCertVerificationError` after only EHLO and STARTTLS; a refused recipient printed `not sent: recipient_refused`; a closed port printed `not sent: ConnectionRefusedError`; a missing or wrong setting ended with a Python error whose last line names the setting, for example `ConfigurationError: Missing required settings: EMAIL_FROM`. This snippet has not been run against any real provider.

Then check the received mail:

1. It arrived in the inbox, not in spam, from the `EMAIL_FROM` address.
2. In the mail client open "show original" or "view source" and find the line `Authentication-Results` (the wording varies by mail service). It should show `spf=pass`, `dkim=pass` and `dmarc=pass`. If any of them is `fail`, `none` or missing, go back to section 6.2 before testing anything else.

### 5.2 Walk the real flows

Needs the web app and the admin app running with the production settings, the API, and the email worker. Labels are those in the admin and web code; they were not clicked in a browser.

| Step | Do this | Mail you should get within about 10 seconds | Check |
|---|---|---|---|
| 1 | Create the first Super Admin as in [SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md) | None | You can sign in to the admin app |
| 2 | Admin app, Manage tenants, "Create tenant". Owner email: your mailbox A, then ask for the code | `owner_email_code`, subject "Your SO-CALLED SALON verification code" | Six digits, valid 10 minutes. No link |
| 3 | Enter the code, finish the form and create the tenant | None | The screen shows the sign-in address and a temporary password once |
| 4 | Sign in at the owner sign-in (`/partner/login`) with mailbox A and the temporary password | None | You are asked for a new password before anything else. After it, signing in with the new one works and the temporary one fails |
| 5 | Open `/password/forgot` and enter mailbox A | `password_reset`, subject "Reset your password", valid 30 minutes | The link opens `/password/reset`, works once, and the new password works. A fourth request for the same address within the hour is refused with HTTP 429 (section 7.6) |
| 6 | As the owner, `/partner/stylists`: add a stylist with your second mailbox B | `invitation` to B | B can set a password and sign in at `/stylist/login` |
| 7 | Admin app: add a second test salon with owner mailbox C, then "Reject" it | `salon_rejected`, subject "Your registration of <salon name> was not approved" | No link in it. The text reads well |
| 8 | Only if the `salon_approved` branch is part of the release: add a third test salon and "Approve" it | `salon_approved` | No link in it. If this fails with an error, migration 0019 is missing |
| 9 | Only when `BOOKING_ENABLED=true` (staging, or right before opening): `/register` with mailbox D, then register D again after verifying it, then book and cancel | `email_verification`, then `account_exists`, then `booking_confirmed` and `booking_cancelled` | Known defects in 2.3 appear here: a dead link and a UTC time |

### 5.3 Tamil and Hindi names

Repeat step 2 and step 7 with a salon name and an owner name in Tamil and in Hindi, for example the salon name `அழகு நிலையம்` and the name `सुंदर सैलून`. Open the mails in at least two different mail apps (for example one web mail and one phone app). Check that the subject, the greeting and the body show the real letters and no raw `=?utf-8?...` text. The code test (section 8) shows the mails are encoded correctly, but how strict mail clients show them is UNVERIFIED until this is done.

### 5.4 After the tests

Run the queries in section 7.1. You expect no `pending` row that is overdue, no `failed` row, and `sent` rows for every mail you received. Keep the test accounts' mailboxes until you are finished: a mail that sits `pending` is still waiting for the worker.

## 6. Provider and DNS checklist

### 6.1 What to ask any provider for

- An **SMTP account** (not a web-mail login): the exact host name, and the port and security mode they support. The app supports STARTTLS (usually port 587) and TLS from the first byte (usually port 465). It refuses to run production mail without encryption.
- The **user name and password** for SMTP login (an API key used as the password is fine). Plain ASCII only.
- Permission to send **from your own domain**, and the steps to verify it (the DNS records in 6.2). The address in `EMAIL_FROM` must be on that verified domain, or the provider will refuse the sender.
- How to **switch off click tracking and open tracking** for the account. The links carry the one-time token after the `#`. A provider that rewrites links to go through its own address breaks them or leaks the token. This must be off.
- How **bounces and spam complaints** are reported to you. The app has no bounce handling.
- The **limits** (mails per second, hour and day, connections, message size) and the **price** for your expected volume, taken from the provider's own documentation or contract. This document has none.
- Where the **delivery logs** are kept and for how long, and in which country the data is stored. The Product Owner decides whether that is acceptable.
- A **status page** or support contact for outages.
- Which mailbox should receive **replies**. The app sets no `Reply-To`, so replies go to the `EMAIL_FROM` address. Use a monitored mailbox, or a clearly labelled no-reply address. Note that the rejection mail tells the owner to "contact the SO-CALLED SALON team" and gives no address.

Any paid plan needs the Product Owner's approval.

### 6.2 DNS records for the sending domain

`example.com` stands for the domain you own. Many people send application mail from a sub-domain such as `mail.example.com` so its reputation is separate from company mail. That is advice, not a requirement of the code. The provider tells you the exact values. Do not invent them.

| Record | Type | Name | Value | Where the value comes from |
|---|---|---|---|---|
| SPF | TXT | `example.com` (or the sub-domain you send from) | Starts with `v=spf1`, then `include:` followed by a host name the provider gives you, and ends with the `all` rule the provider recommends | The provider |
| DKIM | TXT or CNAME | `<selector>._domainkey.example.com` | A long public key (TXT) or a target host name (CNAME) | The provider gives both the selector and the value. Copy them exactly |
| DMARC | TXT | `_dmarc.example.com` | `v=DMARC1; p=none; rua=mailto:dmarc-reports@example.com` | You write it. The mailbox after `rua=` must exist |
| Return path or bounce domain | CNAME or MX | As the provider says | As the provider says | Only if the provider asks for it |

In plain words:

- **SPF** lists the servers that may send mail for your domain. A domain may have **one** SPF record only. If one exists, add the provider's `include:` to it instead of creating a second record, because two records make SPF invalid.
- **DKIM** is a digital signature that the provider adds to each mail. The DNS record holds the public key that lets receivers check it.
- **DMARC** tells receivers what to do when SPF and DKIM fail and asks them to send you reports. Start with `p=none` (report only). Move to `quarantine` and later `reject` only after the reports show that your real mail passes.
- DMARC passes only when SPF or DKIM passes **for the same domain as the one in `EMAIL_FROM`**. Use the provider's option to authenticate your own domain, not the provider's shared domain.

### 6.3 Check the records

Changes can take from minutes up to the record's time-to-live to appear.

```text
nslookup -type=TXT example.com
nslookup -type=TXT _dmarc.example.com
nslookup -type=TXT selector1._domainkey.example.com
```

On Linux `dig TXT _dmarc.example.com +short` does the same. Replace `selector1` with the selector the provider gave you (use `-type=CNAME` when the provider gave a CNAME). Then send the test in 5.1 and read `Authentication-Results`.

## 7. Operations

### 7.1 Read-only queries

The outbox table is protected by row security. Only the `salon_worker` login can read it: other application logins are refused or see no rows, which would wrongly look like an empty queue. A database superuser can read it too.

Connect with `psql` using the worker's connection URL. `psql` does not know the `+psycopg` part, so change the start of the URL from `postgresql+psycopg://` to `postgresql://`. The URL contains the password: never paste it into chat, tickets or logs. These queries select no address, name or token. **NOT RUN against a database.**

```sql
-- Read-only on purpose.
SET default_transaction_read_only = on;

-- A. How many mails are in each state, and how old.
SELECT status, kind, count(*) AS row_count,
       min(created_at) AS oldest_created, max(created_at) AS newest_created
FROM messaging.email_outbox
GROUP BY status, kind
ORDER BY status, kind;

-- B. Stuck: due more than 10 minutes ago and still pending.
SELECT id, kind, attempts, created_at, next_attempt_at,
       now() - next_attempt_at AS overdue_by
FROM messaging.email_outbox
WHERE status = 'pending'
  AND next_attempt_at < now() - interval '10 minutes'
ORDER BY next_attempt_at
LIMIT 100;

-- C. Retrying: pending, but tried at least once.
SELECT id, kind, attempts, next_attempt_at, created_at
FROM messaging.email_outbox
WHERE status = 'pending' AND attempts > 0
ORDER BY next_attempt_at
LIMIT 100;

-- D. Failed, newest first.
SELECT id, kind, attempts, created_at, updated_at
FROM messaging.email_outbox
WHERE status = 'failed'
ORDER BY updated_at DESC
LIMIT 100;
```

How to read them:

- **A:** at rest `pending` is close to zero and `failed` stays zero. `skipped` rows are normal (7.2). `sent` rows older than 90 days disappear.
- **B:** any row here means no worker is claiming mail. A row that was claimed is hidden for 5 minutes, so a healthy worker never leaves a row overdue by 10 minutes.
- **C:** mails being retried. A mail that is being sent right now also shows for a few seconds, because claiming counts as an attempt. Look at rows that stay.
- **D:** failed mails are final. The `id` is the same id the worker prints in its log line (`email <id> ...`). **The reason is not stored in the database.** Look up the id in the worker's log.

### 7.2 What the worker does when a send fails

From code (`backend/app/jobs/email_worker.py`, `backend/app/db/outbox.py`). The back-off steps and the fifth-failure rule are also covered by `backend/tests/unit/test_email_worker.py` (`test_a_failure_is_retried_with_backoff`, `test_the_fifth_failure_is_final`).

| Situation | Result | What happens next |
|---|---|---|
| The provider accepts the mail | `sent` | The row is deleted by the cleanup worker after 90 days |
| A temporary problem: network, timeout, TLS, login, a 4xx reply, or any unexpected error | `pending`, one more attempt counted | Tried again after 1 minute, then 5, 15 and 60 minutes. The fifth failed attempt makes it `failed`. In total about 81 minutes after the first try, plus send time |
| A permanent refusal: the stored address is not a plain address (`invalid_recipient`), every recipient is refused with a 5xx reply (`recipient_refused`), or the message is refused with a 5xx reply after the data (`message_refused`) | `failed` at once | Never retried |
| The link in a link mail was already used or replaced, or the account is disabled or anonymised or has no address | `skipped` | Never sent. This is normal |
| This worker does not know the kind (`unsupported_kind`), or a crash left the row at 5 attempts (`attempts_exhausted`) | `failed` without sending | Never retried |
| The worker is killed while sending | The row is hidden for 5 minutes, then taken again | A duplicate mail is possible. For a link mail the second mail carries a new link and the first link stops working |
| The result cannot be recorded after a successful send (a database blip) | Same as above | Same duplicate risk |
| The database is unreachable | The worker logs `cycle failed` every 5 seconds | Recovers by itself |

### 7.3 Reasons in the worker log

The `reason=` in a `retry` or `failed` line is either a fixed code from the app or the name of the Python error. Names marked with `*` were reproduced locally. The others come from the Python standard library's documented behaviour and were not reproduced.

| Reason | Meaning | What to check |
|---|---|---|
| `accepted` (with `result=sent`) | The provider took the mail | Nothing |
| `ConnectionRefusedError`* | Nothing is listening on that host and port | `SMTP_HOST`, `SMTP_PORT`, the host's firewall and outbound rules |
| `gaierror` | The host name does not resolve | A typo in `SMTP_HOST`, quotes in `backend/.env`, DNS on the host |
| `TimeoutError` | The connection could not be made within 10 seconds | Outbound SMTP blocked by the hosting network, a provider outage |
| `SMTPServerDisconnected`* | The server closed the connection or stayed silent | A wrong port and mode pair; a provider outage or rate limit |
| `SSLError`* | The TLS handshake failed | `tls` mode on a plain port, or the reverse |
| `SSLCertVerificationError`* | The certificate is not trusted, has expired, or is not for this host name | `SMTP_HOST` must be the provider's exact documented name. Update the host's CA certificates. Never switch certificate checking off |
| `SMTPNotSupportedError`* | The server offers no STARTTLS, or no login although credentials are set | The wrong port or the wrong provider endpoint |
| `SMTPAuthenticationError` | The user name or password was refused | Rotated or mistyped credentials |
| `SMTPSenderRefused` | The provider refuses the `EMAIL_FROM` address | The domain is not verified at the provider, or the address is not an allowed sender |
| `UnicodeEncodeError`* | The SMTP password or user name has non-ASCII characters | Use an ASCII password |
| `ValueError`* | The mail could not be built (for example a line break in a header) or no template exists for the kind | A developer: the stored text is invalid |
| `recipient_refused`* | Every recipient was rejected. 4xx is temporary and retried, all 5xx is permanent | One user: a bad address. **Many users in a short time: not the addresses.** Suspect the provider's policy (sender domain not verified, relaying denied, login missing), fix the settings. Those mails are already `failed` (7.5) |
| `message_refused`* | Rejected after the data. 4xx is retried, 5xx is permanent | The provider's dashboard shows why (content or policy) |
| `invalid_recipient` | The stored address is not one plain address | Permanent. For example an address with a comma |
| `unsupported_kind` | This worker version does not know the mail kind | Run the worker of the same release as the API, then re-queue (7.5) |
| `attempts_exhausted` | A crash left the row at 5 attempts | Re-queue if wanted (7.5) |
| `token_used` (with `result=skipped`) | The link was used or replaced before sending | Normal |
| `recipient_unavailable` (with `result=skipped`) | The account is disabled, anonymised or has no address | Normal |

### 7.4 When mail stops

1. **Is the worker running?** Ask the host. Look in its log for the last `email worker started` and for `email worker cycle failed`. A stopped worker is the most likely cause. Pending mail waits and goes out when it is back.
2. **Run query B.** Rows overdue while the worker is running mean it cannot claim them. Its log shows `cycle failed: <ErrorType>`: a database login problem (restart it after fixing the URL) or missing grants after a migration.
3. **Run queries C and D, and read the `reason=` of those ids in the log** with the table in 7.3.
4. **Many different users failing with `recipient_refused` at once** means the provider setup is wrong, not the addresses. Fix the settings, restart the worker, and run the test in 5.1.
5. After the fix, pending mail resumes by itself. A mail that was waiting out a back-off continues at its time, up to 60 minutes later. A worker whose settings changed needs a restart.
6. **`failed` mails are never retried automatically.** For link mails the user asks again: "Forgot password", "Resend invitation" (admin app for owners, owner screen for stylists), "Resend verification" for customers. Asking again replaces the old link. For booking notices there is no user action: tell the customer or the salon, or have a developer re-queue (7.5).
7. If nothing explains it, stop the worker and run section 5.1 from the same host with the same settings. That separates a provider problem from an application problem.

### 7.5 Re-queue (developers only)

Not run. The worker's database login may update only the columns `status`, `attempts`, `next_attempt_at` and `sent_at`, and the table's own checks allow this change. Ask the backend team before using it. Keep the time window short: a re-queued link mail gets a new link with a fresh lifetime, and a re-queued booking mail shows the old snapshot, so do not re-queue booking mails that are more than a few hours old.

```sql
-- DEVELOPER ONLY. NOT RUN. Puts failed mails of one kind from the last two hours back in the queue.
UPDATE messaging.email_outbox
SET status = 'pending', attempts = 0, next_attempt_at = now()
WHERE status = 'failed'
  AND kind = 'password_reset'
  AND created_at > now() - interval '2 hours';
```

### 7.6 Limits that affect users who retry

From `backend/app/core/rate_limit.py`. Fixed windows that count every call, whatever its outcome. A window boundary can let up to twice the limit through.

| Action | Limit |
|---|---|
| Forgot password | 3 per hour per email address, 10 per hour per client IP |
| Password reset (using the link) | 10 per hour per client IP |
| Invitation accept | 10 per hour per client IP |
| Resend invitation | 20 per hour per salon |
| Customer registration | 5 per hour per client IP, 3 per hour per email address, 100 per hour for the whole platform |
| Resend verification mail | 3 per hour per email address, 10 per hour per client IP |
| Verify email | 10 per hour per client IP |

Customer registration, resend and verify count against the trusted client IP and, when there is none, against the address of the machine that connected (`caller.source_ip`, `backend/app/modules/customer/service.py` lines 68, 108 and 127), which is the web server. So if the web app is deployed without `CLIENT_IP_HEADER`, all customers share one counter and registration is capped at **5 per hour for everybody**. Set `CLIENT_IP_HEADER` (see [RELEASE_CONFIG.md](RELEASE_CONFIG.md)) before opening customer booking. The other per-IP limits (sign-in, forgot password, password reset, invitation accept, the public salon list) are skipped, not shared, when no trusted client IP is known.

## 8. Sender review

### 8.1 What was reviewed and how

Reviewed: `backend/app/integrations/mail/smtp_sender.py` and the way `backend/app/jobs/email_worker.py` and `backend/app/jobs/settings.py` use it, plus `sender.py` (`to_mime`), `templates.py` (what reaches a header) and `core/logging.py`.

Method: reading the code, and a set of experiments against a throw-away SMTP server on 127.0.0.1 (a port chosen by the operating system, never a reserved one) with a throw-away certificate authority. The server offered or refused STARTTLS, implicit TLS, login, 8BITMIME and SMTPUTF8, stalled at different points, and refused recipients and data. The worker's real code ran with the real SMTP sender and distinctive sentinel strings for the address, token, names and link, and its log output was searched for them. Test values only. The scripts were scratch files and are not committed. `python -m pytest tests/unit` gave 711 passed and `python -m ruff check .` was clean; no code was changed.

### 8.2 Results

| Topic | Result | Evidence |
|---|---|---|
| TLS is enforced, no plain fallback | Pass | Verified locally. STARTTLS mode upgrades before logging in (`smtp_sender.py` 48 to 51). A server that offers no STARTTLS gives `SMTPNotSupportedError`; it saw only EHLO and QUIT, so no password and no mail were sent. `SMTP_SECURITY=none` and credentials together with `none` are refused by the settings (`settings.py` 79 to 80 and 88 to 89) |
| Certificate and host name are checked | Pass | Verified locally. Both modes use `ssl.create_default_context()` (`smtp_sender.py` 49 and 72): chain and host name required; on the Python used here (3.13.1, OpenSSL 3.0.15) the minimum is TLS 1.2. A self-signed or untrusted certificate gave `SSLCertVerificationError` and the server saw only EHLO and STARTTLS. Giving the host as an IP address against a certificate for a name was refused. So `SMTP_HOST` must be the exact host name the provider documents |
| A wrong port and mode pair | Fails safe | Verified locally (section 3). Nothing is sent. Retried |
| Timeouts | Pass, one gap | Verified locally. 10 seconds for each network operation (`smtp_sender.py` 10). A silent greeting, a stall after EHLO and a stall during DATA each ended after about the timeout |
| Header injection | Pass | Verified locally. The recipient must be one plain address: no whitespace, comma, semicolon, colon, brackets, quotes or backslash, and printable (`sender.py` 11 and 42 to 43). A subject containing CRLF, LF, U+2028 or a vertical tab makes `to_mime` raise `ValueError` (the mail library refuses it), so nothing is sent; the worker retries then fails it with reason `ValueError`. The templates also strip line breaks and control characters from names (`templates.py` 206 to 208), and `EMAIL_FROM` is checked when the worker starts |
| Non-ASCII names (accents, Tamil, Hindi) | Pass, with notes in F1 and F2 | Verified locally. The header block is pure ASCII (RFC 2047 encoded words). Subject and body decode back to the original text for accented, Tamil, Hindi and mixed names. The link is intact in the message bytes. A Tamil display name in `From` is encoded the same way |
| Errors never log a body, address or token | Pass | Verified locally. `SendError` carries a fixed reason and is raised with `from None`. The worker's line is only id, kind, attempt, result and reason. With a server whose replies repeat the address and the token, and with sentinel strings for the address, token, names and link, none appeared in the log. The JSON log formatter writes the exception type and stack frames, never its message (`core/logging.py`), and SMTP debug output is never switched on (from code) |
| Credentials | Pass | Verified locally. Login happens only after TLS. A non-ASCII password fails with `UnicodeEncodeError` before anything is sent. Settings fields holding secrets are hidden from their printed form (from code) |

### 8.3 Findings

| ID | Severity | Where | What | Advice |
|---|---|---|---|---|
| F1 | Low | `backend/app/integrations/mail/sender.py` line 13 (`_POLICY`, maximum line length 998) | Encoded words in the subject and the From name can exceed the 75 characters that RFC 2047 allows: measured 33 for an accented name, 104 for Hindi, 127 to 148 for Tamil and 340 for a long mixed name. Most mail clients decode them anyway. Which strict ones do not is UNVERIFIED. The 998 is deliberate: it keeps links in the body from being split | Do the real-mailbox test in 5.3. Only if a client shows raw `=?utf-8?...` text, restore the library default line length for headers |
| F2 | Low | `sender.py` lines 57 and 58 | Bodies with non-ASCII text are sent as 8-bit UTF-8 (`Content-Transfer-Encoding: 8bit`), and the `MAIL FROM` command carries no `BODY=8BITMIME` parameter, whether or not the server advertises it (verified locally). That is the Python library's default and mainstream relays accept it, but it is a deviation from the standard. A strict relay could reject or alter the mail: UNVERIFIED | Same test. If a provider objects, encode the bodies as quoted-printable or base64 or declare 8BITMIME. Needs a unit test and a real-provider check |
| F3 | Low | `sender.py` lines 11 and 42; `backend/app/modules/customer/schemas.py` lines 6 to 9 | Registration accepts any text with an `@`. A non-ASCII address passes `is_address` and then needs SMTPUTF8 from the server. Without it the send fails with `SMTPNotSupportedError`, is retried five times over about 81 minutes, and then fails. Safe, but wasteful | Reject non-ASCII addresses at registration, or accept the cost |
| F4 | Low | `smtp_sender.py` lines 10 and 46 | No overall deadline for one send, and the DNS lookup of `SMTP_HOST` is not covered by the 10 second limit. A server that trickles bytes could hold a send past the 5 minute lease and cause a duplicate. The normal worst case is about 100 seconds | None needed now |
| F5 | Medium for operations | `smtp_sender.py` lines 56 to 58 | A 5xx reply at the recipient step is treated as permanent. A provider-side mistake (sender domain not verified, relaying denied, login missing) therefore marks **every** mail `failed` at once, with no retry. Verified locally | The real-mailbox test in section 5 before real users. Watch query D after the release |
| F6 | Low | `backend/app/jobs/settings.py` lines 88 to 89 against `smtp_sender.py` lines 50 and 51 | The rule "never send a password without TLS" lives in the settings, not in `SmtpEmailSender`. Code that builds the class directly with security `none` and a password would send it in clear text. The worker cannot reach that path | None needed now |
| F7 | Low | `backend/app/db/envfile.py` lines 16 to 17 | A `backend/.env` reader that keeps quote characters (section 3) | Write values bare, or strip matching quotes in the reader |
| F8 | Info | `smtp_sender.py` | Each mail opens its own connection (about 8 round trips). The EHLO name is the server's own host name (the library default). Fine at launch volume | Revisit if the provider limits connections |

Outside the scope of this review and reported, not fixed: the booking mail defects in 2.3, and the missing worker variables in `backend/.env.example`.

### 8.4 Decision: no code change

No defect was found that is both clear and small. F1 and F2 are judgement calls about wire encoding. They work with mainstream relays, they come from library defaults and a deliberate line-length choice, and changing either alters every mail and needs a real provider to test against. F3 to F8 are low risk. So `smtp_sender.py` and the worker were left alone, no unit test was added, and nothing was committed apart from these two documents.

### 8.5 Not verified

- Behaviour with any real provider: login errors, sender checks, rate limits, 4xx replies, tracking, and how they treat 8-bit bodies.
- The CA store, Python and OpenSSL versions on the production host (the TLS minimum above is for the Python used for the experiments).
- How strict mail clients and spam filters treat long encoded words and 8-bit bodies (section 5.3 is the test).
- The reasons `gaierror`, `TimeoutError`, `SMTPAuthenticationError` and `SMTPSenderRefused`, which were not reproduced.
- The SQL in sections 7.1 and 7.5: **NOT RUN**.
- Whether the web app and API run behind a proxy that lets outbound SMTP out (Q11).

## 9. Open decisions

| Question | Why it matters |
|---|---|
| Which email provider and sender domain? (Q10) | Everything in section 6 waits on it |
| Where do the email worker and the cleanup worker run, and what restarts them? (Q11) | Section 4.2 is a generic list until this is known |
| Is `origin/feat/S6-salon-approved-email` (with migration 0019) part of the release? | Without it no mail is sent when a salon is approved |
| Fix the booking mails (dead link, UTC time) before `BOOKING_ENABLED=true`? | Customers see both defects (2.3) |
| Which header will carry the client IP (`CLIENT_IP_HEADER`)? | Without it registration is capped at 5 per hour platform-wide (7.6) |
| Which mailbox receives replies to the `EMAIL_FROM` address? | The app sets no `Reply-To` |
