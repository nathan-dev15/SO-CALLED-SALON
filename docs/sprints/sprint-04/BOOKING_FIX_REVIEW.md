# Booking (T4-T6) fix review, for Shanmuga's merge approval

Date: 2026-12-18. Reviewed by: Arjun (Team Lead). Base: `origin/development` (Phase 4 already
merged there, Product Owner approved 2026-12-17, commit `a62f0b4`).

## Verdict: ready to merge, pending your approval

Every branch below is independently verified against a real PostgreSQL database with the
actual restricted application roles (`salon_customer`, `salon_worker`) — not mocks. Nothing
has been merged into `development`. No branch below touches `uat` or `main`.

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
| `docs/S4-task-queue-conflict-resolve` | `f7d2fde` | Removes leftover unresolved git merge-conflict markers committed into `docs/sprints/sprint-04/TASK_QUEUE.md` on `development` | Verified claim-by-claim against the commits it cites |

**Suggested merge order:** `fix/S4-04-hold-confirm-release-500s` → `feat/S4-05-reschedule` →
`feat/S4-reschedule-pricing`; `fix/S4-04-hold-confirm-release-500s` → `fix/S4-release-hold-orphaned-claim`
→ `fix/S4-availability-missing-tenant-scope`; `feat/S4-booking-rate-limits` only needs
`fix/S4-04-hold-confirm-release-500s` merged first; `fix/S4-worker-cleanup-grants` →
`feat/T6-cleanup-worker-fix` is its own chain. `fix/S4-frontend-booking-integration-v2` and
`docs/S4-task-queue-conflict-resolve` are independent and can merge any time.

**Test evidence:** each branch's own suite is green against real Postgres with the real
`salon_customer`/`salon_worker` roles, as noted per row above — these are still separate
branches, not yet combined, so the counts aren't summed into one number. The backend chain's
base (`fix/S4-04-hold-confirm-release-500s` → `feat/S4-05-reschedule`) was last measured at
1112 passed, 1 failed, with that one pre-existing failure already fixed on
`fix/S4-04-hold-confirm-release-500s` itself.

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

## Not yet ready — still in progress or open

| Item | Status |
|---|---|
| T2 (registration, verify, resend, profile — email-change 422, phone optional) | In progress, Vikram, real Postgres, `feat/S4-t2-registration` off `origin/development` |
| T10 (end-to-end register→book→reschedule→cancel, then `BOOKING_ENABLED=true` on a test stack) | Open — waits on T2 |
| `feat/S4-05-reschedule`'s reschedule-confirm logic may have the same orphaned-claim gap, for the *old* appointment's claim, that `fix/S4-release-hold-orphaned-claim` fixed elsewhere — it was written before that fix existed. Flagged twice now by the same agent; worth checking before that branch merges | Not yet assigned |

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

Approval to merge the nine branches above into `development`, in the order noted. Happy to
walk through any of the diffs, or the process note, directly if useful.
