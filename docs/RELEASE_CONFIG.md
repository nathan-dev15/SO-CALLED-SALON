# Release configuration checklist

For the 2026-12-25 release. Written on 2026-12-24 from the code on `origin/development` (commit `5c3a9b3`) by the integrations and emails lead. It lists every setting the code reads, what each one does when it is missing or left at a development value, and the order of steps for release day.

How the labels are used:

- **From code**: read in the source, not executed.
- **UNVERIFIED**: the code cannot confirm it. Check it on the real host before relying on it.
- **NOT RUN**: correct by inspection only. No database, deployed server, browser or frontend build was used for this document.
- **Secret = yes**: never in git, chat, tickets or logs. Keep it in the host's secret store. A value in this document is always a placeholder.

Hosting (Q11) and the email provider (Q10) are still TBD in [BACKEND_API_DESIGN.md](BACKEND_API_DESIGN.md), so nothing here is specific to a hosting product. Related: [EMAIL_GO_LIVE.md](EMAIL_GO_LIVE.md) (mail settings, the worker, the mail test), [SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md) (first Super Admin), and section 17 and 18 of [ARCHITECTURE.md](ARCHITECTURE.md) (proposed topology).

[CLOUD_SETUP.md](CLOUD_SETUP.md) is the setup guide for the shared cloud **development** database. It is not a production guide and parts of it are out of date (section 10). Use it only for the general idea of bootstrap, migrate and run. Do not copy its values or commands.

## 1. What runs where

| Component | Start command, run in the folder shown | Reads its settings from | Notes |
|---|---|---|---|
| API | `uvicorn app.main:create_app --factory --host <address> --port <port> --proxy-headers --forwarded-allow-ips "$FORWARDED_ALLOW_IPS"` in `backend/` | Real environment variables only. It never reads `backend/.env` | Python 3.13 and `backend/requirements.txt`. The form `app.main:app` in `CLOUD_SETUP.md` and `setup.sh` is wrong. `--proxy-headers --forwarded-allow-ips` are required behind a gateway (section 3.7); the `backend/Dockerfile` already passes them. The bind address and TLS in front of it are UNVERIFIED (Q11) |
| Email worker | `python -m app.jobs.email_worker` in `backend/` | Real environment, plus `backend/.env` if that file exists (the real environment wins) | Long-running. See [EMAIL_GO_LIVE.md](EMAIL_GO_LIVE.md) |
| Cleanup worker | `python -m app.jobs.cleanup_worker` in `backend/` | Same as the email worker | Long-running. Required once `BOOKING_ENABLED=true` (section 3.3) |
| Database setup, first time only | `python -m app.db.bootstrap` in `backend/` | Same as the email worker | Needs the database administrator login |
| Migrations, every release | `alembic -c migrations/alembic.ini upgrade head` in `backend/` | `MIGRATION_DATABASE_URL`, from the environment or `backend/.env` | The `-c` option matters: `alembic upgrade head` as written in `CLOUD_SETUP.md` does not find the configuration. Offline (SQL script) mode is refused by the code |
| Super Admin commands | `python -m app.cli create-super-admin` and `reset-super-admin` in `backend/` | `OPERATOR_DATABASE_URL` and `MFA_ENCRYPTION_KEY` | See [SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md) |
| Web app | `next build`, then `next start`, in `frontend/apps/web` | The environment of the Node process | Customer and business site. No `start` script exists in the repository (only `dev` and `build`): the command is UNVERIFIED |
| Admin app | `next build`, then `next start`, in `frontend/apps/admin` | The environment of the Node process | Super Admin only. Keep it off the public network if possible (section 3.6) |

- There is **no deployment file** in the repository. The Dockerfiles and `docker-compose.yml` are for local development: the compose file says "not a deployment file", and the frontend image runs `next dev`, which a production build would refuse (it needs an HTTPS API address).
- Versions: Python 3.13 (backend image), Node 22 and pnpm 10.11.0 through corepack (frontend image and `package.json`). PostgreSQL 16 or newer with the `postgis` and `btree_gist` extensions: the bootstrap uses `GRANT ... WITH INHERIT FALSE, SET TRUE`, which exists from PostgreSQL 16, and the compose database image is 16 (inferred from code, not run against a managed database).
- The web and admin pages all render per request (the root layout calls `connection()`, because a nonce cannot be baked into a prerendered page), so their settings are read when the server runs, not when it is built. Not confirmed by a production build here.
- A change to any setting needs a restart of that process. Settings are read once at start.

## 2. Settings by component

For every row: **Secret** says whether the value must be kept out of git, chat and logs. "Required" means the process refuses to start, or the feature stops working, without it.

### 2.1 API

From `backend/app/core/config.py` and `backend/app/api/services.py`.

| Name | Required | Default | Secret | If missing or at a development value |
|---|---|---|---|---|
| `APP_ENV` | No | Unset means `production` | No | `production` is the strict mode: the six secrets below are required, `/docs` and `/openapi.json` are hidden, and the admin key is always enforced. `development` or `test` turns all of that off (section 4). Any other value stops the start |
| `LOG_LEVEL` | No | `INFO` | No | An unknown level stops the start. Logs are one JSON object per line on standard output |
| `DATABASE_URL` | Yes in production | None | **Yes** | Start refused, naming the variable. Must log in as `salon_api` (section 7) |
| `ADMIN_DATABASE_URL` | Yes in production | None | **Yes** | Start refused. Must log in as `salon_admin_api` |
| `BFF_KEY_WEB` | Yes in production | None | **Yes** | Start refused. Must equal the web app's `BFF_KEY`. Must differ from `BFF_KEY_ADMIN` (section 5) |
| `BFF_KEY_ADMIN` | Yes in production | None | **Yes** | Start refused. Must equal the admin app's `BFF_KEY` |
| `MFA_ENCRYPTION_KEY` | Yes in production | None | **Yes** | Start refused. A value that is not 32 bytes in base64url also stops the start. **Back it up (section 5)** |
| `RATE_LIMIT_HMAC_KEY` | Yes in production | None | **Yes** | Start refused. Fewer than 32 characters stops the start. Changing it later resets every rate-limit counter |
| `ADMIN_IDLE_SECONDS` | No | 900 | No | Super Admin idle timeout. A whole number from 1 to 3600, otherwise the start is refused |
| `FORWARDED_ALLOW_IPS` | Yes behind a gateway | Loopback only (`127.0.0.1,::1`) when unset/empty | No | Read by **uvicorn**, not by the app (so not in `config.py`). With `--proxy-headers` it is the comma-separated list of peer addresses whose `X-Forwarded-For` is trusted, which is how the per-IP rate limits see the real client instead of the gateway. Set it to the **gateway's address/CIDR only, never `*`**. Unset/empty leaves it at loopback, so development and tests are unaffected. See section 3.7 |

The API needs no mail settings.

### 2.2 Email worker

Details, meaning of each value and the mail test are in [EMAIL_GO_LIVE.md](EMAIL_GO_LIVE.md) section 3.

| Name | Required | Default | Secret | If missing or at a development value |
|---|---|---|---|---|
| `APP_ENV` | No | Unset means `production` | No | As above. A worker started as `development` accepts the file sender and unencrypted SMTP, and against the production database it would mark mail as sent without delivering it |
| `LOG_LEVEL` | No | `INFO` | No | An unknown level: exit code 2 |
| `EMAIL_SENDER` | Yes | None | No | Exit code 2. `smtp` for production. `file` is refused unless `APP_ENV` is `development` or `test` |
| `EMAIL_FROM` | Yes | None | No | Exit code 2. One address, optionally with a display name, on the domain verified at the provider |
| `WEB_BASE_URL` | Yes | None | No | Exit code 2. The public `https` address of the web app: every link in every mail starts with it. A wrong value sends people to a wrong or dead address |
| `WORKER_DATABASE_URL` | Yes | None | **Yes** | Exit code 2. Must log in as `salon_worker` |
| `SMTP_HOST` | Yes with `smtp` | None | No | Exit code 2. The provider's exact host name |
| `SMTP_PORT` | No | 587 (`starttls`), 465 (`tls`), 25 (`none`) | No | A wrong port or a wrong port and mode pair means no mail leaves; each mail is retried then fails |
| `SMTP_SECURITY` | No | `starttls` | No | `none` is refused unless `APP_ENV` is `development` or `test` |
| `SMTP_USERNAME` | With the password | None | **Yes** | Set it together with `SMTP_PASSWORD` or not at all |
| `SMTP_PASSWORD` | With the user name | None | **Yes** | Plain ASCII only. Not trimmed |

### 2.3 Cleanup worker

From `backend/app/jobs/cleanup_worker.py`.

| Name | Required | Default | Secret | If missing or at a development value |
|---|---|---|---|---|
| `WORKER_DATABASE_URL` | Yes | None | **Yes** | Exit code 2 with a line naming the variable. Must log in as `salon_worker` |
| `LOG_LEVEL` | No | `INFO` | No | Not checked: an unknown level crashes the worker with a Python error |

What it does: every 60 seconds it releases expired booking holds, deletes their claims, and deletes `sent` outbox rows older than 90 days. **Required once `BOOKING_ENABLED=true`** (from code reading, not run): availability ignores an expired hold, but the database rule against overlapping claims (`stylist_claims_no_overlap_excl`) does not, and nothing else deletes an expired claim. Until this worker runs, a customer can get a conflict (HTTP 409) for a slot that looks free. It is not in `docker-compose.yml`.

### 2.4 One-off commands

| Name | Used by | Required | Default | Secret | If missing |
|---|---|---|---|---|---|
| `MIGRATION_DATABASE_URL` | Migrations, bootstrap | Yes | None | **Yes** | Migrations stop with "MIGRATION_DATABASE_URL is not set". Never used by the API. Must log in as `salon_migrator` |
| `OPERATOR_DATABASE_URL` | Super Admin commands, bootstrap | Yes | None | **Yes** | The command stops and names it. Must log in as `salon_operator` |
| `MFA_ENCRYPTION_KEY` | Super Admin commands | Yes | None | **Yes** | The command stops. Must be the **same value as the API's** |
| `POSTGRES_USER` | Bootstrap | Yes | None | No, but keep it out of git | "Missing settings" |
| `POSTGRES_PASSWORD` | Bootstrap | Yes | None | **Yes** | "Missing settings" |
| `POSTGRES_HOST` | Bootstrap | No | `localhost` | No | The bootstrap tries the local machine |
| `POSTGRES_PORT` | Bootstrap | No | `5432` | No | |
| `POSTGRES_DB` | Nothing | No | None | No | Listed in `backend/.env.example` but not read by any code. The bootstrap takes the database name from `MIGRATION_DATABASE_URL` or from `--database` |

The bootstrap also needs **all five** login URLs (`DATABASE_URL`, `ADMIN_DATABASE_URL`, `MIGRATION_DATABASE_URL`, `WORKER_DATABASE_URL`, `OPERATOR_DATABASE_URL`) in its environment. Each must log in **as its own role, with a password**: it sets the role's password from the URL and stops with "must log in as <role> with a password" otherwise. Choose the five passwords first. It never prints them. Do not use `--write-env` in production: it writes URLs with random passwords into `backend/.env` and is for a local machine. `python -m app.seed` creates test accounts with a known or printed password. It refuses to run unless `APP_ENV` is `development` or `test`, so never export those values in a shell that holds production database credentials.

### 2.5 Web app

From `frontend/apps/web/.env.example`, `lib/backend.ts`, `lib/actions.ts`, `features/marketplace/flags.ts` and the app code. All variables are server-only: nothing is exposed to the browser and no `NEXT_PUBLIC_` name is used anywhere.

| Name | Required | Default | Secret | If missing or at a development value |
|---|---|---|---|---|
| `API_BASE_URL` | Yes | No default in the code. `.env.example` shows `http://localhost:8000` | No | Missing: every call fails with "Backend configuration missing". In production mode an address that is not `https` makes every call fail with "HTTPS required", even on a private network. The example value is a development value |
| `BFF_KEY` | Yes | None | **Yes** | Missing or wrong: the API does not recognise the web app. The site still loads, but the API no longer trusts the visitor's address: sign-in, forgot-password, reset, invitation and public-list limits per IP are skipped, and customer registration shares one counter. Must equal the API's `BFF_KEY_WEB` |
| `CLIENT_IP_HEADER` | Yes in practice | Empty | No | Empty: no visitor address is sent (same effect as a wrong `BFF_KEY`). Set it to the request header in which the host's proxy puts the visitor's address. The proxy must overwrite or append to what a browser sends, because the app takes the **last** entry of a comma list and ignores anything that is not an IP address. Which header the chosen host sets is UNVERIFIED (Q11) |
| `BOOKING_ENABLED` | No | `false` (unset is off) | No | Only the exact text `true` turns on customer sign-in, sign-up, email verification and booking. Anything else keeps those pages as 404 and the home page offers "Find", not "Book". See section 4 before turning it on |
| `MARKETPLACE_DEMO` | No | `false` | No | `true` shows sample salons, but only outside production mode: a production build ignores it |
| `SUPPORT_EMAIL` | No | Empty | No | A support address shown as a mail link in the home page FAQ and on the For salons page, where salons ask for an invitation. Empty or not a plain address: no address is shown and the pages still work |
| `SITE_URL` | No, but set it before launch | Empty | No | The public address of the web app, for example `https://salons.example.com` (https only; `http` is accepted only for localhost). Used to list pages in `/sitemap.xml` and to point `/robots.txt` at it. Empty: the sitemap is empty and robots.txt has no sitemap line |
| `NODE_ENV` | Set by the command | `next build` and `next start` set `production`, `next dev` sets `development` | No | Do not set it yourself. Anything but `production` turns off the `Secure` cookie flag, HSTS and `upgrade-insecure-requests`, allows `unsafe-eval` and inline styles in the CSP, and lets the app talk to an `http` API (section 6) |
| Endpoint variables | Yes, each | No default in the code. `.env.example` holds the values shown below | No | Missing: the feature that uses it fails with "Backend configuration missing". A path without a leading `/` is refused |

Endpoint variables of the web app, with the value in `.env.example`. Set each exactly as shown unless the backend route changes. Whether each default matches a backend route was checked by listing the API's routes offline on 2026-12-24 (section 10 lists the three that do not).

| Group | Variable and default value |
|---|---|
| Session and sign-in | `SESSION_ENDPOINT=/api/v1/session`, `LOGIN_ENDPOINT=/api/v1/auth/login`, `LOGOUT_ENDPOINT=/api/v1/auth/logout` |
| Invitations, passwords | `PASSWORD_FORGOT_ENDPOINT=/api/v1/auth/password/forgot`, `PASSWORD_RESET_ENDPOINT=/api/v1/auth/password/reset`, `INVITATION_ACCEPT_ENDPOINT=/api/v1/auth/invitations/accept` |
| Customer email | `EMAIL_VERIFY_ENDPOINT=/api/v1/auth/email/verify`, `EMAIL_RESEND_ENDPOINT=/api/v1/auth/email/resend` |
| Marketplace | `API_MARKETPLACE_PATH=/public/salons` |
| Booking and customer | `BOOKING_AVAILABILITY_PATH=/api/v1/booking/availability`, `BOOKING_HOLD_PATH=/api/v1/booking/holds`, `BOOKING_CONFIRM_PATH=/api/v1/booking/confirm`, `BOOKING_RELEASE_PATH=/api/v1/booking/release`, `BOOKING_CANCEL_PATH=/api/v1/booking/cancel`, `BOOKING_LIST_PATH=/api/v1/customer/appointments`, `CUSTOMER_PROFILE_PATH=/api/v1/customer/profile`, `CUSTOMER_REGISTER_PATH=/api/v1/customer/register` |
| Salon owner | `TENANT_ADMIN_DASHBOARD_PATH=/api/v1/partner/dashboard`, `TENANT_ADMIN_SALON_PATH=/api/v1/partner/salon`, `TENANT_ADMIN_BRANCHES_PATH=/api/v1/partner/branches`, `TENANT_ADMIN_CATEGORIES_PATH=/api/v1/partner/categories`, `TENANT_ADMIN_SERVICES_PATH=/api/v1/partner/services`, `TENANT_ADMIN_STYLISTS_PATH=/api/v1/partner/stylists`, `TENANT_ADMIN_WORKING_HOURS_PATH=/api/v1/partner/working-hours`, `TENANT_ADMIN_HOLIDAYS_PATH=/api/v1/partner/holidays`, `TENANT_ADMIN_CUSTOMERS_PATH=/api/v1/partner/customers`, `TENANT_ADMIN_SUBSCRIPTIONS_PATH=/api/v1/partner/subscriptions`, `TENANT_ADMIN_APPOINTMENTS_PATH=/api/v1/partner/appointments`, `TENANT_ADMIN_CALENDAR_PATH=/api/v1/partner/calendar`, `TENANT_ADMIN_STYLIST_CALENDAR_PATH=/api/v1/partner/stylist-calendar` |
| Stylist | `STYLIST_DASHBOARD_PATH=/api/v1/stylist/dashboard`, `STYLIST_APPOINTMENTS_PATH=/api/v1/stylist/appointments`, `STYLIST_CALENDAR_PATH=/api/v1/stylist/calendar`, `STYLIST_AVAILABILITY_PATH=/api/v1/stylist/availability`, `STYLIST_DAY_OFF_PATH=/api/v1/stylist/day-off`, `STYLIST_PROFILE_PATH=/api/v1/stylist/profile` |
| Closing one's own account | `ACCOUNT_DELETE_PATH=/api/v1/account`, `PARTNER_ACCOUNT_DELETE_PATH=/api/v1/partner/account`, `STYLIST_ACCOUNT_DELETE_PATH=/api/v1/stylist/account` |
| Unused | `TENANT_ADMIN_STAFF_PATH=/api/v1/partner/staff` appears in `.env.example` but no code reads it |

### 2.6 Admin app

From `frontend/apps/admin/.env.example`, `lib/backend.ts`, `lib/entry.ts`, `lib/actions.ts`.

| Name | Required | Default | Secret | If missing or at a development value |
|---|---|---|---|---|
| `API_BASE_URL` | Yes | No default in the code. `.env.example` shows `http://localhost:8000` | No | As in the web app: missing fails every call, `http` in production mode fails with "HTTPS required" |
| `BFF_KEY` | Yes | None | **Yes** | The admin key is enforced on Super Admin sign-in **and on every admin request**, so a missing or wrong key means sign-in fails and every admin page answers 401. Must equal the API's `BFF_KEY_ADMIN` |
| `CLIENT_IP_HEADER` | Yes in practice | Empty | No | As in the web app. Without it the Super Admin sign-in per-IP limit is skipped (the per-account limit stays) |
| `ADMIN_ENTRY_TOKEN` | Yes | None | **Yes** | Exactly 64 lowercase hexadecimal characters, otherwise it is treated as missing. Super Admins sign in at `https://<admin address>/<token>`, and every other address, including `/`, is a 404. Missing or malformed: nobody can sign in. A wrong token in the address is a 404 |
| `NODE_ENV` | Set by the command | As for the web app | No | As for the web app |
| Endpoint variables | Yes, each | No default in the code | No | Missing: the screen that uses it fails |

Endpoint variables of the admin app, with the value in `.env.example`: `SESSION_ENDPOINT=/api/v1/session`, `LOGIN_ENDPOINT=/api/v1/auth/login`, `LOGOUT_ENDPOINT=/api/v1/auth/logout`, `SUPER_ADMIN_DASHBOARD_PATH=/api/v1/admin/dashboard`, `SUPER_ADMIN_TENANTS_PATH=/api/v1/admin/tenants`, `SUPER_ADMIN_USERS_PATH=/api/v1/admin/users`, `SUPER_ADMIN_PLANS_PATH=/api/v1/admin/plans`, `SUPER_ADMIN_SUBSCRIPTIONS_PATH=/api/v1/admin/subscriptions`, `SUPER_ADMIN_CATEGORIES_PATH=/api/v1/admin/categories` (no such backend route, section 10), `SUPER_ADMIN_AUDIT_PATH=/api/v1/admin/audit`, `SUPER_ADMIN_REPORTS_PATH=/api/v1/admin/reports`, `SUPER_ADMIN_SETTINGS_PATH=/api/v1/admin/settings`.

## 3. Details that decide whether the release works

### 3.1 The BFF keys

The web and admin apps call the API as "backend for frontend" (BFF) servers and prove who they are with a shared key sent in the `X-BFF-Key` header.

- `BFF_KEY_WEB` (API) must equal `BFF_KEY` of the web app. `BFF_KEY_ADMIN` (API) must equal `BFF_KEY` of the admin app.
- They **must be different values**. The API checks the key against both and the last match wins, so with equal keys every call from either app would be treated as the admin app (inferred from `backend/app/core/caller.py`, not run).
- The web key only makes the API trust the visitor address the app passes on. The admin key is a hard requirement for everything the admin app does, in production (section 2.6).
- No minimum length is enforced in code. Use a random value of at least 32 characters (section 5).

### 3.2 Visitor address (`CLIENT_IP_HEADER`)

Several limits count per visitor address (sign-in, forgot password, password reset, invitation accept, the public salon list, and customer registration, resend and verify). The API only trusts an address when the BFF key matched and the app sent one. Without `CLIENT_IP_HEADER`:

- sign-in, forgot password, reset, accept and the public list skip their per-IP limits;
- customer registration, resend and verify count against the web server's own address, so **registration is capped at 5 per hour for all customers together**.

Set it to the header your hosting proxy fills in, and make sure a browser cannot set that header itself: a visitor who can choose their own address can dodge every per-IP limit. Ask a developer to confirm after release that audit events carry visitors' own addresses (an audit event's `source_ip` is the trusted visitor address when the header works and the web server's address when it does not). UNVERIFIED for the chosen host.

Note (changed in the B4 hardening): the API no longer *skips* the per-IP limits for a caller without a BFF key. A keyless caller is now metered on the peer address (section 3.7), with loosened numbers suited to shared NAT. So a web deployment that forgets its key or `CLIENT_IP_HEADER` no longer disables these limits — instead its visitors share one coarse bucket keyed on the web server's own address. Set both correctly regardless.

### 3.3 `BOOKING_ENABLED`

It is a web-app switch only. The API has no such switch, and the booking server actions of the web app are not individually checked against it (UNVERIFIED how they are refused). Treat `false` as "customer screens hidden", not as a hard block. Turn it on only when all of these are true:

1. The mail test in [EMAIL_GO_LIVE.md](EMAIL_GO_LIVE.md) section 5 has passed with the real provider (customer sign-up depends on the verification mail).
2. The cleanup worker is running (section 2.3).
3. `CLIENT_IP_HEADER` is set and checked (section 3.2).
4. The two known defects in the booking mails are accepted or fixed (EMAIL_GO_LIVE section 2.3: a dead link, and a UTC time).

To switch off again: set it to `false` or remove it, and restart the web app.

### 3.7 The gateway and `FORWARDED_ALLOW_IPS` (API)

The API is internet-facing behind a gateway. The per-IP rate limits (sign-in, forgot, reset, invitation accept, the public list, customer registration/verify/resend, and failed-authentication) read `request.client.host`. Without `--proxy-headers`, that is the **gateway's** address, so every client collapses into one bucket; with `--proxy-headers` and `--forwarded-allow-ips` set to the gateway, it becomes the real client address the gateway forwarded.

- The `backend/Dockerfile` runs uvicorn with `--proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1,::1}"`. Any other runner (the cloud start command) must pass the same two flags.
- Set `FORWARDED_ALLOW_IPS` to the **gateway's address/CIDR only**. **Never `*`**, and never an address the public can connect from directly: trusting a forwarded header from an arbitrary peer lets anyone forge a client address and defeat every per-IP limit at once.
- **Confirmed deployment constraint (Product Owner, 2026-12-25): the gateway is the only network path to the backend — port 8000 is not otherwise reachable.** Trusting the forwarded client IP is only safe while this holds. If the backend is ever exposed to any peer other than the gateway, `FORWARDED_ALLOW_IPS` must be narrowed to match, or forwarded headers stop being trustworthy.
- Unset/empty keeps uvicorn's loopback default, which trusts no forwarded address — correct for local development and tests, where there is no gateway.

## 4. Development defaults that are unsafe in production

| Setting | Development value | Why it must not reach production | Production value |
|---|---|---|---|
| `APP_ENV` | `development` or `test` | `/docs` and `/openapi.json` are open; the API starts without its secrets and invents a random rate-limit key per process (counters reset on restart); the admin key is only enforced if `BFF_KEY_ADMIN` is set; the email worker accepts the file sender, `http` links and unencrypted SMTP; `python -m app.seed` is allowed | Unset or `production` |
| `BOOKING_ENABLED` | `true` (the end-to-end test configuration) | Opens customer sign-up, sign-in and booking before the mail test, the cleanup worker and the visitor address are in place | `false`, until section 3.3 is satisfied |
| `MARKETPLACE_DEMO` | `true` | Sample salons. Ignored by a production build, but keep it `false` | `false` |
| `API_BASE_URL` | `http://localhost:8000` | A production server refuses an `http` API | The `https` address of the API |
| `BFF_KEY` (both apps) | Empty | The API does not recognise the app (section 3.1) | The matching random key |
| `CLIENT_IP_HEADER` | Empty | Per-IP limits are skipped or shared (section 3.2) | The host proxy's header |
| `ADMIN_ENTRY_TOKEN` | Empty | Nobody can sign in to the admin app | 64 random lowercase hex characters |
| `NODE_ENV` | `development` (from `next dev`) | Cookies without `Secure`, no HSTS, a weaker CSP (section 6) | `production`: always `next build` and `next start`, never `next dev` |
| Database URLs | One administrator login for everything | It defeats the role separation and row security the design depends on | Five separate logins (section 7) |
| `backend/.env` | A file with development values | The API never reads it. The workers and the commands do, to fill any setting the environment lacks, so a forgotten file on a server can silently supply development values (for example a development database URL) | No file on the server: real environment variables only |
| `docker-compose.yml`, root `.env.example`, `docker/make_env.py` | Random local passwords, `next dev`, `127.0.0.1` ports | Local development only | Not used |

## 5. Secrets: where each is used and what happens if it is lost

Generate each with a random generator on a trusted machine, for example `python -c "import secrets; print(secrets.token_urlsafe(32))"` (used in the repository's own examples). Store them in the host's secret store and in one more safe place the Product Owner controls. Never in git, chat or tickets.

| Secret | Used by | How to make it | If it is lost, replaced or leaked |
|---|---|---|---|
| `MFA_ENCRYPTION_KEY` | API and the Super Admin commands (the same value in both) | 32 random bytes in base64url: the command above gives it. Not hex | **Back this one up before first use.** It encrypts every Super Admin's authenticator secret. If it is lost or replaced, those secrets can no longer be read: every Super Admin is locked out of the authenticator code and each one must be reset with `reset-super-admin`, which sets a new password and a new authenticator ([SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md)). That needs the operator login, so keep that working too |
| `BFF_KEY_WEB`, `BFF_KEY_ADMIN` | The API, and one app each | The command above, two different values | Change both sides (API and app) and restart both. Until then the app is not recognised (admin: every request answers 401) |
| `RATE_LIMIT_HMAC_KEY` | API | The command above (at least 32 characters; this gives 43) | Replacing it resets all rate-limit counters. Nothing else breaks |
| `ADMIN_ENTRY_TOKEN` | Admin app | 64 lowercase hex characters: `python -c "import secrets; print(secrets.token_hex(32))"` | Super Admins need the new address. The old address becomes a 404. Treat the address like a password |
| Database login passwords (five) | One URL each (section 7) | Long random values. Letters and digits only if you write them by hand into a URL, as the repository's own note advises, because they sit inside the URL. Other characters must be percent-encoded | Change the password in the database and in the URL, then restart that process |
| `POSTGRES_PASSWORD` | Bootstrap only | Set by the database host | Used only for the first setup |
| `SMTP_USERNAME`, `SMTP_PASSWORD` | Email worker | From the provider; the password must be plain ASCII | New credentials in the secret store, then restart the worker |

## 6. Cookies, HTTPS and headers in production mode

From `frontend/apps/*/lib/actions.ts`, `proxy.ts`, `next.config.ts` and `frontend/packages/ui/csp.ts`. These only work as intended when the apps run with `NODE_ENV=production` (`next build` then `next start`) and are reached over HTTPS.

- **Session cookies:** `salon_session` (web) and `salon_admin_session` (admin). `HttpOnly`, `SameSite=Strict`, path `/`, lifetime the smaller of the session length and 1 hour. **`Secure` only when `NODE_ENV=production`.** With `next dev` the cookie is sent over plain HTTP.
- **HTTPS everywhere:** in production mode both apps send `Strict-Transport-Security: max-age=63072000; includeSubDomains` (two years, all sub-domains), so a site that is ever served over HTTP will lock browsers out. The CSP adds `upgrade-insecure-requests`. TLS is terminated by whatever is in front of the apps (Q11, UNVERIFIED).
- **API address:** the apps refuse an `http` `API_BASE_URL` in production mode, even on a private network. Provide TLS between the apps and the API, or change that rule in code. [ARCHITECTURE.md](ARCHITECTURE.md) section 17 records the same point. UNVERIFIED how this will be done on the chosen host.
- **Content-Security-Policy** (from `proxy.ts`, a new nonce for every request): `default-src 'self'`, scripts only from the app with the nonce and `strict-dynamic`, styles only from the app, `object-src 'none'`, `frame-ancestors 'none'`, `form-action 'self'`, `base-uri 'self'`. No `unsafe-eval` or `unsafe-inline` in production.
- **Other headers on both apps:** `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cross-Origin-Opener-Policy: same-origin`, a restrictive `Permissions-Policy`. The admin app also sends `X-Robots-Tag: noindex, nofollow` and `Cache-Control: no-store`. Its `next.config.ts` switches off request-line logging so that `next dev` does not print the private sign-in address. A production host's own access logs (proxy, gateway) may still record the address `/<ADMIN_ENTRY_TOKEN>`: UNVERIFIED for the chosen host, so keep those logs restricted or leave that path out of them.
- **API exposure:** the API should be reachable only from the two apps. The admin routes of the API should be unreachable from the public network, and the admin app itself is best behind a VPN or an IP allow-list ([ARCHITECTURE.md](ARCHITECTURE.md) section 17). Both are decisions for Q11.

## 7. Database logins

The API connects as one of five **login** roles. Each URL must log in as exactly its role, in the form `postgresql+psycopg://<role>:<password>@<host>:<port>/<database>`. The code does not check at start which role a URL actually uses, and `/health/ready` only checks that both API connections answer, so a wrong role is found by a real request (section 8, step 7).

| Variable | Login role | Used by | Notes |
|---|---|---|---|
| `DATABASE_URL` | `salon_api` | API | Public, sign-in, customer, owner and stylist traffic. Switches to the group roles per request |
| `ADMIN_DATABASE_URL` | `salon_admin_api` | API | Super Admin traffic only |
| `MIGRATION_DATABASE_URL` | `salon_migrator` | Migrations, bootstrap | Never used by the API. Migrations run `SET ROLE salon_owner` |
| `WORKER_DATABASE_URL` | `salon_worker` | Email worker, cleanup worker | The only login that can read the mail outbox |
| `OPERATOR_DATABASE_URL` | `salon_operator` | `python -m app.cli` | Creates and resets Super Admins |

- The tables use forced row-level security: an administrator-style login for everything, or a wrong role, breaks the isolation between salons that the design promises.
- None of these logins can take a full backup (row security hides rows from them). Use the database host's snapshot feature or the administrator login for backups (section 8, step 1).
- The names in `CLOUD_SETUP.md` (`salon_admin`, `salon_tenant` and so on) are not the login roles. The table above is from `backend/app/db/roles.py`.

## 8. Release-day order of steps

Production is `main`; the move from `uat` to `main` needs the Product Owner's approval ([BRANCHING.md](BRANCHING.md)). Deploy exactly the commit that is on `main` and write its hash down.

**Before release day**

1. Close the open decisions (section 11) and do everything in the EMAIL_GO_LIVE checklist up to the mail test.
2. Make every secret in section 5, store them, and **back up `MFA_ENCRYPTION_KEY` in a second place**.
3. Take a test backup and **restore it into a scratch database once**, so the restore steps are known ([ARCHITECTURE.md](ARCHITECTURE.md) section 17: "automated backups with tested restore").
4. Check the migration chain has one head: `alembic -c migrations/alembic.ini heads` in `backend/`. It only reads the migration files and should not need a database. NOT RUN here.

**On release day**

1. **Back up the database** with the host's snapshot feature or the administrator login, immediately before migrating. Note the time. Which tool the host offers is UNVERIFIED (Q11).
2. **Stop the old email and cleanup workers** (SIGTERM; they finish the current mail). An old worker must not run against a newer schema or after a new mail kind is added.
3. **Set up and migrate.** First release on a new database only: `python -m app.db.bootstrap` with the five URLs and the administrator settings in the environment. Then, every release: `alembic -c migrations/alembic.ini upgrade head`, and `alembic -c migrations/alembic.ini current` to confirm it reports the newest revision. Each migration runs in its own transaction, so a failing one is rolled back whole and the ones before it stay applied. If it fails, read the error, fix forward, and re-run; do not use `alembic stamp`.
4. **Start the API.** `uvicorn app.main:create_app --factory ...` with `APP_ENV` unset or `production` and the six secrets. Check `GET /health/live` and `GET /health/ready` answer `{"status":"ok"}`, and `GET /docs` is a 404. First release only: create the first Super Admin ([SUPER_ADMIN_SETUP.md](SUPER_ADMIN_SETUP.md)).
5. **Start the email worker and the cleanup worker** with the new code. Their logs should show `email worker started` and `cleanup worker started`. (The two workers and the API must be the same release.)
6. **Build and start the web app and the admin app** in production mode. In `frontend/`: `corepack pnpm install --frozen-lockfile` and `corepack pnpm -r build` (the same commands the development Dockerfile and the root `package.json` use). Then `next start` for each app with its own environment (sections 2.5 and 2.6). UNVERIFIED: no frontend command was run for this document, and no `start` script exists in the repository.
7. **Smoke test.** Each check also proves a setting:
   - API: `/health/ready` is OK; `/docs` and `/openapi.json` are 404.
   - Web home page loads over HTTPS; the response has `Strict-Transport-Security` and a `Content-Security-Policy` with a nonce. The discover page lists salons or shows its "unavailable" state (this makes a real database call as the public role).
   - With `BOOKING_ENABLED` unset or `false`: `/login`, `/register`, `/verify-email` and `/book/<any id>` are 404.
   - Admin: `/` is 404, `/<ADMIN_ENTRY_TOKEN>` shows the sign-in page, a wrong token is 404. Sign in as the Super Admin with the password and authenticator code (this proves `BFF_KEY_ADMIN`, `ADMIN_DATABASE_URL` and `MFA_ENCRYPTION_KEY`). Look at the session cookie in the browser tools: `HttpOnly`, `Secure`, `SameSite=Strict`.
   - Mail: run the real-mailbox test in [EMAIL_GO_LIVE.md](EMAIL_GO_LIVE.md) section 5, and the outbox queries in its section 7.1.
   - Ask a developer to confirm that visitors' own addresses reach the API (section 3.2).
8. **Open customer booking later, deliberately**: only when section 3.3 is satisfied. Set `BOOKING_ENABLED=true` on the web app and restart it.

## 9. Rollback notes

- **Application versions** (API, workers, web, admin) can be rolled back by redeploying the previous release. That works only if the previous code runs on the migrated schema. The repository states no compatibility rule between releases, so UNVERIFIED. Plan for it: if a release adds a column, a constraint or a mail kind, the previous version may not run.
- **Migrations are forward-only after release** (project rule). The migration files do contain `downgrade()` functions, but they were not run for this document, and at least one deletes data: 0018's downgrade deletes all `salon_rejected` rows from the mail outbox. Do not use them on production. Do not edit, rename or delete a migration that has been pushed. Fix a problem with a new migration.
- **Data problems** after a bad release can only be undone by restoring the backup from step 1. That discards everything written since, so decide quickly, stop the apps and workers first, and have the database administrator do it.
- **Mail:** stopping the email worker is always safe. Mail waits in the table and goes out when it is back.
- **Booking:** set `BOOKING_ENABLED=false` and restart the web app. It hides the customer screens and removes no data.
- **Keys:** see section 5 for what each loss or rotation costs.

## 10. Gaps found while writing this (reported, not fixed)

| Where | What |
|---|---|
| `frontend/apps/web/.env.example` line 52 (`STYLIST_DAY_OFF_PATH`) and `frontend/apps/web/features/management/config.ts` line 285 | The default path `/api/v1/stylist/day-off` matches no route of the API, so the stylist "Day off" screen has nothing to call. Found by generating the API's route list offline on 2026-12-24. How the screen shows this was not checked |
| `frontend/apps/admin/.env.example` line 17 (`SUPER_ADMIN_CATEGORIES_PATH`) and `frontend/apps/admin/features/management/config.ts` line 79 | `/api/v1/admin/categories` matches no API route (the API has only `/api/v1/partner/categories`). The Super Admin "Categories" screen has nothing to call |
| `frontend/apps/web/.env.example` line 39 (`TENANT_ADMIN_STAFF_PATH`) | Not read by any code, and no such API route |
| `backend/.env.example` | Does not list the email worker settings (`EMAIL_SENDER`, `EMAIL_FROM`, `WEB_BASE_URL`, `SMTP_*`). Lists `POSTGRES_DB`, which nothing reads |
| `docs/CLOUD_SETUP.md` | Out of date for any use beyond the shared development database. It says the migrations stop at 0009 (the newest on `development` is 0018); names roles that do not exist (`salon_admin`, `salon_tenant`, `salon_stylist`); shows a user named `postgres` in `DATABASE_URL`, `ADMIN_DATABASE_URL` and `MIGRATION_DATABASE_URL` instead of the per-role logins; says the bootstrap prints connection strings (it does not); and shows `NEXT_PUBLIC_API_URL`, which no code reads (the variable is `API_BASE_URL`). It also contains the development database's host name, which must not be copied into other documents |
| `docs/CLOUD_SETUP.md` and `setup.sh` (lines 73 and 74) | Both use `alembic upgrade head` without `-c migrations/alembic.ini`, and `uvicorn app.main:app --reload`. The right form is `app.main:create_app --factory` |
| `backend/app/db/envfile.py` lines 16 to 17 | A `backend/.env` file keeps quote characters as part of a value (EMAIL_GO_LIVE section 3) |
| `docker-compose.yml` | No service for the email worker or the cleanup worker |

## 11. Open decisions and UNVERIFIED items

| Item | Status |
|---|---|
| Hosting, reverse proxy, TLS in front of each app, and a process manager for the two workers (Q11) | Open. Everything in sections 1 and 6 that depends on it is UNVERIFIED |
| Which header carries the visitor address (`CLIENT_IP_HEADER`) | Open (Q11) |
| TLS between the apps and the API (the apps refuse `http` in production mode) | Open |
| Email provider and sender domain (Q10) | Open. See EMAIL_GO_LIVE |
| Whether `origin/feat/S6-salon-approved-email` and its migration 0019 are part of the release | Open |
| The production start command for the two Next.js apps | UNVERIFIED. Only `dev` and `build` scripts exist. `next start` is the standard command; it was not run here |
| A production build of both apps (no frontend command was run for this document) | NOT RUN |
| Whether the booking server actions are refused when `BOOKING_ENABLED` is off | UNVERIFIED |
| Managed PostgreSQL: that it allows creating the roles, the `postgis` and `btree_gist` extensions, and PostgreSQL 16 | UNVERIFIED |
| Backup and restore tooling | UNVERIFIED (host decision) |
| That the previous release runs on the new schema (rollback) | UNVERIFIED |
| That the cleanup worker is needed for correct booking | From code reading, not run |
| That equal BFF keys would make the API treat both apps as the admin app | From code reading, not run |
| `/health/ready` | Proves both API database connections answer. It does not prove the roles or grants are right |
