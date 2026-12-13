# Sprint 1 developer reports

```
Developer / task ID:
Implementation summary:
Changed files:
Branch and commit:
Unit test commands:
Passed / failed counts:
Build result:
Acceptance criteria check:
Remaining issues and dependencies:
Review request:
```

## Priya: F-02, F-03, F-04, S1-07 (SUBMITTED_FOR_REVIEW)

Branch `feat/F-02-foundation`, one commit per task, not pushed or merged. Commands run from `frontend/` on Windows, Node 22.22.0, pnpm 10.11.0 through corepack.

### F-02: fix the build
- **Summary:** reproduced SEC-01 first (TS7016 from `packages/ui`). Added the React type packages there; root scripts now call `corepack pnpm`; committed the settings `next build` writes into both `tsconfig.json` files; ignored the generated `next-env.d.ts`.
- **Changed files:** `frontend/package.json`, `frontend/.gitignore`, `frontend/packages/ui/package.json`, `frontend/apps/{web,admin}/tsconfig.json`
- **Commit:** `907bf3e`
- **Unit test commands / counts:** none existed yet.
- **Build result:** clean `corepack pnpm install`, `typecheck` and `build` passed for both apps.
- **Acceptance:** met.

### F-03: lockfile
- **Summary:** committed the lockfile (SEC-10).
- **Changed files:** `frontend/pnpm-lock.yaml`
- **Commit:** `18075cb`
- **Unit test commands / counts:** none existed yet.
- **Build result:** `corepack pnpm install --frozen-lockfile` from empty `node_modules` passed, then `typecheck` and `build` passed; lockfile unchanged.
- **Acceptance:** met.

### F-04: unit test setup
- **Summary:** Vitest 5.1.2 with Testing Library and jsdom 29; `*.test.ts` runs in Node, `*.test.tsx` in jsdom, next to the code in `apps/` or `packages/`. First tests cover the admin entry token, role refusal (sign-in and management access), backend response parsing and the record components. Playwright 1.66.0 and Chromium installed; `corepack pnpm test:e2e` and a minimal `playwright.config.ts` are ready for `e2e/`. `typecheck` now also covers `packages/ui`.
- **Changed files:** `frontend/{package.json,pnpm-lock.yaml,vitest.config.mts,playwright.config.ts}`, `frontend/test/`, `frontend/packages/ui/{package.json,tsconfig.json,management.test.tsx}`, `frontend/apps/{web,admin}/tsconfig.json`, `frontend/apps/admin/lib/entry.test.ts`, `frontend/apps/web/lib/actions.test.ts`, `frontend/apps/web/features/{management,marketplace}/repository.test.ts`
- **Commit:** `a245d61`
- **Unit test commands / counts:** `corepack pnpm test`: 24 passed, 0 failed (5 files).
- **Build result:** frozen install, `typecheck` and `build` passed. Chromium launched headless. `test:e2e` exits 1 with "No tests found", as expected before S1-09.
- **Acceptance:** met. Lint and CI (also named in SEC-11) are not part of this task and are still missing.

### S1-07: forms keep values after an error
- **Summary:** React resets a form after its `action` runs, even on failure. `RecordEditor` now submits from `onSubmit` and resets only when the action returns exactly `Saved.`. Added option fields.
- **Changed files:** `frontend/packages/ui/management.tsx`, `management.test.tsx`
- **Commit:** `8e9dec0`
- **Unit test commands / counts:** `corepack pnpm test`: 34 passed, 0 failed (5 files). Before the change, 6 of the 13 component tests failed.
- **Build result:** `typecheck` and `build` passed for both apps.
- **Browser check:** Chromium, `next dev`, mock backend, owner Services page: values kept after failed add and edit; add form cleared and edit form showed stored values after success. Admin forms and the option select were not checked in a browser (no app uses options yet).
- **Acceptance:** met. No app form code changed.
- **For Meera:** `Field` has `options?: readonly string[]`. It renders a required select; underscores show as spaces but the raw value is submitted; `type` is ignored. A stored value outside the list shows "Select…" so it is not silently replaced. `Module.fields` in `features/management/config.ts` needs the property (or use the `Field` type). The select is not a security check: `repository.ts` must still validate the value.

### Remaining issues and dependencies
- `next dev` writes an untracked `AGENTS.md` into the app folder (seen in `apps/web`; I deleted mine). Decide whether to commit it, ignore it or turn it off (`agentRules` in `next.config.ts`).
- Ananya: S1-09 will need a `webServer` entry in `frontend/playwright.config.ts`, which I own. `e2e/` is not covered by `typecheck`.
- Test files are type-checked by `typecheck` and `next build`, so a type error in a test fails the build.
- jsdom is held at 29 because 30 and later need Node 22.22.2 or newer.
- Before JavaScript loads, a failed save still clears typed values.
- Uncommitted changes by others in `docs/`, `AGENTS.md` and `.claude/` were left unstaged.

**Review request:** Arjun, please review the four commits.

## Meera: S1-05 (SUBMITTED_FOR_REVIEW)

Branch `feat/S1-05-meera`, not pushed or merged. Commands run from `frontend/` on Windows.

- **Summary:**
  - Staff `role` is a select with `STYLIST` only. `day` (owner working hours, stylist availability) is a select of `Monday` to `Sunday`.
  - The server checks every value again, and refuses an end time that is not after the start time.
  - Server action arguments (SEC-05): the role must match the session and the slug must exist in that role's modules, otherwise 404 as before. An id must be absent or match `^[A-Za-z0-9_-]{1,64}$` and the form must be `FormData`, otherwise `Invalid request.`. Nothing refused reaches the backend's write routes.
  - `moduleFor` now requires strings: a slug sent as `['services']` was accepted before. An empty id used to create a record; it is now refused.
  - Salon profile and stylist profile have no "Add record" form, and the server refuses to create a record there.
- **Changed files:** `frontend/apps/web/features/management/{config.ts,repository.ts,page.tsx,actions.test.ts,page.test.tsx}`
- **Commit:** `b662dd4`
- **Unit test commands / counts:** `corepack pnpm test`: 109 passed, 0 failed (7 files; 75 tests are new). With the new tests and the old code: 43 failed, 66 passed.
- **Build result:** `corepack pnpm install --frozen-lockfile`, `typecheck` and `build` passed for both apps.
- **Browser check:** Chromium, `next dev -p 3200`, mock backend on 8200: 19 passed, 0 failed. It covered both profiles, the staff and weekday lists, end before start, and tampered server action requests (other role value, create on salon profile, path, object, very long and empty ids). The script was temporary and is not committed. Servers stopped; the generated `apps/web/AGENTS.md` was deleted.
- **Acceptance criteria:** staff role from a fixed list, action arguments validated, no "Add record" on profiles, weekday and end-after-start checked: met.

### Remaining issues and dependencies
- **Priya (`packages/ui/management.tsx`):** pages with an option field log a dev-only React "unique key" warning from `FieldControl`. In the compiled code, `key` after `{...shared}` makes Turbopack use `createElement` with a `children` array. Likely fix, not tried: `<select key={value} {...shared}`. Behaviour is unaffected.
- **Backend:** `day` is sent as the full English name. The approved design says "weekday name" without fixing the spelling, so Sprint 3 must accept exactly these. A stored value spelled otherwise shows "Select…".
- **Backend:** the salon and stylist profile rows must be created by the backend; the UI can only edit them.
- **Staff screen:** the approved design does not grant `tenant_admin.staff.*` and accepts no role field (C2, Q3). With that backend the screen is hidden; whether to remove it is open.
- **SEC-09 rest:** duplicates, overlapping hours and stale edits are not handled here; they need backend checks.
- **Admin copy (Ananya, `05c9e12`):** same accept rule and same message. One difference: for an unknown role or slug, admin returns `Invalid request.` and web returns 404.
- **Docs (Arjun):** `docs/API_CONTRACT.md` lines 140-141 still call `role` and `day` free text.

**Review request:** Arjun, please review `b662dd4`.


## Ananya: S1-06, S1-10, S1-08, S1-09 (SUBMITTED_FOR_REVIEW)

Branch `feat/S1-06-ananya`, one commit per task, not pushed or merged. Commands run from `frontend/` on Windows, Node 22.22.0, pnpm 10.11.0 through corepack. No dependency, `package.json` or `tsconfig` change.

### S1-06: sign-in and admin hardening
- **Summary:** admin sign-in needs a six-digit code before the backend is called (SEC-06); a non-string entry is refused (SEC-14); every account page checks the customer role itself (SEC-12); admin sign-out lands on a new `/signed-out` page that does not reveal the entry address (SEC-17, sign-out part); the admin management action validates its arguments (SEC-05).
- **Argument rule (shared with S1-05):** role and slug are strings naming an existing admin module, the role must match the session, the id is absent or matches `^[A-Za-z0-9_-]{1,64}$`, the form is `FormData`. It is checked in `features/management/actions.ts`. Bad arguments return "Invalid request."; a session with another role gets 404.
- **Changed files:** `apps/admin/lib/{actions,entry}.ts`, `apps/admin/features/management/{actions,config}.ts`, `apps/admin/app/signed-out/page.tsx`, `apps/web/lib/session.ts`, `apps/web/app/account/{layout,page}.tsx`, `apps/web/app/account/{appointments,profile}/page.tsx`, tests beside them.
- **Commit:** `05c9e12`
- **Unit test commands / counts:** `corepack pnpm test`: 93 passed, 0 failed (8 files). Before the fix 37 tests failed; one of those was a mistake in my own test, corrected.
- **Build result:** `typecheck` and `build` passed.
- **Runtime check:** production builds, Chromium, mock backend over HTTPS with a throwaway certificate (not committed): 23 passed, 0 failed, including plan add and edit, sign-out, and the SEC-12 segment request with router headers.
- **Acceptance:** met.

### S1-10: booking date validation
- **Summary:** dates must be real calendar dates, today or later in India time, checked before the backend (SEC-16). New message "Choose a valid date, today or later."; the date picker starts at today.
- **Changed files:** `apps/web/features/booking/{model,actions,date}.ts`, `wizard.tsx`, `actions.test.ts`
- **Commit:** `43e1e92`
- **Unit test commands / counts:** `corepack pnpm test`: 120 passed, 0 failed (9 files). Before the fix: 19 failed, 8 passed in the new file.
- **Build result:** `typecheck` and web `build` passed.
- **Acceptance:** met. The 60-day limit (approved decision 6) is not part of this task and is not enforced.

### S1-08: security headers
- **Summary:** both apps send CSP, Permissions-Policy and, in production builds, HSTS (SEC-07). Admin uses a per-request nonce (`proxy.ts`), so all its pages now render per request. Web sets its CSP in `next.config.ts`.
- **Changed files:** `apps/web/next.config.ts`, `apps/admin/{next.config,proxy}.ts`, `apps/admin/app/layout.tsx`, three test files. `proxy.ts` and the layout are beyond the two files listed for the task.
- **Commit:** `8e7bbf4`
- **Unit test commands / counts:** `corepack pnpm test`: 132 passed, 0 failed (12 files). These header tests were written with the code, not run against the old config first.
- **Build result:** `typecheck` and `build` passed.
- **Header and console check:** production builds, Chromium, 42 page visits across both apps and all four roles: no policy violations, no console errors, pages hydrated, an injected inline handler blocked on admin (85 passed, 0 failed).
- **Acceptance:** met, with the web limitation below.

### S1-09: end-to-end smoke tests
- **Summary:** `e2e/` with a mock backend; `webServer` added to `playwright.config.ts`. Covers discovery, sign-in per role, wrong-role refusal, booking hold and past date, admin refusal and sign-out, no admin links, CSP and Permissions-Policy. Every test fails on a policy violation.
- **Changed files:** `frontend/e2e/`, `frontend/playwright.config.ts`
- **Commit:** `a7f7fec`
- **Test commands / counts:** `corepack pnpm test:e2e`: 34 passed, 0 failed, on two runs in a row.
- **Build result:** after S1-09 work, frozen install, `typecheck` and `build` passed; `corepack pnpm test`: 132 passed, 0 failed.
- **Acceptance:** met.

### Remaining issues and dependencies
- **Web CSP still allows inline scripts** (`script-src 'self' 'unsafe-inline'`), so it does not stop injected inline script. A nonce needs `apps/web/proxy.ts` (not in my files) and makes the static pages render per request. Arjun to decide.
- HSTS is `max-age=63072000; includeSubDomains`, without preload. Confirm `includeSubDomains` once the domain and hosting are chosen.
- The end-to-end tests run `next dev`, because a production server refuses a non-HTTPS backend. HSTS and the production CSP are covered by unit tests and the one-off browser check, not by `test:e2e`.
- `e2e/` is not covered by `typecheck`; I ran `tsc` over it by hand with no errors.
- `next dev` writes `AGENTS.md` into both app folders; I deleted the ones my runs made. Every `test:e2e` run will recreate them.
- An expired session still ends on 404 (SEC-17, backlog PB-12).
- One `vitest` run took about 20 minutes and a worker failed to start; reruns took seconds. I did not find the cause.

**Review request:** Arjun, please review the four commits.


## Priya: S1-04 and option field warning (SUBMITTED_FOR_REVIEW)

Branch `feat/S1-04-priya`, not pushed or merged. Commands run from `frontend/` on Windows.

### S1-04 (SEC-08), commit `9d12792`
- **Summary:** each salon record is validated on its own. A bad one is skipped and logged with `console.warn` (position, id if it passes the schema, field path and error code; no record contents). A response that is not a list is still reported as unavailable, and so is a non-empty list with no valid record, so a broken contract does not show as "no salons".
- **Changed files:** `frontend/apps/web/features/marketplace/{repository.ts,repository.test.ts,pages.test.tsx}`
- **Tests:** with the new tests and the old code: 6 failed, 5 passed (marketplace folder). After the fix: 11 passed. Full suite at this commit: 117 passed, 0 failed (8 files). `typecheck` passed.
- **Acceptance:** met. The invalid record is skipped and logged; the others are listed on `/discover` and the salon page keeps "Book appointment" (page tests). A booking against a running backend was not run.

### Option field warning (reported by Meera), commit `7a666ed`
- **Cause:** as Meera found. Next's compiler (SWC) turns `key` after a spread into `createElement` with `children` in the props, and React then warns about the static options. Vitest's compiler does not, so a plain component test passed on the old code.
- **Fix:** `key` moved before the spread in `FieldControl`.
- **Changed files:** `frontend/packages/ui/{management.tsx,management.warnings.test.tsx,package.json}`, `frontend/pnpm-lock.yaml`. The test compiles the component with the installed Next's SWC (`next/dist/build/swc`, an internal path that a Next upgrade could move). `@types/node` was added to `packages/ui` for it (3 lockfile lines, no new package).
- **Tests:** on the old code the new test failed with the `FieldControl` key warning; after the fix it passes.

### Results at `7a666ed`
- `corepack pnpm install --frozen-lockfile`: passed.
- `corepack pnpm test`: 118 passed, 0 failed (9 files).
- `corepack pnpm typecheck`: passed.
- `corepack pnpm build`: passed for both apps.
- Not run: browser or `next dev` check, Playwright.

### Remaining issues
- A record is one salon: a single bad service or stylist still hides that whole salon (not the others).
- A bad record is logged on every request until the data is fixed.

**Review request:** Arjun, please review `9d12792` and `7a666ed`.

 feat/QA-1-meera
## Meera: QA-1 owner screens match the approved API, SEC-03 (SUBMITTED_FOR_REVIEW)

Branch `feat/QA-1-meera`, not pushed or merged. Commands run from `frontend/` on Windows.

- **Summary:** Categories is read-only (no forms; the action refuses a write). Creating or editing a service requires a category from the five marketplace names, taken from `features/marketplace/model.ts`; any other value is rejected before the backend. The staff module is removed, so it is not in the menu, `/partner/staff` is not found and its action cannot write.
- **Changed files:** `frontend/apps/web/features/management/{config.ts,actions.test.ts,page.test.tsx}`
- **Tests:** new tests on the old code (management folder): 21 failed, 74 passed. After the fix, `corepack pnpm test`: 228 passed, 0 failed (16 files).
- **Typecheck and build:** passed. The first typecheck failed in `packages/ui` on `node:` imports; `corepack pnpm install --frozen-lockfile` in this worktree fixed it, with no lockfile change.
- **Playwright:** a temporary, uncommitted copy of the config on ports 3200, 3201 and 8200. Full run: 33 passed, 1 failed (admin "404 for a visitor", 90 s timeout). `admin.spec.ts` alone afterwards: 7 passed.
- **Acceptance:** categories read-only, met; new services send an accepted category, met; staff screen not offered, met.
- **Not run:** the services form in a real browser, and any call to a real backend.
- **Open, outside this task:** `app/partner/staff/page.tsx` is kept and now returns not found (it can be deleted). A stored service with no category, or one outside the five, must be given one before it can be saved. Section 7.4 lists optional `city`, `area` and `description` for salon and branches, and says a new branch is listed only once it has a city; the owner forms do not offer these fields.

**Review request:** Arjun, please review.
=======
## Ananya: QA-2 and QA-3 (SUBMITTED_FOR_REVIEW)

Branch `feat/QA-2-ananya`, not pushed or merged. Commands run from `frontend/` on Windows. Mock backend only.

### QA-2 (QA-S1-001), commit `1760d4e`
- **Summary:** `ProfileForm` submits from `onSubmit`, as `RecordEditor` does, so React no longer resets it after a failed save. The password is still cleared after every reply, and an accepted registration still empties the form. A successful profile save now leaves the saved values on screen instead of putting the old ones back.
- **Changed files:** `frontend/apps/web/features/booking/{profile-form.tsx,profile-form.test.tsx}`, `frontend/e2e/{customer-forms.spec.ts,mock-backend.mjs}`
- **Tests before the fix:** component 5 failed, 1 passed (the passing one holds the existing success behaviour); Playwright 2 failed.

### QA-3 (QA-S1-002), commit `185def4`
- **Summary:** web sign-in, profile update and registration return their usual invalid-input message for an argument that is not `FormData`, with no backend call.
- **Changed files:** `frontend/apps/web/lib/{actions.ts,actions.test.ts}`, `frontend/apps/web/features/booking/{actions.ts,actions.test.ts}`
- **Tests before the fix:** 15 failed (10 booking, 5 sign-in).

### Results at `185def4`
- `corepack pnpm test`: 237 passed, 0 failed (17 files).
- `corepack pnpm test:e2e`: 36 passed, 0 failed.
- `corepack pnpm build` and `typecheck`: passed.
- **Acceptance:** both tasks met.

### Notes
- This worktree needed `corepack pnpm install --frozen-lockfile` (for `@types/node` in `packages/ui`) and a build (stale `apps/admin/.next` types) before `typecheck` passed. No tracked file changed.
- Outside these tasks: `components/login-form.tsx` still uses a plain form action, so a failed sign-in should also clear the typed email. Seen in source, not reproduced. Arjun to decide.

**Review request:** Arjun, please review `1760d4e` and `185def4`.

