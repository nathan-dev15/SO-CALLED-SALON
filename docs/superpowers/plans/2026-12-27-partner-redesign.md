# Salon Owner Portal Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every salon owner screen and the owner sign-in page the Super Admin design, keeping every feature.

**Architecture:** The console menu moves to `packages/ui` and both apps use it. Owner routes sit under one layout with that menu. A new `PartnerPage` draws owner screens one view at a time and falls back to the existing `ManagementPage` until a view exists, so the portal works after every task.

**Tech Stack:** Next.js 16, React 19, TypeScript strict, Tailwind, CSS modules, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-27-partner-redesign-design.md`

## Global Constraints

- No backend, API or database changes.
- No search, filters, sorting or numbered pages.
- Stylist, customer and Super Admin screens look and behave as today.
- No `style` attributes (`style-src 'self'`).
- Theme comes from `packages/ui/tokens.css` (ink `#171c19`, lime `#d6ed94`, ivory `#f4f3ed`, radius 20px).
- Save, refusal and confirm messages keep their current text.
- No `any`. No top-level `app/dashboard/loading.tsx` or `app/partner/loading.tsx`.
- Branch `feat/partner-redesign` off `development`. Commit per task with `Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>`. No merge or push without approval.
- Commands run from `frontend/`: `corepack pnpm exec vitest run <paths> --testTimeout=60000 --maxWorkers=2` and `corepack pnpm typecheck`.

## Review Focus

- A signed-out visitor, a stylist, or an owner who must change the password opens `/partner/...`: no owner menu; the existing redirect or not-found still happens. (Task 2)
- An owner with read but not write permission: no Add, Edit, Resend, Deactivate, Mark complete or No show. (Tasks 3 to 5)
- A save is refused: the side panel stays open with what was typed and the message. (Task 3)
- A salon with exactly 50 or more than 50 customers: every customer is reachable; an empty last page says so. (Task 5)
- A phone-width screen: menu opens and closes, tables become cards, every button stays reachable. (Task 10)

---

### Task 1: Share the console menu

**Files:**
- Move to `packages/ui/console/`: `apps/admin/components/console/{console-shell.tsx,console.module.css,nav-types.ts,profile-menu.tsx}`, `apps/admin/components/popover.{tsx,module.css}`
- Move to `packages/ui/`: `apps/admin/features/list/{heading.tsx,list.module.css}`
- Modify: `packages/ui/package.json` (exports `./console`, `./console/nav-types`, `./popover`, `./heading`, `./list.module.css`; `next` added to peer and dev dependencies with the apps' range), `packages/ui` types (`declare module '*.module.css'`), lockfile
- Modify: admin imports and the `vi.mock` paths in `tenants-view.test.tsx` and `users.test.tsx`
- Test: `packages/ui/console/console-shell.test.tsx` (moved)

**Interfaces:**
- Produces: `ConsoleShell({home, brandSub, accountHref?, defaultCollapsed, groups, user, signOut, children})`; `ListHeading({title, lead, action})`; `NavGroup`, `ConsoleUser`.

- [ ] **Step 1:** Add failing tests: with `home="/partner/dashboard"` and `brandSub="Salon owner"`, the brand links to `/partner/dashboard` and reads "Salon owner"; without `accountHref` the profile menu has no "My profile" link.
- [ ] **Step 2:** Run `vitest run packages/ui/console`. Expected: FAIL.
- [ ] **Step 3:** Move the files with `git mv`, add the three props (`accountHref` passed to `ProfileMenu`), and add icons for `salon, branches, services, working-hours, holidays, stylist-day-off, customers, subscriptions, calendar, stylist-calendar`. Admin's layout passes `home="/dashboard" brandSub="Super admin" accountHref="/dashboard/account"`.
- [ ] **Step 4:** Run `vitest run apps/admin packages/ui` and `corepack pnpm typecheck`. Expected: PASS.
- [ ] **Step 5:** Commit `refactor(ui): share the console menu between portals`.

### Task 2: Owner layout and frame

**Files:**
- Move: every folder of `apps/web/app/partner/` except `login` into `apps/web/app/partner/(console)/`
- Create: `apps/web/app/partner/(console)/layout.tsx`, `apps/web/features/partner/{page.tsx,frame.tsx,nav.ts}`
- Modify: `apps/web/app/globals.css` (import `tokens.css` before `responsive.css`), `features/management/{page.tsx,day-off-page.tsx}`
- Test: `apps/web/features/partner/layout.test.tsx`; update the menu tests in `management/page.test.tsx`

**Interfaces:**
- Produces: `ownerNav(permissions: readonly string[]): NavGroup[]` with the spec's five groups; `PartnerFrame({title, lead, action?, suspended, children})`; `PartnerPage({slug, query}: {slug: string; query: Record<string, string | string[] | undefined>})`.

- [ ] **Step 1:** Failing tests: `ownerNav` with all permissions returns groups `Home, Bookings, Salon, Team, Business` and no `staff`; with only `tenant_admin.services.read` returns one group with "Services". The layout renders only its children for no session, a `STYLIST` session, and `must_change_password`.
- [ ] **Step 2:** Run `vitest run apps/web/features/partner`. Expected: FAIL.
- [ ] **Step 3:** Write the layout on the pattern of `apps/admin/app/dashboard/layout.tsx` (`home="/partner/dashboard"`, `brandSub="Salon owner"`, cookie `console-menu`). `ManagementPage` and `DayOffPage` render without `DashboardShell` when the role is `TENANT_ADMIN`. `PartnerPage` delegates to `ManagementPage`; point the owner `page.tsx` files at it (day off keeps `DayOffPage`).
- [ ] **Step 4:** Run `vitest run apps/web` and typecheck. Expected: PASS. Open a customer page and `/stylist/availability`: unchanged.
- [ ] **Step 5:** Commit `feat(web): owner portal side menu`.

### Task 3: Services and Branches

**Files:**
- Modify: `packages/ui/management.tsx`
- Create: `apps/web/features/partner/{edit-drawer.tsx,views/services.tsx,views/branches.tsx}`
- Test: `apps/web/features/partner/{services,branches}.test.tsx`

**Interfaces:**
- Produces: `Field.label?: string`; `RecordEditor` props `heading?: string`, `onSaved?: () => void` (defaults leave other portals unchanged); `EditDrawer({buttonLabel, title, fields, action, row?})`; views take `{rows, canWrite, nextHref?}`.

- [ ] **Step 1:** Failing tests: services table shows name, price as `money()`, duration in minutes and category; "Add service" opens a panel with the four fields and the five categories; "Edit" keeps the stored category; a refused save keeps the typed values and shows the message; a saved one closes the panel; without write permission there is no Add or Edit. Same shape for branches (name, address, phone).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** `EditDrawer` wraps `Drawer` and `RecordEditor`; views use `DataTable` and `EmptyState`; `PartnerPage` routes the two slugs to them, with "Next page" when `next_cursor` is set.
- [ ] **Step 4:** Run `vitest run apps/web packages/ui` and typecheck. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): redesign owner services and branches`.

### Task 4: Stylists

**Files:**
- Create: `apps/web/features/partner/views/stylists.tsx`
- Modify: `features/management/stylist-actions.tsx` (classes only, `ui-btn`)
- Test: `apps/web/features/partner/stylists.test.tsx`

- [ ] **Step 1:** Failing tests: status badges "Invited", "Active", "Deactivated"; resend only on invited rows; deactivate asks first; add and edit in a panel; nothing but the table without write permission.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Table with `StylistActions` and `EditDrawer` in the actions column.
- [ ] **Step 4:** Run, including `stylist-actions.test.tsx`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): redesign owner stylists`.

### Task 5: Appointments and Customers

**Files:**
- Create: `apps/web/features/partner/views/{appointments.tsx,customers.tsx}`
- Modify: `features/management/repository.ts` (`readModule`), `features/management/appointment-actions.tsx` (export `OutcomeButtons({id})`)
- Test: `apps/web/features/partner/{appointments,customers}.test.tsx`

- [ ] **Step 1:** Failing tests: dates use `istDateTime`; statuses read Confirmed, Completed, Cancelled, No show; `OutcomeButtons` only on a confirmed row that has ended, and only with write permission; "Deleted account" still shows. Customers: the backend is asked with `offset=50` for the second page; 50 rows give a "Next page" link; 49 give none.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** For `TENANT_ADMIN` customers, `readModule` turns a numeric cursor into `offset` (with `limit` 50) and sets `next_cursor` to `offset + 50` when 50 rows come back. Build the two views; the separate "Mark outcome" section is not rendered for the owner.
- [ ] **Step 4:** Run `vitest run apps/web`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): redesign owner appointments and customers`.

### Task 6: Calendars

**Files:**
- Create: `apps/web/features/partner/views/calendar.tsx`
- Modify: `features/management/calendar.tsx` (optional `dayClass`, `eventClass`; defaults are today's classes)
- Test: `apps/web/features/partner/calendar.test.tsx`

- [ ] **Step 1:** Failing tests: the date picker holds `from`; seven day columns; the stylist picker appears on `stylist-calendar` only.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Card around the date form and `Calendar`, with the owner classes.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): restyle owner calendars`.

### Task 7: Overview, Subscription, Salon profile, Categories, Working hours, Holidays

**Files:**
- Create: `apps/web/features/partner/views/{overview,subscription,salon-profile,categories,working-hours,holidays}.tsx`
- Modify: `features/account/delete-account-panel.tsx` and `suspended-banner.tsx` only if their look clashes (text unchanged)
- Test: `apps/web/features/partner/other-screens.test.tsx`; move the owner cases out of `management/page.test.tsx`

- [ ] **Step 1:** Failing tests: six `Metric` cards on Overview; subscription shows plan, price, term, status, and the empty state when there is none; salon profile has Edit (no Add) and the delete-account panel; categories has no form; working hours and holidays add and edit in a panel; the suspended banner shows on each owner screen.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Build the views; `PartnerPage` no longer delegates to `ManagementPage` for any owner slug.
- [ ] **Step 4:** Run `vitest run apps/web`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): redesign the remaining owner screens`.

### Task 8: Stylist day off

**Files:**
- Create: `apps/web/features/partner/day-off.tsx`
- Modify: `features/management/day-off-manager.tsx` (optional class props; stylist look unchanged), `app/partner/(console)/stylist-day-off/page.tsx`
- Test: `apps/web/features/management/day-off.test.tsx` (existing must pass)

- [ ] **Step 1:** Failing test: the owner screen shows the frame heading "Stylist day off", the stylist picker with `aria-current`, and the "Add a day off" form.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Owner version in `PartnerFrame`; remove the owner branch from `DayOffPage`.
- [ ] **Step 4:** Run. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): redesign owner day off`.

### Task 9: Owner sign-in

**Files:**
- Modify: `apps/web/app/partner/login/page.tsx`
- Create: `apps/web/app/partner/login/sign-in.module.css`
- Test: `apps/web/features/partner/sign-in.test.tsx`

- [ ] **Step 1:** Failing test: heading "Salon owner sign in", Email, Password, "Sign in", "Forgot password?", "Home", and the password-changed note.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Page frame and card like `apps/admin/app/[entry]/page.tsx`. `LoginForm` is shared with customers and stylists and is not edited: style it from the wrapper's CSS module.
- [ ] **Step 4:** Run, plus `components/login-form.test.tsx`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(web): redesign owner sign-in`.

### Task 10: Browser tests and final checks

**Files:**
- Modify: `frontend/e2e/{responsive,accessibility,day-off}.spec.ts`

- [ ] **Step 1:** Update owner expectations: the menu has the spec's labels; "Save" is reached by opening "Add ..." or "Edit" first.
- [ ] **Step 2:** Run `corepack pnpm exec playwright test`. Expected: PASS, or each failure shown to be present on `development` too.
- [ ] **Step 3:** Run the whole `vitest` suite, `corepack pnpm typecheck` and `corepack pnpm build`. Expected: all pass.
- [ ] **Step 4:** In the browser at phone and desktop width, check every owner screen and confirm no console content-security errors.
- [ ] **Step 5:** Commit `test(web): browser tests for the owner redesign`.
