# Sprint 2 QA handover

For the external QA tester. Sprint 2 delivers the backend foundation and sign-in. It does not deliver salon features: after signing in, most screens have no data.

**Exit criterion:** every role can sign in against a real database, the admin is refused without a code, every route declares a permission, and two tenants cannot see each other.

Test the commit that contains this file (branch `sprint/02-backend`, or `development` after the merge).

## 1. Start

You need Docker with Compose, and Python 3. Ports 3000, 3001, 8000 and 55433 on 127.0.0.1 must be free. Run from the repository root.

```sh
python docker/make_env.py          # writes ./.env with random values; never commit it
docker compose up --build -d
docker compose ps                  # wait until db, backend, web and admin are "healthy"
```

The apps run with `next dev`, so the first visit to each page is slow.

| What | Address |
|---|---|
| Web app | http://localhost:3000 |
| Admin app | `http://localhost:3001/<ADMIN_ENTRY_TOKEN from .env>` (anything else there is 404) |
| Backend | http://localhost:8000 (`/health/ready`, `/docs`) |

## 2. Test accounts

```sh
docker compose run --rm -e APP_ENV=development migrate python -m app.seed
```

It prints one password, used by all five accounts. To choose it (12 to 128 characters), set `SEED_PASSWORD` in your shell and add `-e SEED_PASSWORD` to the command. Running it again keeps the accounts, makes them active again and sets the new password. It refuses any `APP_ENV` other than `development` or `test`.

| Account | Role | Salon | Sign in at | Lands on |
|---|---|---|---|---|
| owner.a@example.test | Owner | Test Salon A | /partner/login | /partner/dashboard |
| stylist.a@example.test | Stylist | Test Salon A | /stylist/login | /stylist/dashboard |
| owner.b@example.test | Owner | Test Salon B | /partner/login | /partner/dashboard |
| stylist.b@example.test | Stylist | Test Salon B | /stylist/login | /stylist/dashboard |
| customer@example.test | Customer | none | /login | /account |

Super Admin (asks for a password twice, then prints an `otpauth://` address once; add it to an authenticator app):

```sh
docker compose run --rm operator create-super-admin --email admin@example.test --name "Test Admin"
```

In a script, add `-T` and pipe the password twice on standard input.

## 3. What to test

| # | Test | Expected |
|---|---|---|
| 1 | Sign in with each account on its page | Lands on the page above; the name is shown |
| 2 | Sign out | Home page (admin: `/signed-out`); the old token gets 401; going back to the signed-in page gives 404 |
| 3 | Wrong password, unknown email, an account on another role's page, the Super Admin on the web app | Always "Sign in failed."; no session cookie |
| 4 | Admin sign-in without a code | The form does not submit. A direct `POST /api/v1/auth/login` without `otp` gets 401 |
| 5 | Admin sign-in with a wrong code, then with a code already used | Refused |
| 6 | Admin sign-in with a fresh code | `/dashboard` |
| 7 | Admin root and a wrong entry address | 404 |
| 8 | Owner A and owner B | Neither sees the other's name or salon |
| 9 | Rate limits and error answers | 429 after the limits below; errors are `{"error":{"code","message","request_id"}}` with no detail about the account |
| 10 | Every route has an access rule | The backend refuses to start without one; `tests/unit/test_access.py` covers it |

Calling the backend directly: send `X-BFF-Key` (`BFF_KEY_WEB` or `BFF_KEY_ADMIN` from `.env`). A Super Admin session works only with the admin key. Body of the sign-in: `email`, `password`, `role` (`CUSTOMER`, `TENANT_ADMIN`, `STYLIST`, `SUPER_ADMIN`) and `otp` for the admin.

**Tenant isolation** cannot be shown through the screens, because no endpoint returns salon data yet. It is enforced by row security in the database and covered by `backend/tests/db` and `backend/tests/integration`. To look at it in the running stack, open `docker compose exec db psql -h 127.0.0.1 -U salon_api -d socalled_dev` (password: `DB_API_PASSWORD`). Take salon A's id from `salon.memberships` as the `postgres` user, then:

```sql
BEGIN;
SET LOCAL ROLE salon_tenant;
SELECT set_config('app.tenant_id', '<salon A id>', true);
SELECT name FROM salon.tenants;          -- only salon A
SELECT email FROM identity.users;        -- only salon A's members
ROLLBACK;
```

**Rate limits** (per 15 minutes, failed sign-ins only): 20 per account, 5 per account for the admin. The stack forwards no client IP, so the per-IP limits (5 per account and IP, 30 per IP) apply only to direct calls that send `X-Client-IP` with the key. The apps show "Sign in failed." when limited. To reset in this local stack:

```sh
docker compose exec db psql -U postgres -d socalled_dev -c "DELETE FROM identity.rate_limits"
```

**Automated tests:** the backend suite (`python -m pytest` in `backend/`) needs its own PostgreSQL with PostGIS, set up in `backend/.env` (see `backend/.env.example`). It creates and drops `socalled_test`; never run two suites against one server.

## 4. Known not to work yet (do not report)

- **No invitations, registration or password reset.** Owners, stylists and customers exist only through the seed. `/register` shows a form, but there is no endpoint behind it.
- **The backend has only** sign-in, sign-out, session and health routes.
- **Owner, stylist and admin screens** all show "Service unavailable or invalid response. No live data displayed."
- **Customer:** "My appointments" and "My profile" show "Request could not be completed."; booking does not work.
- **Public pages:** `/discover`, `/salons/{id}` and `/stylists/{id}` say salon data is unavailable.
- **Deployment:** this stack is for local development only.

## 5. Already known findings

| Finding | Severity (developer's view) |
|---|---|
| The admin app's `next dev` request log prints the private entry address (`docker compose logs admin`). Backend, web and database logs do not | Low in local development; check before any deployment |
| A signed-out visitor to `/account`, `/partner/...` or `/stylist/...` gets a 404 page, not a sign-in page | Usability; decision for the product owner |
| A rate-limited user is told only "Sign in failed." | Usability |

## 6. Stop

```sh
docker compose down        # keeps the database
docker compose down -v     # removes this stack's database volume
```
