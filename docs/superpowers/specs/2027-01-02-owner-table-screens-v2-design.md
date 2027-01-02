# Owner Table Screens v2 — Design Spec

## Intent and the why

The owner portal's table-based screens (categories, stylists, and every
paginated list) use a bare `DataTable` with no visual styling, no record
counts, and no filtering. The shop profile redesign introduced card-based
sections with a polished layout; these screens should match that standard
so the portal feels like one product.

**Who it's for:** salon owners managing their team and viewing platform data.

**Why now:** the shop profile redesign raised the visual bar; the rest of
the owner portal needs to follow before the next release.

## Goals

- Wrap table screens in `ui-card` sections with headings and lead text, consistent with shop profile.
- Give stylists a status filter so owners can quickly find invited or deactivated team members.
- Replace the bare "Next page" link with a styled pager showing record context ("Showing 1–50") and Previous/Next buttons.

## Non-goals

- No server-side filter endpoint changes. Stylists are client-side filtered (a salon rarely has >50).
- No numbered page navigation. The cursor-based API stays; the pager gets Previous/Next only.
- No redesign of the Edit drawer, Add button, or action buttons — they keep their current style.
- No changes to the admin portal's tables.

## Anti-goals (failure if)

- The pager component is tightly coupled to one screen and can't serve appointments, customers, etc.
- The filter requires a backend deploy before the frontend ships.
- The table loses its mobile responsive behavior (cards below 1024px via `responsive.css`).

## Constraints

- Next.js 16 / React 19 / TypeScript strict / CSS modules.
- Shared `DataTable` from `@salon/ui` must not be changed (other portals use it).
- The cursor-based API contract stays: `next_cursor` string or absent, `limit` query param.
- `ui-card` class from `packages/ui/tokens.css` for card containers.
- No `any`. Zod for API shapes.

## Approaches considered

### A. Restyle DataTable globally
Modify the shared `DataTable` in `@salon/ui` with card wrappers and paging built in.
**Rejected:** the admin portal and stylist portal also use `DataTable`; changing it would
force a redesign of every consumer at once.

### B. Wrapper components in the owner feature (chosen)
Build thin wrapper components (`TableCard`, `Pager`, `StatusFilter`) inside
`apps/web/features/partner/` that compose around the existing `DataTable`.
`TableScreen` gains a `Pager` at the bottom and each screen opts into
filter and card styling. The shared `DataTable` stays untouched.
**Why:** minimal blast radius, each screen can adopt at its own pace,
no cross-portal side effects.

### C. Full custom table replacing DataTable
Build a new table component from scratch for the owner portal with built-in
filtering, pagination, and styling.
**Rejected:** over-engineering; the existing `DataTable` is fine for rendering
rows, and the new concerns (cards, pager, filter) are separate responsibilities.

## The parts

### 1. Pager component

A `Pager` at the bottom of every paginated table screen. It replaces the bare
"Next page" link in `TableScreen`.

**Props:** `page` (1-based current page number, derived from cursor presence),
`hasNext` (boolean from `next_cursor`), `prevHref` / `nextHref` (the URLs),
`pageSize` (default 50), `total` (optional, for "Showing X–Y of Z" when the
API provides it — most owner endpoints don't, so the text falls back to
"Page N").

**Rendering:**
- A `<nav aria-label="Pagination">` with two buttons: Previous (disabled on page 1)
  and Next (disabled when `!hasNext`).
- Between them: "Page 1", "Page 2", etc. (or "Showing 1–50 of 127" when total is known).
- Styled as a row inside the card, with muted text and outline buttons.

**Cursor tracking:** the owner screens already pass `cursor` as a query param. Page
number is derived: page 1 has no cursor, page 2+ has one. For Previous, the browser's
back button already works (each page is a URL). To make it explicit, we store the
previous cursor in the URL (e.g. `?cursor=X&prev=Y`) or simply rely on `history.back()`.
Simplest approach: Previous = `history.back()` wrapped in a client component, Next =
the existing link. This avoids any new API or state.

### 2. Categories card

The categories view wraps its content in a `ui-card` section with a heading.
No functional changes — it's read-only. The table gets consistent padding
and card styling.

### 3. Stylists status filter

A row of filter chips above the stylists table: **All**, **Active** (`active`),
**Invited** (`invited`), **Deactivated** (`disabled`). Client-side: the full
list is fetched (most salons have <50 stylists), then filtered in the component.
The active filter is stored in a query param (`?status=active`) so it persists
on reload.

**Counts:** each chip shows its count in parentheses: "Active (5)".

**Integration:** the filter sits between the heading and the table. When a
filter is active and no rows match, the empty state says "No {status} stylists"
instead of the generic empty.

### 4. TableScreen card wrapper

`TableScreen` gains `ui-card` wrapping with a section heading, consistent
with the shop profile. The `Pager` replaces the "Next page" link.

## What's left to the builder

- Exact CSS values for pager spacing and filter chip styles (follow `tokens.css` conventions).
- Whether Previous uses `history.back()` or a stored cursor param — the builder picks whichever is simpler.
- The exact heading text for each screen is already in `LEADS` in `page.tsx`.
