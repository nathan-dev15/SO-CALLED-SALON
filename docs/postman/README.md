# Super Admin API — Postman collection

`super-admin.postman_collection.json` is an importable Postman collection
(schema v2.1) covering every Super Admin endpoint that exists in the backend
as of 2026-12-25. The bodies were read from the route code and the POST/PATCH
samples were run against the local dev stack, so they work as-is.

## Import and run

1. Start the local API at `http://127.0.0.1:8000`.
2. In Postman: **Import** → drop in `super-admin.postman_collection.json`.
3. Open the collection's **Variables** tab and confirm these (defaults are the
   local dev values):

   | Variable | Default | What it is |
   |---|---|---|
   | `baseUrl` | `http://127.0.0.1:8000` | API root |
   | `adminKey` | `dev-bff-key-admin-0123456789abcd` | admin BFF key, sent as `X-BFF-Key` |
   | `email` | `superadmin@socalled.test` | super admin login |
   | `password` | `SalonAdmin2026` | **no spaces — never trimmed** |
   | `otp` | `000000` | authenticator code (any 6 digits while the dev bypass is on) |
   | `access_token` | *(empty)* | filled by Login |
   | `tenant_id` | a real demo tenant | used by the write requests |
   | `plan_id` | *(empty)* | filled by List plans |

4. Run **Auth & session → Login** first. Its test script stores
   `{{access_token}}`; every other request sends it as a Bearer token
   automatically (collection-level auth).
5. Run **List tenants** and **List plans** once — their test scripts capture
   `{{tenant_id}}` and `{{plan_id}}` so the write requests resolve.

## Two things every request needs

- `X-BFF-Key: {{adminKey}}` — on each request.
- `Authorization: Bearer {{access_token}}` — collection-level, automatic
  (Login is the only request that doesn't send it).

## Request envelopes

- **POST** write body: `{ "values": { … } }`
- **PATCH** write body: `{ "id": …, "values": { … } }`
  (settings uses the literal id `"platform"`; everything else a UUID)
- Unknown fields are rejected, strings are trimmed, `null` is not a value.
  Send only the fields you want changed inside `values`.

## Gotcha: one sign-in per 30 seconds

Even with the dev MFA bypass on, the TOTP replay guard allows **one**
super-admin login per 30-second window. Re-running Login twice quickly returns
`401 Authentication failed` — that's the guard, not a bad password. Wait for
the next window, or keep using the token you already have (valid 3600 s).

## The 19 requests

| Folder | Requests |
|---|---|
| Auth & session | Login, Session, Logout |
| Dashboard | Dashboard KPIs |
| Tenants / salons | List, Create, Update, Change status, Resend invitation |
| Users / audit / reports / settings | List users, Audit, Reports, Read settings, Update settings |
| Billing — plans & subscriptions | List plans, Create plan, Update plan, List subscriptions, Assign subscription |

This is the **current** surface. New admin routes (categories, offers, etc.)
from S09-02/S09-03 will be added here once those branches land.
