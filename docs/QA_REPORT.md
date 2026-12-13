# QA report: baseline, before Sprint 1

Date: 2026-12-13. Tested: the files in `frontend/` (no Git, no integration branch, no developer handover existed).

## Verdict: FAIL

The build fails from a clean install and there are open High security defects. Large areas are also **BLOCKED** because there is no backend or database, and functional and browser testing did not finish.

## What ran

| Stream | Result |
|---|---|
| Security and code quality review (subagent) | Completed. 0 Critical, 3 High, 8 Medium, 9 Low ([BUG_REPORT.md](BUG_REPORT.md)) |
| QA automation (subagent) | **Stopped before reporting. No results** |
| Unit tests | Not run: the project has none |
| API integration tests | Blocked: no backend |
| Playwright, functional and regression tests | Not run |

## Executed checks

All runtime results used a mock backend and a scratch copy with one workaround (React type packages added to `packages/ui`).

| Check | Result |
|---|---|
| Type check and build as delivered | **Fail** (SEC-01) |
| Build with workaround | Pass |
| Dependency audit | No known vulnerabilities, but no lockfile (SEC-10) |
| Page access by role: 247 requests across both apps | Only the permitted role and permission got content; `/account` exception is SEC-12 |
| Admin entry URL | Only the correct token opens it |
| Server actions by wrong or anonymous role | No unauthorized write reached the backend |
| CSRF origin check, cookie flags, XSS payloads, error leakage | Pass |
| Rate limiting, security headers | **Fail** (SEC-02, SEC-07) |

## Review areas

| Area | Result |
|---|---|
| Frontend authorization, Super Admin separation, injection, XSS, CSRF, secrets, dependency audit | Pass |
| Build, authentication and session, headers, rate limiting, SOLID, performance | Fail |
| Tenant isolation, MFA, database concurrency and integrity, API-level authorization | Blocked |
| Accessibility, responsive layout | Not assessed |

## Requirements

| ID | Result | Note |
|---|---|---|
| FR-02 role access | Blocked | Frontend refusal passes; direct API access untestable |
| FR-03 tenant isolation | Blocked | Guessed ids are forwarded to the backend |
| FR-11 no double booking | Blocked | No database |
| FR-13 Super Admin isolation | Blocked | Frontend separation passes; API untestable |
| Other FR IDs | Not tested | Functional run did not finish |

## Confirmed by the Team Lead

SEC-01 (reproduced earlier), and SEC-05, SEC-06, SEC-12, SEC-14 (checked against the code). The other defects are as reported by the reviewer and have not been re-run.

## Returned to the Team Lead

Fixes are planned in [Sprint 1](sprints/sprint-01/TASK_LIST.md). Retest after that sprint.
