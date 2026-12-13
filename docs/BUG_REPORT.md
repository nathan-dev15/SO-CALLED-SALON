# Bug report: baseline, before Sprint 1

Date: 2026-12-13. Summary and verdict: [QA_REPORT.md](QA_REPORT.md). Paths are relative to `frontend/` unless they end in `.md` or start with `.`. **Executed** = shown at runtime (mock backend where one is involved); **Read** = found in code or files.

## High

### SEC-01: Build fails from a clean install
- **Module:** build. **Where:** `packages/ui/package.json:1-10` (errors at `index.tsx:1-2`, `management.tsx:2,6`). **Executed.**
- **Steps:** clean copy, `corepack pnpm install`, `next build` in either app.
- **Expected:** build succeeds. **Actual:** TS7016, no React type declarations.
- **Fix:** add `@types/react` and `@types/react-dom` to `packages/ui`. **Task:** F-02.

### SEC-02: No rate limiting; client IP not forwarded
- **Module:** authentication, booking. **Where:** `apps/web/lib/actions.ts:9-13`, `apps/admin/lib/actions.ts:10-14`, `apps/web/lib/backend.ts:8`, `apps/web/features/booking/actions.ts:10`. **Executed.**
- **Steps:** 25 wrong-password sign-ins per app; 10 registrations.
- **Expected:** throttled, caller identifiable. **Actual:** all reached the backend; no forwarding header.
- **Fix:** limits by account and IP at gateway and server; forward a trusted client IP and request id. **Task:** backlog PB-06.

### SEC-03: Frontend paths do not match the documented backend
- **Module:** integration. **Where:** `API-COVERAGE.md` against both `.env.example` files. **Read (documents only).**
- **Steps:** compare the configured paths with the listed routes.
- **Expected:** they exist. **Actual:** POST-only routine routes; no `/partner`, `/stylist` or `/admin` groups.
- **Fix:** agree one OpenAPI contract. **Task:** S1-01.

## Medium

### SEC-04: Staff role is free text, including `SUPER_ADMIN`
- **Module:** staff management. **Where:** `apps/web/features/management/config.ts:119-122`, `repository.ts:8`. **Executed.**
- **Steps:** as owner, save staff with role `SUPER_ADMIN`.
- **Expected:** rejected. **Actual:** forwarded; UI says "Saved." Critical if the backend does not allow-list roles.
- **Fix:** fixed list in UI, action and backend. **Task:** S1-05.

### SEC-05: Server action arguments are not validated
- **Module:** management. **Where:** `apps/web/features/management/actions.ts:3`, `repository.ts:8` (same in admin). **Executed.**
- **Steps:** call `mutate` with the record id replaced by another id, an object, or a very long string.
- **Expected:** rejected. **Actual:** forwarded in the request body.
- **Fix:** schema for all arguments; backend ownership check. **Task:** S1-05, S1-06.

### SEC-06: Admin sign-in does not require a one-time code
- **Module:** Super Admin MFA. **Where:** `apps/admin/lib/actions.ts:8,12,17`. **Executed.**
- **Steps:** call admin sign-in with no code, mock returns `mfa_verified: true`.
- **Expected:** refused before the backend. **Actual:** session issued.
- **Fix:** require six digits for admin; backend must verify the factor. **Task:** S1-06.

### SEC-07: No CSP, HSTS or Permissions-Policy
- **Module:** both apps. **Where:** `apps/web/next.config.ts:2`, `apps/admin/next.config.ts:2`. **Executed.**
- **Steps:** inspect response headers.
- **Expected:** present. **Actual:** missing.
- **Fix:** nonce-based CSP, HSTS in production, minimal Permissions-Policy. **Task:** S1-08.

### SEC-08: One invalid record hides every salon
- **Module:** marketplace, booking. **Where:** `apps/web/features/marketplace/repository.ts:5`, `model.ts:4`. **Executed.**
- **Steps:** add a salon with category `Bridal`; open `/discover`.
- **Expected:** only that record skipped. **Actual:** "Salon data is temporarily unavailable".
- **Fix:** validate per record and log rejects. **Task:** S1-04.

### SEC-09: Duplicates, lost updates and invalid schedules accepted
- **Module:** management. **Where:** `packages/ui/management.tsx:6`, `apps/web/features/management/page.tsx:2`, `repository.ts:8`, `config.ts:11,129`. **Executed.**
- **Steps:** add a second salon profile; submit two stale edits; save hours `Blursday 18:00-09:00`.
- **Expected:** refused. **Actual:** all forwarded; no version or idempotency value.
- **Fix:** singleton screens, stricter fields, version check, database constraints. **Task:** S1-05 (part).

### SEC-10: No lockfile, floating versions
- **Module:** supply chain. **Where:** `package.json:4`, `apps/web/package.json:9-29`. **Read.**
- **Steps:** list the files.
- **Expected:** committed lockfile. **Actual:** none, so installs can differ.
- **Fix:** commit it; frozen installs. **Task:** F-03.

### SEC-11: No tests, lint or CI
- **Module:** quality. **Where:** `package.json:5-9`. **Read.**
- **Steps:** look for test scripts and files.
- **Expected:** as in `docs/CODING_STANDARDS.md` section 7. **Actual:** none.
- **Fix:** add suites, lint and CI. **Task:** F-04, S1-09.

## Low

### SEC-12: `/account` is guarded only by its layout
- **Where:** `apps/web/app/account/layout.tsx:2`, `page.tsx`. **Module:** customer account. **Executed.**
- **Steps:** request the page segment with router headers claiming the layout is loaded.
- **Expected:** refused. **Actual:** page text returned to anonymous and owner; no private data.
- **Fix:** authorize in each page. **Task:** S1-06.

### SEC-13: Old tokens stay valid
- **Where:** `apps/web/lib/actions.ts:17,22`. **Module:** sessions. **Executed.**
- **Steps:** make logout fail, then replay the old cookie; or sign in over an existing session.
- **Expected:** revoked or recorded. **Actual:** failure ignored; old token works.
- **Fix:** check the response, revoke on re-login, short expiry. **Task:** backlog PB-06.

### SEC-14: Crafted input throws in admin sign-in
- **Where:** `apps/admin/lib/entry.ts:3`. **Module:** admin entry. **Executed.**
- **Steps:** send `entry` as a one-element array with 64 hex characters.
- **Expected:** "Sign in unavailable". **Actual:** unhandled `RangeError`; nothing disclosed.
- **Fix:** check it is a string first. **Task:** S1-06.

### SEC-15: Errors swallowed without logging
- **Where:** `apps/web/lib/session.ts:7`, `lib/actions.ts:19,22`, `features/management/repository.ts:7-8`, `features/booking/repository.ts:3`. **Module:** logging. **Read.**
- **Steps:** read the catch blocks.
- **Expected:** redacted logs. **Actual:** nothing recorded.
- **Fix:** central logging with request ids. **Task:** backlog PB-18.

### SEC-16: Past and impossible dates forwarded
- **Where:** `apps/web/features/booking/model.ts:3`. **Module:** booking. **Executed.**
- **Steps:** request slots for `2000-01-01` or `2027-99-99`.
- **Expected:** rejected. **Actual:** sent to the backend.
- **Fix:** real date and minimum-date validation. **Task:** S1-10.

### SEC-17: Expired session and admin sign-out end on 404
- **Where:** `apps/web/features/management/repository.ts:6`, `apps/admin/lib/actions.ts:23`. **Module:** sessions. **Executed.**
- **Steps:** use an expired token; sign out of admin.
- **Expected:** a sign-in or signed-out page. **Actual:** 404.
- **Fix:** separate "no session" from "forbidden". **Task:** S1-06 (sign-out), backlog PB-12.

### SEC-18: Ignore rules miss other env files
- **Where:** `.gitignore:3-4`. **Module:** secrets. **Read.**
- **Steps:** check `.env.production` against the rules.
- **Expected:** ignored. **Actual:** would be committed.
- **Fix:** `.env*` plus `!.env.example`. **Task:** F-01.

### SEC-19: Duplicated code and very long lines
- **Where:** admin and web copies of `lib/backend.ts`, management files, login form, providers; `apps/web/features/booking/wizard.tsx:4-8`. **Module:** maintainability. **Read.**
- **Steps:** compare the copies.
- **Expected:** shared, small modules. **Actual:** fixes must be made twice.
- **Fix:** shared package, formatter, typed roles. **Task:** backlog PB-20.

### SEC-20: Redundant requests, no public caching, unused packages
- **Where:** `apps/web/features/management/repository.ts:6-8`, `lib/session.ts:7`, `features/marketplace/repository.ts:5`, `package.json:14-19`. **Module:** performance. **Executed and read.**
- **Steps:** count backend calls per page.
- **Expected:** one session call; cached public data. **Actual:** two or three; whole catalogue each time.
- **Fix:** React `cache()`, cache public data, remove unused packages. **Task:** backlog PB-20.
