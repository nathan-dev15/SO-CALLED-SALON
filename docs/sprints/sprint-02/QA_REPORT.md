# Sprint 2 independent QA

**Original gate result — FAIL.** The full backend suite failed its account rate-limit assertion across a wall-clock boundary. The customer profile component test exceeded Vitest’s default timeout in both the full run and an isolated retry. A separate registration assertion failed once and passed when rerun on its own. See [BUG_REPORT.md](BUG_REPORT.md).

Tested `development` at `f91b843948f0ae740d3f0eae379fa5aca8a992f9` on 2026-12-14 against the [Sprint 2 handover](QA_HANDOVER.md). The checkout was clean before QA. The database suite and the live browser runs used separate, loopback-only PostgreSQL instances. The browser regression suite used the repository’s mock backend.

## Executed checks

| Check | Command and result |
| --- | --- |
| Backend unit tests | `python -m pytest tests/unit -q` with pinned dependencies — **131 passed**. Starlette emitted one test-client deprecation warning. |
| Backend full suite | `python -m pytest -q` against a dedicated PostgreSQL 16.9 and PostGIS 3.5.2 container — **598 passed, 1 failed** in 23m 45s. The account-wide rate-limit assertion received HTTP 200 instead of 429. The isolated retest passed in 13.84 seconds inside one database window. |
| Frontend type check | `corepack pnpm typecheck` — both apps and the shared UI package passed. |
| Frontend production build | `corepack pnpm build` — web and admin passed. |
| Frontend unit and component suite | `corepack pnpm test --maxWorkers 2` — **290 passed, 1 failed** at the five-second default. |
| Focused customer forms | `corepack pnpm test apps/web/features/booking/profile-form.test.tsx --maxWorkers 1` — **5 passed, 1 timed out**. With `--testTimeout 20000`, the profile cases passed and a registration password assertion failed. Retesting that registration case alone with the longer timeout passed. |
| Compose startup | The first `docker compose up --build -d --wait` attempt timed out contacting Docker Hub. Both base images downloaded on retry and `docker compose build migrate web` passed. The build-and-start command then passed against a fresh volume with QA-specific image tags and loopback ports. The migrator exited 0, and the database, backend, web and admin services reported healthy. |
| Live Chromium handover | **14 distinct checks passed across the initial run and the targeted Super Admin retest.** The initial Compose stack used cached images with matching runtime source. The comparison covered 52 backend files and 123 frontend files and normalized line endings. The initial run passed 13 checks and failed Super Admin sign-in. A first retry reached HTTP 200 at the backend after about 14 seconds, outside the admin app’s 10-second request timeout. The final fresh-stack retry passed using a code generated against the backend container’s clock. |
| Mock-backed Chromium regression | `corepack pnpm test:e2e --workers 2 --reporter=line` hit the 120-second server startup timeout. The retry loaded the same config and extended only the startup timeout to 300 seconds, with output captured for diagnosis. **38 passed** in 11 minutes. |
| Lint | The workspace manifests define no standalone lint command. |

## Handover coverage

| Handover check | Evidence |
| --- | --- |
| 1–2. Role sign-in and revocation | Both owners, both stylists and the customer reached their expected pages with their own names. All five signed out, cleared the browser cookie and received HTTP 401 when the same token was presented again. Revisiting the protected page returned HTTP 404. The Super Admin reached `/dashboard`, had a separate cookie, and the session was refused with the web key. Signing out cleared the cookie and revoked the session. |
| 3. Generic web login errors | Wrong password, unknown email, wrong web portal and Super Admin on the web app showed “Sign in failed.” and issued no cookie. |
| 4–6. Super Admin MFA | The browser refused missing and incorrect codes. Direct API checks on the rebuilt stack returned HTTP 401 without a code, HTTP 200 with a fresh code and HTTP 401 when the code was reused. Both error responses matched the documented error envelope. |
| 7. Admin entry | The root, wrong entry and signed-out dashboard returned HTTP 404. |
| 8. Tenant separation | Neither tenant’s signed-in pages showed the other fixture’s identity. The backend database and integration suites cover row-level read and write isolation because Sprint 2 has no live salon-data endpoints. |
| 9. Rate limits and error envelope | The error response envelope and the other rate-limit cases passed. The full-run account-wide threshold assertion crossed a quarter-hour boundary in the request logs. Its isolated retest passed, with the database clock bracketed between 15:54:40 and 15:55:04 UTC. |
| 10. Route access declarations | The backend access tests verified that each app route declares a rule and that a route missing its rule fails the check. |
| Responsive sign-in | At 390 × 844, the customer sign-in fields and button were visible, labels resolved and the document had no horizontal overflow. |

The handover’s existing finding about the admin development request log was reproduced. The test checked for presence of the synthetic entry value and recorded only the result. The protected dashboard returned HTTP 404 while signed out.

Booking, registration, password reset and live management data are outside this handover. The mock-backed suite covers relevant frontend regressions for those screens. A full device and accessibility audit and deployment validation were outside this QA run.

## Targeted retest on 2026-12-14

**Result PASS.** All three Sprint 2 findings passed their targeted retests. Development at `071e5ac` contains both fixes. Its `frontend/` and `backend/` trees match the corresponding tested commits.

| Finding | Fix commit | Command and result |
| --- | --- | --- |
| S2-QA-01 and S2-QA-02 | `f90cd47` | `corepack pnpm test apps/web/features/booking/profile-form.test.tsx --maxWorkers 1` passed all 6 cases at the default test timeout. An earlier run timed out starting the fork worker before executing tests. Three runs with `--pool threads` passed all 6 cases each at the same test timeout. |
| S2-QA-03 | `afa5989` | `python -m pytest -q tests/integration/test_rate_limits.py tests/integration/test_super_admin.py::test_admin_sign_in_is_limited_to_five_failures` passed all 13 cases against disposable PostgreSQL 16.9 and PostGIS 3.5.2. The existing Starlette test-client deprecation warning remained. |

The full sprint run remains recorded above. These targeted checks covered all files changed by the fixes.
