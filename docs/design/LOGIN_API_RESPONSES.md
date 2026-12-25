# Sign-in responses: plan

How `POST /api/v1/auth/login` answers, what the sign-in pages do with it today, and what they
should do. Covers all three portals, which share the one endpoint: customer (`/login`),
salon owner (`/partner/login`), stylist (`/stylist/login`), super admin (`/<entry>`).

Written 2026-12-25. Plan only: no code changed.

---

## 0. The finding that shapes this plan

**The API's JSON is already correct and consistent. The sign-in pages throw it away.**

Every error from this backend has one shape, set in `backend/app/core/errors.py`:

```json
{"error": {"code": "rate_limited", "message": "Too many requests", "request_id": "73725978..."}}
```

and a 429 already carries a `Retry-After` header in seconds (`backend/app/core/rate_limit.py:124`).

But `frontend/apps/admin/lib/actions.ts` does:

```ts
if(!response.ok)return 'That did not work. …'
```

It never reads the body, never reads `Retry-After`, and never distinguishes 429 from 401. So a
locked-out operator is told to check their password, which is wrong and wastes their time. The
web app's sign-in does the same.

**So most of the work is in the frontend, not the API.** That is good news: no migration, no
contract change, no other agent blocked.

---

## 1. What the endpoint returns today

Verified live against the running backend on 2026-12-25.

| Outcome | Status | Body | Headers |
| --- | --- | --- | --- |
| Success | 200 | `{"access_token": "<43 chars>", "expires_in": 3600}` | — |
| Wrong password | 401 | `{"error":{"code":"unauthorized","message":"Authentication failed","request_id":"…"}}` | `WWW-Authenticate: Bearer` |
| Wrong or expired OTP | 401 | identical to the above | `WWW-Authenticate: Bearer` |
| Unknown email | 401 | identical to the above | `WWW-Authenticate: Bearer` |
| Account not active | 401 | identical to the above | `WWW-Authenticate: Bearer` |
| Too many attempts | 429 | `{"error":{"code":"rate_limited","message":"Too many requests","request_id":"…"}}` | `Retry-After: <seconds>` |
| Malformed body | 422 | `{"error":{"code":"validation_error",…}}` | — |
| Identity service down | 503 | `{"error":{"code":"unavailable",…}}` | — |

### Why every 401 is identical, and why it must stay that way

`backend/app/modules/identity/service.py` raises one `unauthorized()` for every credential
failure. That is deliberate and correct:

- Distinguishing "no such account" from "wrong password" lets a stranger enumerate who has an
  account — on this platform, which customers use which salon.
- Distinguishing "wrong password" from "wrong code" tells an attacker who already has the
  password that they now only need the second factor — and confirms the password was right.
- The service also hashes against `_DUMMY_TOTP_SECRET` for unknown accounts, so the response
  time does not leak existence either.
- The rate limiter counts *before* the password is checked and calls `give_back` on success,
  so counting does not leak either.

**This plan does not add 401 sub-codes.** Everything below works within the uniform 401.

---

## 2. What is wrong, from the operator's seat

| # | Problem | Consequence | Where |
| --- | --- | --- | --- |
| 1 | 429 is shown as a credentials error | Locked-out user retries, extending the lock, and doubts a correct password | `admin/lib/actions.ts`, web equivalent |
| 2 | `Retry-After` ignored | Nobody is told how long to wait, though the server says exactly | both |
| 3 | `request_id` discarded | A support report cannot be tied to a log line | both |
| 4 | 503 reads as a credentials error | An outage looks like user error | both |
| 5 | Raw RSC payload visible on failure | A no-JS or hydration-failed submit shows `0:{"a":"$@1"…}` | admin `[entry]` page |
| 6 | No sign that a code expires | The single commonest real cause is never named up front | all sign-in forms |

Problem 5 is the one the Product Owner actually saw. It is a different defect from 1–4: it is
what a server action looks like when the client never took over the response. Needs its own
check (see step 4).

---

## 3. Target: what each page shows

Status and `error.code` map to a message. Nothing here reveals whether an account exists: every
credential failure still yields one message.

| Status | `error.code` | Message shown | Extra |
| --- | --- | --- | --- |
| 429 | `rate_limited` | "Too many sign-in attempts. Try again in **N seconds**." | N from `Retry-After`; disable the button until then |
| 503 | `unavailable` | "Sign-in is temporarily unavailable. This is not a problem with your details — try again shortly." | — |
| 401 | `unauthorized` | "Email, password or code was not accepted. Codes last 30 seconds, so take a fresh one." | admin only mentions codes |
| 401 | `unauthorized` | "Email or password was not accepted." | customer/partner/stylist, no MFA |
| 422 | `validation_error` | "Check the details you entered." | should not happen; client validates first |
| 200 but bad token | — | "Sign-in could not be completed. Try again." | existing `Sign in unavailable.` |
| fetch threw | — | "Cannot reach the sign-in service. Check your connection." | existing |

**Always, under any failure:** `Reference: <request_id>` in small muted text, when the body
carried one. It is already generated per request and already logged. It is safe to show: it
identifies the request, not the account.

### What the sign-in form says before anything fails

Under the code field, for super admin only: "6 digits from your authenticator app. Each code
lasts 30 seconds." Problem 6 is cheaper to fix here than in any error message.

---

## 4. Steps

Each step leaves the portal working and is checkable by hand. No step needs a migration. Only
step 6 touches the backend.

### Step 1 — Read the error body in the admin sign-in · 1.5 h · frontend only

`frontend/apps/admin/lib/actions.ts`. Replace the single `if(!response.ok)` with a reader that
parses the body defensively and maps per the table in §3. The body must be treated as
untrusted: parse with a zod schema (`{error:{code:string,message:string,request_id?:string}}`),
cap `code` to `/^[a-z_]{1,40}$/`, and never render `error.message` from the server directly —
pick our own wording from `code`. A server message rendered as-is is an injection surface and
is written for developers, not operators.

Carry `request_id` back to the page as a separate field, not concatenated into the message.

**See it working:** attempt a sign-in with a deliberately wrong password 6 times in a minute at
`http://localhost:3001/<entry>`. Attempts 1–5 say the code/password was not accepted; the one
that trips the limiter says "Try again in N seconds" with a real number.

### Step 2 — Show the reference and style the states · 1 h · frontend only

`frontend/apps/admin/components/login-form.tsx`. The alert box already has error styling. Add
the muted `Reference:` line beneath it, and the helper line under the code field (§3).
Class names only — the production CSP is `style-src 'self'`.

**See it working:** any failed attempt shows a reference string; copying it and grepping the
API log finds that exact request.

### Step 3 — Disable the button while rate limited · 1 h · frontend only

When the answer is 429, the form knows the wait in seconds. Disable submit and count down.
A countdown stops the retry loop that extends the lock — this is the step that actually saves
the operator time.

**See it working:** trip the limiter; the button is greyed with "Try again in 38s" and
re-enables by itself.

### Step 4 — Make a no-JS submit render a page, not an RSC payload · 2 h · frontend only

Problem 5. Reproduce first: open the entry page, disable JavaScript, submit. If the raw
`0:{"a":…}` appears, the fix is to give the form a plain server-action endpoint path for the
no-JS case, or to accept no-JS as unsupported and render a `<noscript>` notice telling the
operator to enable JavaScript. Decide which after reproducing — do not guess.

**See it working:** with JavaScript off, the page either signs in or shows a readable message.
No JSON text is ever visible.

### Step 5 — Same treatment for the customer and partner sign-in · 2 h · frontend only

`frontend/apps/web/lib/actions.ts` has the same shape. Reuse the mapper from step 1 by moving
it to a shared module; `packages/ui` is the wrong home for it (it is server-side logic, not a
component) — put it in a small shared `lib` the two apps import, or duplicate it deliberately
and note why.

**See it working:** `http://localhost:3000/login` and `/partner/login` show the same accurate
messages and references.

### Step 6 — Backend: nothing to change for 401; one thing to confirm · 0.5 h · backend owner

No new 401 codes, for the reasons in §1. Two things to confirm with the backend owner:

- That `Retry-After` is present on **every** 429 from the login path, not only the account
  counter. §1 shows it on the one case tested; the other two counters are untested here.
- Whether 503 from a down identity service really reaches the client as `unavailable`, or is
  swallowed into a 401 somewhere.

### Step 7 — Document it · 0.5 h

Add the §1 table to `docs/API_CONTRACT.md` under the auth section, so the mobile app team is
not left to discover these shapes by experiment.

**Total: ~8.5 hours**, of which 7.5 is frontend and needs nobody else.

---

## 5. Explicitly not in this plan

- **Naming which factor failed.** §1 explains why. If the Product Owner wants it anyway, it
  must be a written decision with the enumeration risk recorded, like `docs/uploads/PUBLIC_FILES.md`.
- **Account lockout after N failures.** Rate limiting is not lockout. A real lockout policy is
  a product decision with a support cost (who unlocks, how).
- **Showing the server's own `message`.** Never rendered to a user; see step 1.

## 6. Unverified

- Whether `frontend/apps/web/lib/actions.ts` has the identical defect — strongly expected from
  the admin app's shape, but not read line by line for this plan.
- Whether the no-JS submit genuinely produces the raw payload, or whether the Product Owner
  copied it from the DevTools network tab. Step 4 begins by reproducing it.
- The exact per-counter `Retry-After` coverage, per step 6.
