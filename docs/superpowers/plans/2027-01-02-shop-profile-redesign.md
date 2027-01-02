# Shop Profile Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Redesign the owner's Shop profile into sections with a Save bar, with phone required and checked.

**Architecture:** One form and one save, as today; only its layout changes. The phone rule lives in `model.ts` (used by the page and the server action) and in `SalonChanges` (API). Upload limits are unchanged.

**Tech Stack:** FastAPI and Pydantic; Next.js 16, React 19, Zod, CSS modules; pytest, Vitest.

**Spec:** `docs/superpowers/specs/2027-01-02-shop-profile-redesign-design.md`

## Global Constraints

- Branch `feat/shop-profile-redesign`, in `wt-integrate`. No push or merge without the Product Owner.
- No database change. Logo and banner stay JPEG or PNG, up to 5 MB, at least 200x200 and 1200x400.
- Phone: ignoring spaces and hyphens, `^(\+91|0)?[1-9][0-9]{9}$`; stored as typed (trimmed); at most 30 characters.
- Messages: `Enter the phone number.` (empty) and `Enter a 10-digit phone number.` (anything else).
- `BranchChanges.phone` and the shared `Phone` type do not change.
- No inline `style` attribute (the CSP forbids it). TypeScript strict, no `any`.
- Read the relevant guide in `apps/web/node_modules/next/dist/docs/` before writing web code.
- Commit trailer: `Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>`.

Web commands run from `frontend/`, backend commands from `backend/`. `SP` below is
`frontend/apps/web/features/partner/shop-profile`.

## Review Focus

- A shop whose stored phone is empty or invalid changes only the logo: nothing is saved, Phone takes focus, the chosen logo is kept (Task 2).
- A number typed as `(044) 2345 6789` or `91 98765 43210`: refused with the message, never silently rewritten (Task 1).
- Discard while an image is still uploading: Discard is blocked, so a late upload cannot reappear (Task 3).
- The profile is changed in another tab, then this page refreshes: untouched boxes update and the unsaved count stays 0 (Task 3).
- Enter pressed in a field during a save: no second request (Task 3).

---

### Task 1: Phone rule, page model and API

**Files:**
- Modify: `backend/app/modules/salons/schemas.py`, `docs/API_CONTRACT.md` (the `PATCH /api/v1/partner/salon` row), `SP/model.ts`
- Test: `backend/tests/unit/test_shop_profile.py`, `SP/shop-profile.test.tsx`

**Interfaces:**
- Produces: `checkChanges({phone})` returns the two messages above; `SalonChanges.phone: SalonPhone`, an invalid value answers 422 `validation_error`.

- [ ] **Step 1: Write the failing API tests**

Add to the `test_a_bad_value_is_422_and_nothing_is_stored` list: `{"phone": ""}`, `{"phone": "044"}`, `{"phone": "98765abcde"}`, `{"phone": "(044) 2345 6789"}`, `{"phone": "91 98765 43210"}`, `{"phone": "0000000000"}`, `{"phone": "987654321012"}`. Add to `test_the_limits_themselves_are_accepted`: `{"phone": "9876543210"}`, `{"phone": "+91 98765-43210"}`, `{"phone": "044 2345 6789"}`. In `test_every_field_is_saved_where_it_belongs_and_answered` replace `"044"` (in `business`) with `"044 2345 6789"`; leave the branch-row test alone.

- [ ] **Step 2: Run, expect the new refusal cases to fail**

Run: `python -m pytest tests/unit/test_shop_profile.py -q`

- [ ] **Step 3: Add `SalonPhone` in `schemas.py` and use it in `SalonChanges.phone`**

`Annotated[Phone, AfterValidator(check)]`, where `check(value: str) -> str` removes spaces and hyphens only for matching and returns `value` unchanged.

- [ ] **Step 4: Run, expect PASS**; then `python -m ruff check .`

- [ ] **Step 5: Write the failing page test** (in `describe('saving')`)

```tsx
it.each([
  ['', 'Enter the phone number.'],
  ['(044) 2345 6789', 'Enter a 10-digit phone number.'],
  ['91 98765 43210', 'Enter a 10-digit phone number.'],
])('refuses the phone %j', async (typed, message) => {
  await open();
  await userEvent.clear(field('Phone'));
  if (typed) await userEvent.type(field('Phone'), typed);
  await userEvent.click(saveButton());
  expect(field('Phone')).toHaveAccessibleDescription(message);
  expect(api.save).not.toHaveBeenCalled();
});
```

In the "changed elsewhere" tests, replace short phones such as `'111'` with valid ones such as `'9111111111'`, here and wherever they are asserted.

- [ ] **Step 6: Run, expect FAIL**: `corepack pnpm exec vitest run apps/web/features/partner/shop-profile`

- [ ] **Step 7: Change `fields.phone` in `model.ts`** to `text(30)` plus the two refinements; the empty check comes first. Give the Phone input `required`.

- [ ] **Step 8: Update the contract row**: `phone` (when sent: the rule above, else `422 validation_error`).

- [ ] **Step 9: Run both test commands, expect PASS, and commit** `feat(salon): require a valid shop phone number`

### Task 2: Sections, field checks and upload message

**Files:**
- Modify: `SP/shop-profile-form.tsx`, `SP/shop-profile-view.tsx`, `SP/image-picker.tsx`, `SP/shop-profile.module.css`
- Test: `SP/shop-profile.test.tsx`

**Interfaces:**
- Consumes: Task 1's `checkChanges`.
- Produces: one `<form aria-label="Business details">` holding four `<section>`s with `h2` headings `Photos`, `Basics`, `Location and contact`, `Capacity`; class `.section` in the CSS module. `ReadOnlyDetails` uses the same headings inside a region named `Business details`.

- [ ] **Step 1: Write the failing tests**

- Order test: names become `['Upload banner', 'Upload logo', 'Shop name', 'Category', 'Description', 'Address', 'Area', 'City', 'State', 'PIN code', 'Phone', 'Available chairs']`; the four headings exist in that order.
- `checks a field when the owner leaves it`: clear Shop name, `userEvent.tab()`; `field('Shop name')` has description `Enter the shop name.`; `api.save` not called. Leaving an unchosen category shows no error.
- `counts the description`: text `16 / 500` is shown and is part of Description's accessible description; typing `!` shows `17 / 500`.
- Over-size row of the upload table: expect `This image is 5.1 MB. The most you can upload is 5 MB.`
- `keeps a chosen logo when the stored phone is invalid`: `open({phone: ''})`, choose a logo, Save; Phone has focus, `api.save` not called, img `New logo` is still there.

- [ ] **Step 2: Run, expect FAIL**: `corepack pnpm exec vitest run apps/web/features/partner/shop-profile`

- [ ] **Step 3: Implement**

- `ORDER` follows the new order. `onBlur` in `attributes()` sets or clears that field's error from `checkChanges({[name]: value})`; skip an empty category.
- Counter counts code points (`[...value].length`), id `shop-description-hint`.
- In `problemWith`, for a JPEG or PNG above `MAX_UPLOAD_BYTES` (from `@salon/ui/upload`) return the message above, with the size rounded **up** to one decimal.
- CSS: `.section` is a `ui-card`-style block with `display: grid; gap: 18px`; `.preview` is `position: sticky; top: 20px; align-self: start`, and `position: static` under 900px.

- [ ] **Step 4: Run, expect PASS; commit** `feat(salon): group the shop profile into sections`

### Task 3: Save bar

**Files:**
- Modify: `SP/model.ts`, `SP/shop-profile-form.tsx`, `SP/shop-profile.module.css`
- Test: `SP/shop-profile.test.tsx`

**Interfaces:**
- Produces, in `model.ts` (moving `shownValue` and `means` there):
  `unsaved(typed: Partial<Record<FieldName, string>>, saved: ShopProfile): FieldName[]`. A box that means the saved value, however typed, is not listed; `logo_upload_id` and `banner_upload_id` are passed only when a choice is waiting.

- [ ] **Step 1: Write the failing tests**

- `counts unsaved changes`: starts at `No unsaved changes`; typing in City gives `1 unsaved change`; changing Area too gives `2 unsaved changes`; typing City back gives `1 unsaved change`.
- `discards`: change City and Category, choose a logo, click `Discard`; both boxes show saved values, no img `New logo`, `No unsaved changes`, `api.save` not called.
- `Discard` is disabled with no changes and while an upload is running.
- Upload-running and saving: `saveButton()` has `aria-disabled="true"` (replaces `toBeDisabled`/`toBeEnabled`); `fireEvent.submit` during a pending save leaves `api.save` called once.
- `keeps focus on Save after saving`: after the saved message, `saveButton()` has focus.
- `drops the saved message when the owner edits again`.
- After the existing "changed elsewhere" rerender: `No unsaved changes`.

- [ ] **Step 2: Run, expect FAIL**: `corepack pnpm exec vitest run apps/web/features/partner/shop-profile`

- [ ] **Step 3: Implement**

- The bar is the form's last child: count, `Discard` (`type="button"`), `Save changes`; the status and alert messages sit inside it.
- Recount on the form's `onInput`/`onChange`, on an image choice, and after the profile effect.
- `Discard` writes `shownValue(filledFrom.current, name)` into each box, clears errors, message and image choices, and remounts both pickers with a changing `key`.
- Save uses `aria-disabled`, not `disabled`, so focus stays; the existing guard in `submit` already stops a second request.
- CSS: `.bar { position: sticky; bottom: 0; }` with a solid background and top border, wrapping on narrow screens; `.input { scroll-margin-bottom: 120px; }`.

- [ ] **Step 4: Run, expect PASS**

- [ ] **Step 5: Run the whole gate**

`corepack pnpm test` and `corepack pnpm typecheck` from `frontend/`; `python -m pytest tests/unit -q`, `python -m ruff check .` from `backend/`, and `python -m pytest tests/integration/test_shop_profile.py -q` against the local test cluster, never `socalled_dev`.

- [ ] **Step 6: Look at it in the running app** (`http://localhost:3006/partner/salon`) at 1366px and 390px wide: the bar covers no field or focused control, and the preview stays in view.

- [ ] **Step 7: Commit** `feat(salon): shop profile save bar`
