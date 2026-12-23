# Pre-launch polish audit (public site and shared UI)

Reviewer: Priya. Date: 2026-12-24 (go-live 2026-12-25). Branch: `chore/S6-prelaunch-polish`, off `origin/development` (5c3a9b3). 17 fix and test commits plus this document.

Scope: the public pages of `frontend/apps/web` (home, discover, salon and stylist pages, booking wizard, customer sign-in and registration, password and verify-email pages, error and not-found pages), the owner and stylist sign-in pages, the page titles of every `apps/web` page, and `frontend/packages/ui`. Not audited: `apps/admin`, the backend, and the signed-in owner and stylist screens beyond their titles.

Method: reading the code, then the tooling the repo already has (typecheck, vitest, production build). Not used: any browser or dev server, Playwright (the release gate owns those ports) and axe (the repo runs axe only inside Playwright, `e2e/accessibility.spec.ts`; there is no jest-axe or vitest-axe). Every statement below comes from reading code or from a test or command that ran. Anything else is marked UNVERIFIED.

## Summary

| Status | Rows | Notes |
|---|---|---|
| Fixed | 16 | 17 commits, each small, with a test where behaviour changed |
| Needs decision | 16 | Not changed. Copy, SEO policy, legal, design or env settings; recommendation and, where useful, a snippet below |
| Won't fix / watch | 7 | Deliberate, harmless, or risky to touch the night before launch |

Severity: High = the first customer sees it, or it is a trust or legal gap. Medium = noticeable, or affects sharing and search. Low = polish.

What I would settle before go-live, in this order:

1. D-16: production settings. `BOOKING_ENABLED` is off unless set; with it off the customer site has no sign-in, registration or booking (404 by design). `API_BASE_URL` must be https. `MARKETPLACE_DEMO` must not be set.
2. D-7: a privacy notice, terms and a support contact. The site collects names, emails and phone numbers, and a suspended owner is told to "Contact support" with no way to do it.
3. D-1 and D-2: link previews and search. No description, Open Graph tags, canonical address, robots.txt or sitemap exist. Needs the production URL.
4. D-3: a favicon. The browser tab and bookmarks show the generic icon.
5. D-4 and D-5: developer-style wording in the booking wizard and the registration confirmation.

## Checks run

All from `frontend/`, on commit 3e5801a (the last code commit; this document adds only a docs file). The e2e gate file did not exist when each command started.

| Command | Result |
|---|---|
| `corepack pnpm install --frozen-lockfile` (once, at the start) | exit 0, +148 packages |
| `corepack pnpm typecheck` | exit 0. packages/ui, apps/admin and apps/web all Done |
| `corepack pnpm test` | exit 0. Test Files 51 passed, 1 skipped (52). Tests 980 passed, 7 skipped (987) |
| `NEXT_TELEMETRY_DISABLED=1 corepack pnpm --filter @salon/web build` | exit 0. Next.js 16.5.1 (Turbopack), compiled, TypeScript finished, 33 of 33 pages, no warnings |
| Baseline before any change (same commands on 5c3a9b3) | typecheck exit 0. Test Files 45 passed, 1 skipped (46). Tests 836 passed, 7 skipped (843) |
| Playwright e2e, including `playwright.booking-off.config.ts` | NOT RUN. The release gate owns the ports and servers |
| axe (`e2e/accessibility.spec.ts`) | NOT RUN. Runs only inside Playwright |
| Any browser, `next dev` or `next start`, Lighthouse | NOT RUN |

Net effect on the suite: +6 test files, +144 tests, none failing. One test was replaced: `booking-flag.test.tsx` asserted the unfinished-feature sentence that F-2 removed, and now asserts it is absent.

Each behaviour fix has a test that I saw fail against the old code and pass against the new: F-1, F-2, F-3, F-5, F-6, F-7, F-8, F-9, F-10, F-12, F-13, F-14 and F-15 (old file restored temporarily, then put back; `git status` clean afterwards). F-11 adds new files, so there is no old code to run; its tests cover the new pages directly. The two test-only commits (F-16) were mutation-checked: an always-on Sign in link plus a bad footer link made 14 tests fail, and removing `<main>` from the error page made 2 fail.

## Findings

### Fixed

| ID | Sev | What a customer would have seen | Where now | Commit |
|---|---|---|---|---|
| F-1 | High | Discover said "1 results" with exactly one salon, which is the day-one case | `apps/web/app/discover/page.tsx:6`; tests `features/marketplace/states.test.tsx`, `app/pages.test.tsx`; e2e `e2e/discovery.spec.ts:10` updated | 23dadc4 |
| F-2 | High | With booking on, every stylist page ended with "Live stylist availability will be connected in the booking phase." | `apps/web/app/stylists/[id]/page.tsx` (sentence and import removed); test `features/marketplace/booking-flag.test.tsx` | bfeaafd |
| F-3 | Medium | A salon with no services or no stylists showed empty headings and a Book button leading to a wizard with nothing to choose. Now "No services are listed yet." and no empty stylist section or Book link | `apps/web/app/salons/[id]/page.tsx:24,52,59,64`; tests `states.test.tsx` | 3d95505 |
| F-4 | Low | Comment said customer booking "arrives in Phase 4. Until then" (stale) | `apps/web/features/marketplace/flags.ts:3-6` | 07d37e9 |
| F-5 | Medium | Prices printed as raw numbers: `₹12500`, `₹499.5`. Now Indian grouping and two decimals when there are paise: `₹12,500`, `₹499.50`. Whole rupees such as `₹500` are unchanged | new `apps/web/lib/format.ts`; used in `features/marketplace/components.tsx:4,8`, `app/salons/[id]/page.tsx:7,55`, `features/booking/wizard.tsx:8,9`, `features/booking/appointment-details.tsx:1,32`, `features/booking/rules.ts:52`, `app/account/appointments/page.tsx:4` | d7bcbaa |
| F-6 | Medium | Appointment list read "25/12/2026, 10:00:00 am" and raw `no_show`; the confirmation screen did not say which salon, when or how much. Now "25 Dec 2026, 10:00 am IST · No-show · ₹500" and the confirmation repeats salon, time and total | `features/booking/date.ts:5`, `features/booking/rules.ts:18`, `app/account/appointments/page.tsx:4`, `features/booking/wizard.tsx:8`, `features/booking/appointment-details.tsx:32` | ef082e4 |
| F-7 | Low | Name, email and phone fields had no autocomplete tokens (WCAG 1.3.5), so browsers could not offer saved details | `apps/web/features/booking/profile-form.tsx:15` | 2cae12f |
| F-8 | Medium | After a customer reset a password the done screen led nowhere. Now it links to customer sign-in, only while booking is on (the invitation page is unchanged) | `apps/web/components/new-password-form.tsx:13-23`, `app/password/reset/page.tsx:14` | 2e4709d |
| F-9 | Medium | `/book/[id]` showed the bare line "Live booking unavailable." with no retry when salon data could not be loaded. Now the usual unavailable page with a retry link to the same address, reschedule kept | `apps/web/app/book/[id]/page.tsx:4`; tests `app/book/page.test.tsx` | de7b2ac |
| F-10 | Medium | The hold countdown was a live region that changed every second, so a screen reader would speak it constantly. Now a `timer` (not announced) plus a status line that speaks only when the hold expires. Visible text unchanged | `apps/web/features/booking/wizard.tsx:9` | 7000c12 |
| F-11 | Medium | No `error.tsx` or `global-error.tsx`: an unexpected failure would show Next's bare default error screen. Now branded pages with "Try again", a Home link and the error reference (the digest only, never the message) | new `apps/web/app/error.tsx`, `error-notice.tsx`, `global-error.tsx`; tests `app/error.test.tsx` | 9a9f9d0 |
| F-12 | Low | Salon names on the discover list were `div`s, so heading navigation skipped them. Now `h2`, same look | `apps/web/features/marketplace/components.tsx:8` | d257074 |
| F-13 | Low | Nine served owner and stylist screens (owner overview, appointments, appointment calendar, stylist calendar, customers, subscription; stylist overview, appointments, calendar) had no page title, so every tab said only "SO-CALLED SALON" (WCAG 2.4.2). They now use `screenTitle` like their siblings | `apps/web/app/partner/{appointments,calendar,customers,dashboard,stylist-calendar,subscriptions}/page.tsx`, `app/stylist/{appointments,calendar,dashboard}/page.tsx`; test `lib/titles.test.ts` | 8484164 |
| F-14 | Low | The two day-off pages used a fixed title. Next sends a page's metadata even with a 404 (the comment at `lib/titles.ts:7-8`; not observed in a browser), so a visitor asking for `/stylist/day-off` was told the screen's name, against the rule every other screen follows. Now `screenTitle`; the same titles for a signed-in stylist or owner | `apps/web/app/stylist/day-off/page.tsx`, `app/partner/stylist-day-off/page.tsx`; test `lib/titles.test.ts` | 15c6049 |
| F-15 | Low | Same leak on `/verify-email` and `/verify-email/resend` while booking is off (they answer 404 but kept their fixed titles). Now `bookingTitle`, noindex kept | `apps/web/app/verify-email/page.tsx:7-8`, `app/verify-email/resend/page.tsx:7-8`; test `app/public-links.test.tsx` | c92472d |
| F-16 | n/a | Tests for both booking states. `app/public-links.test.tsx` (75 tests) renders every public page with `BOOKING_ENABLED` off and on, builds the route list from `app/**/page.tsx`, and checks that every internal link resolves, that with the flag off nothing links to `/login`, `/register`, `/book` or `/verify-email` and those pages answer not-found, and that each page has one `main` and one `h1` | `apps/web/app/public-links.test.tsx` | c368bc3, 3e5801a |

### Needs decision (not changed)

| ID | Sev | Finding | Where | Recommendation |
|---|---|---|---|---|
| D-1 | Medium | No meta description, Open Graph or Twitter tags, `metadataBase` or canonical on any page. A salon link shared on WhatsApp previews as a title only, and search results have no snippet. The salon model has no image field, so previews are text only | `app/layout.tsx:6`, `app/discover/page.tsx:5`, `app/salons/[id]/page.tsx:10-13`, `app/stylists/[id]/page.tsx:5-8` | Add them once the production URL and one-line description are approved. Needs a new `SITE_URL` variable (none exists in `apps/web/.env.example`). Snippet below |
| D-2 | Medium | No `robots.txt` or `sitemap.xml` for the public site (the admin app has `robots.ts` and `X-Robots-Tag`). Salon pages are indexable by default. The customer sign-in, registration, owner sign-in and stylist sign-in pages lack `noindex`, unlike the verify, password and invitation pages | `apps/admin/app/robots.ts`, `apps/web/next.config.ts` (no robots header); `app/login/page.tsx:3`, `app/register/page.tsx:3`, `app/partner/login/page.tsx:2`, `app/stylist/login/page.tsx:2` | SEO policy: index salon pages from day one, or not until a pilot ends. Snippet below. Portal and account pages answer 404 to visitors, so there is nothing to index there |
| D-3 | Medium | No favicon, app icon, manifest or sharing image; no `public/` folder. By reading (no server was started), the browser's automatic `/favicon.ico` request gets the 404 page. The CSP allows an icon from our own origin (`img-src 'self' data: blob:`, `packages/ui/csp.ts`) | whole of `apps/web/app`; `proxy.ts:15` (matcher skips `favicon.ico`) | Design decision. A simple monogram `app/icon.svg` is a 10-minute change (snippet below) |
| D-4 | Medium | Developer-style wording in the booking wizard: "Server-quoted total", "Release / restart", "Reserve temporarily", "Payment is not collected on this screen.", a hold countdown in raw seconds ("Hold expires in 285s") | `features/booking/wizard.tsx:9`; unit tests `wizard.test.tsx` (lines 43-182); e2e `e2e/booking.spec.ts:18,21,22,25,57`, `e2e/responsive.spec.ts:40,121` | Copy decision. Suggested wording below. Unit and e2e strings must change in the same commit, which is why I did not change it on the eve of launch |
| D-5 | Medium | Registration success says "Registration accepted. Follow any verification instructions from the service." It is deliberately the same whether or not the email exists, but it reads like a system message | `features/booking/profile-form.tsx:5`, pinned by `profile-form.test.tsx:9` | Keep it enumeration-safe, say what to do: "If this email can be registered, we have sent a message with a link to verify it. Check your inbox and spam folder." |
| D-6 | Low | The registration form shows no password rule; only the browser's `minLength` message appears. The reset form says "Use 12 to 128 characters." | `features/booking/profile-form.tsx:15` vs `components/new-password-form.tsx:53` | Show the same hint under the registration password field |
| D-7 | High | No privacy policy, terms or contact anywhere. The footer is only the name and "Explore services". A suspended owner is told to "Contact support" with no contact | `features/marketplace/components.tsx:6`, `features/account/suspended-banner.tsx:6` | Product and legal decision, not mine. At minimum a support email in the footer and the suspended banner; a privacy notice and terms before collecting customer details at scale. The site collects name, email and phone, so legal should review (I am not giving legal advice) |
| D-8 | Medium | A signed-in customer still sees "Sign in" in the header; the header never reads the session | `features/marketplace/components.tsx:5` | Show "My account" (`/account`) for a customer session. Needs an async header and test changes, so not a last-day edit |
| D-9 | Medium | A visitor who taps "Book appointment" is sent to `/login`, and after signing in lands on `/account`, not back on the booking | `lib/actions.ts:11-26`; pinned by `e2e/discovery.spec.ts:43-47` | Pass a validated `next` address (only `/book/...`). Changes the e2e and the sign-in action, so it needs a decision and a run of the gate |
| D-10 | Low | When a customer's session expires, `/account/*` shows the 404 page. This is documented design (`docs/PROJECT_AUDIT.md:109`) | `lib/session.ts:14` | Optionally redirect to `/login` while booking is on |
| D-11 | Low | The stylist page has no way to book (only a link back to the salon); the salon's Book button is at the very bottom, below every service and stylist | `app/stylists/[id]/page.tsx:11`, `app/salons/[id]/page.tsx:64` | Design decision: a Book link near the top of the salon page and on the stylist page |
| D-12 | Low | Repeated names for assistive technology: "View salon" on every card, "Cancel" on every appointment. The dashboard sidebar's `h2` comes before the page `h1`. Links have no underline (`a{text-decoration:none}`), so inline links in text may rely on colour alone (UNVERIFIED visually) | `features/marketplace/components.tsx:8`, `features/booking/cancel.tsx:1`, `packages/ui/index.tsx:5`, `app/globals.css:4` | A label that includes the salon name or date would change the accessible names that unit and e2e tests query ("View salon" in `e2e/discovery.spec.ts:13`, `e2e/responsive.spec.ts:66`), so I left it. Check inline links visually |
| D-13 | Low | Generated field labels render in lower case ("name", "price", "duration minutes") on the owner's forms and tables | `packages/ui/management.tsx:9`; pinned by `features/management/page.test.tsx:162-164` | Capitalise in `readable()` and update the tests; the owner portal is not the public site, so after launch |
| D-14 | Low | Home: "Grow your salon business" and the "Business portal" button both lead only to owner sign-in; there is no self-service sign-up. With booking off the headline reads "Find your style. Find your salon." | `app/page.tsx:5` | Make sure the copy matches how salons are onboarded (admin-driven today) |
| D-15 | Low | The city field's placeholder is "Chennai" | `features/marketplace/components.tsx:7` | Confirm the launch city or use a neutral hint |
| D-16 | High | Production settings are not in this repository. `BOOKING_ENABLED` defaults to off. The compose file's web service runs `next dev` and reads `apps/web/.env.example` (`BOOKING_ENABLED=false`, line 22). A production server refuses a backend that is not https | `docker-compose.yml:82-90`, `frontend/apps/web/.env.example:20,22`, `frontend/Dockerfile:2`, `apps/web/lib/backend.ts:21`, `features/marketplace/flags.ts:7` | Ops check before go-live: `BOOKING_ENABLED=true`, https `API_BASE_URL`, `MARKETPLACE_DEMO` unset or false, and a look at the live `/login` and `/discover`. UNVERIFIED: I could not see the production configuration |

### Won't fix / watch

| ID | Finding | Why |
|---|---|---|
| W-1 | Do not add `loading.tsx` to the salon, stylist, booking or sign-in routes | Without Cache Components a loading fallback starts streaming, which fixes the status at 200, so `notFound()` would stop answering 404 (`node_modules/next/dist/docs/app/api-reference/file-conventions/loading.md`, "Status codes"). The hidden-page contract and e2e depend on 404. `app/discover/loading.tsx` is safe because discover never calls `notFound()` |
| W-2 | Demo salons remain in the server bundle | `features/marketplace/repository.ts:6`. They are served only when `MARKETPLACE_DEMO=true` and `NODE_ENV` is not production (`repository.ts:24`), so they cannot appear in production. Removing them would touch tests and local development |
| W-3 | `lib/ui-store.ts` (Zustand) is imported nowhere | Harmless dead code; remove after launch |
| W-4 | The frontend accepts five service categories (`features/marketplace/model.ts:2,13`). A salon with a service in any other category is dropped from the marketplace (logged by the `console.warn` at `repository.ts:16`) | Matches the backend's seeded categories today (Hair, Skin, Nails, Spa, Grooming). Becomes a problem the day an admin can add a category. The warning logs the record index and id only |
| W-5 | `global-error` is prerendered (`_global-error.html` is in the build output), so its inline script cannot carry the per-request CSP nonce | The notice and its Home link work; the "Try again" button on that one page may be blocked by the CSP. `error.tsx` (used for almost every failure) is not affected. UNVERIFIED in a browser |
| W-6 | Prices are INR only and times are Asia/Kolkata only | By design (BR-7 and BR-8, `docs/REQUIREMENTS.md:429-430`). `formatPrice` groups digits by hand rather than with `Intl` so the server and the browser cannot disagree |
| W-7 | The one `console.warn` in application code | `features/marketplace/repository.ts:16`. Server side, intended, no personal data |

## Ready-to-apply snippets for the decision items

These are sketches. None has been run.

**D-1, root metadata** (replace `export const metadata` in `app/layout.tsx`; `SITE_URL` is the production origin):

```ts
export async function generateMetadata(): Promise<Metadata> {
  return {
    metadataBase: process.env.SITE_URL ? new URL(process.env.SITE_URL) : undefined,
    title: {default: 'SO-CALLED SALON', template: '%s | SO-CALLED SALON'},
    description: '<one sentence, to be approved>',
    openGraph: {siteName: 'SO-CALLED SALON', type: 'website', locale: 'en_IN'},
    twitter: {card: 'summary'},
  };
}
```

For `app/salons/[id]/page.tsx`, return `{title: salon.name, description: <name, area and the first 160 characters of the description>, alternates: {canonical: `/salons/${id}`}}`, and nothing for a demo salon.

**D-2, robots and noindex.** `app/robots.ts`:

```ts
import type {MetadataRoute} from 'next';
export default function robots(): MetadataRoute.Robots {
  return {rules: {userAgent: '*', allow: '/'}, sitemap: process.env.SITE_URL ? `${process.env.SITE_URL}/sitemap.xml` : undefined};
}
```

Use `noindex` on the four sign-in and registration pages rather than robots.txt rules: they are linked from public pages, and a crawler that is blocked by robots.txt never reads their `noindex`. The shape is the same as the one I used for the verification pages (`app/verify-email/page.tsx:7-8`). If salon pages must stay out of search during a pilot, use `rules: {userAgent: '*', disallow: '/'}` and no sitemap. A sitemap (`app/sitemap.ts`) can list `/`, `/discover` and one `/salons/<id>` per salon from `getMarketplace()`, skipping demo and error results; its URLs must be absolute, so it needs `SITE_URL`. The staff areas are `/stylist/...` (never block the prefix `/stylist`, because it also matches the public `/stylists/...` pages).

**D-3, favicon** (`app/icon.svg`; Next adds the link tag, the CSP allows it):

```svg
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#20231f"/><text x="16" y="23" font-family="Arial,sans-serif" font-size="20" font-weight="700" text-anchor="middle" fill="#d9f76e">S</text></svg>
```

**D-4, wizard wording** (all under `features/booking/wizard.tsx:9`; update `wizard.test.tsx` and the e2e lines above in the same commit):

| Now | Suggested |
|---|---|
| Server-quoted total | Total |
| Release / restart | Cancel and choose another time |
| Reserve temporarily | Hold this time |
| Payment is not collected on this screen. | Say where payment happens, for example "You pay at the salon." (Product Owner to confirm) |
| Hold expires in 285s | Time left to confirm: 4:45 (the e2e regex `/Hold expires in \d+s/` at `e2e/booking.spec.ts:22` changes with it) |

**D-9, return to the booking after sign-in.** `signIn` accepts an optional `next`; use it only when it starts with `/book/` and contains no `//`, `\` or scheme; the "Book appointment" link becomes `/login?next=/book/<id>`; `e2e/discovery.spec.ts:46` changes to match.

## BOOKING_ENABLED on and off

- The flag is read on the server at request time (`features/marketplace/flags.ts:7`): any value other than the text `true` means off.
- Off: the header hides "Sign in"; the salon page hides "Book appointment"; the home headline says "Find" instead of "Book"; `/login`, `/register`, `/book/[id]`, `/verify-email` and `/verify-email/resend` answer 404, and none of them names itself in the tab title (F-15 fixed the two verification pages; the other three already used `bookingTitle`). Owner and stylist sign-in stay.
- Covered by vitest in both states: `app/public-links.test.tsx` (75 tests: every public page renders, every internal link resolves to an existing route, no link to a hidden page while off, one `main` and one `h1` per page, hidden pages throw not-found and keep the default title), `features/marketplace/booking-flag.test.tsx`, `app/book/page.test.tsx`, `app/password/reset/page.test.tsx`, `lib/titles.test.ts`.
- Covered by e2e but NOT RUN by me: `e2e/visitor.booking-off.spec.ts` with `playwright.booking-off.config.ts` (run after the main config), and the booking-on specs.

## Checked and found fine

- No TODO, FIXME, XXX or HACK markers, no `console.log`, `debugger` or `alert(` in application code; the single `console.warn` is W-7.
- No lorem ipsum, "example.com", "foo" or other placeholder copy. The only placeholders are the two search hints (`features/marketplace/components.tsx:7`; the city one is D-15).
- No `localhost` outside `.env.example` files, tests, e2e and Playwright configs. No `NEXT_PUBLIC_` variables. No inline styles, no `dangerouslySetInnerHTML`, no `<img>`, no `target=` links, so the `style-src 'self'` CSP holds.
- No mock or test data imported into application code. The demo salons cannot be reached in production (W-2).
- The product name is written "SO-CALLED SALON" in every non-test file of `apps/web`, `apps/admin` and `packages/ui` (variant spellings searched: none found). `<html lang="en">` is set (`app/layout.tsx`). Page titles use the template `%s | SO-CALLED SALON`; the not-found page has its own.
- Credential forms carry the right autocomplete tokens (`username`, `current-password`, `new-password`, `one-time-code`).
- Dates and times are shown in Asia/Kolkata with "IST" (`features/booking/date.ts:5`), and the booking date input's minimum is today in India (`min={indiaToday()}` at `features/booking/wizard.tsx:9`, `date.ts:2`).

## Not verified

- Everything in a real browser: rendering, focus order, colour contrast, link visibility (D-12), hydration, the CSP's effect on the global error page (W-5), the actual tab titles.
- Playwright e2e and axe on this branch. I read the e2e specs for strings my changes touch and updated the one that needed it (`e2e/discovery.spec.ts:10`, "1 result"); the other assertions I checked (`Server-quoted total: ₹500`, `/Hold expires in \d+s/`, the visitor and booking-off specs, `titles.spec.ts`) still match. The release gate should still run the full e2e on this branch before merge.
- The backend, the deployed environment (D-16) and how real data looks (long names, missing ratings, many services).

## Questions for the Product Owner

1. Is customer booking on at go-live (`BOOKING_ENABLED=true`)?
2. What is the production web address, for canonical links, link previews and a sitemap?
3. Should search engines index salon pages from day one, or only after a pilot?
4. Which city or cities launch? (The search hint says "Chennai".)
5. Who supplies the privacy notice, terms and a support email or phone, and where should they appear?
6. Do you approve the wizard wording in D-4 and the registration message in D-5? Does the customer pay at the salon?
7. After signing in, should a customer return to the salon they were booking (D-9), and should an expired session send them to sign-in (D-10)?
8. Is there a logo or mark for the favicon and link previews (D-3)?

## Review notes

- Some commits touch files that belong to other roles: the booking wizard and its helpers, the account pages, the auth forms, the title lines of eleven owner and stylist pages, and one line of one e2e spec (`e2e/discovery.spec.ts:10`). Each is a small commit with a test where behaviour changed; `git log --format='%h %s' origin/development..HEAD` lists them.
- E2e specs most likely to notice these changes, for the gate: `discovery`, `booking`, `responsive`, `titles`, `visitor.booking-off`, `account-access`, `verify-email`, `accessibility`.
