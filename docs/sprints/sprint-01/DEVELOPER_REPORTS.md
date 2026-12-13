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
