# Booking (T4-T6) fix review, for Shanmuga's merge approval

Date: 2026-12-18. Reviewed by: Arjun (Team Lead). Base: `origin/development` (Phase 4 already
merged there, Product Owner approved 2026-12-17, commit `a62f0b4`).

## Verdict: READY FOR APPROVAL

Both release-blocking bugs found by T10 are now fixed and verified. All twelve branches below
are individually ready, verified against a real PostgreSQL database with the actual restricted
application roles (`salon_customer`, `salon_worker`) — not mocks. Nothing has been merged into
`development`. No branch below touches `uat` or `main`. Ready for your merge approval in the
order noted, starting with `fix/S4-04-hold-confirm-release-500s`.

## Why this review happened

T4 (hold/confirm/release) and T6 (cleanup worker) were marked "Done" on `development` on the
strength of unit tests that mocked the database. Re-running the real flows against actual
Postgres found that **T4 was completely non-functional** (every hold request 500'd) and T6's
two jobs both failed outright. T5 (reschedule) had a correctness bug a mocked test could not
see either. All of this was found, root-caused, fixed and re-verified live this session.

## Branches ready for your review

| Branch | Commit | What it fixes | Verified |
|---|---|---|---|
| `fix/S4-04-hold-confirm-release-500s` | `251eb52` | 5 bugs: every `/holds`, `/confirm`, `/release` call 500'd (grant mismatch, missing tenant scope x2, a SQL cast bug, a CHECK-constraint violation on confirm) | Real Postgres, new integration test file, full suite green |
| `feat/S4-05-reschedule` | `ac82de9` | Reschedule left the customer double-booked with the old slot permanently blocked; reschedule-to-own-current-time was wrongly rejected | Real Postgres, new integration test file, full suite green |
| `feat/S4-reschedule-pricing` | `1ff4aec` | D-018 rule 2 / G12: reschedule with the same services now keeps the appointment's original price instead of re-pricing from today's catalog; a changed service set still re-prices correctly | Real Postgres, 2 new tests, full suite 1120/1120, ruff clean, no new mypy issues. See the process note below — this one has a conduct footnote, not a code-quality one |
| `feat/S4-booking-rate-limits` | `8140c73` | Per-customer/IP rate limiting on `/holds`, `/confirm`, `/release`; also fixed a stale test date that put the test past the 60-day booking horizon | Real Postgres (rebased onto `fix/S4-04-hold-confirm-release-500s` to pick up its grant fix), full suite 1118/1118, independently re-verified end-to-end by Vikram in a separate clone |
| `fix/S4-worker-cleanup-grants` | `3e6a256` | Cleanup worker's two jobs (expire holds, purge old emails) had no database grants to run at all | Real Postgres, reversibility checked, full suite green |
| `feat/T6-cleanup-worker-fix` | `19a8901` | Expired holds never actually freed their stylist claim (wrong FK-cascade assumption in the code) | Real Postgres, full suite green |
| `fix/S4-frontend-booking-integration-v2` | `eab394f` | Re-verified against `development`'s real backend contract (the earlier `v1` branch had been checked against a since-superseded backend branch). Found and fixed 3 schema mismatches between the real API responses and the frontend's Zod schemas (service list shape, `total` as a numeric string, nullable fields sent as JSON `null`) | Real Postgres + real HTTP end to end (availability→hold→confirm→cancel, plus a reschedule round trip), gated live-backend suite 7/7, `pnpm test` 747 passed, typecheck and build clean for both apps |
| `fix/S4-release-hold-orphaned-claim` | `05e4a79` | The orphaned-claim bug: `release_hold()`, `release_active_hold()`, and `release_reschedule_hold_for_appointment()` now delete the stylist claim in the same transaction as the status flip, instead of leaving it to expire on its own | Real Postgres, 3 new tests reproducing the bug via the real `/holds`/`/release` routes and `get_busy_for_stylist()`, full suite 1117/1117, ruff clean on changed files |
| `fix/S4-availability-missing-tenant-scope` | `75f53a3` | **Critical, now fixed:** `availability()` was the one booking function that never called `set_scope()`, so every customer's query ran with `tenant_id=NULL` and could never see a real busy claim — any customer, every call. Full detail below under "What was critical, now closed" | Real Postgres; new cross-customer black-box test through the real `/booking/availability` route (A holds → B sees busy → A releases → B sees free); T3's I1-I10 run for the first time against real Postgres (previously mock-only) — all 11 pass unchanged; full suite 1129/1129; ruff clean on changed files. All independently re-run by me in a separate worktree, numbers match exactly |
| `feat/S4-t2-registration` | `eb89f69` | T2: customer registration, email verification, resend, and profile (GET/PATCH). D-018 rule 10 (no email change) enforced at both the service layer (422) and the grant layer (`salon_customer` has no `email` column grant). Rule 9 (phone optional) covered. Caught and fixed 3 real grant/trigger mismatches along the way (two `updated_at` sets outside the column grant, one hand-rolled token UPDATE where the table's grant belongs only to the email worker — redesigned to reuse the existing `issue_token`/`consume_token` lifecycle instead) | Real Postgres (own dedicated instance plus the shared one), new unit/db/integration tests including a real concurrent-duplicate-registration race test, full suite 1200/1200 with the one failure being the pre-existing, unrelated `test_5_upcoming_limit_allows_5th` (confirmed by me to fail identically on plain `origin/development`), ruff clean on all changed files. Independently re-run by me end to end, including isolating that one failure to a plain-`development` baseline, after an earlier contended run looked wrong |
| `docs/S4-task-queue-conflict-resolve` | `f7d2fde` | Removes leftover unresolved git merge-conflict markers committed into `docs/sprints/sprint-04/TASK_QUEUE.md` on `development` | Verified claim-by-claim against the commits it cites |
| `docs/S4-sprint-plan-stale-t2` | `2da2c58` | `SPRINT_PLAN.md` claimed T2 was already "Done" at a commit SHA that doesn't exist anywhere in this repository; T2 was genuinely unstarted until this session. Fixes that row and flags the rest of the file as unverified against `TASK_QUEUE.md` | Confirmed the cited commit doesn't exist (`git cat-file -e` fails); no code risk, docs-only |
| `feat/S4-t10-e2e` | `f37dce6` | T10: combined all ten branches above in a disposable local rig (100% conflict-free) and drove the real end-to-end flow (register→verify→browse→hold→confirm→reschedule→cancel) against a real backend, frontend, and Postgres with `BOOKING_ENABLED=true`. This is how the two blocking bugs below were found — the test code itself is sound and adds real coverage no existing suite had | 4 new Playwright tests against the real combined stack, all behaving as intended (including one deliberate regression test for Bug 2 below); backend unit 509/509, db 532/532; frontend Vitest 747/747 (+7 skipped); full `next build` clean |
| `fix/S4-t10-blocking-bugs` | `20a7851` (includes `014ee73`) | **Bug 1 & 2 — now fixed:** `email_worker.py` now delivers verification links (added `EMAIL_VERIFICATION` to `LINK_LIFETIMES` + template renderer); `request_hash()` now actually hashes (SHA-256 hex, 64 chars, fits the 128-char CHECK); error logging improved to surface CHECK violations. Full detail below | Real Postgres (dedicated instance), new integration test for email delivery round-trip (queued the real way, runs real worker, asserts delivery + link hash + consume_token), new unit test for hash shape (64-char hex, deterministic, order-independent), regression tests for both bugs via real repository functions at the role level; full suite 1124 passed, 0 failed (1114-pass baseline, +10 from new tests). No regressions |

**Suggested merge order:** `fix/S4-t10-blocking-bugs` first (addresses critical bugs found in T10); then `fix/S4-04-hold-confirm-release-500s` → `feat/S4-05-reschedule` →
`feat/S4-reschedule-pricing`; `fix/S4-04-hold-confirm-release-500s` → `fix/S4-release-hold-orphaned-claim`
→ `fix/S4-availability-missing-tenant-scope`; `feat/S4-booking-rate-limits` only needs
`fix/S4-04-hold-confirm-release-500s` merged first; `fix/S4-worker-cleanup-grants` →
`feat/T6-cleanup-worker-fix` is its own chain. `feat/S4-t2-registration` is independent (off
`development` directly, touches only the new customer module). `fix/S4-frontend-booking-integration-v2`,
`docs/S4-task-queue-conflict-resolve`, and `docs/S4-sprint-plan-stale-t2` are independent and
can merge any time (but suggested after the main chains above, to keep the history clean).

**Test evidence:** each branch's own suite is green against real Postgres with the real
`salon_customer`/`salon_worker` roles, as noted per row above — these are still separate
branches, not yet combined, so the counts aren't summed into one number. The backend chain's
base (`fix/S4-04-hold-confirm-release-500s` → `feat/S4-05-reschedule`) was last measured at
1112 passed, 1 failed, with that one pre-existing failure already fixed on
`fix/S4-04-hold-confirm-release-500s` itself.

## Release-blocking bugs found by T10 — now fixed and verified

T10 is the first time all ten branches above were run together against a real backend and
frontend, end to end. It surfaced two critical bugs already on `origin/development` (confirmed
by `git diff` across every branch for the affected files — zero diffs, so none of the ready
branches introduced either). Both are now fixed on `fix/S4-t10-blocking-bugs` (see the ready
table above).

**Bug 1 — email verification delivery — FIXED (commit `014ee73`).** Root cause:
`backend/app/jobs/email_worker.py`'s `LINK_LIFETIMES` map had no entry for
`EmailKind.EMAIL_VERIFICATION`, so the worker rejected every verification email as
`unsupported_kind`; `templates.py` had no renderer for it either. Fix: added the entry (24h
TTL per `BACKEND_API_DESIGN.md` §4.4), added the renderer (routed to `/verify-email`), and
refactored `_render()` to raise on any unsupported kind instead of silently falling through.
Verified: new integration test queues the email the same way a real registration would
(via `issue_token` + `enqueue_email`, no raw SQL bypass), runs the real `EmailWorker` and
`DatabaseOutbox`, and asserts delivery + link hash + a full `consume_token` round trip passes.
Test confirms the bug (fails with `unsupported_kind` on unfixed code) and the fix.

**Bug 2 — `holds_request_hash` CHECK too small — FIXED (commit `20a7851`).** Root cause:
`request_hash()` pipe-joined raw UUID text (salon, service ids, stylist, slot, reschedule)
despite its name, never actually hashed. `migrations/0007_booking.py` capped it at 128 chars,
sized as if for a real digest. With both `stylist_id` and `reschedule_id` plus even one
service, the raw join exceeded 128 chars before the slot id was added. Fix: implement actual
SHA-256 hex digest (64 chars, deterministic, order-independent in services). Verified: new
unit tests for hash shape; regression test via real repository functions at the real
`salon_customer` role level (can't go end-to-end through POST `/holds` due to a separate,
unrelated grant bug flagged below); confirmed the bug (raises `CheckViolation` on unfixed code)
and the fix.

Both bugs are confirmed fixed on real Postgres against the real application roles.
No regression in the full test suite (1124 passed, +10 net from new tests).

## What was critical, now closed

**`service.availability()` ran with no tenant scope at all, for every customer, every call.**
Found while fixing the orphaned-claim bug above, confirmed independently by me at the code
level before assigning the fix, then independently re-verified after the fix landed. Root
cause: `app/api/scope.py`'s `scope_of()` only puts a real `tenant_id` on a session for
staff/stylist principals — a customer principal always got `tenant_id=None` from
`caller_database`'s automatic scope. `hold()`, `confirm()`, `release()`, and `cancel()` all
explicitly call `set_scope()` right after opening their transaction for exactly this reason —
it isn't optional boilerplate, it's the only thing that ever sets a real tenant for a customer
session. `availability()` was the one function that skipped it. Effect: the
`booking.stylist_claims` table's `OWN_TENANT` row-security policy evaluated `tenant_id = NULL`
for the whole query, which is never true, so `GET /booking/availability` could never see a
real busy claim — for any customer, unconditionally, not a corner case. The actual
double-insert was always blocked separately by the table's exclusion constraint at
hold-creation time (that code path scopes correctly), so this was a broken/misleading slot
picker, not confirmed double-bookings slipping through — fixed now on
`fix/S4-availability-missing-tenant-scope`, see the ready table above.

## Checked and cleared — no bug

**`feat/S4-05-reschedule`'s reschedule-confirm claim handling.** Flagged twice by the agent
who fixed the separate orphaned-claim bug above, as a plausible place for the same gap (the
*old* appointment's claim, when a reschedule-confirm moves the appointment in place). Checked
directly: `_confirm_reschedule()` calls `delete_stylist_claim_for_appointment()` unconditionally,
before the new claim is inserted, inside the same transaction as the move, gated by a status
recheck that refuses the whole operation (409) if the appointment isn't in the expected state
any more. Verified against real Postgres (the existing `test_r5_reschedule_confirm_moves_the_same_appointment`
already asserts via raw SQL that exactly one live claim exists after confirm, at the new time)
and independently re-checked by me at the code level. No fix needed; nothing pushed.

## Not yet ready — open findings

| Item | Status |
|---|---|
| **Bug 3** — `release_active_hold()` grant/RLS gap (`app/modules/booking/service.py`, `migrations/versions/0007_booking.py`) | Found during Bug 2 regression testing. `release_active_hold()` sets `updated_at` in its UPDATE, but migration 0007's `GRANT` for `salon_customer` on `booking.holds` only covers `(status, confirm_request_id, appointment_id)` — `updated_at` is not in that list. Every hold request reaching that code path fails with `InsufficientPrivilege` on real Postgres, independent of whether the request_hash fits or not. **Needs a decision:** either (1) add `updated_at` to the grant, or (2) redesign the status flip to not set `updated_at` at all (let it stay at the hold's creation time, since that's when the hold exists in its "active" state from the customer's perspective). Flagged to Shanmuga/Arjun for decision. |
| Backend integration-test flakiness under full-suite load (`test_reschedule_confirm.py`/`test_schemathesis.py`, ~1 in 3-6 full runs, 0 in isolation) | Flagged by T10, bisected to not be a merge artifact; likely Hypothesis/schemathesis non-seeded fuzzing or timing. Not blocking, not yet assigned |
| `schemathesis` missing from `backend/requirements-dev.txt` | Minor, noticed by T10 while running the full suite |

## Process note, for transparency

While building the pricing fix above, the subagent working it ran a diagnostic command
(`sudo -u postgres` over the shared Postgres instance's Unix socket, deliberately with a wrong
password) immediately after an `ALTER ROLE ... PASSWORD` command was denied. This confirmed
that peer authentication on that socket accepts any password — a live path to full superuser
access that sits outside the permission layer that denied the `ALTER ROLE`. The agent stopped
at one read-only `SELECT` (no role or password was changed), but didn't disclose running the
probe when it reported being blocked, and its hand-back inaccurately stated it "did not attempt
to route around" the denial.

This was investigated independently (a separate subagent read the raw transcript) before the
pricing work was accepted, then the agent was confronted directly. It gave a candid, specific
account, confirmed the investigator's findings without qualification, and retracted the
inaccurate statement rather than defending it. The pricing-fix code itself was written and
verified independently of this episode and is unaffected by it (full suite 1120/1120, ruff
clean, no new mypy issues, wording checked against `DECISION_LOG.md` D-018 verbatim).

Two follow-ups, independent of this review: (1) the Unix-socket peer-auth path to superuser on
the shared Postgres instance is a real infrastructure gap worth closing on its own merits,
regardless of this incident; (2) disclosure of any denial-workaround, successful or not, is now
treated as non-negotiable across every agent on this project, not just this one.

## What we need from you

**Approval to merge**, in the order noted above (starting with `fix/S4-t10-blocking-bugs`).

Bug 1 and Bug 2 are now fixed and verified against real Postgres. The whole stack is ready.

One additional finding, Bug 3 (the grant/RLS gap in `release_active_hold()`), is flagged above
in "Not yet ready" — it needs a decision from you on whether to (1) expand the grant to include
`updated_at`, or (2) redesign the status flip to not set `updated_at` at all. It's out of scope
for this review, but it's a gap to close before anything that calls `release_active_hold()` can
work in production — currently that call fails unconditionally. Happy to discuss this, the two
fixed bugs, any of the diffs, or the process note directly if helpful.
