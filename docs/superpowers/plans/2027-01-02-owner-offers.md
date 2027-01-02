# Owner Offers Module Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the owner offers UI (list with filters, 4-step editor wizard, status cards) adapted to our CSS modules architecture, wired to stub data.

**Architecture:** Client-side `useOffers` hook drives the full offers state (list filtering, sorting, editor wizard). A stub `repository.ts` provides sample data. The `OffersPage` client component tree sits inside the existing `PartnerPage` server component, gated by a new `offers` module entry in the config/nav.

**Tech Stack:** Next.js 16, React 19, TypeScript strict, CSS modules with `ui-*` tokens from `@salon/ui`, Vitest + Testing Library, Zod schemas.

**Spec:** `docs/superpowers/specs/2027-01-02-owner-offers-design.md`

## Global Constraints

- No inline styles (`style-src 'self'` CSP).
- CSS modules + `ui-*` token classes only — no Tailwind.
- TypeScript strict, no `any`.
- Reuse `Chip` from `features/partner/availability/controls.tsx`.
- All new components need Vitest tests.
- No backend changes — stub data only.
- `type(scope): description` commit messages with `Co-Authored-By` trailer.

## Review Focus

1. **Offer with zero services selected tries to proceed** — checkStep(offer, 1, ...) must return an error string; the "Next" button must show validation.
2. **Discount value exceeds regular price** — checkStep(offer, 2, ...) must block; user sees "must be less than regular price".
3. **End date before start date** — checkStep(offer, 3, ...) must block.
4. **Empty offer name on final step** — checkStep(offer, 4, ...) must block publish.
5. **Filter + empty state interaction** — filtering to a status with zero offers shows "No offers match", not the "no offers yet" empty state.

---

### Task 1: Types, rules and sample data

**Files:**
- Create: `frontend/apps/web/features/partner/offers/types.ts`
- Create: `frontend/apps/web/features/partner/offers/rules.ts`
- Create: `frontend/apps/web/features/partner/offers/rules.test.ts`
- Create: `frontend/apps/web/features/partner/offers/sample-data.ts`

**Interfaces:**
- Consumes: nothing
- Produces: `Offer`, `OfferKind`, `OfferState`, `OfferService`, `Step`, `Sort`, `OffersData`, `Visit` types. Functions: `stateOf(offer, today)`, `savingFor(offer, regular)`, `headline(offer)`, `checkStep(offer, step, regular)`, `checkVisit(offer, visit, minutes, stylistName)`, `money(amount)`, `shortDay(date)`, `hoursText(offer)`, `servicesOf(offer, services)`, `totalPrice(services)`, `totalMinutes(services)`. Constant: `STATES`, `STEPS`. `SAMPLE_OFFERS` data object.

- [ ] **Step 1: Write types.ts**

Define with Zod schemas and inferred types:

```typescript
// types.ts
import {z} from 'zod';

export const offerKindSchema = z.enum(['percent', 'amount', 'set-price']);
export type OfferKind = z.infer<typeof offerKindSchema>;

export const offerSchema = z.object({
  id: z.string(),
  name: z.string(),
  serviceIds: z.array(z.string()),
  kind: offerKindSchema,
  value: z.number().nullable(),
  start: z.string(), // YYYY-MM-DD
  end: z.string(),
  stylistId: z.string().nullable(),
  from: z.string(), // HH:MM
  until: z.string(),
  active: z.boolean(),
  blocked: z.boolean(),
});
export type Offer = z.infer<typeof offerSchema>;

export type OfferService = {id: string; name: string; minutes: number; price: number};
export type OfferState = 'Live' | 'Scheduled' | 'Paused' | 'Ended' | 'Blocked';
export type OffersData = {stylists: {id: string; name: string}[]; services: OfferService[]; offers: Offer[]};
export type Visit = {date: string; time: string; stylistId: string};
export type Step = 1 | 2 | 3 | 4;
export type Sort = 'live' | 'ends' | 'saving' | 'name';
```

- [ ] **Step 2: Write rules.ts**

Port the pure functions from the reference `rules.ts`, adapting imports. Use simple date arithmetic (no external date library). Key functions: `stateOf`, `savingFor`, `headline`, `checkStep`, `checkVisit`, `money` (INR formatting), `shortDay`, `hoursText`, `servicesOf`, `totalPrice`, `totalMinutes`, `windowLength`. Export `STATES` and `STEPS` arrays.

- [ ] **Step 3: Write failing tests for rules**

```typescript
// rules.test.ts — at least these:
test('stateOf returns Live for an active offer within dates')
test('stateOf returns Scheduled for a future active offer')
test('stateOf returns Paused for an inactive offer within dates')
test('stateOf returns Ended for an offer past its end date')
test('stateOf returns Blocked for a blocked offer')
test('savingFor computes percent saving correctly')
test('savingFor computes amount saving correctly')
test('savingFor computes set-price saving correctly')
test('savingFor returns 0 when value is 0')
test('headline returns percent text')
test('headline returns amount text')
test('headline returns set-price text')
test('checkStep step 1 rejects empty serviceIds')
test('checkStep step 2 rejects zero value')
test('checkStep step 2 rejects percent over 100')
test('checkStep step 2 rejects amount >= regular price')
test('checkStep step 3 rejects end before start')
test('checkStep step 4 rejects empty name')
test('money formats INR with ₹ symbol')
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/rules.test.ts`
Expected: FAIL — functions not defined or not returning expected values

- [ ] **Step 5: Implement rules.ts to make tests pass**

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/rules.test.ts`
Expected: PASS all tests

- [ ] **Step 7: Write sample-data.ts**

Hardcode 5 sample offers matching different states (Live, Scheduled, Paused, Ended, Blocked), 3 services with INR prices, and 2 stylists. Export as `SAMPLE_OFFERS: OffersData`.

- [ ] **Step 8: Commit**

```bash
git add frontend/apps/web/features/partner/offers/types.ts \
       frontend/apps/web/features/partner/offers/rules.ts \
       frontend/apps/web/features/partner/offers/rules.test.ts \
       frontend/apps/web/features/partner/offers/sample-data.ts
git commit -m "feat(offers): types, pure rules and sample data for owner offers"
```

---

### Task 2: useOffers hook

**Files:**
- Create: `frontend/apps/web/features/partner/offers/useOffers.ts`
- Create: `frontend/apps/web/features/partner/offers/useOffers.test.ts`

**Interfaces:**
- Consumes: `Offer`, `OfferState`, `OffersData`, `Sort`, `Step`, `Visit` from Task 1 types. All functions from Task 1 rules.
- Produces: `useOffers(data: OffersData, today: string)` hook returning `OffersState`. `OfferEditorState` type (the `editor` property when non-null). State includes: `offers`, `filter`, `search`, `sort`, `shown` (filtered/sorted list), `isEmpty`, `count(state)`, `notice`, `editor`, plus mutators: `setFilter`, `setSearch`, `setSort`, `showAll`, `create`, `toggle`, `edit`, `runAgain`, `undo`, `dismiss`. Editor state includes: `draft`, `step`, `price`, `isNew`, `isDone(n)`, `problem`, `warning`, `rivalNote`, `canTest`, `visitProblem`, `change`, `next`, `back`, `cancel`, `save`, `goTo`, `canOpen`.

- [ ] **Step 1: Write failing tests for the hook**

Use `renderHook` from Testing Library. Tests:

```typescript
test('initial state has all offers shown and filter "All"')
test('setFilter narrows shown list to matching state')
test('setSearch filters by offer name')
test('count returns per-state counts')
test('create opens editor at step 1 with empty draft')
test('toggle flips active and shows notice with undo')
test('undo restores previous offers')
test('editor.next advances step when valid')
test('editor.next shows problem when step is invalid')
test('editor.back returns to previous step')
test('editor.save with active=true adds offer and closes editor')
test('editor.save rejects when a step has errors')
test('editor.cancel on clean draft closes immediately')
test('editor.cancel on dirty draft shows asking confirmation')
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/useOffers.test.ts`
Expected: FAIL — hook not defined

- [ ] **Step 3: Implement useOffers hook**

Port from the reference `useOffers.ts`, adapting:
- Remove `branchId` state (single branch, non-goal)
- Keep all filtering, sorting, editor, notice, undo logic
- Use our types from Task 1

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/useOffers.test.ts`
Expected: PASS all tests

- [ ] **Step 5: Commit**

```bash
git add frontend/apps/web/features/partner/offers/useOffers.ts \
       frontend/apps/web/features/partner/offers/useOffers.test.ts
git commit -m "feat(offers): useOffers hook with filtering, sorting and editor state"
```

---

### Task 3: Offer list, cards and shared styles

**Files:**
- Create: `frontend/apps/web/features/partner/offers/offers-page.tsx`
- Create: `frontend/apps/web/features/partner/offers/offers-page.module.css`
- Create: `frontend/apps/web/features/partner/offers/offer-list.tsx`
- Create: `frontend/apps/web/features/partner/offers/offer-list.module.css`
- Create: `frontend/apps/web/features/partner/offers/offer-card.tsx`
- Create: `frontend/apps/web/features/partner/offers/offer-list.test.tsx`

**Interfaces:**
- Consumes: `useOffers` hook and `OffersState` from Task 2. `Chip` from `features/partner/availability/controls.tsx`. `OfferState`, `Sort`, `Offer` from Task 1. `SAMPLE_OFFERS` from Task 1.
- Produces: `OffersPage({data, today})` — "use client" root component. `OfferList({state})` — filter chips, search, sort, card grid, empty states. `OfferCard({offer, state})` — single status-coloured card.

- [ ] **Step 1: Write offers-page.module.css**

Shared styles adapted from the reference's `OffersPage.module.css`:
- `.page` — flex column with gap
- `.field` — form input styling using `var(--line)`, `var(--ink)`
- `.btnLime`, `.btnDark`, `.btnPlain` — button variants using `var(--lime)`, `var(--ink)`
- `.ticket`, `.tear` — tear-off voucher card with dashed border and circle cutouts
- `.toastArea`, `.toast`, `.undo` — fixed toast at bottom

- [ ] **Step 2: Write offer-list.module.css**

Status card colours and grid:
- `.tools` — flex toolbar row
- `.search` — search input flex
- `.filters` — horizontal scrollable chip row
- `.grid` — `grid-template-columns: repeat(auto-fill, minmax(min(310px, 100%), 1fr))`
- `.card[data-state="Live"]` through `[data-state="Blocked"]` — `--top` and `--dot` custom properties
- `.top`, `.headline`, `.name`, `.body`, `.status`, `.price`, `.bar`, `.actions`

- [ ] **Step 3: Write offer-card.tsx**

Port from reference `OfferCard.tsx`, replacing Tailwind classes with CSS module classes. Use `data-state` attribute for status colour. Show status dot, headline, name, services, price, progress bar, date range, and action buttons (Edit/Pause or Run again).

- [ ] **Step 4: Write offer-list.tsx**

Port from reference `OfferList.tsx`:
- Import `Chip` from `../availability/controls`
- Filter chips using `aria-pressed` (All, Live, Scheduled, Paused, Ended; Blocked only when count > 0)
- Search input, sort `<select>`
- Card grid rendering `OfferCard` for each shown offer
- Two empty states: "No offers yet" (isEmpty) vs "No offers match" (filtered empty)
- "Create offer" button calls `state.create`

- [ ] **Step 5: Write offers-page.tsx**

`"use client"` component: `OffersPage({data: OffersData, today: string})`. Calls `useOffers(data, today)`. Renders `OfferEditor` when `editor` is non-null, otherwise `OfferList`. Toast area with `role="status"` for notices with undo/dismiss. `OfferEditor` doesn't exist yet — create a placeholder export that renders `null` until Task 4.

- [ ] **Step 6: Write failing tests for the list**

```typescript
// offer-list.test.tsx
test('renders all offer cards')
test('filter chips show counts')
test('clicking a filter chip narrows the list')
test('search filters by offer name')
test('shows "No offers yet" empty state when no offers exist')
test('shows "No offers match" when filter/search yields nothing')
test('create button calls state.create')
test('card shows correct status and headline')
test('pause button toggles offer active state')
test('ended offer shows "Run again" button')
```

- [ ] **Step 7: Run tests to verify they fail**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/offer-list.test.tsx`
Expected: FAIL

- [ ] **Step 8: Verify tests pass after implementation**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/offer-list.test.tsx`
Expected: PASS all tests

- [ ] **Step 9: Commit**

```bash
git add frontend/apps/web/features/partner/offers/offers-page.tsx \
       frontend/apps/web/features/partner/offers/offers-page.module.css \
       frontend/apps/web/features/partner/offers/offer-list.tsx \
       frontend/apps/web/features/partner/offers/offer-list.module.css \
       frontend/apps/web/features/partner/offers/offer-card.tsx \
       frontend/apps/web/features/partner/offers/offer-list.test.tsx
git commit -m "feat(offers): offer list with status cards, filters and search"
```

---

### Task 4: Offer editor wizard

**Files:**
- Create: `frontend/apps/web/features/partner/offers/offer-editor.tsx`
- Create: `frontend/apps/web/features/partner/offers/offer-editor.module.css`
- Create: `frontend/apps/web/features/partner/offers/services-step.tsx`
- Create: `frontend/apps/web/features/partner/offers/discount-step.tsx`
- Create: `frontend/apps/web/features/partner/offers/when-step.tsx`
- Create: `frontend/apps/web/features/partner/offers/name-step.tsx`
- Create: `frontend/apps/web/features/partner/offers/customer-preview.tsx`
- Create: `frontend/apps/web/features/partner/offers/offer-editor.test.tsx`

**Interfaces:**
- Consumes: `OfferEditorState`, `OffersState` from Task 2 hook. `Chip` from availability/controls. `money`, `headline`, `shortDay`, `hoursText`, `STEPS` from Task 1 rules. `Step`, `OfferKind`, `OfferService` from Task 1 types. Shared CSS from Task 3 `offers-page.module.css`.
- Produces: `OfferEditor({state, editor})` — 4-step wizard. `ServicesStep`, `DiscountStep`, `WhenStep`, `NameStep`, `CustomerPreview` — step components.

- [ ] **Step 1: Write offer-editor.module.css**

Port from reference `OfferEditor.module.css`:
- `.editor` — page wrapper
- `.steps` — horizontal step nav with `aria-current`
- `.number` — circular step number
- `.columns` — two-column grid (form + preview)
- `.form`, `.actions` — card-like form area with bottom action bar
- `.question` — large heading per step
- `.problem`, `.warning` — alert boxes
- `.service` — checkbox card for services step
- `.kinds` — 3-column grid for discount type
- `.amount` — large number input with currency symbol
- `.chips` — flex wrap chip row
- `.pair` — two-column date/time inputs
- `.recap` — definition list row for name step
- `.asking` — dark confirmation bar
- `.progress` — mobile-only progress dots
- Responsive breakpoints at 1180px and 860px

- [ ] **Step 2: Write services-step.tsx**

Checkbox list of services with name, minutes, price. Uses `editor.change({serviceIds})`. Shows count and regular price summary.

- [ ] **Step 3: Write discount-step.tsx**

Three discount type buttons (`aria-pressed`). Number input with ₹ or % adornment. Quick-value chips. Price split visualisation bar when discount is ready.

- [ ] **Step 4: Write when-step.tsx**

Date range inputs (first day / last day). Length quick chips (1 week, 2 weeks, 30 days). Time range inputs (from / until). Hour quick chips (All day, Morning, Afternoon, Evening). Stylist picker chips (Any stylist + team members). Warning display.

- [ ] **Step 5: Write name-step.tsx**

Name input with maxLength 60. Name idea chips. Recap definition list with "Change" links back to earlier steps. Rival note display.

- [ ] **Step 6: Write customer-preview.tsx**

Side panel: ticket-style card showing headline, offer name, service prices, savings, total. "Test a booking" form (date, time, stylist select) with pass/fail status message. Visible on step 4 always, hidden on mobile for steps 1-3.

- [ ] **Step 7: Write offer-editor.tsx**

4-step wizard shell:
- Step nav buttons with numbers/checkmarks
- Progress dots (mobile)
- Confirmation bar when cancelling with unsaved changes
- Current step content area
- Action bar: Cancel/Back, Next/Save buttons
- Price strip (mobile)

- [ ] **Step 8: Write failing tests**

```typescript
// offer-editor.test.tsx
test('renders step 1 (services) on create')
test('selecting a service updates the draft')
test('next button advances to step 2 when services selected')
test('next button shows error when no services selected')
test('discount type buttons switch kind')
test('entering a value updates the draft')
test('step 3 shows date inputs and stylist chips')
test('step 4 shows name input and recap')
test('save button publishes the offer and closes editor')
test('save paused button saves with active=false')
test('cancel on clean draft closes editor')
test('cancel on dirty draft shows confirmation')
test('discard confirmation closes editor')
test('customer preview shows price breakdown')
```

- [ ] **Step 9: Run tests to verify they fail**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/offer-editor.test.tsx`
Expected: FAIL

- [ ] **Step 10: Verify tests pass**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/offer-editor.test.tsx`
Expected: PASS all tests

- [ ] **Step 11: Remove OfferEditor placeholder from Task 3 if one was created**

- [ ] **Step 12: Commit**

```bash
git add frontend/apps/web/features/partner/offers/offer-editor.tsx \
       frontend/apps/web/features/partner/offers/offer-editor.module.css \
       frontend/apps/web/features/partner/offers/services-step.tsx \
       frontend/apps/web/features/partner/offers/discount-step.tsx \
       frontend/apps/web/features/partner/offers/when-step.tsx \
       frontend/apps/web/features/partner/offers/name-step.tsx \
       frontend/apps/web/features/partner/offers/customer-preview.tsx \
       frontend/apps/web/features/partner/offers/offer-editor.test.tsx
git commit -m "feat(offers): 4-step offer editor wizard with customer preview"
```

---

### Task 5: Nav, config and page integration

**Files:**
- Modify: `frontend/apps/web/features/management/config.ts` — add `offers` module entry
- Modify: `frontend/apps/web/features/partner/nav.ts` — add "Marketing" group with `offers`
- Modify: `frontend/apps/web/features/partner/page.tsx` — add `slug === 'offers'` branch
- Create: `frontend/apps/web/features/partner/offers/repository.ts` — stub
- Create: `frontend/apps/web/features/partner/offers/integration.test.tsx`

**Interfaces:**
- Consumes: `OffersPage` from Task 3. `SAMPLE_OFFERS` from Task 1. `PartnerFrame` from `frame.tsx`. `authorize`, `salonSuspended` from `management/repository`. `moduleFor` from `management/config`. `ownerNav` from `nav.ts`.
- Produces: Offers screen accessible at `/partner/offers`. Nav entry under "Marketing". `readOffers(token)` stub function.

- [ ] **Step 1: Add offers module to config.ts**

Add to `TENANT_ADMIN` modules:
```typescript
"offers": {
  "label": "Offers",
  "fields": [],
  "editable": true,
  "endpoint": "TENANT_ADMIN_OFFERS_PATH",
  "permission": "tenant_admin.offers.read",
  "writePermission": "tenant_admin.offers.write"
}
```

Add `'offers'` to the `released.TENANT_ADMIN` array.

- [ ] **Step 2: Add Marketing group to nav.ts**

Add `['Marketing', ['offers']]` to the `GROUPS` array, after "Business".

- [ ] **Step 3: Write repository.ts stub**

```typescript
import {SAMPLE_OFFERS} from './sample-data';
import type {OffersData} from './types';

export async function readOffers(_token: string): Promise<OffersData> {
  return SAMPLE_OFFERS;
}
```

- [ ] **Step 4: Add offers branch to page.tsx**

In `PartnerPage`, add before the calendar branch:
```typescript
if (slug === 'offers') {
  const today = toSalonTime(Date.now()).date;
  const canWrite = session.permissions.includes(mod.writePermission);
  const data = await readOffers(token);
  return (
    <PartnerFrame title={mod.label} lead="Discounts, packages and happy hours for your salon." suspended={suspended}>
      <OffersPage data={data} today={today} />
    </PartnerFrame>
  );
}
```

The `OfferList` component already has its own "Create offer" button, so the heading needs no action prop.

- [ ] **Step 5: Write failing integration tests**

```typescript
// integration.test.tsx
test('nav includes Offers under Marketing group')
test('offers module is in the released config')
test('readOffers returns sample data')
```

- [ ] **Step 6: Run tests to verify they fail**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/integration.test.tsx`
Expected: FAIL

- [ ] **Step 7: Verify tests pass**

Run: `cd frontend && npx vitest run apps/web/features/partner/offers/integration.test.tsx`
Expected: PASS

- [ ] **Step 8: Run full partner test suite**

Run: `cd frontend && npx vitest run --reporter=verbose apps/web/features/partner/`
Expected: All tests pass (existing + new)

- [ ] **Step 9: TypeScript check**

Run: `cd frontend && npx tsc --noEmit -p apps/web/tsconfig.json 2>&1 | head -30`
Expected: No errors in changed files

- [ ] **Step 10: Commit**

```bash
git add frontend/apps/web/features/management/config.ts \
       frontend/apps/web/features/partner/nav.ts \
       frontend/apps/web/features/partner/page.tsx \
       frontend/apps/web/features/partner/offers/repository.ts \
       frontend/apps/web/features/partner/offers/integration.test.tsx
git commit -m "feat(offers): wire offers into owner nav and page routing"
```
