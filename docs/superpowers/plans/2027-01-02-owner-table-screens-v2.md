# Owner Table Screens v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wrap owner table screens in cards, add a styled Pager component, and add client-side status filtering to the stylists screen.

**Architecture:** Thin wrapper components (`Pager`, `StatusFilter`) inside `apps/web/features/partner/` compose around the existing shared `DataTable`. `TableScreen` gains a `ui-card` wrapper and a `Pager` at the bottom. Categories and stylists get screen-specific enhancements. No shared `@salon/ui` changes.

**Tech Stack:** Next.js 16 / React 19 / TypeScript strict / CSS modules / Vitest

**Spec:** `docs/superpowers/specs/2027-01-02-owner-table-screens-v2-design.md`

## Global Constraints

- Shared `DataTable` from `@salon/ui` must not be changed.
- No `any`. TypeScript strict mode.
- CSS modules for new styles; `ui-card`, `ui-chip`, `ui-chip-active`, `ui-btn`, `ui-btn-outline` from `packages/ui/tokens.css` for card/chip/button styling.
- Cursor-based API contract unchanged: `next_cursor` string or absent, `limit` query param.
- No backend changes.
- Filter chips use `ui-chip` / `ui-chip-active` classes already in tokens.css.
- Mobile responsive behavior (cards below 1024px via `responsive.css`) must not break.

## Review Focus

1. **Empty cursor on page 1:** Pager receives no cursor on the first page — Previous must be disabled and page number must be 1, not 0 or NaN.
2. **All-filtered-out empty state:** when every stylist is filtered out by a status chip, the empty state must say "No {status} stylists", not the generic "No stylists yet".
3. **Filter chip with zero count:** a status that has 0 matches must still show as a selectable chip (e.g. "Deactivated (0)"), not be hidden.
4. **Pager with exactly one page:** when there are rows but no `next_cursor` and no cursor param, Pager renders with both buttons disabled and shows "Page 1" — not hidden entirely.
5. **Status query param injection:** `?status=<script>` or `?status=unknown` must not crash or render raw HTML; unknown statuses fall back to "All".

---

### Task 1: Pager component and TableScreen card wrapper

**Files:**
- Create: `apps/web/features/partner/pager.tsx`
- Create: `apps/web/features/partner/pager.module.css`
- Modify: `apps/web/features/partner/table-screen.tsx`
- Modify: `apps/web/features/partner/page.tsx` (pass `page` number to TableScreen)
- Test: `apps/web/features/partner/pager.test.tsx`

**Interfaces:**
- Consumes: `nextHref` from `page.tsx` (existing), `RecordRow[]` from `readModule` (existing)
- Produces:
  - `Pager({page, hasNext, prevHref, nextHref}: {page: number; hasNext: boolean; prevHref?: string; nextHref?: string}): ReactNode` — a `<nav aria-label="Pagination">` with Previous/Next links and "Page N" text.
  - `TableScreen` gains `page: number` prop and wraps its content in a `<section className="ui-card">`, with `Pager` at the bottom replacing the bare "Next page" link.

- [ ] **Step 1: Write the failing tests in `pager.test.tsx`**

```typescript
// Test 1: renders page text and navigation
// - Render Pager with page=1, hasNext=true, nextHref='/partner/stylists?cursor=abc'
// - Expect nav with aria-label "Pagination"
// - Expect text "Page 1"
// - Expect Previous link/button to be disabled (aria-disabled or disabled)
// - Expect Next link with href containing cursor

// Test 2: page 2 with previous
// - Render Pager with page=2, hasNext=true, prevHref='/partner/stylists', nextHref='...'
// - Expect "Page 2"
// - Expect Previous link with the prevHref
// - Expect Next link active

// Test 3: last page (no next)
// - Render Pager with page=3, hasNext=false, prevHref='...'
// - Expect "Page 3"
// - Expect Next to be disabled
// - Expect Previous active

// Test 4: single page (page=1, hasNext=false)
// - Render Pager with page=1, hasNext=false
// - Expect "Page 1"
// - Expect both Previous and Next disabled

// Test 5 (Review Focus): empty cursor gives page 1
// - Integration test via PartnerPage: render stylists with no cursor in query, rows present, no next_cursor
// - Expect "Page 1" in the nav
// - Expect both pager buttons disabled
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/pager.test.tsx --reporter=verbose`
Expected: FAIL — module `./pager` not found

- [ ] **Step 3: Implement `Pager` in `pager.tsx`**

`Pager` is a server component. Props: `page: number`, `hasNext: boolean`, `prevHref?: string`, `nextHref?: string`. Renders `<nav aria-label="Pagination" className={styles.pager}>` containing:
- Previous: `<Link>` when `prevHref` is set, otherwise a `<span>` with `aria-disabled="true"` and `ui-btn ui-btn-outline` class.
- Text: `<span className={styles.text}>Page {page}</span>`
- Next: `<Link>` when `nextHref` is set, otherwise a `<span>` with `aria-disabled="true"`.

Both links use `ui-btn ui-btn-outline` class. Disabled spans use `opacity: 0.45; pointer-events: none`.

- [ ] **Step 4: Create `pager.module.css`**

```css
.pager { display: flex; align-items: center; justify-content: center; gap: 16px; padding: 16px 0 4px }
.text { color: var(--muted); font-size: 14px }
```

- [ ] **Step 5: Modify `TableScreen` in `table-screen.tsx`**

- Add `page: number` to `TableScreen` props.
- Wrap the existing `<>...</>` fragment in `<section className="ui-card">`.
- Replace the `{nextHref && <Link ...>}` block with `<Pager page={page} hasNext={Boolean(nextHref)} prevHref={page > 1 ? prevHref : undefined} nextHref={nextHref} />`.
- Add `prevHref?: string` to props so the caller can pass the previous page URL.

Updated signature: `TableScreen({desc, rows, canWrite, page, nextHref, prevHref}: {desc: Descriptor; rows: RecordRow[]; canWrite: boolean; page: number; nextHref?: string; prevHref?: string})`

- [ ] **Step 6: Modify `page.tsx` to compute page number**

In the table-screen branch (around line 93):
- Derive `page`: if no `cursor` query param, page = 1; otherwise page = `parseInt(query.page as string) || 2`. Track page number via a `page` query param alongside `cursor`.
- Build `nextHref`: if `data?.next_cursor`, set to `/partner/${slug}?cursor=${encodeURIComponent(data.next_cursor)}&page=${page + 1}`.
- Pass `page` to `TableScreen`.

**Approach for Previous:** Pager is `'use client'`. Previous uses `router.back()` from `next/navigation` (the spec's suggested "simplest approach"). Next uses `<Link>`. On page 1, Previous is disabled. This handles cursor history correctly without storing cursor chains.

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/pager.test.tsx --reporter=verbose`
Expected: PASS (all 5 tests)

- [ ] **Step 8: Run the full partner test suite**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/ --reporter=verbose`
Expected: All existing tests pass (stylists, other-screens, etc.)

- [ ] **Step 9: Commit**

```bash
git add apps/web/features/partner/pager.tsx apps/web/features/partner/pager.module.css apps/web/features/partner/pager.test.tsx apps/web/features/partner/table-screen.tsx apps/web/features/partner/page.tsx
git commit -m "feat(partner): pager component and card wrapper for table screens"
```

---

### Task 2: Categories card wrapper

**Files:**
- Modify: `apps/web/features/partner/views/categories.tsx`
- Modify: `apps/web/features/partner/other-screens.test.tsx` (add card assertion)

**Interfaces:**
- Consumes: `CategoriesView` (existing), `ui-card` class from tokens.css
- Produces: `CategoriesView` now wraps its DataTable in a `<section className="ui-card">`.

- [ ] **Step 1: Write the failing test**

In `other-screens.test.tsx`, add to the `owner categories` describe block:

```typescript
it('wraps the table in a card', async () => {
  await open('categories', {rows: [{id: '1', values: {name: 'Hair', description: 'Cuts'}}]});
  const table = screen.getByRole('table');
  // The table's containing section has the ui-card class
  expect(table.closest('section')).toHaveClass('ui-card');
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/other-screens.test.tsx -t "wraps the table in a card" --reporter=verbose`
Expected: FAIL — no `<section>` ancestor, or it doesn't have `ui-card`

- [ ] **Step 3: Wrap CategoriesView in a card section**

In `categories.tsx`, wrap the `<DataTable>` in `<section className="ui-card">`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/other-screens.test.tsx --reporter=verbose`
Expected: PASS (all categories tests including the new one)

- [ ] **Step 5: Run the full partner test suite**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/ --reporter=verbose`
Expected: All pass

- [ ] **Step 6: Commit**

```bash
git add apps/web/features/partner/views/categories.tsx apps/web/features/partner/other-screens.test.tsx
git commit -m "feat(partner): wrap categories in ui-card"
```

---

### Task 3: Stylists status filter

**Files:**
- Create: `apps/web/features/partner/views/status-filter.tsx`
- Create: `apps/web/features/partner/views/status-filter.module.css`
- Modify: `apps/web/features/partner/views/stylists.tsx` (add filter to the descriptor or wrap the view)
- Modify: `apps/web/features/partner/page.tsx` (pass query `status` param for client-side filtering)
- Test: `apps/web/features/partner/stylists.test.tsx` (add filter tests)

**Interfaces:**
- Consumes: `RecordRow[]` from `readModule` (existing), `query.status` string from URL
- Produces:
  - `StatusFilter({rows, status}: {rows: RecordRow[]; status: string}): ReactNode` — a `'use client'` component rendering filter chips and the filtered DataTable.
  - `StylistsView({rows, canWrite, status, nextHref, page}: {...}): ReactNode` — wraps StatusFilter + TableScreen with stylists descriptor.
  - The `page.tsx` stylists branch uses `StylistsView` instead of generic `TableScreen`.

- [ ] **Step 1: Write the failing tests in `stylists.test.tsx`**

```typescript
// Test 1: shows filter chips with counts
// - Render stylists page with 3 rows (1 invited, 1 active, 1 disabled)
// - Expect 4 buttons: "All (3)", "Active (1)", "Invited (1)", "Deactivated (1)"

// Test 2: filters by active status
// - Render stylists page with query {status: 'active'}
// - Expect only Bala visible in the table
// - Expect "Active" chip to have the active style (ui-chip-active)

// Test 3: shows filtered empty state
// - Render stylists page with 1 row (active only), query {status: 'invited'}
// - Expect "No invited stylists" text
// - Expect no table rows

// Test 4 (Review Focus): unknown status falls back to All
// - Render stylists page with query {status: 'bogus'}
// - Expect all 3 rows visible
// - Expect "All" chip active

// Test 5 (Review Focus): zero-count chip is still rendered
// - Render stylists with rows that have no 'disabled' status
// - Expect "Deactivated (0)" chip present and clickable
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/stylists.test.tsx --reporter=verbose`
Expected: FAIL — filter chips not found

- [ ] **Step 3: Create `StatusFilter` in `status-filter.tsx`**

A `'use client'` component. Props: `allRows: RecordRow[]`, `status: string`, `slug: string`. 

The filter definitions: `{key: '', label: 'All'}`, `{key: 'active', label: 'Active'}`, `{key: 'invited', label: 'Invited'}`, `{key: 'disabled', label: 'Deactivated'}`.

For each filter: count = `key === '' ? allRows.length : allRows.filter(r => r.values.status === key).length`.

Each chip is an `<a>` with `className={status matches key ? 'ui-chip ui-chip-active' : 'ui-chip'}` and `href={key ? `/partner/stylists?status=${key}` : '/partner/stylists'}`.

The chip text: `${label} (${count})`.

**Approach:** `StatusFilter` is a server component. It renders the chip row as `<Link>` elements. The actual filtering of rows happens in `page.tsx` before passing to `TableScreen`. This keeps everything server-rendered.

- [ ] **Step 4: Create `status-filter.module.css`**

```css
.chips { display: flex; flex-wrap: wrap; gap: 8px; padding: 0 0 12px }
```

- [ ] **Step 5: Modify `page.tsx` to handle stylists filtering**

In the table screen branch of `page.tsx`, when `slug === 'stylists'`:
- Read `query.status` string.
- After fetching all rows, filter client-side: if `status` matches a known key (`active`, `invited`, `disabled`), filter `data.rows`; otherwise show all.
- Pass `allRows` (unfiltered) to `StatusFilter` for counts, and `filteredRows` to `TableScreen`.
- When filtered rows are empty and a filter is active, override the empty state to "No {status label} stylists".

- [ ] **Step 6: Modify `stylists.tsx`**

Export the `badge` map (or its keys/labels) so `StatusFilter` and `page.tsx` can reference the label for each status key. Add a `STATUSES` constant: `[{key: '', label: 'All'}, {key: 'active', label: 'Active'}, {key: 'invited', label: 'Invited'}, {key: 'disabled', label: 'Deactivated'}]`.

- [ ] **Step 7: Run tests to verify they pass**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/stylists.test.tsx --reporter=verbose`
Expected: PASS (all tests including new filter tests)

- [ ] **Step 8: Run the full partner test suite**

Run: `cd frontend && corepack pnpm exec vitest run apps/web/features/partner/ --reporter=verbose`
Expected: All pass

- [ ] **Step 9: Commit**

```bash
git add apps/web/features/partner/views/status-filter.tsx apps/web/features/partner/views/status-filter.module.css apps/web/features/partner/views/stylists.tsx apps/web/features/partner/page.tsx apps/web/features/partner/stylists.test.tsx
git commit -m "feat(partner): stylists status filter with chips and counts"
```
