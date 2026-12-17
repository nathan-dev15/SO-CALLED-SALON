# Sprint 3 preparation: public marketplace

**Author:** Priya. **Date:** 2026-12-14. **Status:** proposal for Arjun. No code changed, no tests or build run.

Extends FE3-04 in `FRONTEND_PREP.md` (branch `docs/S3-prep-frontend`); screens and endpoints are listed there. Read from `origin/development` at `f829c93`.

## 1. The one endpoint

The public pages call only `GET /public/salons` ([repository.ts](../../../frontend/apps/web/features/marketplace/repository.ts), [model.ts](../../../frontend/apps/web/features/marketplace/model.ts)). It is not built yet. Discover, salon, stylist and booking pages each load the whole list and pick from it. No parameters, detail endpoint or paging are needed for Sprint 3.

Sources: [API design](../../BACKEND_API_DESIGN.md) 3 and 7.1, [database design](../../DATABASE_DESIGN.md) 2.2, migrations 0003 and 0004.

| Field | Frontend requires | Backend source | Gap |
|---|---|---|---|
| `id` | string of `a-zA-Z0-9_-` | branch id (UUID) | None |
| `name` | string | tenant or branch `name`, not stated | M1 |
| `city` | string | branch `city`; needed to be listed | None |
| `area` | string | branch `area`, may be `""` | M2 |
| `description` | string | tenant and branch both have one | M1, M3 |
| `rating` | number 0 to 5 or `null`; key required | no column; `null` | M4 |
| `services[].id`, `name` | string | tenant's active services | None |
| `services[].category` | exactly Hair, Skin, Nails, Spa or Grooming | `platform.categories.name` | M5 |
| `services[].price` | JSON number, 0 or more | `numeric(10,2)` | M6 |
| `services[].minutes` | number above 0 | `duration_minutes` | Rename in the API |
| `stylists[].id` | string as `id` | stylist id | None |
| `stylists[].name` | string | `display_name` | Rename in the API |
| `stylists[].specialty`, `bio` | string | stylist columns, default `""` | M2, M3 |
| address, phone | not in the schema | branch `address`, `phone` | M7 |

## 2. Mismatches

| ID | Problem | Proposed handling |
|---|---|---|
| M1 | A salon with two branches would appear twice with the same name; the description source is undefined. The owner's Salon screen edits the tenant | `name` = tenant name; `description` = branch, else tenant. Area tells branches apart |
| M2 | Empty values render badly: `, Chennai`, `Name ·  →`, empty paragraphs | Frontend, one shared location formatter |
| M3 | No screen edits `description`, `specialty` or `bio` until F10 (Phase 5), so all are `""` in Phase 3 | Bring the F10 fields into Sprint 3, or hide the empty blocks (question P2) |
| M4 | Design 3 says optional fields are omitted, never `null`. An omitted `rating` fails the schema and every salon is dropped | Backend always sends `"rating": null`, and `""` for missing text |
| M5 | One service with another category drops the whole salon. No category seed exists, and a service without a category is not listed, so no salon can appear | Backend seeds the five names and omits services with no active category |
| M6 | Pydantic writes `Decimal` as a string by default, which would drop every salon | Backend sends a number; contract test |
| M7 | A visitor cannot see where a salon is or how to call it, and cannot book yet | Add `address` and `phone` (question P1) |
| M8 | The stylist page returns 404 without `?salon=` | Frontend falls back to a salon that lists the stylist |
| M9 | Only the primary branch can be listed: new stylists join it, and a branch needs a city and a stylist | Accept for Sprint 3 unless F10 comes in |
| M10 | The 120 per minute limit is per client IP. If `CLIENT_IP_HEADER` is unset, all visitors likely share the web server's IP | Vikram to confirm; set the header at deployment |

The design's 60 s cache is the backend's. The web app fetches with `no-store` on every view; keep that for Sprint 3, so approval changes show without a second cache.

## 3. Empty and error states

| Case | Today | Proposed |
|---|---|---|
| No approved salon, no filters | "0 results", "No matching salons. Try another city or service." | "No salons are listed yet." without a count |
| Filters match nothing | As above | Keep the text and "Clear filters" |
| API down, 429 or invalid response | Alert; Discover also shows "0 results" | Alert only, with a heading and "Try again" on all three page types |
| Some records invalid | Skipped and logged | Keep |
| Unknown, unapproved or suspended salon; unknown stylist | Default Next.js 404, no header | Shared `not-found` page with header and link to Discover |
| Salon with no services or stylists | Empty headings | Backend rule excludes it; no extra work |

## 4. Hide until Phase 4

One server-only setting, `BOOKING_ENABLED`, off by default, read in one place. Tests of the existing booking screens turn it on.

| Item | When off |
|---|---|
| "Book appointment" on the salon page; `/book/[id]` | Hidden; 404 |
| "Create account", `/register` | Hidden; 404 |
| Header "Sign in" and `/login` (no customer account can exist) | Hidden; 404. Business sign-in stays |
| "Book your salon" on home; booking sentences on salon and stylist pages | Reworded |

Independent of the setting, until ratings exist: remove "Not rated" and the Rating sort. "Near you" on home should go until MKT-3.

## 5. PB-24, nonce script policy: include in Sprint 3

- Phase 3 is the first time text typed by others (salon names, service names, bios) reaches public pages, and the web app gains password reset and invitation pages. React escapes the text, so this is a second line of defence.
- The usual cost, losing static pages, looks small: pages that fetch salons already render per request. Home and a few form pages would change. From code reading; a build must confirm it.
- The admin app already has the pattern ([proxy.ts](../../../frontend/apps/admin/proxy.ts)). Share the policy function in `frontend/packages/` instead of copying it.
- Do it first, so the new pages are built and tested under it.

## 6. Proposed tasks

All also need typecheck, build and affected unit tests passing, English text, the existing theme and no admin link in `apps/web`.

| ID | Task (developer) | Depends on | Acceptance criteria | Tests |
|---|---|---|---|---|
| FE3-07 | Web nonce policy, PB-24 (Priya; Ananya reviews the admin change) | Arjun assigns `apps/web/proxy.ts` | No `'unsafe-inline'` in web `script-src`; one policy function for both apps; no violations on public, sign-in and portal pages in a production build | Unit: policy, new nonce per request, single CSP header. Playwright: injected inline handler blocked on web |
| FE3-06 | Hide Phase 4 features (Priya) | P3; Meera's question 1 | Section 4 with the setting off; present with it on | Unit: each link and route, both settings. Playwright: no booking or register link when off |
| FE3-04a | Marketplace states and display (Priya) | None | Section 3; M2, M8; rating removed | Unit: empty catalogue, no match, error, empty text, stylist without `?salon=`. Playwright: discovery, 404 |
| FE3-04b | Real `/public/salons` (Priya with Vikram) | Backend endpoint, category seed, M1 | Approved salon appears with correct services and stylists; unapproved, suspended and uncategorised do not; M4 and M6 hold | Unit: schema against a captured real response. Backend: contract test. Manual run recorded |
| FE3-04c | Address and phone (Priya) | P1; backend fields | Shown on the salon page; hidden when empty | Unit: present and empty |

## 7. Questions for the Product Owner

- **P1:** Show each salon's address and phone publicly? Recommended: yes, it is the only way to reach a salon before online booking.
- **P2:** Should owners be able to enter description, specialty and bio in Sprint 3 (part of F10)? Recommended: yes, otherwise public profiles are nearly blank.
- **P3:** Hide customer sign-in as well as booking and sign-up until Phase 4? Recommended: yes.
- **P4:** For a salon with several branches, list each branch separately under the salon's name? Recommended: yes (design A2).
