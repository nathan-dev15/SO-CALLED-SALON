# Mobile session and rate-limit review — gaps B3 and B4

**Reviewer:** Rahul, independent Security and Code Quality Reviewer
**Date:** 2026-12-24
**Branch:** `docs/P9-mobile-session-security`, off `development` @ `f4e7ec1`
**Subject:** the React Native / Expo app calling `backend/app` **directly from the device**
**Decides:** gap **B3** (session lifetime) and gap **B4** (rate limiting) of
[`docs/MOBILE_API_MAPPING.md`](../MOBILE_API_MAPPING.md) (read from `origin/docs/P9-mobile-plan`)

Every line marked **FACT** was read in this worktree at the cited `file:line`. Every line
marked **JUDGEMENT** is my opinion and is open to argument. Paths are relative to the
repository root; backend paths are under `backend/`.

---

## 0. Summary for the Team Lead

| | Decision |
|---|---|
| **B3 — session** | **Option (b), amended.** Lengthen, but only for a **new `mobile` audience**, and only with a **server-side idle window**. Customer: **30 days absolute / 14 days idle**. Owner and stylist: **7 days absolute / 24 hours idle**. Super Admin: **unchanged, 3600 s / 15 min, web only.** The web's `app` audience stays at 3600 s. No refresh endpoint, no refresh token on the device. |
| **B4 — rate limiting** | **Limit by account and by email, which the code already does; restore the per-IP dimension only on a peer address the deployment has made trustworthy; never key a limit on a device identifier.** |
| **Blocking finding** | B4 as written in the mapping document **understates the problem**. Six of the eight per-IP limits are not "bucketed by peer IP" for a keyless caller — they are **skipped entirely**. See section 2.1. I will not sign off a device shipping against the keyless path as it stands. |
| **Sizing correction** | B3 is recorded as "Small". It is not. It needs a migration against a security constraint, two role-grant changes, an idle-touch write path, a write throttle, a purge job and a user-visible session list. Call it **Medium**. |

---

## 1. Decision 1 — gap B3, the session

### 1.1 What is true today

| # | FACT | Where |
|---|---|---|
| F1 | Sessions are opaque random tokens; only the hash is stored | `app/modules/identity/service.py:93`, `repository.py:111` |
| F2 | `SESSION_SECONDS = 3600`, absolute, applied at insert as `expires_at = clock_timestamp() + lifetime` | `service.py:40`, `repository.py:125` |
| F3 | There is no refresh route. `/auth/login`, `/auth/logout`, `/session` are the only session routes | `app/modules/identity/router.py:30,47,114` |
| F4 | `expires_in` is returned to the client as `SESSION_SECONDS` | `router.py:43` |
| F5 | Five live app sessions per account, one admin; the surplus is revoked at each sign-in | `service.py:41-42`, `repository.py:133-151` |
| F6 | A session is revocable at once, individually, per account and per membership | `repository.py:154-163, 222-228, 231-237` |
| F7 | Every request re-reads the session, the account's status, the platform-admin flag, the membership and the tenant; a revoked, expired, deactivated or demoted principal fails on the **next** request | `service.py:196-221`, `repository.py:76-98` |
| F8 | The session row **already has `last_seen_at`**, and an idle-window implementation **already exists** for the admin audience | `app/db/models/identity.py:119`, `repository.py:289-303` |
| F9 | `audience` is constrained in the database to `('app','admin')`, with `(role = 'SUPER_ADMIN') = (audience = 'admin')` and `audience <> 'admin' OR mfa_verified` | `migrations/versions/0002_identity_audit_outbox.py:106-109` |
| F10 | `salon_auth` may INSERT only `audience = 'app'`; `salon_platform` only `'admin'` | `migrations/versions/0002_identity_audit_outbox.py:271,274` |
| F11 | The web cookie is capped at `Math.min(expires_in, 3600)` in the browser | `frontend/apps/web/lib/actions.ts:23` |
| F12 | `LoginRequest` sets `extra="forbid"`: any new field the app sends is a 422 until the schema changes | `app/modules/identity/schemas.py:13` |
| F13 | The design record states the token choice as "Opaque random token with a server-side session. **No JWT, no refresh token**" | `docs/BACKEND_API_DESIGN.md:13` |
| F14 | The design record states "Lifetime 3600 s absolute… Idle timeout TBD (proposed 15 minutes for admin only)" | `docs/BACKEND_API_DESIGN.md:90` |
| F15 | `salon_worker` already holds `DELETE` on `identity.sessions WHERE expires_at <= clock_timestamp()`, but the cleanup worker **does not use it** — it releases holds and purges emails only | `migrations/versions/0002_identity_audit_outbox.py:250,277-278`; `app/jobs/cleanup_worker.py:34,66,85-94` |

### 1.2 The decision

**Deepak is right about the direction and wrong about the version.** Take option (b), with
three amendments that are not optional.

1. **A new audience, `mobile`.** Not a longer `app`. FACT F9 and F10 mean this is a
   migration — the CHECK constraint becomes `audience IN ('app','admin','mobile')` and
   `salon_auth`'s INSERT policy becomes `audience IN ('app','mobile')`. The two other
   constraints at `0002:107-109` must be kept **exactly as they are**: because
   `(role = 'SUPER_ADMIN') = (audience = 'admin')` already holds, a Super Admin mobile
   session becomes impossible for free, enforced by the database and not by a code path
   anyone can forget. Do not loosen it while editing the file next to it.
2. **A server-side idle window**, written on the session row, using the machinery that
   exists (F8). An absolute cap alone is what makes a bare constant bump unacceptable: it
   hands an attacker the full remaining lifetime whether or not the real user ever came
   back.
3. **A session list the user can see and revoke from.** Without it, lengthening is a
   security regression; with it, it is a trade. This is the condition on which my approval
   rests, and it is a product deliverable, not a backend nicety.

**Numbers.** These are the values I am willing to approve; the Product Owner ratifies them
(section 3).

| Audience and role | Absolute | Idle | Unchanged? |
|---|---|---|---|
| `app` — the web, all roles | **3600 s** | none | Yes, unchanged. Not negotiable. |
| `admin` — Super Admin | **3600 s** | 15 min | Yes, unchanged. Web only. |
| `mobile` — `CUSTOMER` | **2 592 000 s (30 days)** | **1 209 600 s (14 days)** | New |
| `mobile` — `TENANT_ADMIN`, `STYLIST` | **604 800 s (7 days)** | **86 400 s (24 hours)** | New |
| `mobile` — `SUPER_ADMIN` | **refused** | — | No mobile admin session, ever |

**JUDGEMENT — why staff are tighter than customers.** A customer's stolen session exposes
one person's own bookings and profile. An owner's or stylist's stolen session exposes other
people: `GET /api/v1/partner/customers` returns every customer's name, e-mail, appointment
count and last appointment (mapping document section 2), which D-020 in
`docs/DECISION_LOG.md` deliberately permits, and
`PATCH /partner/appointments/{id}/status` can mark other people's appointments completed or
no-show. A lost staff phone is a tenant-wide exposure. One day of idle tolerance covers a
weekend shift pattern; two weeks does not need to.

### 1.3 Why not (a), the refresh endpoint

**JUDGEMENT.** Rotation with reuse detection is a good design — for a *bearer* token the
server cannot revoke. That is not this system. F6 and F7 mean theft is already recoverable
in one request, so the only thing rotation adds here is **detection**: the attacker's use of
a rotated token collides with the real client's next use, and the family is burned. That
same detection can be had for far less by writing `last_seen_at` on every request (F8,
already implemented for admin) and showing the user a session list — "signed in on an
Android device, Chennai, 4 hours ago" is detection a human acts on, and it needs no second
credential class.

What (a) *costs* that (b′) does not:

- A second credential type on a device, long-lived by definition, which is precisely the
  thing Deepak is right to want to avoid.
- A new endpoint that must accept a secret from an unauthenticated caller, i.e. a new
  pre-auth attack surface, needing its own rate limit — and section 2 of this document is
  about the fact that the pre-auth rate limits do not currently work for a device.
- Reuse-detection state, family identifiers, and a race between a client retrying a
  refresh over flaky mobile signal and the server treating that retry as theft. A phone on
  a train produces that race routinely; a false positive logs out a legitimate user and
  teaches the team to soften the detection until it means nothing.
- It contradicts design record A1 (F13). Overriding a recorded architecture decision is the
  Product Owner's call, not mine and not the mobile lead's.
- **A concrete collision with F5:** a refresh that issues a new session row and calls
  `revoke_older_sessions(keep=5)` (`repository.py:133-151`) would churn the five-session
  budget. A phone refreshing every 30 minutes evicts the user's web and tablet sessions
  within hours. Anyone implementing (a) must keep the same row, which is to say: implement
  (b′) and call it a refresh.

**If the Product Owner overrules me and wants (a) anyway:** rotation on every use, reuse
detection with whole-family revocation, an idle window and an absolute cap are all
**mandatory**, not a subset. A refresh token without reuse detection is strictly worse than
a 30-day session, because it is a long-lived credential whose theft is undetectable.

### 1.4 Why not (c), hourly re-authentication

**JUDGEMENT.** (c) is the only option that is better than today, and it is still wrong.
Passwords here are 12–128 characters, Argon2id (`docs/BACKEND_API_DESIGN.md:87`). Typing
one on a phone keypad every hour, while a **120-second** booking hold is running (mapping
document section 2; hold is fixed at 120 s), means a 401 mid-flow loses the slot. The
predictable user response is to keep the password in the phone's clipboard manager or
password-reuse it down to something short enough to retype. (c) does not buy the hour of
safety it appears to buy; it spends it on weaker passwords. I am not willing to approve it
as a release posture.

### 1.5 What the attacker gains and loses

| | Attacker with a stolen **token** | Attacker with a stolen **unlocked phone** | Defender |
|---|---|---|---|
| **Today (3600 s)** | ≤ 1 hour, then nothing | ≤ 1 hour | Nothing to do |
| **(a) refresh pair** | Indefinite, until the real client's next refresh collides — then burned, and the collision is a **signal** | Indefinite; a phone that refreshes for itself never collides | Rotation detects remote theft; it does not detect a stolen device at all |
| **(b) bare constant** | The full new lifetime, with no activity required and nothing the user can see | The full new lifetime | Only manual revocation, and the user has no reason to ask for it |
| **(b′) decided** | Up to 14 days of **continued** use; silent for more than 14 days and it dies by itself; capped at 30 | Up to 14 days, visible in the session list as a device the user does not recognise | Revoke in one request (F6); the next request fails (F7); `last_seen_at` shows the theft |
| **(c) hourly** | ≤ 1 hour | ≤ 1 hour, and they have the phone, so they can watch the user retype the password | Nothing to do; weaker passwords platform-wide |

**The honest cost of my decision, stated plainly:** a customer token stolen today is useful
for one hour. After this change it is useful for up to fourteen days of continued use.
I am accepting that, and I am accepting it *only* because the token is server-side,
revocable in one request, re-validated against account status on every single request, and
— once the session list ships — visible to the person it belongs to. Remove any one of
those four and the decision is wrong.

### 1.6 What must be implemented (Vikram)

1. **Migration.** `audience IN ('app','admin','mobile')`; `salon_auth` INSERT policy
   `audience IN ('app','mobile')`. Keep `0002:107-109` byte-for-byte in meaning.
2. **Login must be able to say it is a phone.** F12: `LoginRequest` forbids extra fields, so
   this is a schema change. Prefer a header (`X-Client-Kind: mobile`) over a body field —
   it keeps the sign-in contract identical for web and mobile. Whichever is chosen, the
   **server** picks the lifetime from `(audience, role)`; a lifetime the client asks for is
   never honoured.
3. **Lifetime table in one place**, next to `SESSION_SECONDS` (`service.py:40`), as named
   constants per `(audience, role)`. No magic numbers at the call site in
   `_sign_in_app` (`service.py:134`).
4. **Idle window for `mobile`**, modelled on `touch_admin_session`
   (`repository.py:289-303`) — refuse the request when
   `coalesce(last_seen_at, created_at) <= now() - idle`.
5. **Throttle the touch.** `touch_admin_session` writes on every request. Admin traffic is
   one session per account; a customer is allowed 300 reads a minute
   (`app/core/rate_limit.py:44`), which would be 300 UPDATEs a minute on one row, each its
   own hot row with its own lock. Write `last_seen_at` only when it is already older than
   **300 s**. This is a real contention defect waiting to be copied, not a nicety.
6. **Purge expired sessions** in `app/jobs/cleanup_worker.py`. The grant already exists and
   is already scoped to expired rows (F15); the job simply never used it. At 3600 s this was
   cosmetic. At 30 days it is not.
7. **Session list and revoke**: `GET /api/v1/sessions` (own sessions only: created,
   last seen, a device label, current-or-not) and `DELETE /api/v1/sessions/{id}`, plus
   "sign out everywhere" over the existing `revoke_all_sessions`
   (`repository.py:222-228`). Approval is conditional on this.
8. **Note, found by reading, not proven by execution.** `("identity.sessions",
   "salon_auth", "UPDATE", "true", "true")` at
   `migrations/versions/0002_identity_audit_outbox.py:272` lets the `salon_auth` role update
   **any** session row, admin rows included, while `salon_platform` is correctly fenced to
   `audience = 'admin'` (line 275). This is pre-existing and not caused by mobile, but items
   4–6 all add new `UPDATE` paths on this table under `salon_auth`. Write every one of them
   with an explicit `audience` predicate so a future bug cannot extend or touch an admin
   session. Tightening the policy itself is a separate change; I am raising it, not
   bundling it.

### 1.7 What must be tested

- A `mobile` customer session is live at 29 days and refused at 31 (clock injected — the
  service already takes a `clock` callable, `service.py:74`).
- A `mobile` session untouched for 15 days is refused even though its absolute cap has not
  passed; one touched daily survives to the absolute cap and is then refused.
- A `mobile` staff session dies at 25 hours idle and at 8 days absolute.
- **An `app` (web) session still expires at exactly 3600 s.** This is the regression test
  that proves the web was not lengthened by accident.
- `audience = 'mobile'` with `role = 'SUPER_ADMIN'` is rejected **by the database**, not
  only by the application — assert the constraint violation directly.
- `salon_auth` still cannot INSERT `audience = 'admin'`; `salon_platform` still cannot
  INSERT or UPDATE a non-admin row.
- Revocation beats lifetime: revoke a 30-day session, next request is 401 (F6, F7).
- Deactivating the account kills a live mobile session on the next request (F7).
- `last_seen_at` is written once, not 300 times, across 300 reads inside the throttle
  window.
- The purge job deletes expired sessions and **not** live ones.
- Existing suites that must stay green: `tests/integration/test_sign_in.py`,
  `test_super_admin.py`, `test_tenant_isolation.py`, `test_cleanup_worker.py`,
  `tests/unit/test_access.py`, `tests/unit/test_api_contract.py`.

### 1.8 What I am not willing to accept (B3)

1. A long-lived **refresh token on the device** — option (a) as written — unless the
   Product Owner overrules A1 in writing *and* rotation, reuse detection, family
   revocation, an idle window and an absolute cap all ship together.
2. A **JWT** or any access token the server cannot revoke in one request. It would destroy
   F7, which is the property the whole access model rests on.
3. **Option (b) exactly as Deepak wrote it** — a lengthened constant with no idle window and
   no session list. Same credential, several hundred times the exposure, nothing added on
   the defensive side.
4. **Reusing `audience = 'app'`** for mobile. F11 means the browser's own cookie would still
   expire at 3600 s while the server-side token stayed valid for weeks — a token lifted from
   a log, a proxy or the Next.js server would outlive the browser session that created it,
   invisibly.
5. **Any mobile session for `SUPER_ADMIN`**, at any lifetime, with any MFA arrangement.
6. **Any lifetime extension for the `admin` audience.** 3600 s absolute and 15 min idle
   stand.
7. **A client-chosen lifetime.** The server decides from `(audience, role)`.
8. **The token stored anywhere but the OS keystore** — iOS Keychain, or Android Keystore via
   an encrypted store. Not `AsyncStorage`, not Redux persisted to disk, not a file, not a
   logged header. A 30-day token in `AsyncStorage` is a 30-day token in any backup of the
   device. This is a mobile-side condition of the decision and it belongs in Deepak's shell
   this week.

---

## 2. Decision 2 — gap B4, rate limiting an untrusted device

### 2.1 What is true today — and the mapping document is wrong about it

| # | FACT | Where |
|---|---|---|
| G1 | A caller is "known" only when the supplied key matches `bff_key_web` or `bff_key_admin` by constant-time compare | `app/core/caller.py:46-50` |
| G2 | **`client_ip` is populated only when a key matched**: `client_ip=parse_ip(supplied_ip) if app else None`. A keyless caller has `client_ip = None` and `peer_ip` set | `app/core/caller.py:53-54` |
| G3 | `peer_ip` is `request.client.host`, the immediate TCP peer | `app/api/services.py:144` |
| G4 | **Uvicorn runs with no `--proxy-headers` and no `--forwarded-allow-ips`**, and nothing in `app/` reads `X-Forwarded-For` | `backend/Dockerfile:12`; no match for `proxy_headers`/`X-Forwarded` under `backend/app/` |
| G5 | Authenticated requests are already limited **per account**: 300 reads and 60 writes a minute, keyed on `str(principal.user_id)` | `app/api/access.py:39-40`, `app/core/rate_limit.py:44-45` |
| G6 | Booking limits are also per account: availability 60/min, hold 10/min, mutate 20/min | `app/modules/booking/router.py:59,79,103,121,138`, `rate_limit.py:51-53` |
| G7 | Account closure is per account, 5 per 15 min | `app/modules/account/service.py:84`, `rate_limit.py:38` |
| G8 | Per-account and per-e-mail pre-auth limits exist and do **not** depend on the caller's key: login 20/15 min per account, admin login 5/15 min, forgot 3/h per e-mail, registration 3/h per e-mail and 100/h overall, resend 3/h per e-mail | `rate_limit.py:33-34,62,69-71`; `service.py:90` |
| **G9** | **Six per-IP limits are skipped entirely for a keyless caller**, because each is guarded by `if caller.client_ip:` — `LOGIN_ACCOUNT_AND_IP` and `LOGIN_IP`, `FORGOT_IP`, `RESET_IP`, `ACCEPT_IP`, `PUBLIC_IP` | `service.py:87-89`; `password_reset.py:38,61-62`; `invitations.py:77-78`; `app/modules/salons/public.py:32-34` |
| **G10** | **Three limits fall back to the peer address**, or to the literal string `"unknown"` — registration 5/h, verify 10/h, resend 10/h | `app/modules/customer/service.py:68,108,127` |
| G11 | A failed authentication is counted against **nothing**: `ACCOUNT_READS` is counted after `authenticate()` succeeds, because the key is the principal that only exists on success | `app/api/access.py:38-40` |
| G12 | `parse_ip` returns the exact address, IPv6 included — no prefix grouping | `app/core/caller.py:27-33` |
| G13 | Limit keys are HMACs, so the table holds no address or e-mail; a window boundary can pass up to twice a limit | `rate_limit.py:1-6,108-110` |
| G14 | The design record calls all limit numbers "proposed and configurable" and still recommends "a gateway limit in front of the API… (deployment TBD)" | `docs/BACKEND_API_DESIGN.md:305,324` |

**The correction.** `docs/MOBILE_API_MAPPING.md:36` and gap B4 say the limiter "buckets by
peer IP rather than by the forwarded client IP" and that "everyone behind one mobile
carrier's NAT shares a bucket". By G9 that is not what happens on the endpoints that matter
most. For a keyless caller:

- **Login has no per-IP limit at all.** Not a shared one — none. Only `LOGIN_ACCOUNT`
  (20 per 15 min per e-mail) applies. Credential stuffing spread across 10 000 accounts from
  one address is unmetered by address.
- Forgot-password, reset, invitation-accept and the public salon listing have no per-IP
  limit either.
- Where the peer address *is* used (G10), G4 means it is the **reverse proxy's** address, so
  every mobile user in the world lands in **one** bucket. `REGISTRATION_IP` is 5 per hour:
  that is five customer sign-ups an hour for the entire app, and `"unknown"` when there is
  no peer at all. That is not a weak control, it is a self-inflicted outage.

So B4 is both **less protected** and **more fragile** than recorded. It is correctly sized
"Small" in code terms and it is a **release blocker** in risk terms.

### 2.2 The decision

**Limit by what the server can verify. In order:**

1. **Post-authentication: change nothing. Limit per account.** G5–G7 already do this,
   keyed on the account, and the account is the strongest identity the server has. A device
   identifier would add nothing here except a way to get it wrong.
2. **Pre-authentication: per account and per e-mail stay the backstop** (G8). They are
   unaffected by NAT, by key presence and by anything the client sends, and they are what
   actually stops an attack aimed at a *person*.
3. **Restore the per-IP dimension by making the peer address trustworthy — not by trusting
   the device.** Run uvicorn with `--proxy-headers --forwarded-allow-ips=<the proxy's own
   address, never `*`>`, so `request.client.host` (G3) becomes the real client, then let
   `identify()` populate a per-caller address for keyless callers from the **peer**
   address — never from the caller's own `X-Client-IP`. Keep the two separate in `Caller`
   so the distinction between "a browser address a trusted server vouched for" and "whoever
   connected" stays visible in the type.
4. **Loosen the per-IP numbers for keyless callers**, because they genuinely do share
   carrier NAT. A per-IP limit for an untrusted caller is a coarse abuse bucket, not a
   precise control; the per-account and per-e-mail limits are the precise ones.

| Limit | BFF caller (today) | Keyless caller (proposed) |
|---|---|---|
| `login.ip` | 30 / 15 min | **300 / 15 min** |
| `login.account_ip` | 5 / 15 min | **5 / 15 min**, unchanged — it is keyed on account *and* address, so NAT cannot make it fire for an innocent user |
| `registration.ip` | 5 / h | **60 / h** |
| `verify.ip`, `reset.ip`, `accept.ip` | 10 / h | **60 / h** |
| `forgot.ip` | 10 / h | **60 / h** |
| `public.ip` | 120 / min | **600 / min** |
| **new** `auth.failed_ip` | — | **60 / 15 min** (see G11) |

5. **Bucket IPv6 by the /64 prefix, not the exact address** (G12). A mobile client is
   routinely handed a whole /64; an attacker rotates inside it for free, so a limit on the
   full 128-bit address is decorative for exactly the callers this decision is about.
6. **Add a per-address limit on *failed* authentication** (G11). Today an untrusted device
   can hammer `GET /session` with guessed tokens and each attempt costs a token hash and a
   database transaction while being counted against nothing at all. The token is 256 random
   bits (`docs/BACKEND_API_DESIGN.md:88`), so this will not *succeed* — it is an unmetered
   load amplifier, not a guessing risk. Count it in the 401 path of `current_principal`
   (`app/api/access.py:32-41`).

### 2.3 What each candidate lets an attacker do

| Bucket | Verdict | What the attacker gets |
|---|---|---|
| **Per account** | **Chosen**, post-auth | Held to one account's budget (G5–G7). They can burn the victim's own budget with a stolen token — a self-denial of one account, strictly less harmful than holding the token at all. Accepted. |
| **Per e-mail** | **Chosen**, pre-auth | Held to 20 login attempts per 15 min against any one person (G8) no matter how many addresses they come from. This is the control that matters for a targeted attack. |
| **Per session** | **Rejected** | Strictly weaker than per-account. Five live sessions per account (F5) means five full budgets, and an attacker who has the password simply signs in five times to get them. It limits nothing an account limit does not already limit, and it limits it five times more loosely. |
| **Per device identifier** | **Rejected** | Two failures, either of which is fatal. **(i)** It is a string the client chooses, so the attacker regenerates it per request and the limit is decorative — worse than no limit, because it looks like one on the dashboard. **(ii)** Far worse: it is *attributable*. An attacker who learns or guesses a victim's identifier can deliberately fill that bucket and 429 the victim out of the app. Keying a limit on attacker-controlled input turns a rate limit into a targeted denial-of-service weapon. |
| **Trusted peer IP** | **Chosen**, pre-auth, loosened | The only control that binds an attacker with **no account and no valid e-mail** — credential stuffing across thousands of accounts, mass registration, link scanning. Costs: CGNAT false positives, which the loosened numbers above are sized for, and a dependency on the deployment actually setting G4 correctly. |

### 2.4 What the app must send

**For security: nothing new.** `Authorization: Bearer <token>` is the whole contract
(`app/api/access.py:24-30`). No key, no device identifier, no client address. If a build
of the app cannot be rate-limited without sending something, the limit is in the wrong
place.

**If product wants the session list (section 1.6 item 7) or push (gap B7), then exactly
this, and Deepak can build it into the shell this week:**

Header `X-Device-Id`.

**It must be:**
- A **UUIDv4 the app generates itself on first launch**, from a cryptographic random
  source.
- Stored in the **OS keystore** alongside the token — iOS Keychain, Android
  Keystore-backed encrypted storage.
- **Opaque and per-install**: regenerated on reinstall, and on sign-out of the last account
  on the device.
- Constrained on the wire: **at most 64 characters**, matching `^[A-Za-z0-9-]{36,64}$`,
  **validated server-side before it reaches SQL, a log line or a response**. It is untrusted
  input from an untrusted device and it must be treated as such.
- Sent **only on authenticated requests.** Never on `/auth/login`,
  `/auth/password/forgot`, `/auth/password/reset`, `/customer/register`,
  `/auth/email/verify`, `/auth/email/resend`, `/auth/invitations/accept` or
  `/public/salons`. On a pre-auth endpoint it has no legitimate consumer and would only
  become one.

**It must not be:**
- IDFV, IDFA, the Android advertising ID, `ANDROID_ID`, IMEI, MAC address, serial number,
  or anything else assigned by the hardware or the platform.
- Derived from the phone number, the e-mail, the account id, the push token, or any hash of
  them — a hash of an identifier is still that identifier.
- Shared between apps, between users of the same device, or stable across a reinstall.
- **Present in any rate-limit key**, in any bucket, pre- or post-auth. See 2.3.
- Part of any authorization decision. It never influences what a principal may do.
- Written to `audit_events.source_ip`, which is a PostgreSQL `INET`
  (`app/db/models/audit.py:29`). A device identifier is not an address and does not belong
  in that column, or in any other column that is documented as holding one.
- Treated as a second factor, a trusted-device marker, or any kind of credential.

`X-App-Version` and a plain `User-Agent` are welcome for diagnostics. Neither is a security
control and neither may gate anything.

### 2.5 What must be implemented (Vikram)

1. Set `--proxy-headers --forwarded-allow-ips=<the proxy's address>` in the deployment
   (`backend/Dockerfile:12` and whatever runs it in the cloud). **This must land before, or
   with, the keyless change — not after.** Populating a per-caller address from the peer
   while G4 still holds would key every mobile user to the proxy's own address, which is the
   single shared bucket described in 2.1.
2. In `app/core/caller.py`, give `Caller` a resolvable per-caller address for keyless
   callers taken from `peer_ip` only, keeping `client_ip` meaning "vouched for by a trusted
   server" exactly as it does now (G2). The six call sites at G9 then stop silently
   skipping.
3. Two sets of numbers, selected by whether a key matched — the table in 2.2. Put them in
   `app/core/rate_limit.py` next to the existing constants, with the reason in a comment, as
   that file already does.
4. Normalise IPv6 to its /64 before it becomes a limit subject (G12). `parse_ip` is the
   right place; the audit `source_ip` must keep the **full** address — truncating an audit
   record to help a rate limiter would be its own defect.
5. Add `auth.failed_ip` and count it in the 401 path of `current_principal`
   (`app/api/access.py:32-41`).
6. Leave `rate_limit.py:112-126` alone. The narrowest-limit-first ordering and the
   give-back-on-success pattern are correct and are load-bearing.

### 2.6 What must be tested

- **The regression that matters:** a keyless request now counts against a per-IP limit on
  login, forgot, reset, accept and the public listing. Each of the five, separately. These
  are the five that silently do nothing today (G9).
- A BFF caller still has its `X-Client-IP` honoured and its original tight numbers applied —
  the web must not be loosened by this change.
- A keyless caller's `X-Client-IP` is **ignored**: send a forged one, assert the bucket
  follows the peer address and not the header. Assert it twice — once with a plausible
  address, once with a syntactically valid address belonging to someone else.
- Two IPv6 clients inside one /64 share a bucket; two in different /64s do not.
- `registration.ip` does not fire for the 6th sign-up of the hour across the whole app — the
  G10 self-DoS, as an explicit test with a name that says so.
- 61 failed authentications from one address in 15 minutes gets a 429 with `Retry-After`;
  61 *successful* ones do not.
- A device identifier, if one is implemented, **changes no limit**: send 200 requests with
  200 different `X-Device-Id` values from one account and assert the account limit still
  fires at its own number. This is the test that keeps 2.3's rejection true a year from now.
- `X-Device-Id` of 65 characters, of non-matching charset, and containing SQL and newline
  payloads: rejected or ignored, never stored, never logged unescaped.
- `tests/integration/test_rate_limits.py` and `test_booking_rate_limits.py` stay green.

### 2.7 What I am not willing to accept (B4)

1. **A BFF key in the mobile bundle — of either app, and under no circumstances the admin
   key.** This is the most tempting wrong answer available here and it is the worst. By G2,
   a matched key makes the server trust the caller's **own** `X-Client-IP` header, so a key
   extracted from a shipped app lets anyone forge a fresh client address per request and
   defeat **every** per-IP limit in the system at once — including the web's. A leaked
   `bff_key_admin` additionally reopens the Super Admin sign-in gate at
   `app/modules/identity/service.py:106`. Not negotiable, not behind obfuscation, not "just
   for the beta".
2. **Trusting `X-Client-IP` from any caller that did not present a key.**
3. **A device identifier in a rate-limit key**, in an authorization decision, or in the
   audit address column (2.4).
4. **`--forwarded-allow-ips=*`**, or any configuration that accepts forwarded headers from
   an arbitrary peer. That is the same forgery as item 1 by another route.
5. **Shipping the app against the keyless path as it stands.** With login, forgot, reset,
   accept and the public listing carrying no per-IP limit (G9), failed authentication
   counted against nothing (G11), and registration collapsed into one global bucket (G10),
   exposing this API to the open internet is a High-severity finding, and my mandate says a
   release does not pass with one open. Items 1–2 of 2.5 are the minimum that closes it.
6. **Relying on a gateway that does not exist yet.** G14 records the gateway as "deployment
   TBD". A limit nobody has deployed is not a control, and the application-level limits must
   stand on their own.

---

## 3. What I cannot decide — for the Product Owner

| # | Question | Why it is not mine |
|---|---|---|
| **P1** | **Ratify the lifetimes** — 30 days / 14 days for a customer, 7 days / 24 hours for staff. | How long a lost phone may stay signed in is a business risk acceptance, not a technical fact. `docs/BACKEND_API_DESIGN.md:305` records every such number as "proposed and configurable", and `:90` leaves the idle timeout explicitly TBD. I have given the values I will approve and the reasoning; the acceptance is the owner's signature, and it belongs in `docs/DECISION_LOG.md` next to D-018 and D-020. |
| **P2** | **Overrule design record A1** (`:13`, "No JWT, no refresh token") — only if a refresh endpoint is wanted despite section 1.3. | Overriding a recorded architecture decision is the owner's call. My answer without an override is no. |
| **P3** | **Is the API becoming internet-facing, and is a gateway or WAF going in front of it?** | This changes how much the application-level per-IP numbers in 2.2 have to carry, and G14 leaves it as "deployment TBD". It is an ops and budget decision. My numbers assume **no** gateway, because that is the state of the repository. |
| **P4** | **Must resuming a long-lived mobile session require biometric re-authentication**, and must a staff phone re-authenticate daily regardless of use? | A product and usability trade. Both would materially reduce the cost I accept in 1.5, and I would welcome either, but neither is a decision a reviewer imposes. |
| **P5** | **Is a user-visible session list in scope for mobile v1?** | Section 1.2 makes it a condition of my approval of the lengthened lifetime. If product will not fund it, the lifetime decision goes back to option (c) and the phone re-authenticates every hour. That is the actual choice; it should be made knowingly rather than discovered at the end of the phase. |

---

## 4. Verdict

**B3 — approved as amended** (section 1.2), conditional on the session list (1.6 item 7) and
on the lifetimes being ratified by the Product Owner (P1).

**B4 — not approved as it stands.** Items 1 and 2 of 2.5 are a release blocker for any
internet-facing device build; the remainder of 2.5 follows in the same change. The mapping
document's description of B4 should be corrected to match section 2.1 — it understates the
exposure, and it is the document the rest of the phase is being planned against.

Both decisions were reached by reading the code cited above. Nothing here was proven by
execution; the tests named in 1.7 and 2.6 are how they get proven, and I will review the
results rather than the intent.

— Rahul
