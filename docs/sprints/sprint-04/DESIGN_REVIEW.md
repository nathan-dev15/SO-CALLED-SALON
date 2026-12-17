# Design and accessibility review: main customer screens

**Author:** Priya. **Date:** 2026-12-17. **Method:** reading the code in `frontend/apps/web` and `packages/ui` on branch `feat/P4-t7b-reschedule-wizard`, plus the existing axe e2e suite (`frontend/e2e/accessibility.spec.ts`). No manual screen-reader or real-device run was done, and contrast values below are calculated from the hex codes, not measured on screen. Severity: High (blocks a task or fails WCAG A/AA), Medium, Low.

Screens: home, discover, salon page, sign in, register, booking wizard, reschedule, my appointments, profile.

## Findings

| No. | Area | Screen | Finding | Severity | Suggested fix |
|---|---|---|---|---|---|
| D1 | Accessibility | Booking wizard review step | `aria-live="polite"` sits on the hold countdown, which changes every second. A screen reader would announce each tick. | High | Announce only at 60 s, 30 s, 10 s and on expiry; keep the visual countdown without `aria-live`. |
| D2 | Accessibility | All pages | The axe baseline (`accessibility-baseline.ts`) still lists `document-title` for 30 screens. Only discover, not-found and password pages set a title. | High | Add `metadata.title` per page (branch `fix/S3-page-titles` covers this). Then empty the baseline. |
| D3 | Accessibility | Wizard | After "Find available slots" and "Reserve temporarily" the fieldset becomes `disabled` while busy, which drops keyboard focus to the page body. Focus is not moved to the new slot list or review step. | Medium | Use `aria-busy` instead of `disabled`, and move focus to the next step heading when it appears. |
| D4 | Accessibility | Wizard | The `role="status"` message area is always present and errors (for example "No available slots.") share it with success text. Overlap and limit messages use `role="alert"`. | Low | Keep as is; use `alert` for failures only and `status` for information. |
| D5 | Accessibility | Wizard | Slot choices are bare radios inside bordered labels with no visible selected state beyond the browser radio. | Medium | Style the selected label (lime fill and 2 px border) so selection does not depend on the small radio. |
| D6 | Accessibility | All forms | Focus rings rely on the browser default. Lime buttons (#d9f76e) on the ivory page (#faf9f2) have a contrast of about 1.1:1 against the background, so the button edge is invisible without text. | Medium | Add a 2 px dark `:focus-visible` outline (offset 2 px) in `globals.css` and a dark border on lime buttons. |
| D7 | Colour | Header, footer | Brand accent #63752b on #faf9f2 is about 4.8:1, passing AA for normal text but with little margin. The amber notices (`bg-amber-100`) use default text, fine. | Low | Keep. Do not use this green for text smaller than 14 px. |
| D8 | Colour | Home hero | `text-white/75` on #20231f is about 9:1, acceptable. The lime label "BEAUTY. STYLE. SIMPLIFIED." on #20231f is about 14:1. | Low | No change. |
| D9 | Colour | Wizard | Error text uses Tailwind `red-800` on white: passes. Status is conveyed by text, not colour alone. | Low | No change. |
| D10 | Typography | All pages | Body font is `Arial, sans-serif` with no web font. Headings use Tailwind bold with no explicit scale, so h1 sizes differ across screens (home `text-5xl`/`7xl`, booking and account `text-3xl`). | Medium | Define a heading scale in `globals.css` (h1, h2, h3) and one font stack for both apps. |
| D11 | Typography | Home, wizard | Small text: `text-sm` hints and labels are 14 px. On phones, inputs are forced to 16 px (good). | Low | No change. |
| D12 | Layout | Wizard, appointments | Pages use `max-w-3xl` or the dashboard shell with different paddings. Cards use `rounded-xl` in booking and `rounded-2xl` in marketplace. | Low | Pick one card radius and padding as a shared class in `packages/ui`. |
| D13 | Layout | My appointments | Each card shows salon, time, status and total, but the status is a raw lower-case word (`confirmed`, `cancelled`). | Medium | Show a capitalised status label; add stylist and services (done in T7b). |
| D14 | Layout | Reschedule | Reschedule panel labelled "Rescheduling" with current time, stylist and services added in T7b. The page title still says "Reschedule · {salon}". | Low | Fine. Add a per-page `<title>` once D2 is fixed. |
| D15 | Motion | All pages | No animation or transition exists, and no `prefers-reduced-motion` rule is needed today. Hover colour changes are instant. | Low | If motion is added later (slot selection, step change), wrap it in `@media (prefers-reduced-motion: no-preference)`. |
| D16 | Accessibility | Touch targets | Under 768 px buttons, selects and text inputs get 44 px minimum, and standalone links use `.tap`. Checkbox and radio labels use `min-h-11` only in the service list; slot radio labels are about 40 px high. | Medium | Give slot labels `min-h-11 px-4`. |
| D17 | Accessibility | Wizard | Service checkboxes and the stylist select are inside one `fieldset` with one legend, "1. Select services and stylist". The date input is in the same fieldset. | Low | Fine; the legend gives the group a name. |
| D18 | Content | Wizard | "Payment is not collected on this screen." and "Release / restart" are unclear to a customer. | Low | Use "Pay at the salon" (if confirmed by the Product Owner) and "Choose a different time". |
| D19 | Layout | Reschedule | At the 5-booking limit a new booking shows a message in place of the wizard (T7b). The customer has no direct link to cancel one from that message. | Low | Link to the appointments list (done) and keep as is. |
| D20 | Accessibility | Home, discover | Search inputs have visible labels and placeholders. The "Find salons" button is not a `type="submit"` default issue: it is inside a form, so it works. | Low | No change. |

## Suggested order

1. D1, D2, D6 (fail or nearly fail WCAG A/AA).
2. D3, D5, D13, D16 (usability on phones and keyboard).
3. D10, D12, D18 (consistency and wording).

## Not checked

Real screen reader behaviour, Windows high contrast mode, 200 percent zoom, and the admin app. The axe suite runs on the mock backend and reports only serious and critical violations.
