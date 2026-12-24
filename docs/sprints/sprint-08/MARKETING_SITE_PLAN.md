# Phase 8: marketing home page and public pages (plan)

Owner: Arjun. For review by the Product Owner. Status: **plan and draft copy only, nothing is built.**

## 1. What we have and what we want

Today `/` is a basic landing page: a hero ("BEAUTY. STYLE. SIMPLIFIED."), a search box, category links and a "Grow your salon business" block. It meets FR-01 in its basic form. It is not a full public website: no sections that explain the product, no pricing, no legal or contact pages, no search-engine basics, a one-line footer.

Goal: a home page that makes a **customer** want to book and a **salon owner** want to join (by invitation), plus the pages a real product must have (privacy, terms, contact), and the basics that make the site findable and shareable.

## 2. Rules for the content

- Say only what the product does today. Features that exist: find salons by service, city and category; salon and stylist pages with services and prices in rupees; online booking with a short hold, confirmation, cancel and reschedule (when booking is on); confirmation emails; an owner portal (salon profile, branches, services, stylists, working hours, holidays, calendar, appointments, customers, dashboard, subscription); a stylist portal; times in India time.
- Do not claim: online payment, SMS or WhatsApp reminders, reviews and ratings, loyalty, offers, or a mobile app. None exists. Do not invent customer numbers, testimonials or awards.
- Prices appear only after the Product Owner decides plan names and prices (section 6).
- No copied text or images from other sites (dasalon.com was inspiration only, FR-01).
- Plain English, short sentences, no jargon. Indian format for prices (₹1,250).

## 3. Pages

| Page | Address | Needs from the Product Owner |
|---|---|---|
| Home (rebuilt) | `/` | approve copy; images or approval for plain colour blocks |
| For salons | `/for-salons` | approve copy; plan prices if shown |
| Pricing | `/pricing` | plan names, prices, what each plan includes. **Blocked until decided.** Until then the section is left out and "For salons" explains that salons join by invitation |
| Contact and support | `/contact` | a support email address (and phone if wanted) |
| Privacy policy | `/privacy` | the text (legal), contact for data requests, how long `audit.events.source_ip` is kept |
| Terms of use | `/terms` | the text (legal) |
| FAQ | `/faq` | approve answers (draft below); can also sit on the home page |

All pages use the existing header and footer components. The footer grows into a real footer: About line, Discover, For salons, Pricing, Contact, Privacy, Terms.

## 4. Home page structure and draft copy

1. **Hero.** Kicker: BEAUTY. STYLE. SIMPLIFIED. Headline: "Find your salon. Book your time." (when booking is off: "Find your salon.") Sub-line: "Salons in Chennai, Coimbatore and Trichy: compare services and prices in rupees, and pick a time that suits you." Search box (existing). Secondary link: "I run a salon →".
2. **How it works (customers), three steps.** "1 Search: by service, city or category." "2 Choose: a salon, a stylist and a time that is free." "3 Book: we hold the slot for a few minutes while you confirm, then email you the details." (Booking-off variant: the steps stop at "Choose" and say "Online booking opens soon".)
3. **Cities and popular services.** Three city tiles, Chennai, Coimbatore and Trichy, each linking to the Discover page filtered by that city (`/discover?city=Chennai`), then the existing category links as tiles.
4. **For salon owners.** Headline: "Run your salon from one place." Four points: "Your public page: services, prices and stylists." "Working hours and holidays that stop double bookings." "A calendar and a list of today's appointments, for you and for each stylist." "Your customers and your subscription in one portal." Button: "Business portal" (sign in) and a link to the For salons page. **There is no self-registration:** a salon is created by the platform, the owner accepts an emailed invitation, and the salon is approved before it is listed.
5. **Trust and clarity.** "Times are shown in India time. Prices are in rupees. You can cancel or reschedule from your account while the salon's notice period allows." (The notice period is D-018; wording checked against the rule before launch.)
6. **FAQ (short).** Is it free for customers? Yes, no fee to search or book. How do I cancel or reschedule? From My appointments. How does my salon get listed? Salons join by invitation: we create the salon and email an invitation, and we approve every salon before it appears. Which cities? Chennai, Coimbatore and Trichy, with more to follow. Where is my data kept and can I delete my account? Account deletion is in your profile; see the Privacy policy.
7. **Closing call to action.** "Ready? Find a salon" and "List your salon".

Every sentence above is checked against the code before it ships. Anything not true on launch day is removed, not softened.

## 5. Search and sharing basics (needs the production address)

- Page titles (done for existing pages) and a **meta description** per public page.
- **Open Graph and Twitter card** tags with one share image (`1200x630`), provided or generated as plain brand colours and the name.
- `sitemap.xml` (public pages plus salon and stylist pages that are approved), `robots.txt` (admin already has one; web gets one that blocks `/account`, `/partner`, `/stylist`, `/book`).
- **Canonical URL** from one setting `SITE_URL`; `lang="en-IN"`.
- **Favicon and app icons** (needs the logo or approval of a simple wordmark icon).
- `Organization` structured data on the home page only. No review or rating markup, because there are no reviews.
- Salon pages keep a per-salon title and description built from real data.

## 6. Decisions and inputs needed

1. Plan names and prices, and what each plan includes (also needed to assign plans at all; `platform.plans` is empty).
2. Support email address; privacy contact.
3. Privacy policy and terms text, written or approved by someone qualified.
4. The production address (for `SITE_URL`, sitemap, share image).
5. Logo or approval of a wordmark; brand colours stay as they are.
6. Is customer booking on at launch? Home and "How it works" have a booking-on and a booking-off version.
7. ~~Launch city~~ **Decided 2026-12-24: Tamil Nadu, in Chennai, Coimbatore and Trichy (Tiruchirappalli).** See section 10.

## 7. Technical approach

- Stays in `frontend/apps/web`, server components, existing Tailwind styling and components; no new dependencies, no images from outside, no third-party scripts (the Content-Security-Policy is strict and stays strict).
- Pages render per request because the nonce-based policy requires it; they are small and fast. Revisit caching only if measured slow.
- Copy lives in one file per page so the Product Owner can edit text without touching layout.
- Metadata through Next's `generateMetadata`, `sitemap.ts`, `robots.ts`, `icon` files in `app/`.
- Accessibility: one `h1` per page, landmarks, visible focus, contrast as today, axe passes.

## 8. Tasks, owners, order

| # | Task | Owner | Depends on |
|---|---|---|---|
| M1 | Footer with real links, contact and legal page shells, `SITE_URL` setting | Priya | decisions 2, 4 |
| M2 | Home page rebuild with sections 1 to 7 (booking on/off variants) | Priya | copy approved |
| M3 | For salons page | Priya | copy approved |
| M4 | Privacy, Terms, Contact, FAQ pages with the approved text | Priya | decisions 2, 3 |
| M5 | Pricing page and plan cards from real plans | Priya, Vikram (public plans route if wanted) | decision 1 |
| M6 | Metadata, Open Graph, sitemap, robots, favicon, structured data | Priya | decisions 4, 5 |
| M7 | Tests: page tests, titles, axe, responsive 390/768/1024/1280, e2e for links; `app/public-links.test.tsx` extended | Priya, Divya | M1 to M6 |
| M9 | City names: one agreed spelling for the three launch cities used by the city tiles, the search and the salon forms (section 10) | Priya, Vikram | decision in section 10 |
| M8 | Review of every claim against the code, CSP check in a browser | Arjun, Ananya | M2 to M6 |

Estimate once inputs exist: M1 to M4 and M6 about one working day for one developer; M5 half a day after prices; M7 and M8 half a day. Without the inputs only M2 and M3 (with draft copy) and M6 (without the production address) can start.

## 9. Acceptance criteria

- Every public page has one `h1`, a unique title and meta description, and passes axe at 390, 768, 1024 and 1280 px with no sideways scroll.
- No claim on any page that the code does not support; no placeholder text such as "lorem" or "coming soon" without a reason.
- Footer links all resolve (no 404); privacy and terms carry the approved text and a date.
- `sitemap.xml` and `robots.txt` correct; admin and signed-in areas are not indexable.
- The production Content-Security-Policy shows no violation on any new page.
- Booking on and booking off both read correctly.

## 10. Launch in Tamil Nadu: Chennai, Coimbatore, Trichy

Decided by the Product Owner on 2026-12-24. What it changes in this plan:

- **Copy:** the hero and the FAQ name the three cities; the home page has a city tile for each. "More cities soon" is only written if a next city is really planned.
- **Search findability:** page titles and descriptions carry the city names ("Salons in Chennai, Coimbatore and Trichy | SO-CALLED SALON"). One page per city is possible later (`/discover?city=Chennai` already works, because the search matches the city text) but is not planned for launch.
- **One real risk, city spelling.** The Discover city filter matches the text a salon owner typed in the free "city" field. "Trichy" and "Tiruchirappalli" (and "Coimbatore" and "Kovai") do not match each other, so a salon can be missing from a city search. Proposal (M9): use one canonical name per launch city, "Chennai", "Coimbatore" and "Tiruchirappalli (Trichy)" shown as "Trichy", and offer the three as a choice on the salon and branch forms instead of free text, with the filter accepting both spellings. This needs a small backend check on the city value and a form change. Product Owner to confirm the canonical names.
- **Launch data:** the first salons in the three cities need to be created and approved before launch, otherwise Discover is empty. Super Admin setup and salon invitations are in [SUPER_ADMIN_SETUP.md](../../SUPER_ADMIN_SETUP.md). The demo catalogue must stay off (`MARKETPLACE_DEMO` unset).
- **Language:** the product is English only. A Tamil version needs every screen and email translated and is a separate project; the plan keeps English for launch and records this as an open question for the Product Owner (recommended: after launch).
- **Time and money:** unchanged; India time and rupees already apply everywhere.

## 11. Status, 2026-12-24 (branch `feat/P8-marketing-home`)

Built and tested, waiting for the Product Owner's approval to merge into `development`:

| Task | State |
|---|---|
| M2 Home page | Built (3D design A). Sections: hero with search, how it works, salons strip, city tiles, services, owner section, trust row, FAQ, closing call to action. Booking on and booking off both covered by tests. |
| M3 For salons page | Built at `/for-salons` (what the owner portal does, how a salon joins, FAQ). Joining is by invitation. |
| M6 SEO (partly) | `robots.txt` and `sitemap.xml` built; both need `SITE_URL`. The home page and For salons page have descriptions. Open Graph, favicon and structured data are not done (need the production address and a logo). |
| Added: Share on WhatsApp | Link on every salon page (`https://wa.me/?text=`). Loads nothing from WhatsApp until clicked. |
| Added: salons strip | Up to six listed salons, taken in turn from each city. It does **not** say "new": the public salon list carries no approval date, and the database hides it from the public on purpose. Showing "new" would need a migration that opens that column or adds a public function, and a security decision. |

Still open: M1 (copy approval), M4 (privacy, terms, contact need the Product Owner's text), M5 (prices), M8 (claims review and CSP check in a browser), M9 (city spelling). Configuration: `SUPPORT_EMAIL` and `SITE_URL` in `docs/RELEASE_CONFIG.md`.
