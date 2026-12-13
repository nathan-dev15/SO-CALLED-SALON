# Sprint 1 independent QA report

**Verdict** FAIL  
**Date** 2026-12-13 (Asia/Kolkata)  
**Branch and commit** `development` at `b3f1b7ae501358b3161228f41abd92da11da5b72`  
**Git confirmation** `git log --oneline -1` returned `b3f1b7a docs: approve remaining Sprint 1 tasks and prepare QA handover`. The existing `development` worktree started clean.  
**Reviewers** Divya (functional QA), Rahul (security and code review). The primary reviewer ran the workspace commands and production header probe.

The canonical unit and browser suites passed. Supplemental Chromium runs reproduced a failed-save defect in the customer profile and registration forms. SEC-03 also remains partly fixed with High baseline severity, and the local-only advisory check was blocked. See [BUG_REPORT.md](BUG_REPORT.md).

Scope followed [QA_HANDOVER.md](QA_HANDOVER.md), [TASK_LIST.md](TASK_LIST.md), [CODE_REVIEW.md](CODE_REVIEW.md), the [baseline defects](../../BUG_REPORT.md), [coding standards](../../CODING_STANDARDS.md), [requirements](../../REQUIREMENTS.md) and [requirements baseline](../../REQUIREMENTS_BASELINE.md). Frontend scope covered both Next.js apps and shared UI on a local mock. Developer results were excluded from the evidence.

## Commands and results

Commands ran from `frontend/` on Windows with Node 22.22.0 and Corepack pnpm 10.11.0. All browser work used synthetic credentials and loopback endpoints.

| Command | Result | Observed evidence |
| --- | --- | --- |
| `corepack pnpm install --frozen-lockfile` | Passed on retry, exit 0 | The default offline store lacked Playwright 1.66.0 (exit 1, `ERR_PNPM_NO_OFFLINE_TARBALL`). The retry used the existing complete local store with `npm_config_offline=true`. pnpm reused all 146 packages and downloaded 0. |
| `corepack pnpm typecheck` | Passed, exit 0 | All three workspace projects completed `tsc --noEmit`. |
| `corepack pnpm build` | Passed, exit 0 | Clean production builds for both apps on Next.js 16.5.1, with TypeScript and page generation complete. |
| `corepack pnpm test` | Passed, exit 0 | 216 passed across 16 Vitest files. Zero failures or skips reported. |
| `corepack pnpm test:e2e` | Passed, exit 0 | 34 Chromium tests passed in 5.7 minutes with zero failed tests. All assertions finished before teardown. Playwright's Windows process-tree cleanup stalled because `taskkill /T` returned Access denied in a separate local diagnostic. The reviewer stopped the three verified listeners started by QA, and Playwright recorded a passed run. |
| `corepack pnpm audit` | Blocked, exit 1 | The command targeted loopback to honor the local-only rule and returned `ECONNREFUSED`. No local npm advisory service was available. The current dependency advisory status remains unverified. |

Ports 3000, 3001 and 8100 were checked before runs. No unrelated listeners were found. The canonical suite's listeners were released before supplemental QA.

Two production `next start` servers on loopback were probed with Chromium before the development-mode E2E suite. Ten visits passed across the web landing and three sign-ins, the admin entry twice, signed-out, root, anonymous dashboard and robots route. All ten responses had CSP, HSTS and Permissions-Policy, along with frame, referrer and MIME controls. Admin responses also carried no-store and noindex. Entry nonces were distinct across requests and matched the page scripts. No policy warnings or page errors occurred on the ten visits.

## Sprint acceptance criteria

| Task | Acceptance criterion and evidence | Result |
| --- | --- | --- |
| F-01 | `main` includes baseline `be1a341`. The `development` integration branch is present. Executed ignore checks showed `.env*` and `.claude/worktrees/` exclusions and inclusion of both tracked examples. | Pass |
| F-02 | Fresh frozen install from a local cache, workspace type check and both production builds ran via Corepack pnpm. | Pass |
| F-03 | `frontend/pnpm-lock.yaml` is tracked and the offline frozen install succeeded. | Pass |
| F-04 | Vitest executed component tests and cases for entry token, wrong-role refusal and response parsing. Playwright is installed and locked. All 11 root frontend dev dependencies declare MIT or Apache-2.0. | Pass |
| S1-04 | Repository tests verified warning and removal of one invalid salon while preserving valid rows. Page tests verified display and booking availability. The supplemental mixed-catalogue run showed two valid salons and logged the invalid one. A surviving salon completed a mock booking. | Pass |
| S1-05 | Staff role allow-list, server action arguments, weekday allow-list, end-after-start, and owner/stylist singleton profile behavior were covered by executed tests. Supplemental browser checks covered owner and stylist profiles, staff role and weekday selects, and reversed hours rejected before a write. | Pass |
| S1-06 | Admin malformed or missing code rejected before backend; guarded entry input; admin action argument checks, separate admin cookie, verified MFA, signed-out page, and individual guards on all three customer pages. Unit and mock browser results supported all criteria, including wrong entry, wrong roles, code validation and successful admin sign-out. | Pass |
| S1-07 | Shared `RecordEditor` tests covered typed text and select persistence after errors, success behavior and pending state. Owner Services and Admin Plans retained values in all four browser cases (create and edit in each app). The separate customer profile and registration forms lost name, email and phone values after a failed submit. See QA-S1-001 and the AUTH failed-submit criterion. | Shared editor passed. Customer regression check failed on existing behavior. |
| S1-08 | Both production builds returned CSP, HSTS and Permissions-Policy. Admin used rotating nonces. Zero policy complaints were recorded during ordinary production probe visits. The E2E test that deliberately verifies blocking a non-nonce script produced the expected violation in its own context. | Pass |
| S1-09 | Mock-backed Chromium covered search, salon and stylist detail, all four sign-ins, wrong-role refusal, booking hold and release, and admin separation including no links from web. | Pass |
| S1-10 | Executed booking action cases for dates before India today and impossible calendar dates, and date validation in the browser suite. The cases assert no booking backend call on rejection. | Pass |
| F-05, S1-01 to S1-03 | Outside frontend implementation acceptance. D-009 records replacement approval, D-013 records API/database design approval. The live backend was excluded and `docs/BOOKING_SCENARIOS.md` is absent from this commit. | Outside runtime scope |

## Supplemental functional checks

- **Supplemental scenarios:** 14 passed and two failed across 16 distinct Chromium scenarios. Both invocations of the temporary Node/Playwright harness returned exit 1. The harness was removed after the checks. Initial run: 11 passed, four assertion failures. Focused rerun: three passed, two failed, including a newly added registration case. Three initial failures were caused by ambiguous or incorrect test selectors and passed after the selectors were corrected. Profile retention failed both times, and registration retention failed on the focused run.
- **Discovery and booking:** Both valid salons remained visible beside one discarded record in the fixture payload. The app logged the skipped record. Completed a mock booking through one valid salon, exercised cancellation and observed updated history, and checked the reschedule link. The past-date case stopped before an availability request.
- **Management:** Role and weekday choices, the reversed-hours rejection, owner and stylist singleton profile forms, populated owner appointment and stylist calendars, the owner stylist filter and the populated personal stylist calendar passed. Owner Services and Admin Plans retained typed values after a mock HTTP 409 for each create and edit case.
- **Customer forms:** Successful registration passed. After mock HTTP 503 responses, editing an existing profile reverted the typed name, email and phone to the stored values. Failed registration cleared those three fields.
- **Responsive and screen regression:** At 320 and 390 CSS pixels, 41 routes passed per viewport (82 visits): eight public, four customer and booking, 14 owner, five stylist and ten admin. The run checked response status, selected headings and absence of document/body horizontal overflow. Browser viewport emulation was used.

## Security and code review

- Reviewed five server action modules and all 13 exports. Booking and profile actions check the customer session before protected forwarding. Web and admin management enforce role and configured permissions. Admin management also requires verified MFA. Registration and sign-in are public operations by design. Sign-out handles the caller's app cookie.
- Reviewed 32 protected pages, including 19 owner/stylist management routes, nine admin management routes, three account pages and the booking page. Each protected page checks access in the page or a called server-side component. The admin route tree and cookie namespace are separate, and static review found no reachable admin links in web or shared UI. The Chromium suite confirmed this on public, customer, owner and stylist pages and confirmed the web app has no admin routes.
- A local, pattern-based secret scan covered 187 working-tree text files, 51 commits reachable from local refs and 326 unique historical blobs. No real credentials were identified. Flagged entries were synthetic fixtures, examples, localhost test settings and prototype markup. No credential values were logged or checked against external services.
- Code review confirmed remaining input validation, duplication, logging and request efficiency findings. See the [Sprint 1 defect report](BUG_REPORT.md) and the baseline dispositions below.

## Verified known gaps

- Public web allows inline scripts in production. The header probe and source show the documented policy. The admin policy uses nonces.
- Expired sessions reach 404. A mock-backed browser visit confirmed the 404 after the fixture customer's session was expired.
- No lint script or CI workflow is present in the reviewed snapshot. The executed Vitest and Playwright suites supply test coverage.
- Source review confirmed that authoritative rate limiting and trusted client-IP handling (SEC-02), duplicate protection and stale-write protection (SEC-09) remain open. The frontend singleton and schedule checks were exercised. Backend enforcement was outside scope.

## Not tested

- Advisory results from a live registry or a current local advisory service. The local-only audit attempt could not reach an audit service.
- The unfinished backend folder or any deployed service. This includes real sign-in and MFA lifecycle, token revocation, rate limiting, verified record ownership and tenant isolation, backend audit trails, duplicate/stale write integrity, hold concurrency, and booking persistence or conflicts against a real database.
- Crafted action requests and historical router-header variant reproductions. Defensive review used source inspection, current test suites and ordinary mock-backed navigation. Findings supported only by source are identified as such.
- Authenticated flows against production-mode servers. The production probe covered headers and console behavior on the stated visits. Authenticated flows used the local development-mode mock.
- Manual accessibility review, screenshots, physical handsets, and cross-browser coverage beyond the Chromium build used for the desktop and supplemental runs.
- Completing a reschedule, form retention with JavaScript disabled, exhaustive CRUD and error cases for all screens, visual comparisons across devices, and all proposed or future product requirements. The report records the browser routes and workflows exercised.

## Baseline defect disposition

“Fixed” applies to the defect in its stated frontend scope. An unresolved backend dependency or unverified ownership check is called out explicitly. The original report retains its severity assignments.

| ID | Status | Independent evidence and remaining work |
| --- | --- | --- |
| SEC-01 | Fixed | Fresh dependency tree installed from cache. Workspace type check and both production builds passed. Shared UI declares React type packages. |
| SEC-02 | Still open | Known gap. Authoritative throttling depends on the backend or gateway. The frontend fetch helpers supply no trusted caller IP. Reviewed in source. |
| SEC-03 | Partly fixed | The Product Owner approved a backend design (D-013). Partner categories still expose writes despite the design specifying GET only. Service creation omits the required category and the frontend exposes staff management while the design specifies no endpoint methods. The authoritative backend was outside scope. |
| SEC-04 | Fixed | Staff role is constrained to `STYLIST` in the form configuration and server-side option validation. Executed unit cases reject platform and other role values. |
| SEC-05 | Partly fixed | Executed tests verified role, module, ID and form guards in the management actions. Well-formed record IDs still require the backend to enforce record ownership and tenant scope. |
| SEC-06 | Fixed | Executed unit and browser checks confirmed six digits are required before forwarding auth and the returned session must be an MFA-verified Super Admin session. Real OTP verification remains a backend dependency. |
| SEC-07 | Fixed | Production Chromium responses carried CSP, HSTS and Permissions-Policy in both apps. Admin nonces rotated and matched script attributes. Known public web inline-script allowance remains. |
| SEC-08 | Fixed | Executed repository/page cases confirmed the invalid row is logged and skipped while valid rows render and remain bookable. |
| SEC-09 | Partly fixed | Executed frontend tests confirmed singleton create refusal, weekdays and end-after-start checks. Known gap for duplicates and stale writes remains. The design currently calls out last-write-wins. |
| SEC-10 | Fixed | The tracked lockfile was accepted by the successful frozen install. |
| SEC-11 | Partly fixed | Unit, component and Chromium suites were executed. The known lint and CI gap remains. |
| SEC-12 | Fixed | All three customer pages independently call `requireCustomer`. Executed guard cases and browser role refusals. |
| SEC-13 | Still open | Source review found that sign-in replaces the local cookie without revoking its old token, and sign-out clears the cookie without checking successful backend revocation. Token replay was outside the defensive checks performed. |
| SEC-14 | Fixed | Entry validation checks input type before constant-time comparison. Executed malformed-entry unit cases. |
| SEC-15 | Still open | Session, sign-out, booking and management error paths still suppress many exceptions without structured diagnostics. The new marketplace rejection warning covers invalid records only. Source reviewed. |
| SEC-16 | Fixed | Executed past/impossible-date action cases and a browser past-date check. Rejected selections were stopped before forwarding, with the date floor in India time. |
| SEC-17 | Partly fixed | Admin sign-out returned the signed-out screen in the browser suite. Expired sessions still reach a 404, a known gap. |
| SEC-18 | Fixed | Executed ignore checks for nested environment files and worktrees. Both tracked `.env.example` files are explicitly included. |
| SEC-19 | Still open | Identical backend, provider and calendar implementations remain in both apps, and booking logic and markup remain densely packed. Source reviewed. |
| SEC-20 | Partly fixed | Customer layouts and pages share a cached session lookup per render. Management and the booking repository still perform direct validation calls, marketplace fetches remain uncached, and the unused direct dependency findings remain. Source reviewed. |

## Retest

**Verdict** PASS for the three scoped fixes

**Date** 2026-12-13 (Asia/Kolkata)

**Branch and commit** `development` at `536ccdbb4e12ff68657976d9d5924f4802751fc7`

**Git confirmation** `git log --oneline -1` returned `536ccdb Merge origin/development into sprint/01-integration`.

The verdict covers the three requested fixes in [BUG_REPORT.md](BUG_REPORT.md) and the required frontend checks. Divya retested customer behavior in Chromium. Rahul reviewed the API contract, input guards and the optional SEC-13 branch check. The earlier report above records the original run.

| Command from `frontend/` | Observed result |
| --- | --- |
| `corepack pnpm install --frozen-lockfile` | Passed, exit 0. The lockfile was current. pnpm used the existing offline store and reported the workspace was up to date. |
| `corepack pnpm typecheck` | Passed, exit 0. Shared UI, web and admin completed `tsc --noEmit`. |
| `corepack pnpm build` | Passed, exit 0. Both Next.js production builds completed. |
| `corepack pnpm test` | Passed, exit 0. 249 tests passed across 17 files. |
| `corepack pnpm test:e2e` | Passed, exit 0. All 36 Chromium tests passed in 4.0 minutes. After the assertions finished, Windows teardown stalled. The reviewer stopped only the three server processes started by this run, and Playwright recorded a passed run. |
| Focused security retest | `corepack pnpm exec vitest run apps/web/lib/actions.test.ts apps/web/features/booking/actions.test.ts apps/web/features/management/actions.test.ts apps/web/features/management/page.test.tsx` passed with exit 0. All 132 tests across four files passed. |
| Independent Chromium retest | `node <temporary harness>.mjs <absolute frontend path>` passed all five scenarios, exit 0. It covered profile and registration retries and the three owner contract cases. |

| Finding | Retest result | Evidence |
| --- | --- | --- |
| SEC-03 | Fixed in the frontend | Under the approved contract, owner Categories is read-only and the action rejects writes. Service create and edit send the required category from the five permitted options. Missing and invalid choices are rejected. Staff is absent from navigation, and the remaining route returns 404 even with a fixture that grants staff permissions. Divya’s mock recorded only GET for Categories and no Staff API call. Creating a service sent `Nails` with numeric price and duration and displayed the returned record. Rahul’s focused tests also verified the category on PATCH. |
| QA-S1-001 | Fixed | The committed browser suite and Divya’s independent run verified that after HTTP 503, profile and registration retained name, email and phone. The registration password cleared. The profile retry sent the same values and they appeared after reload. Registration succeeded after re-entering only the password and then cleared the form. |
| QA-S1-002 | Fixed | All 15 checks for unexpected form argument types on sign-in, profile update and registration returned the normal validation result and performed no mock backend request. Source review confirmed the guards run before reading or converting the form. |
| SEC-13 (optional) | Still open on this commit | Source and Git comparison confirmed `038f6da` is present on `sprint/02-backend` and its changes are absent from this `development` snapshot. Web and admin still replace the local session on re-login without revoking the old token, and their sign-out actions do not check whether server revocation succeeded. |

All runtime checks used local mock responses. Form retention was exercised after browser hydration. Live backend compatibility and actual token revocation were outside runtime scope. No application code, Git commits or remote refs were changed.
