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
| `fix/S4-worker-cleanup-grants` | `3e6a256` | Cleanup worker's two jobs (expire holds, purge old emails) had no database grants to run at all | Real Postgres, reversibility checked, full suite green |
| `feat/T6-cleanup-worker-fix` | `19a8901` | Expired holds never actually freed their stylist claim (wrong FK-cascade assumption in the code) | Real Postgres, full suite green |
| `docs/S4-task-queue-conflict-resolve` | `f7d2fde` | Removes leftover unresolved git merge-conflict markers committed into `docs/sprints/sprint-04/TASK_QUEUE.md` on `development` | Verified claim-by-claim against the commits it cites |

**Suggested merge order:** the four code/migration branches form a chain
(`fix/S4-04-hold-confirm-release-500s` → `feat/S4-05-reschedule`; `fix/S4-worker-cleanup-grants`
→ `feat/T6-cleanup-worker-fix`) and should merge in that order. The docs branch is independent
and can merge any time.

**Test evidence:** full real-Postgres suite (`tests/db` + `tests/unit` + `tests/integration`,
excluding `test_schemathesis.py` — missing an unrelated dependency, pre-existing) on the latest
branch: **1112 passed, 1 failed**. The one failure is a pre-existing, environment-specific test
bug unrelated to any of this work (a test reads its database URL from the wrong place); it is
already fixed on `fix/S4-04-hold-confirm-release-500s`.

## Not yet ready — still in progress or open

| Item | Status |
|---|---|
| `feat/S4-booking-rate-limits` (`3ba00a3`, Vikram) | Unit-tested only; DB/integration tests not yet run against real Postgres |
| `fix/S4-frontend-booking-integration` (`1a0a726`, Ananya) | Verified against an earlier, now-superseded backend branch; needs re-verification against `development`'s actual contract before trusting it |
| D-018 rule 2 / G12 pricing on reschedule (unchanged services should keep the original price) | Not implemented. Flagging for a decision — small scope, can be a fast follow |
| `CLAUDE.md`'s "Phase 4 in progress on `sprint/04-booking`" line | Stale — Phase 4 is already on `development`. Needs a docs update, not a code change |

## What we need from you

Approval to merge the five branches above into `development`, in the order noted. Happy to
walk through any of the diffs directly if useful.
