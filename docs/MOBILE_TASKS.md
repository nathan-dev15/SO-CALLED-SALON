# Mobile app — tasks and timeline

**Status:** Proposed, awaiting Product Owner approval
**Written:** 2026-12-24 · Team Lead (Arjun)
**Rests on:** `docs/MOBILE_API_MAPPING.md` (the Phase 0 audit) and `docs/MOBILE_PLAN.md`
**Assumed start:** Monday 28 December 2026, the first working day after the 25 December web release

Sprints are two weeks. Every task below names an owner, what it waits for, and how we will
know it is done. The work is carried by the mobile team — **Deepak** (lead: shell, navigation,
theme, API client, release), **Kavya** (customer screens), **Manoj** (partner and stylist
screens) and **Sneha** (QA) — so no task here competes with the web product. The only shared
person is Vikram, for the four backend unblockers in M1. Nothing starts until the three decisions at the end of `MOBILE_PLAN.md` are
answered.

---

## 1. The timeline at a glance

| Sprint | Dates | What ships | Milestone at the end |
|---|---|---|---|
| **M1** | Mon 28 Dec – Fri 8 Jan | Foundation, typed API client, backend unblockers, store enrolment begins | **It runs and signs in** on a real Android phone and a real iPhone |
| **M2** | Mon 11 Jan – Fri 22 Jan | Authentication, secure session storage, role-aware routing | Customer, owner and stylist each land in the right experience |
| **M3** | Mon 25 Jan – Fri 5 Feb | The whole customer booking journey | **A real booking made from a phone**, end to end |
| **M4** | Mon 8 Feb – Fri 19 Feb | Partner dashboard, bookings, calendars, hours | **Android beta APK in the Product Owner's hands** |
| **M5** | Mon 22 Feb – Fri 5 Mar | Partner catalogue and staff, stylist screens, QA pass 1, closed test opens | Both experiences feature-complete for v1 |
| **M6** | Mon 8 Mar – Fri 19 Mar | QA pass 2, accessibility, performance, security review | **Release candidate, both platforms, all tests green** |
| **M7** | Mon 22 Mar – Fri 2 Apr | Signing, store listings, privacy disclosures, submission | **Submitted to both stores** |

**Store availability is not on this timeline, deliberately.** It depends on two external
gates described in section 5, neither of which we control. Realistically: Google Play in
early-to-mid April 2027, Apple whenever enrolment clears, which could be sooner or
considerably later.

These are my estimates. They assume the decisions are answered in the first week, and that
the web product does not need the whole team for post-release defects.

---

## 2. Sprint M1 — foundation · Mon 28 Dec to Fri 8 Jan

Three tracks run in parallel. The store enrolment track matters most and costs the least.

| Task | Owner | Waits for | Done when |
|---|---|---|---|
| **M-G1** Start Apple and Google developer enrolment | Product Owner + Team Lead | Decision on company vs individual accounts, and the fees | Both applications submitted; D-U-N-S requested if enrolling as an organisation |
| **M-B1** Expo app scaffold: strict TypeScript, Expo Router, lint, Vitest or Jest, folder structure | Deepak | Repo-location decision, app name and identifier | `npx expo start` opens the app in Expo Go on a real Android phone and a real iPhone; lint and an example test pass in CI |
| **M-B2** Theme from the brand tokens and the base components: button, input, card, header, loader, skeleton, empty state, error state | Deepak | M-B1 | Every component has typed props, a rendered test, a 44 px minimum tap target, and reads correctly in light and dark |
| **M-B3** Typed API client: base URL per environment, bearer attachment, timeout, cancellation, consistent error mapping | Deepak | M-B1 | A request to `GET /public/salons` against the dev API returns parsed, Zod-validated data; a 401, a 500 and a network failure each map to a distinct typed error, covered by tests |
| **M-B4** Secure session storage in Expo SecureStore | Deepak | M-B3 | A token survives an app restart; `SecureStore` is the only place it is written; no token appears in any log |
| **M-A1** Session refresh, or a longer mobile session (gap B3) | Vikram | Product Owner decision 4 | New behaviour has tests for success, 401, expired and revoked; the existing one-hour web behaviour is unchanged |
| **M-A2** Rate limiting for untrusted callers (gap B4) | Vikram, reviewed by Rahul | — | A device without a BFF key is limited per account or per device rather than per shared IP; Rahul signs off in writing |
| **M-A3** `GET /public/salons/{id}` (gap B1) | Vikram | — | Returns one salon; tests cover found, not found, and a salon that is not approved |
| **M-A4** Paging and city filter on `GET /public/salons` (gap B2) | Vikram | — | Default page size documented; existing callers keep working; the web app still passes its tests |

**Milestone 1, Friday 8 January:** the app opens on both platforms, draws real salons from
the dev API, and stores a session securely.

---

## 3. Sprint M2 — authentication and role routing · Mon 11 Jan to Fri 22 Jan

| Task | Owner | Waits for | Done when |
|---|---|---|---|
| **M-C1** Sign-in screens for customer and for salon staff | Kavya | M-B2, M-B3 | A wrong password, a locked account and a network failure each show a specific message; no partner sign-up is offered anywhere |
| **M-C2** Session restore and role-aware navigation | Kavya | M-B4, M-A1 | On launch the app calls `GET /session` and opens the experience the backend's roles allow, never the one a UI choice implied |
| **M-C3** Account states: unverified email, pending partner, disabled, revoked session | Kavya | M-C2 | Each state has a screen that says what is wrong and what to do; an expired session returns the user to sign-in without losing their place |
| **M-C4** Logout and cache clearing | Kavya | M-C2 | Logout clears SecureStore and every per-user query; signing in as another account shows none of the previous account's data |
| **M-C5** Customer registration, email verification and password reset | Kavya | M-C1 | All three flows complete against the real API, including resending a verification mail |
| **M-D1** Salon discovery list | Kavya | M-A4 | Paged list with loading, empty, error and offline states; pull to refresh; search by name and city |
| **M-F1** Test harness: component and integration test patterns, fixtures, a mock API layer | Sneha | M-B3 | A new screen can be tested without hitting the network; the pattern is documented |
| **M-B5** First-login guided tour: the skippable step-through overlay, driven by the anchor registry built in M-B1 | Deepak | M-B1, M-C2a | It never blocks the app; **Skip is reachable on every step**; every step is read in order by a screen reader; it respects reduced motion; it survives rotation. Whether the user has seen it is stored **on the device** |

**On M-B5 and what device-only storage means.** Whether the tour has been seen is kept in
device storage for v1, so **the tour reappears on a new phone and after a reinstall**. That
is stated plainly rather than glossed: carrying it across devices would need a per-account
field the backend does not have, and we are not opening a new gap for a guided tour. The
overlay reads the anchors registered by the base components; it holds no list of screens, so
a screen that moves does not break it.

The tour *content* is deliberately not in this sprint. The steps are assembled after the
screens they describe — **M-D8** in M4 and **M-E9** in M5 — so they are not rewritten every
time a screen moves.

**Milestone 2, Friday 22 January:** a customer, an owner and a stylist each sign in on a
phone and reach their own experience, with the wrong one unreachable.

---

## 4. Sprints M3 to M7 — the rest

### M3 — customer booking · Mon 25 Jan to Fri 5 Feb

| Task | Owner | Waits for | Done when |
|---|---|---|---|
| **M-D2** Salon detail: services, stylists, hours, contact | Kavya | M-A3 | One request fills the screen; a salon with no rating and no description still looks finished |
| **M-D3** Service and stylist selection | Kavya | M-D2 | Price and duration come from the API, never computed on the device |
| **M-D4** Date and slot picking | Kavya | M-D3 | Slots come from `POST /booking/availability`; the device never invents availability; times are shown in India time |
| **M-D5** Hold, confirm, and recovery | Kavya | M-D4 | The 120-second hold is visible and counts down; an expired hold, a taken slot and a lost connection each have a recovery path; a confirmation appears only after the backend confirms |
| **M-D6** My appointments and cancellation | Kavya | M-C2 | Past and upcoming are separated; cancellation follows the backend's answer, not a local rule |
| **M-D7** Profile and delete account | Kavya | M-C2 | Editing persists; deletion warns clearly and signs the user out |

**Milestone 3, Friday 5 February:** a real appointment booked from a phone, visible in the
owner's web portal.

### M4 — partner and stylist, part one · Mon 8 Feb to Fri 19 Feb

| Task | Owner | Waits for | Done when |
|---|---|---|---|
| **M-E1** Partner dashboard and today's bookings | Manoj | M-C2 | Counts and the day's list match the web portal for the same salon on the same day |
| **M-E2** Booking detail and the status actions the backend permits | Manoj | M-E1 | An action the role lacks is absent, and is also refused by the API if forced |
| **M-E3** Calendar and per-stylist calendar | Manoj | M-E1 | Day and week views; a month with no bookings shows an empty state, not a blank screen |
| **M-E4** Opening hours and holidays | Manoj | M-E1 | Changes appear in the web portal; overlapping or invalid ranges are refused with a clear message |
| **M-G2** Android beta build and distribution | Deepak | M-B1 | A signed APK installs on a phone that has never had a development build |
| **M-D8** Customer tour steps | Kavya | M-B5, M-D5 | **The fewest steps that get a new customer to their first booking** — not a tour of the app. Every step points at a `customer.*` anchor that exists; a step whose control is absent is skipped, never shown blank |

**Milestone 4, Friday 19 February:** the Android beta is in the Product Owner's hands.

### M5 — partner and stylist, part two · Mon 22 Feb to Fri 5 Mar

| Task | Owner | Waits for | Done when |
|---|---|---|---|
| **M-E5** Stylists and invitations | Manoj | M-E1 | An invited stylist receives the mail and can accept it on the phone |
| **M-E6** Services and categories | Manoj | M-E1 | Price and duration edits reach the public listing |
| **M-E7** Salon profile and plan | Manoj | M-E1 | The plan is read-only; nothing in the app can change billing |
| **M-E8** Stylist availability and profile | Manoj | M-C2 | A stylist's day off blocks slots for customers |
| **M-F2** Integration tests for both journeys | Sneha | M-D5, M-E3 | Booking hold, conflict, expiry and tenant isolation are each covered |
| **M-G3** Closed test opens on Google Play | Team Lead | M-G1, M-G2 | Testers opted in; the 14-day clock has started (see section 5) |
| **M-E9** Partner tour steps | Manoj | M-B5, M-E3, M-E6 | The dashboard, the calendar, and where stylists and services live. **Owners need this more than customers do** — they arrive with a salon to run, not a booking to make. Every step points at a `partner.*` anchor that exists |

### M6 — quality · Mon 8 Mar to Fri 19 Mar

| Task | Owner | Waits for | Done when |
|---|---|---|---|
| **M-F3** End-to-end flows on real devices | Sneha | M-F2 | The seven critical flows pass on at least two Android phones and one iPhone |
| **M-F4** Accessibility and reduced motion | Sneha | — | Screen-reader labels on every control; contrast checked; no essential information carried by animation |
| **M-F7** The guided tour, tested as a first-run experience | Sneha | M-D8, M-E9 | **Not a tap-through.** On a **fresh install**, with a **screen reader**, in both experiences: every step is announced in order, Skip works on every step including the first and last, reduced motion is honoured, rotating mid-tour does not strand the overlay, and a reinstall shows the tour again (which is the stated v1 behaviour, not a defect). A step whose control is missing is skipped silently |
| **M-F5** Performance on a mid-range Android phone | Sneha | — | Lists are virtualised; the discovery screen is usable on a slow connection; no dropped frames on the booking flow |
| **M-F6** Security review | Rahul | M-C4 | Tenant isolation, token storage, deep-link validation and logging all signed off |
| **M-G4** Store listings, screenshots, privacy disclosures, DPDP privacy notice | Nisha + Product Owner | — | Both store forms complete; the privacy notice names what the app collects and why |

**Milestone 5, Friday 19 March:** release candidate on both platforms, every test green.

### M7 — release · Mon 22 Mar to Fri 2 Apr

Build profiles and signing, release-candidate smoke tests, rollback and support plan, then
submission to both stores. Owner: Team Lead, with Deepak on the builds.

---

## 5. The two gates we do not control

Both were checked against Google's and Apple's own pages on 24 December 2026.

**Google Play's closed-test rule.** A personal developer account created after 13 November
2023 must run a closed test with **at least 12 testers, opted in continuously for 14 days**,
before it can even apply for production access. Several sources say organisation accounts are
exempt, but Google's own page does not say so, and I could not confirm it. If we enrol as an
individual we need twelve real people with Google accounts willing to install the app and
stay opted in for a fortnight, and losing testers mid-test is reported to restart the clock.
That is why M-G3 opens the closed test in M5, three weeks before the release candidate.

**Apple's organisation enrolment.** A D-U-N-S number takes up to 5 business days from D&B,
then up to 2 more for Apple to receive it, and after that Apple runs an identity and
binding-authority check. Apple does not publish how long that check takes; developers report
two to four weeks and sometimes months. Individual enrolment skips the D-U-N-S step entirely
and is much faster, but the listing then shows a person's name rather than the company's.

**This is the real critical path.** The app will be ready before the accounts are. Starting
both enrolments in the first week of M1 costs almost nothing and is the single most valuable
thing on this plan.

---

## 6. What could move these dates

| Risk | Effect | What we do about it |
|---|---|---|
| Apple organisation enrolment stalls | iOS release slips indefinitely | Start in week 1; consider individual enrolment as a fallback |
| We enrol on Play as an individual | Adds at least 14 days plus finding 12 testers | Decide the account type in week 1 |
| Decisions 1 to 3 are not answered in week 1 | Everything slips one for one | They are the first thing on the plan |
| Post-release defects on the web product | None on the mobile timeline | The mobile team is separate: Deepak, Kavya, Manoj and Sneha work on nothing else. Only Vikram is shared, for the four backend unblockers |
| Backend unblockers slip | M2 and M3 stall | They are small and start in M1 alongside the foundation |
| No physical iPhone for testing | iOS bugs found late | Expo Go on any iPhone covers most of it; confirm device access before M6 |
| Scope grows back to the full blueprint | Four to six weeks of backend work before any screen | The v1 scope in `MOBILE_PLAN.md` is the thing being approved |

---

## 7. What this plan does not include

Nearby search, wallet, referral points, offers, live queue, walk-ins, push notifications,
rescheduling and photographs. None has a backend today. Each is a product feature with its
own design, migration, security policy and tests, and together they are a programme of
roughly four to six weeks of backend work before a single screen could be drawn. They belong
to a version 2 decision, not to this timeline.
