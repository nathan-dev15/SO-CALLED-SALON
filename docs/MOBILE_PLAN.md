# Mobile app — plan and phasing

**Status:** Proposed, awaiting Product Owner approval
**Written:** 2026-12-24 · Team Lead (Arjun)
**Audit it rests on:** `docs/MOBILE_API_MAPPING.md`
**Blueprint it answers:** the Product Owner's mobile architecture document

One React Native + Expo app, Android and iOS, Customer and Salon Partner experiences, on
the existing backend. This document records what that costs, what currently blocks it, and
the order the work should happen in. It does not approve itself.

---

## 1. The three findings that shape the plan

**1. The backend expects a trusted server, not a phone.** The web browser never calls the
API; the Next.js server does, holding a BFF key. A phone cannot hold a secret. The app will
call the API directly as an untrusted client, which the API accepts, but rate limiting and
session length were both designed around the server-side assumption. Four small backend
changes (B1–B4 in the mapping) make the API safe and practical for devices.

**2. Roughly a third of the blueprint has no backend at all.** Wallet, referrals, offers,
live queue, walk-ins, push notifications, earnings summaries and every image field do not
exist in `backend/app/`. These are not mobile tasks; they are new product features, and
each needs its own design, migration, RLS policy and tests before a screen can be drawn.

**3. Shared code is thinner than the blueprint assumes.** `packages/ui` is React DOM and
cannot be imported. The web API client is `server-only`. The only portable asset is the Zod
schemas, and those still live inside `apps/web/features/*`.

---

## 2. Scope recommendation: ship what the backend already supports

| | Customer | Partner / Stylist |
|---|---|---|
| **In v1** | Sign up, sign in, email verification, password reset, browse salons, salon detail, services, stylists, date and slot picking, hold, confirm, cancel, my appointments, profile, delete account | Sign in, dashboard, today's bookings, booking detail, calendar, per-stylist calendar, opening hours, holidays, stylists, invite a stylist, services, categories, salon profile, plan, availability, delete account |
| **Not in v1** | Nearby/map search, wallet, referral points, offers, live queue, push notifications, reschedule, photos | Queue and walk-ins, offers, earnings summary, push notifications |

Everything in the left column is reachable through endpoints that exist today. Everything in
the right column needs backend work first and should be a separate, later decision.

This is the scope cut I recommend. The alternative — build the full blueprint — means
roughly four to six weeks of backend feature work before the mobile team can start on those
screens, with no customer-visible mobile app in the meantime.

---

## 3. Free-tier path, and what it does not cover

The Product Owner asked for the free version. This is what free actually buys.

| Need | Free option | Cost | Note |
|---|---|---|---|
| Develop and preview on a real phone | Expo Go, from either store | Free | Our whole stack is Expo SDK and JS, so Expo Go covers development without a single cloud build |
| Android builds on this Windows machine | `npx expo run:android` with Android Studio | Free, unlimited | |
| Cloud builds | Expo free plan: 15 Android + 15 iOS builds a month, low-priority queue, 60 min CI/CD time; free accounts cannot be charged overage | Free | Enough for a release cadence, not for build-on-every-commit |
| **iOS binary** | **No local option on Windows** | — | iOS needs either an Expo cloud build or a Mac. This is the one hard platform constraint |
| iOS testing without a binary | Expo Go on an iPhone | Free | |
| Push notifications | Expo push service, FCM | Free | Blocked anyway by gap B7; APNs also needs the Apple programme |
| **Google Play release** | — | **US$25, once** | Unavoidable to publish |
| **App Store release** | — | **US$99 a year** | Unavoidable to publish. Apple lists 99 USD, charged in local currency at enrolment; enrolment in India goes through the Apple Developer app. No rupee figure was confirmed — check the enrolment screen |

**So the genuinely zero-cost deliverable is an Android app, installed from an APK we hand
out directly, with iOS previewed through Expo Go.** Publishing to either store costs money:
about US$124 in year one, US$99 a year after. Nothing in the build pipeline requires a paid
Expo plan.

Pin the Expo SDK at setup with `create-expo-app@latest` rather than from this document. SDK
58 is the newest stable release I could confirm, with 59 in beta; Expo Go only supports the
current SDK, so the pin and Expo Go must agree.

---

## 4. Where the code goes

Two options, and the decision belongs to the Product Owner.

**A. `frontend/apps/mobile`, inside the pnpm workspace.** Shares the lockfile and makes the
Zod schemas importable once they are extracted. Costs: Metro and pnpm's symlinked
`node_modules` need explicit configuration, and adding a workspace member changes
`pnpm-lock.yaml`, which the web build depends on.

**B. A separate `mobile/` folder with its own lockfile.** Cannot break the web build, starts
in minutes, but sharing types means publishing or copying them.

**Recommendation: B to start, move to A when the schemas are extracted.** The reason is
sequencing, not taste — option A touches `frontend/` and its lockfile, and the web release
is tomorrow. Starting outside the workspace keeps the release surface untouched.

**No mobile work touches `frontend/` before the 25 Dec release ships.**

---

## 5. Phases

Estimates are team-weeks for the existing agent team, and they assume the backend unblockers
land when the phase that needs them starts. A phase that is blocked is marked.

| Phase | Work | Needs first | Estimate |
|---|---|---|---|
| **0. Audit** | API mapping, gap list, this plan | — | **Done 24 Dec** |
| **1. Foundation** | Expo app, TypeScript strict, Expo Router, theme from the brand tokens, base components, query client, typed API client, error mapping, lint and tests | Repo-location and app-identifier decisions | 1 week |
| **2. Auth and role routing** | Real backend login, secure token storage, session restore, role-aware navigation, pending/disabled accounts, logout and cache clearing | **B3 session refresh, B4 rate limiting** | 1 week |
| **3. Customer booking** | Discovery, salon detail, service and stylist choice, slots, hold, confirm, my appointments, cancel, every screen state | **B1 salon detail, B2 paging** | 2–3 weeks |
| **4. Partner and stylist** | Dashboard, bookings, calendars, availability, holidays, services, stylists, salon profile | — | 2–3 weeks |
| **5. Supporting features** | Wallet, referrals, offers, queue, push, nearby | **B5, B7, B8, B9, B10 — all new backend features** | 4–6 weeks of backend work, then 3–4 of mobile |
| **6. Quality** | Unit, component, integration and Maestro e2e; real-device testing; accessibility; performance; security review | — | 2 weeks |
| **7. Release** | Build profiles, signing, icons, splash, store privacy disclosures, release-candidate smoke tests, rollback plan | Store accounts paid for | 1–2 weeks plus store review |

### What that means in dates

Sprint-by-sprint dates, tasks, owners and acceptance criteria are in
**`docs/MOBILE_TASKS.md`**. The headlines:

| Milestone | Date |
|---|---|
| It runs and signs in on both platforms | **Fri 8 Jan 2027** |
| A real booking made from a phone | **Fri 5 Feb 2027** |
| Android beta APK in the Product Owner's hands | **Fri 19 Feb 2027** |
| Release candidate, both platforms, all tests green | **Fri 19 Mar 2027** |
| Submitted to both stores | **by Fri 2 Apr 2027** |
| Full blueprint including wallet, referrals and queue | **May 2027 or later** |

Store *availability* is not on this list on purpose. Google Play's closed-test rule and
Apple's organisation enrolment are external gates of unpredictable length, and they, not the
code, are the critical path to a public release. Both enrolments therefore open in the first
week. See `docs/MOBILE_TASKS.md` section 5.

These are my estimates, not commitments, and they assume mobile work starts on Monday
28 December with the web release behind us.

---

## 6. Who does what

The mobile app has its own team, so the web product keeps all of its people. Four agents are
new; the rest appear only where the work is genuinely theirs.

| Agent | Mobile responsibility | Team |
|---|---|---|
| **Deepak** | Mobile App Lead. App shell, navigation, theme, typed API client, error mapping, session storage, release configuration. Plans the programme and splits it into tasks for Kavya, Manoj and Sneha | Mobile (new) |
| **Kavya** | Customer screens: discovery, salon detail, service and stylist choice, slots, hold and confirmation, appointments, profile | Mobile (new) |
| **Manoj** | Partner and stylist screens: dashboard, bookings, calendars, opening hours, holidays, staff, services, salon profile | Mobile (new) |
| **Sneha** | Independent mobile QA: end-to-end tests, real-device matrix, accessibility, performance. Reports to Arjun, not to Deepak | Mobile (new) |
| Vikram | Backend unblockers B1–B4, then the version 2 features. The only person shared with the web team | Web |
| Karthik | Coordinate backfill and any radius query, if nearby search is approved | Web |
| Surya | Push notifications and device tokens, when B7 is approved | Web |
| Rahul | Security review of the untrusted-device posture, before M2 ends | Web |
| Nisha | Store compliance research: DPDP privacy notice, store privacy disclosures, permission copy | Web |

Priya, Ananya, Meera and Divya are **not** on the mobile programme. They stay on the web
product, which is what makes both plans hold at once: mobile does not stall when a web defect
lands, and the web release does not wait for a mobile sprint.

No file has two owners. Deepak owns the shell and the shared layer and publishes its
signatures before Kavya and Manoj build against it. The mobile team never edits `backend/` or
`frontend/`: a missing endpoint becomes a written gap and a proposed contract from Deepak to
Arjun, who gives the work to Vikram.

---

## 7. Rules this plan inherits

- Task branches off `development`; never commit to `development`, `uat` or `main` without
  Product Owner approval.
- Every new backend route needs tests for success, 401, 403 and another tenant's id.
- Authorization stays on the backend. Hiding a button is not security; tenant isolation is
  enforced by RLS, and the app never sends a tenant id the server did not establish.
- No secrets in the bundle. Tokens go in Expo SecureStore, never AsyncStorage, and are never
  logged.
- Backend availability is authoritative. The app never computes or promises a slot, never
  shows a confirmation the backend did not return, and respects the 120 s hold.
- Migrations are forward-only; never edit a pushed migration.

---

## 8. Decisions

The Product Owner delegated the engineering choices to the Team Lead on 2026-12-24. Those are
settled below and recorded where the team will actually read them. The remaining ones cost
money or carry the company's identity, so they stay with the Product Owner.

### Settled by the Team Lead — 2026-12-24

| # | Decision | Recorded in |
|---|---|---|
| **D1** | **Branching: one repository, no long-lived mobile branch.** Mobile task branches off `development`; a short-lived `release/mobile-<version>` per submission; a tag, not a branch, records what is in a store. `uat` and `main` keep their web meaning | `docs/BRANCHING.md` |
| **D2** | **The app lives in a top-level `mobile/` folder with its own lockfile**, not inside `frontend/`. It therefore cannot disturb the web build. When the Zod schemas are extracted into a package both apps can import, moving into the workspace becomes a separate, reviewable change | this document, section 4 |
| **D3** | **Version 1 scope is the left-hand column of section 2** — what the existing endpoints support. Wallet, referrals, offers, queue, push, rescheduling, photos and nearby search are a version 2 decision | this document, section 2 |
| **D4** | **Superseded by Rahul's security review, 2026-12-24 — read that, not this.** My original ruling (a refresh endpoint with a rotating token) was referred to Rahul because it changes the session model, and he ruled the other way: **no refresh endpoint**, because a refresh token on a device contradicts design record A1 and the token is already opaque, server-side and revocable. Instead a separate `mobile` audience with a server-side idle window and a user-visible session list. Lifetimes: customer 30 days absolute and 14 days idle; owner and stylist 7 days and 24 hours, because they can read other customers' personal details; Super Admin and the web unchanged at 3600 s. Stated cost: a stolen customer token goes from one hour of use to up to 14 days. **Sized Medium, not Small** — it needs a migration, per-audience lifetimes, a throttled idle touch, a purge job and the session list. **The Product Owner must ratify the lifetimes**, and if the session list is not built, B3 reverts to hourly re-login | `docs/security/MOBILE_SESSION_REVIEW.md` on branch `docs/P9-mobile-session-security` |
| **D6** | **Working app name and identifier so M-B1 is not blocked:** package and bundle id `com.socalledsalon.app`, app name `SO-CALLED SALON`. **Both are freely changeable until the first store upload in M7** — the identifier only becomes permanent at that point, so this costs nothing and unblocks the scaffold. Two things still need the Product Owner before M7: the home-screen name (iOS truncates a long one, so `SO-CALLED SALON` at fifteen characters will likely be cut — test it on a device), and whether the identifier should match a domain the company controls, which matters later for deep links | this document |
| **D5** | **Pinned, 2026-12-24, by `create-expo-app@latest` rather than from any document: Expo SDK 58.1.5, React Native 0.88.2, React 19.3.0, TypeScript 6.0.3.** Recorded in `mobile/package.json` and `mobile/README.md`. Expo Go supports only the current SDK, so this pin and the Expo Go build on a test phone must agree | `mobile/README.md`, task M-B1 |

### Still with the Product Owner

| # | Decision | Why it cannot be mine |
|---|---|---|
| **P1** | **Store accounts: company or individual — and open them in week one.** A company listing needs a D-U-N-S number and an Apple review of unpublished length; an individual account is far faster but carries a person's name and triggers Google Play's 12-tester closed-test rule | It needs company details, a payment card, and US$25 once plus US$99 a year |
| **P2** | **Confirm the home-screen name and the identifier before M7.** A working pair is set (D6) so nothing waits, but they must be confirmed before the first upload | The name is the brand. After the first upload the identifier is permanent: Apple's documentation says a bundle ID cannot be changed once a build is uploaded, and the only remedy is a new listing with no ratings or installs |
| **P3** | **Are photographs wanted?** | No image field exists anywhere today, and image hosting would be this project's first recurring bill |
| **P4** | **Is nearby or map search wanted?** | It needs a coordinate backfill for every salon before it can work at all |

P1 blocks the **release**, not the build, and it has a multi-week queue behind it, so it is the one to answer first. P2 is no longer blocking day-to-day work thanks to D6, but it must be settled before M7. P3 and P4 belong to version 2.
