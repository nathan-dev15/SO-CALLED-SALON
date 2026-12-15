# Sprint 2 bug report

Tested `development` at `f91b843948f0ae740d3f0eae379fa5aca8a992f9` on 2026-12-14.

## S2-QA-01 — Customer profile regression test exceeds the five-second limit

| Field | Evidence |
| --- | --- |
| Status | Verified fixed on development at `071e5ac`. See the QA report for the retest. |
| Severity | Medium. The timed-out test fails the frontend QA gate. |
| Module | Customer profile component tests |
| Source | [profile-form.test.tsx line 40](../../../frontend/apps/web/features/booking/profile-form.test.tsx#L40) |
| Expected | The test completes within the default timeout and verifies that a failed save keeps the edited fields and submits their values. |
| Actual | The full suite timed out at 5,000 ms and recorded 290 passed and 1 failed. An isolated file run timed out on the same case and recorded 5 passed and 1 failed. |

From `frontend/`, run:

```powershell
corepack pnpm test --maxWorkers 2
corepack pnpm test apps/web/features/booking/profile-form.test.tsx --maxWorkers 1
```

Make the form setup and interactions reliable under routine QA runner load, then rerun the case at the default timeout. Preserve the value-retention and submitted-payload assertions.

The profile case passed when the file was rerun with `--testTimeout 20000`.

## S2-QA-02 — Registration test reads the password before the form clears it

| Field | Evidence |
| --- | --- |
| Status | Verified fixed on development at `071e5ac`. See the QA report for the retest. |
| Severity | Medium. Intermittent assertion in a regression suite. |
| Module | Registration component tests |
| Source | [profile-form.test.tsx line 65](../../../frontend/apps/web/features/booking/profile-form.test.tsx#L65) |
| Expected | A failed registration retains the name, email and phone and clears the password when the reply is handled. |
| Actual | With a 20-second test timeout, the mocked error message appeared and the password assertion still read the typed value. The test checks the field immediately after finding the message. The component clears the field in a React effect. |

From `frontend/`, run `corepack pnpm test apps/web/features/booking/profile-form.test.tsx --maxWorkers 1 --testTimeout 20000`.

An isolated retry of this case passed. Wait for the password field to clear in the test and keep the assertion on the submitted password. Verify the failed-registration scenario through the existing mock-backed browser test.

## S2-QA-03 — Account rate-limit regression test depends on the wall clock

| Field | Evidence |
| --- | --- |
| Status | Verified fixed on development at `071e5ac`. See the QA report for the retest. |
| Severity | Medium. A timing-dependent assertion fails the backend QA gate. |
| Module | Account sign-in rate limiting |
| Source | [test_rate_limits.py line 64](../../../backend/tests/integration/test_rate_limits.py#L64) |
| Expected | The existing test receives HTTP 429 once the account limit is reached within the same database window. |
| Actual | The full-suite run received HTTP 200. Request logs span 15:44:21 to 15:45:19 UTC, and the implementation groups counters into fixed quarter-hour windows using the database clock. The isolated retest passed when the database clock stayed between 15:54:40 and 15:55:04 UTC. |

With the handover’s isolated PostgreSQL test fixture configured, run `python -m pytest -q tests/integration/test_rate_limits.py::test_twenty_failures_per_account_from_any_address` from `backend/`.

Make the rate-limit test deterministic by controlling or asserting its database time window. Preserve the separate test for a new window and the production policy until the product owner requests a policy change.
