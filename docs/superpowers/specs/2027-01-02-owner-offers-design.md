# Owner Offers Module — Design Spec

## Intent and why

Salon owners need to create and manage service offers (discounts, packages, happy hours) from
their portal. This attracts customers, fills quiet time slots, and lets owners experiment with
pricing. The reference UI at `so-called-salon-calendar-ui/apps/web/src/features/offers` is the
approved design. This spec covers the **frontend-first** slice: the full offers UI wired to a
stub repository that returns hardcoded sample data. Backend routes follow in a separate branch.

## Goals

- Owner can browse, filter, search, sort and paginate offers in a card grid.
- Owner can create an offer through a 4-step wizard (Services → Discount → When/Who → Name).
- Owner can edit, pause/unpause, and "run again" on ended offers.
- Offers show status-coloured cards: Live (lime), Scheduled (blue), Paused (grey), Ended (muted), Blocked (red).
- Customer preview panel shows what the booking price looks like.
- Toast notifications with undo on toggle/save actions.
- "Offers" appears in the owner nav under a new "Marketing" group, gated behind permission.
- All state is client-side (the `useOffers` hook pattern) — no backend calls yet.

## Non-goals

- No backend API routes in this branch.
- No booking-engine integration (the `bestOffer` function in `rules.ts` is included for completeness but not called by any route).
- No platform campaign management (that's the admin module).
- No branch picker (the portal is single-branch for now; the reference design's branch `<select>` is omitted).

## Anti-goals

- Don't break existing partner portal screens — offers is additive.
- Don't introduce Tailwind — adapt everything to CSS modules + `ui-*` tokens.

## Constraints

- **No inline styles** — CSP enforces `style-src 'self'` (see `tokens.css` comment).
- **Server components by default** — only the OffersPage component tree is `"use client"`.
- **CSS modules** with `ui-*` token classes from `@salon/ui`. No Tailwind.
- **Zod** for any data shapes.
- **TypeScript strict mode**, no `any`.
- **Tests**: Vitest + Testing Library for all new components.

## Approaches

### A. Frontend-first with stub data (chosen)
Build the complete offers UI adapted to our architecture. A stub repository returns hardcoded
sample data. The owner nav gets an "Offers" entry. The PO reviews the full UX, then backend
wiring comes separately.
- **Trade-off**: Can't persist data, but PO sees the complete design early.

### B. Full vertical slice (rejected)
Build backend routes and frontend together. Complete, but the branch is huge, harder to review,
and couples backend/frontend changes.

### C. Static mockup (rejected)
Just screenshots or a static page. Doesn't let the PO interact with the wizard or test
filtering. Wastes an opportunity to get real feedback.

## Architecture

### File structure

```
features/partner/offers/
  types.ts              Offer, OfferKind, OfferState, Step, etc. (Zod schemas)
  rules.ts              Pure functions: stateOf, savingFor, headline, checkStep, checkVisit, etc.
  rules.test.ts         Unit tests for rules
  sample-data.ts        Hardcoded offers for the stub
  repository.ts         Stub: readOffers() returns sample data (swap for real API later)
  useOffers.ts          Client hook: all offers state, filtering, sorting, editor state
  offers-page.tsx       "use client" root: switches between list and editor
  offers-page.module.css  Shared styles (field, buttons, ticket/tear, toast)
  offer-list.tsx        Filter chips, search, sort, card grid, empty states
  offer-list.module.css Card grid, status colors, toolbar
  offer-card.tsx        Single offer card with status, headline, progress bar, actions
  offer-editor.tsx      4-step wizard shell with step nav and action buttons
  offer-editor.module.css  Editor layout, step buttons, form fields
  services-step.tsx     Step 1: checkbox list of services
  discount-step.tsx     Step 2: discount type picker, value input, quick chips
  when-step.tsx         Step 3: date range, hours, stylist picker
  name-step.tsx         Step 4: name input, name ideas, recap table
  customer-preview.tsx  Side panel showing what the customer sees
```

### Integration points

- `features/partner/page.tsx` — add `slug === 'offers'` branch that renders `OffersPage`
- `features/partner/nav.ts` — add `'offers'` under a new "Marketing" group
- `features/management/config.ts` — add `offers` module entry with endpoint and permissions
- Reuse `Chip` from `features/partner/availability/controls.tsx` for filter and quick-value chips

### Styling adaptation

The reference uses Tailwind utilities. We map them to:

| Reference | Our codebase |
|-----------|-------------|
| `bg-lime`, `text-muted` | CSS custom properties `var(--lime)`, `var(--muted)` |
| `rounded-[13px]`, `px-5` | CSS module classes with explicit values |
| `font-[750]`, `text-2xl` | `font-weight: var(--weight-heading)`, `font-size: 24px` |
| `gap-3.5`, `mt-1.5` | CSS module classes with `gap: 14px`, `margin-top: 6px` |
| Chip component | Reuse `Chip` from availability/controls or `ui-chip`/`ui-chip-active` tokens |
| `shared.lime`, `shared.dark`, `shared.plain` | CSS module equivalents using our token vars |

### Status colours mapping

| Status | Card top bg | Dot colour | Token equivalent |
|--------|-----------|-----------|------------------|
| Live | `var(--lime)` | `var(--green)` | `--tone-ok-*` family |
| Scheduled | `#dde8ef` | `#27466b` | `--tone-info-*` family |
| Paused | `var(--tone-muted-bg)` | `var(--tone-muted-fg)` | `--tone-muted-*` |
| Ended | `#ecede6` | `#8a948b` | slightly lighter muted |
| Blocked | `var(--tone-bad-bg)` | `var(--tone-bad-fg)` | `--tone-bad-*` |

### What's left to the builder

- Exact pixel dimensions in CSS modules — follow the reference values
- The `useOffers` hook implementation — adapt from the reference but use our `Chip` component
- Test names and assertions — cover list rendering, filtering, editor navigation, validation
- Toast animation/timing details — the reference uses 4s auto-dismiss
