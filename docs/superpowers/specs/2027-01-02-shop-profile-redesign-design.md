# Shop profile redesign

**Asked by:** Product Owner, 2027-01-02. Builds on `2026-12-29-shop-profile-design.md`.

## Why

The page is one long list of details with a single Save button at the bottom. The owner wants it redesigned,
with validation and a stated upload maximum.

## Goals

- Grouped sections, a preview that stays in view, and a Save bar that is always reachable.
- Phone is required and checked, on the page and on the server.
- Logo and banner keep the 5 MB maximum, shown clearly.

## Not in scope

New fields, a map, branches, a change to the upload limit, the salon registration form, and a warning when
leaving with unsaved changes.

## Approaches

- **A. Sections with a fixed Save bar (chosen).** Easy to scan, one save as today.
- **B. Tabs.** Shorter screens, but an error can hide on another tab.
- **C. A card and Save button per section.** Quick single edits, but changes how saving works.

## Design

**Layout.** Left column, in order: Photos (banner, logo); Basics (shop name, category, description);
Location and contact (address, area, city, state, PIN code, phone); Capacity (available chairs). Right
column: the marketplace preview, which stays in view while scrolling. On a phone, one column with the preview
last. The close-account panel stays below everything.

**Save bar.** Fixed to the bottom of the window: the number of unsaved changes, **Discard** (back to the
saved values, including image choices) and **Save changes**. It must not cover the last field or the focused
field. Save is off while an image is uploading.

**Validation.** Each field is checked when the owner leaves it, and all are checked on Save; the first wrong
field takes focus. An error clears as soon as the field is edited. The description shows a character count
out of 500. Existing rules are unchanged except phone.

**Phone.** Required. Ignoring spaces and hyphens: ten digits not starting with 0, optionally preceded by
`+91` or `0`. Stored as typed. Message: "Enter a 10-digit phone number." (empty: "Enter the phone number.")

- The page checks phone on every Save, even when it was not changed, so a shop with a missing or invalid
  number must correct it before saving anything else.
- The server (`PATCH /api/v1/partner/salon`) refuses an empty or invalid phone when `phone` is sent, with
  422. A request without `phone` is not refused (our call: other updates must keep working).

**Uploads.** Each box states "JPEG or PNG, up to 5 MB" and the smallest size in pixels. A file that is too
large is refused before upload and the message gives its size.

**Fixed along the way.** The "saved" message goes away when the owner edits again, and keyboard focus is
kept after saving.

**Read-only owners** see the same sections as values, with no Save bar.

## Constraints

- No database change. `docs/API_CONTRACT.md` records the new phone rule.
- Existing tests keep passing; new tests cover the phone rule (page and API) and the Save bar.
- Read the Next.js docs in `node_modules/next/dist/docs/` before writing web code.

## Left to the builder

Spacing, headings' wording and component structure, following the other owner pages.
