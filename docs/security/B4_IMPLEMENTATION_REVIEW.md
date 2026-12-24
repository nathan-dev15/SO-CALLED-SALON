# B4 implementation review — rate-limit hardening

**Reviewer:** Rahul, independent Security and Code Quality Reviewer
**Date:** 2026-12-25
**Subject:** `origin/feat/P9-rate-limit-hardening` (head `bf90184`, off `development`), Vikram's
implementation of gap **B4 only** (section 2 of `docs/security/MOBILE_SESSION_REVIEW.md`).
**Method:** read-only. `git diff origin/development origin/feat/P9-rate-limit-hardening`,
plus the full post-change `caller.py` and `rate_limit.py`, the identity call sites, and the
integration `conftest.py`. Nothing proven by execution (no PostgreSQL here); see item D.

**Verdict: CHANGES-REQUIRED.** One blocking defect (ruling B), one required test (item D).
Everything else passes and matches section 2.

---

## 1. Checks against section 2

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | uvicorn `--proxy-headers --forwarded-allow-ips` from `FORWARDED_ALLOW_IPS`, default loopback (`127.0.0.1,::1`), never `*` | **PASS** | `Dockerfile` CMD uses `--proxy-headers --forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-127.0.0.1,::1}"`; `.env.example` and `RELEASE_CONFIG.md` §3.7 say gateway-only, never `*`, loopback when unset |
| 1a | Keyless caller cannot get its claimed `X-Client-IP` trusted | **PASS** | `identify()`: `client_ip = parse_ip(supplied_ip) if app else None`. No key → `client_ip = None`. `Caller.limit_ip` returns `rate_limit_subject(self.client_ip if self.app else self.peer_ip)` → keyless uses the **peer**, never the forged header. Unit-tested twice (plausible + valid-belonging-to-another) |
| 1b | Absent/forged forwarded header falls back to peer, not a free pass | **PASS** | Falls back to `peer_ip`; per-account/per-email backstops still fire. A total skip happens only when there is no parseable peer at all (never true behind the gateway) |
| 2 | Keyless numbers: login.ip 300/15m; registration/verify/reset/accept/forgot 60/h; public.ip 600/min; tight BFF numbers unchanged; per-account/per-email backstops intact; failed auth counted (`auth.failed_ip` 60/15m) | **PASS** | `rate_limit.py`: `LOGIN_IP_KEYLESS 300`, the five `*_IP_KEYLESS 60/h`, `PUBLIC_IP_KEYLESS 600/60`, `AUTH_FAILED_IP 60/_QUARTER_HOUR`. Tight twins (30/10/10/10/5/10/120) and `LOGIN_ACCOUNT 20`/`*_EMAIL 3`/`REGISTRATION_ALL 100`/`LOGIN_ACCOUNT_AND_IP 5` all unchanged. Failure counted in the 401 path of `current_principal` (`access.py`), keyless only (`not caller.trusted and caller.limit_ip`) |
| 3 | IPv6 bucketed to /64 | **PASS** | `rate_limit_subject()` maps IPv6 → `/64` network, IPv4 unchanged; `source_ip` (audit) keeps the **full** address. Unit-tested |
| 4 | B3 untouched (no session lifetime, token or migration change); identity files touch only rate-limit call sites | **PASS (confirmed independently)** | No `migrations/`, no `identity/service.py` lifetime constants, no `repository.py`/models in the diff. In the identity files the only changes are rate-limit call sites: `service.py` (login), `invitations.py` (accept), `password_reset.py` (forgot/reset), `access.py` (failed-auth count). **Scope note below.** |

**Scope note (not blocking, for Arjun):** the diff also **removes** `GET /public/salons/{salon_id}`
and all public-list pagination (`optional_page`, the `page()`/`salon()` methods,
`core/paging.optional_page`, the `X-Next-Cursor` contract, and the matching tests/`API_CONTRACT.md`).
That is unrelated to B4 rate limiting. It is not a security regression (it reduces attack
surface and the default caller still gets the whole cached list), but it is product-behaviour
change riding in a security-gate branch and should ideally be a separate PR. Arjun's statement
("only rate-limit call sites in the **identity** files") is accurate; this change is in the
salons module, not identity.

---

## 2. Ruling A — `resend.ip`

**CONFIRMED.** My section 2.2 table omitted `resend.ip`, but G10 explicitly groups resend with
registration and verify (the peer-fallback group), and resend already shared verify's tight
number (both 10/h). Loosening `RESEND_IP_KEYLESS` to 60/h to match the verify group is the
correct reading of my own spec and avoids a carrier-NAT self-DoS on legitimate resends. The
omission was a gap in my document, not in Vikram's implementation. Vikram correctly flagged it
rather than making it silently. **No change required.** I will patch the 2.2 table to list
`resend.ip` at 60/h keyless.

## 3. Ruling B — shared counter name

**NOT ACCEPTABLE. CHANGES-REQUIRED: the keyless limits must use a distinct counter namespace.**

The counter key is `key_hash = HMAC(f"{limit.name}\0{subject}")` (`rate_limit.py`); the
`maximum` is **not** part of the key. So `LOGIN_IP` (name `login.ip`, max 30) and
`LOGIN_IP_KEYLESS` (name `login.ip`, max 300) write to the **same counter row** whenever the
subject is equal — and the subjects *do* coincide in the realistic case: a web browser user
whose BFF-vouched `client_ip` equals a keyless mobile user's `peer_ip` because both sit behind
one CGNAT public address.

The harm is one-directional. Keyless traffic (allowed up to 300) accumulates in the shared row;
the web request is then judged against **30**. So up-to-300 keyless attempts from a CGNAT can
push the shared counter past 30 and **429 a trusted web user who made almost no requests** —
including on `login.ip`, i.e. locking web users out of sign-in. Web traffic (≤30) can never
exhaust the keyless 300, so sharing only ever harms the trusted path and helps no one.

This defeats the whole point of the two-number design and of keeping `client_ip` (vouched) and
`peer_ip` (untrusted) distinct in the type: the loosened untrusted population ends up eating the
tight trusted population's allowance. A single shared per-IP cap would be one limit with one
number; two numbers require two buckets. **Fix:** give every `*_KEYLESS` limit a distinct name
(e.g. `login.ip.keyless`, `public.ip.keyless`, …) so keyless and vouched traffic can never share
a counter row. Trivial change; update the three `test_rate_limit_hardening.py` assertions that
look limits up by name.

---

## 4. Item D — must a DB-backed test run before merge?

**Yes.** Vikram's reasoning *holds factually*: `conftest.caller_headers` always sends a valid
`X-BFF-Key`, so `test_rate_limits.py` / `test_booking_rate_limits.py` drive only the **trusted**
path, and `TestClient(app)`'s peer is the literal `"testclient"`, which `parse_ip` rejects →
`peer_ip = None` → `limit_ip = None` → the keyless per-IP counting is skipped. The suites stay
green **because they never exercise the new path.**

That is exactly the problem: the keyless-peer path — the entire substance of B4 — has **zero
DB-backed coverage**. The new unit file proves only *which `Limit` object is selected* against a
fake recorder; it cannot see the real PostgreSQL counter, and so it cannot see the shared-counter
collision in ruling B at all. Both the G9 regression fix (keyless now actually counts on the
peer) and the ruling-B fix (keyless/vouched counters are separate) are counter-level behaviours
that only a DB-backed test can prove.

**Required before merge:** add DB-backed tests in **`backend/tests/integration/test_rate_limits.py`**
driven by a keyless `TestClient` with a *real* peer address (e.g. `TestClient(app, client=
("198.51.100.4", 12345))`) and no BFF key, asserting (i) the keyless per-IP limit fires at its
loosened number against the peer on at least `login` and `/public/salons`, and (ii) a keyless
peer and a BFF-vouched web client on the *same* IP do **not** share a bucket (the ruling-B
regression). Suggested names: `test_a_keyless_peer_is_limited_per_ip` and
`test_the_keyless_and_web_buckets_for_one_ip_are_separate`.

---

## 5. What Vikram must change

1. **Ruling B (blocking):** give each `*_KEYLESS` limit a distinct `Limit.name` so it cannot
   share a counter row with its tight twin; adjust the three name-based assertions in
   `test_rate_limit_hardening.py`.
2. **Item D (blocking):** add the two DB-backed keyless-peer tests named above and run the
   integration suites against PostgreSQL before merge.

Everything else in section 2 is implemented correctly and matches the spec. Ruling A needs no
change. Do not merge until 1 and 2 are done.

— Rahul
