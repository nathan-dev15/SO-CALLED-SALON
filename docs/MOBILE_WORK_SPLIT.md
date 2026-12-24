# Mobile work split — M1 to M3

**Status:** Section 4's six amendments and section 5's answers are **accepted by Arjun,
24 Dec**, and the audit was corrected in `6a97bf0`. The contract in section 1 remains a
proposal until M1 implements it.
**Written:** 2026-12-24 · Deepak (Mobile App Lead)
**Rests on:** `docs/MOBILE_API_MAPPING.md` (the Phase 0 audit), `docs/MOBILE_PLAN.md`, `docs/MOBILE_TASKS.md`
**For:** Kavya (customer screens), Manoj (partner and stylist screens), Sneha (QA), and Arjun

This turns sprints M1 to M3 into a queue each developer can pick up without asking anyone a
question. It adds no scope. It changes no endpoint. Where it departs from
`docs/MOBILE_TASKS.md` it says so in section 4 and asks Arjun to accept the change.

**The app's root folder is decided and built: a top-level `mobile/` folder with its own
lockfile**, not inside `frontend/` (decision D2). The tables below keep writing `<app>/`,
which now means exactly `mobile/` — read the two as the same thing. One deviation from the
paths written below: under Expo SDK 58 the router root is **`src/app/`**, not `app/`, so
every route file lives there; nothing else moved.

**M-B1 is built** on `feat/mobile-M-B1-foundation`, with the identity from decision D6
(`com.socalledsalon.app`, `SO-CALLED SALON`) and the SDK pinned by `create-expo-app@latest`:
**Expo SDK 58.1.5, React Native 0.88.2, React 19.3.0, TypeScript 6.0.3**. Section 1 below is
therefore no longer only a proposal — it is code Kavya and Manoj can import today, with one
exception noted in each subsection. Device sign-off is outstanding: no phone or emulator is
attached to the build machine.

---

## 0. What is fixed and what is a proposal

| | |
|---|---|
| **Fixed** | Every endpoint path, method and field shape quoted here was read in `backend/app/`. **The booking hold is 120 s and stays at 120 for v1** — it is `HOLD_SECONDS` in `booking/repository.py` and shared with the web, so it is not a mobile-side decision (Arjun, 24 Dec). The session is a Bearer token, 3600 s absolute, with no refresh route today. |
| **Implemented** | Section 1 is now code on `feat/mobile-M-B1-foundation`: the client, the error union, the session types, the key factory, the base props, `QueryView` and the tour registry. Two signatures moved while being built, and the text below reflects the built version: `useTourAnchor` returns a ref callback typed `AnchorView` (`ComponentRef<typeof View>`, which is what a `<View>` ref resolves to under the new architecture), and the session store exposes `getState()`/`subscribe()` rather than a hook of its own. |
| **Still a proposal** | The parts of section 1 that M2 implements: the expiry prompt (1.7), the paging wrapper, and `SessionStore`'s method bodies. A correction is announced to Kavya and Manoj by me, in writing, before it lands. |
| **Not negotiable by a developer** | No screen calls an endpoint the audit does not record as available. No screen computes availability, a price or a permission. No confirmation is shown that the API did not return. |

---

## 1. The shared layer contract

I publish this on **day 1 of M1** so Kavya and Manoj can write schemas, fixtures and tests
before the client itself exists. They build against these signatures; they do not change
them. If one is wrong, they tell me and I change it.

### 1.0 Two facts about the API that shape the client

1. **`GET /public/salons` is not under `/api/v1`.** Its router is `APIRouter(prefix="/public")`
   and the file says so explicitly. Everything else we call — auth, session, customer,
   booking, partner, stylist — is under `/api/v1`. The client therefore takes a **full path
   from the host root** and never prepends a version segment. A client that assumed
   `/api/v1` would silently 404 on the one public screen.
2. **There is exactly one error envelope:** `{"error": {"code", "message", "request_id"}}`
   (`app/core/errors.py`). The codes are a closed set. That is what makes an exhaustive
   typed error union possible rather than string-matching in screens.

### 1.1 The API client — `<app>/src/lib/api/client.ts`

```ts
export type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'DELETE';

export interface ApiRequest<TOut> {
  /** Full path from the host root, e.g. '/api/v1/booking/holds' or '/public/salons'.
   *  The client never adds a version prefix: '/public/*' genuinely has none. */
  readonly path: `/${string}`;
  readonly method: HttpMethod;
  /** Every response is parsed. There is no untyped escape hatch. */
  readonly schema: ZodType<TOut>;
  readonly body?: unknown;
  readonly query?: Readonly<Record<string, string | number | boolean | undefined>>;
  /** Attach the bearer token. Default true. Set false only for '/public/*' and the
   *  pre-session '/api/v1/auth/*' routes. */
  readonly auth?: boolean;
  readonly signal?: AbortSignal;
  /** Default 15_000. */
  readonly timeoutMs?: number;
}

export type ApiResult<T> =
  | { readonly ok: true; readonly data: T; readonly requestId: string | null }
  | { readonly ok: false; readonly error: ApiError };

/** The only HTTP path in the app. Never throws for an API refusal; it returns ok:false.
 *  It throws only for a programming error, such as a path that is not absolute. */
export function apiRequest<TOut>(req: ApiRequest<TOut>): Promise<ApiResult<TOut>>;

/** For TanStack Query, which wants a rejected promise. Rejects with an ApiError. */
export function apiQueryFn<TOut>(req: ApiRequest<TOut>): () => Promise<TOut>;
```

Notes that are part of the contract:

- `X-Request-ID` is generated per request and returned as `requestId` on both branches, so a
  defect report can name the request the backend logged. It is the only correlation id we
  send; we send **no `X-BFF-Key`** — a device cannot hold one (see gap B4).
- The booking routes take their own idempotency field, `request_id`, **inside the body**
  (`HoldRequest.request_id`, `ConfirmRequest.request_id`). That is the screen's value, not
  the client's: Kavya generates one UUID per booking attempt and reuses it across retries.
  The client does not invent or overwrite it.

### 1.2 The typed error union — `<app>/src/lib/api/errors.ts`

Members are the closed code set in `app/core/errors.py` plus the four failures that happen
before an HTTP status exists.

```ts
export interface ApiErrorBase {
  readonly message: string;        // the backend's message, already safe to show
  readonly requestId: string | null;
}

export type ApiError =
  | ({ readonly kind: 'unauthorized' } & ApiErrorBase)   // 401
  | ({ readonly kind: 'forbidden' } & ApiErrorBase)      // 403
  | ({ readonly kind: 'notFound' } & ApiErrorBase)       // 404
  | ({ readonly kind: 'conflict'; readonly code: string } & ApiErrorBase)  // 409
  | ({ readonly kind: 'validation' } & ApiErrorBase)     // 400 | 422
  | ({ readonly kind: 'rateLimited'; readonly retryAfterSeconds: number | null } & ApiErrorBase) // 429
  | ({ readonly kind: 'server'; readonly status: number } & ApiErrorBase)  // 500 | 503
  | { readonly kind: 'offline' }        // the request never left the device
  | { readonly kind: 'network' }        // it left and failed in transit
  | { readonly kind: 'timeout'; readonly timeoutMs: number }
  | { readonly kind: 'cancelled' }
  | { readonly kind: 'decode'; readonly issues: readonly string[] };

export function isApiError(value: unknown): value is ApiError;

/** The one place user-visible error copy lives. A screen never writes its own sentence for
 *  a generic failure; it passes the error here and adds a sentence only for a case that is
 *  specific to that screen (an expired hold, a taken slot). */
export function messageFor(error: ApiError): string;

/** True when the user must sign in again. The shell acts on this; screens do not. */
export function isSessionEnded(error: ApiError): boolean;   // kind === 'unauthorized'
```

`retryAfterSeconds` is real: the backend sends a `Retry-After` header on 429
(`app/core/rate_limit.py:124`). `conflict.code` is kept as a string because 409 is how both
*this slot was taken* and *your hold expired* arrive, and the two need different copy.

### 1.3 The session store — `<app>/src/lib/session/store.ts`

Grounded in `Token { access_token, expires_in }` and
`SessionInfo { role, permissions[], display_name?, mfa_verified?, salon_status? }`.

```ts
export type Role = 'CUSTOMER' | 'TENANT_ADMIN' | 'STYLIST' | 'SUPER_ADMIN';

export interface Session {
  readonly role: Role;
  readonly permissions: readonly string[];
  readonly displayName: string | null;
  /** Only ever set for a STYLIST; null for everyone else. */
  readonly salonStatus: 'active' | 'suspended' | null;
  /** Epoch ms, computed once from the login response's expires_in. */
  readonly expiresAt: number;
}

export type SessionState =
  | { readonly status: 'loading' }                              // reading SecureStore
  | { readonly status: 'signedOut'; readonly reason: 'initial' | 'userAction' | 'expired' | 'revoked' }
  | { readonly status: 'signedIn'; readonly session: Session };

export interface SessionStore {
  /** Synchronous read for render. Never returns a token. */
  getState(): SessionState;
  subscribe(listener: (state: SessionState) => void): () => void;

  /** POST /api/v1/auth/login, then GET /api/v1/session. */
  signIn(input: { readonly email: string; readonly password: string }): Promise<ApiResult<Session>>;
  /** GET /api/v1/session against a token already in SecureStore. */
  restore(): Promise<SessionState>;
  /** POST /api/v1/auth/logout, then clear SecureStore and the whole query cache. */
  signOut(reason?: 'userAction' | 'expired' | 'revoked'): Promise<void>;

  /** Seconds until expiresAt, floored at 0. Drives the pre-emptive re-auth prompt. */
  secondsRemaining(): number;
}

/** Hooks are the only thing a screen uses. The token is never exposed to a screen. */
export function useSession(): SessionState;
export function useRequirePermission(permission: string): boolean;
```

Rules inside the store, not open to a screen:

- The token is written to **Expo SecureStore only**, under one key, and is never logged,
  never placed in an error message, and never passed to a component.
- `signOut` clears SecureStore **and** calls `queryClient.clear()` in the same call, so no
  second account can ever see the first one's cache (M-C4's acceptance criterion).
- There is **no `refresh()` method**, because there is no endpoint. See 1.7.

### 1.4 Query keys — `<app>/src/lib/query/keys.ts`

One factory. A screen never writes a key literal.

```ts
export const qk = {
  session: () => ['session'] as const,

  // Kavya's namespaces
  salons: {
    list: (p: { readonly cursor?: string; readonly city?: string; readonly q?: string }) =>
      ['salons', 'list', p] as const,
    detail: (salonId: string) => ['salons', 'detail', salonId] as const,
  },
  booking: {
    availability: (p: {
      readonly salonId: string;
      readonly serviceIds: readonly string[];
      readonly stylistId: string | null;
      readonly date: string;            // YYYY-MM-DD, India time
    }) => ['booking', 'availability', p] as const,
  },
  customer: {
    appointments: () => ['customer', 'appointments'] as const,
    profile: () => ['customer', 'profile'] as const,
  },

  // Manoj's namespaces
  partner: {
    dashboard: () => ['partner', 'dashboard'] as const,
    customers: () => ['partner', 'customers'] as const,
    appointments: (p: { readonly date: string }) => ['partner', 'appointments', p] as const,
    calendar: (p: { readonly from: string; readonly to: string }) => ['partner', 'calendar', p] as const,
    stylistCalendar: (p: { readonly stylistId: string; readonly from: string; readonly to: string }) =>
      ['partner', 'stylistCalendar', p] as const,
    workingHours: () => ['partner', 'workingHours'] as const,
    holidays: () => ['partner', 'holidays'] as const,
    stylists: () => ['partner', 'stylists'] as const,
    services: () => ['partner', 'services'] as const,
    categories: () => ['partner', 'categories'] as const,
    salon: () => ['partner', 'salon'] as const,
  },
  stylist: {
    dashboard: () => ['stylist', 'dashboard'] as const,
    appointments: () => ['stylist', 'appointments'] as const,
    calendar: (p: { readonly from: string; readonly to: string }) => ['stylist', 'calendar', p] as const,
    availability: () => ['stylist', 'availability'] as const,
    profile: () => ['stylist', 'profile'] as const,
  },
} as const;
```

The convention, which is also the collision rule:

1. **Segment 1 is the owning domain.** Kavya writes keys only under `salons`, `booking` and
   `customer`. Manoj writes keys only under `partner` and `stylist`. Neither adds a key to
   the other's namespace; neither invalidates across the boundary. That is how two people
   edit this file in the same sprint without a conflict that matters.
2. **No tenant or salon id from the device.** The server establishes tenancy from the
   session. A partner key never contains a tenant id; if one appeared, it would mean a
   screen was sending one.
3. **Identity change clears everything.** We do not selectively invalidate on sign-out;
   `queryClient.clear()` is the only correct answer, because a stale key is a data leak.
4. Writes invalidate the narrowest prefix that covers them, e.g. a working-hours PATCH
   invalidates `['partner','workingHours']` and `['partner','calendar']`.

### 1.5 Base component props — `<app>/src/ui/`

```ts
export interface BaseProps {
  /** Required on anything Sneha must drive from a test. */
  readonly testID?: string;
  readonly accessibilityLabel?: string;
  readonly style?: StyleProp<ViewStyle>;
  /**
   * Makes this control a possible step of the first-login guided tour. Passing it only
   * registers an anchor: the component looks and behaves identically without one, and
   * nothing here knows whether a tour is running. See 1.6.
   */
  readonly tourId?: TourId;
}

export interface ButtonProps extends BaseProps {
  readonly label: string;
  readonly onPress: () => void;
  readonly variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  readonly loading?: boolean;
  readonly disabled?: boolean;
  /** Enforced at 44 px minimum in the component; a screen cannot shrink it below that. */
  readonly size?: 'md' | 'lg';
}

export interface FieldProps extends BaseProps {
  readonly label: string;
  readonly value: string;
  readonly onChangeText: (next: string) => void;
  readonly error?: string;
  readonly keyboard?: 'default' | 'email' | 'phone' | 'number';
  readonly secure?: boolean;
  readonly autoComplete?: 'email' | 'password' | 'one-time-code' | 'off';
}

export interface ScreenProps extends BaseProps {
  readonly title?: string;
  readonly onRefresh?: () => void;
  readonly refreshing?: boolean;
  readonly children: ReactNode;
}

export interface EmptyStateProps extends BaseProps {
  readonly title: string;
  readonly body?: string;
  readonly action?: { readonly label: string; readonly onPress: () => void };
}
```

And the component that matters most, because it is what stops two developers inventing two
different ideas of "loading":

```ts
export interface QueryViewProps<T> extends BaseProps {
  readonly query: UseQueryResult<T, ApiError>;
  /** Called only when the query succeeded. */
  readonly children: (data: T) => ReactElement;
  /** Return true to render emptyState instead of children. */
  readonly isEmpty?: (data: T) => boolean;
  readonly emptyState?: ReactNode;
  /** Shown on first load only; refetches keep the previous content and show a bar. */
  readonly skeleton?: ReactNode;
}

/** Renders, from one place and identically in both feature trees:
 *  first load · refreshing · empty · success · API error (with retry) · offline ·
 *  permission denied (403) · session ended (401, which it hands to the shell).
 *  A screen that renders a bare spinner instead of this is a review rejection. */
export function QueryView<T>(props: QueryViewProps<T>): ReactElement;
```

The eight states both developer briefs demand are therefore implemented **once, by me**, and
tested once by Sneha, rather than eight times each by two people.

### 1.6 Tour anchors — `<app>/src/lib/tour/anchors.ts`

The Product Owner asked for a first-login guided tour of the menus and navigation. The
*overlay* is M-B5 (mine, M2) and the *content* is M-D8 (Kavya, M4) and M-E9 (Manoj, M5). What
belongs in M1 is only the convention, because retrofitting it later would mean editing every
screen Kavya and Manoj have written by then. **Built in M-B1.**

```ts
/** The domain prefix mirrors the query-key namespaces, so ownership is visible in the id.
 *  The suffix convention is `screen.control`, e.g. 'customer.discovery.search'. */
export type TourDomain = 'shell' | 'customer' | 'partner' | 'stylist';
export type TourId = `${TourDomain}.${string}`;

export interface TourAnchorRect {
  readonly x: number; readonly y: number;
  readonly width: number; readonly height: number;
}

export interface TourAnchor {
  readonly id: TourId;
  /** Measured on demand, never cached, so rotation and scrolling cannot hand the overlay a
   *  stale rectangle. Resolves null when the view has gone. */
  measure(): Promise<TourAnchorRect | null>;
}

export function registerTourAnchor(anchor: TourAnchor): () => void;
/** Null when that control is not on screen: the step is skipped, never blocked on. */
export function resolveTourAnchor(id: TourId): TourAnchor | null;
export function subscribeTourAnchors(listener: (ids: readonly TourId[]) => void): () => void;
/** Base components call this for you when given `tourId`. */
export function useTourAnchor(id: TourId | undefined): (view: AnchorView | null) => void;
```

What this buys, and what it costs a developer: **nothing**. Kavya and Manoj pass `tourId` to a
base component and do no more. They never import the overlay, never check whether a tour is
running, and their screens behave identically when there is none. The overlay holds no list
of screens — it resolves anchors — so a screen that moves does not break the tour.

Two things recorded here because they are easy to forget later. **Whether the user has seen
the tour is stored on the device for v1, so it reappears on a new phone and after a
reinstall**; carrying it across devices would need a per-account field the backend does not
have, and a guided tour is not worth opening a gap for. And a tour step must never trap
anyone: Skip is reachable on every step, and a step whose anchor is missing is skipped in
silence.

### 1.7 What happens if the Product Owner refuses gap B3

B3 is "no session refresh, 3600 s absolute". **The mechanism is Rahul's decision, not the
Product Owner's alone, because it changes the session model; the answer is expected M1 day 5**
(Arjun, 24 Dec). Until then the client stays agnostic: the decision is isolated behind the
session store and **no screen changes whichever way it goes**.

| Outcome | What changes |
|---|---|
| **A refresh route is added** | `SessionStore` gains `refresh(): Promise<ApiResult<Session>>`, and the client retries a single 401 once after a successful refresh. Screens: unchanged. |
| **Mobile sessions are lengthened** | `expiresAt` is simply larger. Nothing in the app changes at all. |
| **Nothing is added — hourly re-login accepted** | The behaviour below ships. Screens: unchanged. |

**The no-refresh design, which is what M2 builds unless told otherwise.** It is the default
because it needs no backend work and it must exist as the backstop even if B3 lands.

1. `expiresAt` is computed once from the login response's `expires_in`, which the backend
   already returns. The app therefore knows when the hour ends without a new endpoint.
2. At **T minus 5 minutes** the shell shows a non-blocking "stay signed in" prompt that
   re-authenticates by asking for the password again. Nothing is lost: the prompt is a
   sheet over the current screen.
3. A `401` at any other time is terminal. `isSessionEnded` fires, the shell signs out with
   reason `expired`, and routes to sign-in carrying a `returnTo` so the user comes back to
   the screen they were on, not to a home tab.
4. **A booking in flight is never carried across a re-login.** If the session dies while a
   hold is held, the app does not try to resume it: the 120-second server-side expiry
   releases it, and after signing in the customer is returned to the slot picker for the
   same salon, service and date, with a line saying the held slot was let go. Pretending to
   hold a slot across a dead session would be the device promising something the backend
   never agreed to.
5. This is the single worst thing about the app as specified, and I want it recorded as
   such: an hour is short enough that a customer browsing, choosing and booking can be
   thrown out mid-flow. See question 1 in section 5.

---

## 2. File ownership map

Relative to the undecided root `<app>/`. **No folder appears twice.**

| Path under `<app>/` | Owner | Contents |
|---|---|---|
| `src/app/` (Expo Router route tree) | **Deepak** | Every route file, layouts, role gating, the `(customer)`, `(partner)` and `(auth)` groups. A developer adds a screen by asking me for the route; the screen body lives in their feature folder. |
| `src/lib/api/` | **Deepak** | `client.ts`, `errors.ts`, request building, timeout, cancellation |
| `src/lib/session/` | **Deepak** | SecureStore access, `SessionStore`, expiry prompt, sign-out and cache clearing |
| `src/lib/query/` | **Deepak** | `QueryClient` configuration, `keys.ts` (see the namespace rule in 1.4) |
| `src/lib/tour/` | **Deepak** | Anchor convention and registry (M-B1), then the overlay (M-B5). The *steps* are not here: Kavya's live in her feature folders and Manoj's in his, so neither edits the other's content |
| `src/lib/schemas/common.ts` | **Deepak** | Shared primitives only: error envelope, `Token`, `SessionInfo`, paging wrapper, rupee and India-time helpers |
| `src/ui/` | **Deepak** | Theme, brand tokens, `Button`, `Field`, `Card`, `Header`, `Loader`, `Skeleton`, `EmptyState`, `ErrorState`, `QueryView` |
| `src/features/customer/**` | **Kavya** | Discovery, salon detail, service and stylist choice, slots, hold and confirm, appointments, profile — screens, hooks, Zod schemas and unit tests |
| `src/features/partner/**` | **Manoj** | Dashboard, bookings, calendars, working hours, holidays, stylists, services, categories, salon profile |
| `src/features/stylist/**` | **Manoj** | Stylist appointments, calendar, availability, profile |
| `e2e/` | **Sneha** | Maestro flows, device matrix, release smoke tests |
| `src/test/` | **Sneha** | Mock API layer, fixtures, render helpers, the documented test pattern (M-F1) |
| `app.json`, `eas.json`, `package.json`, `tsconfig.json`, `metro.config.js`, lint config | **Deepak** | Nobody else edits a config file or adds a dependency. Ask me. |
| `docs/sprints/mobile/` *(repo docs, not under `<app>/`)* | **Sneha** | QA reports |
| `docs/MOBILE_*.md` *(repo docs, not under `<app>/`)* | **Deepak** | This document, the plan, the tasks and the mapping |

Two consequences worth stating plainly:

- **Kavya and Manoj never edit the same file.** Their only shared files are `keys.ts` and the
  route tree, and both are mine — they request an addition, I make it. That is the whole
  reason the queues below can run in parallel.
- `backend/` and `frontend/` are **read-only** for all four of us. A missing endpoint becomes
  a written gap from me to Arjun, never a workaround on the device.

---

## 3. The task queues

Ids are from `docs/MOBILE_TASKS.md`. A letter suffix is a split I made; the parent task's
acceptance criterion still governs the whole set.

**Read the "waits for" column as a promise:** if everything above an item in the same
person's queue is done, the item can start. Nothing in Kavya's queue waits on Manoj, and
nothing in Manoj's queue waits on Kavya.

### 3.1 Deepak — M1 to M3

| # | Id | What | Endpoint | Files under `<app>/` | Waits for | Proven by |
|---|---|---|---|---|---|---|
| 1 | **M-B0** | Publish this contract (section 1) to Kavya, Manoj and Sneha | — | this document | Nothing | Both developers confirm in writing that they can start without further questions |
| 2 | **M-B1** | ✅ **Done.** Expo scaffold at the `mobile/` root, strict TS, Expo Router, lint, Jest, the folder skeleton from section 2, the whole of section 1 as real code, and the tour anchor registry (1.6) | — | `mobile/` — `package.json`, `tsconfig.json`, `app.json`, `jest.config.js`, `eslint.config.js`, `src/lib/**`, `src/ui/**`, `src/app/**` | Unblocked by D6 | **Pinned by `create-expo-app@latest`, not by a document: Expo SDK 58.1.5, React Native 0.88.2, React 19.3.0, TypeScript 6.0.3.** Typecheck, lint and 26 tests pass, and the Android bundle builds. **Device sign-off is outstanding** — no phone or emulator is attached to the build machine, so "opens in Expo Go" is the Product Owner's to confirm, not mine to claim |
| 3 | **M-B3a** | `apiRequest`, path handling, timeout, cancellation, `X-Request-ID`, Zod parse | `GET /public/salons` | `src/lib/api/client.ts`, `src/lib/schemas/common.ts` | M-B1 | A real call to the dev API returns Zod-validated salons; a test proves `/public/salons` is sent **without** an `/api/v1` prefix |
| 4 | **M-B3b** | The error union and `messageFor` | — | `src/lib/api/errors.ts` | M-B3a | Unit tests map 401, 403, 404, 409, 422, 429-with-`Retry-After`, 500, offline, timeout, cancel and a schema mismatch to eleven distinct `kind`s |
| 5 | **M-B2** | Theme from brand tokens; `Button`, `Field`, `Card`, `Header`, `Loader`, `Skeleton`, `EmptyState`, `ErrorState` | — | `src/ui/**` | M-B1 | Each has typed props, a render test, a 44 px tap target, and reads in light and dark |
| 6 | **M-B2b** | `QueryView` — the eight states, once | — | `src/ui/QueryView.tsx` | M-B2, M-B3b | A test drives all eight branches from a fake query result |
| 7 | **M-B4** | SecureStore token storage, `SessionStore`, `restore()` | `GET /api/v1/session` | `src/lib/session/**` | M-B3b | A token survives an app restart; a grep of the log output shows no token; SecureStore is the only write site |
| — | *M1 ends* | | | | | |
| 8 | **M-C2a** | Role-aware route tree and session bootstrap: `(auth)`, `(customer)`, `(partner)` groups gated on `session.role` | `GET /api/v1/session` | `app/_layout.tsx`, `app/(auth)/_layout.tsx`, `app/(customer)/_layout.tsx`, `app/(partner)/_layout.tsx` | M-B4 | A CUSTOMER token cannot reach a `(partner)` route by deep link; a TENANT_ADMIN cannot reach `(customer)`; the landing group comes from the backend's role, never from a UI choice |
| 9 | **M-B4b** | Expiry handling per 1.7: T-5min prompt, terminal 401, `returnTo` | — | `src/lib/session/expiry.ts` | M-C2a | A clock-advanced test shows the prompt at T-5min; an injected 401 signs out and returns to the same screen after re-login |
| 9b | **M-B5** | The guided-tour overlay, driven by the M-B1 anchor registry | — | `src/lib/tour/Overlay.tsx`, `src/lib/tour/useTour.ts` | M-C2a | Never blocks the app; Skip on every step; screen-reader order; reduced motion respected; survives rotation; a missing anchor skips its step. "Seen" is stored on the device, so a reinstall shows it again |
| 10 | **M-B3c** | Paging wrapper for `limit`/`cursor` — **confirmed to follow `app/core/paging.py`**: `limit` default 50, 1 to 100, opaque base64 `cursor` | `GET /public/salons` | `src/lib/api/paging.ts` | M-A4 landing, or the fallback in section 4 | An infinite-query test walks two pages and stops on a null cursor; a test rejects a page-number style, since a second paging convention would be a defect |
| — | *M2 ends* | | | | | |
| 11 | **M-G2a** | Android build profile and a signed debug APK ahead of M4 | — | `eas.json`, `app.json` | M-B1 | An APK installs on a phone that never had a development build |
| 12 | **Review** | Review every Kavya and Manoj submission on a device before reporting it done | — | — | — | I quote what I ran and what it printed, per my brief |

### 3.2 Kavya — M1 to M3 (customer)

| # | Id | What | Endpoint (method and path) | Files under `<app>/src/features/customer/` | Waits for | Proven by |
|---|---|---|---|---|---|---|
| 1 | **M-D1a** | Zod schemas and fixtures for every customer shape, written from the audit before any screen exists | *(shapes for)* `GET /public/salons`, `POST /api/v1/booking/availability`, `POST /api/v1/booking/holds`, `POST /api/v1/booking/confirm`, `GET /api/v1/customer/appointments` | `schemas/salon.ts`, `schemas/booking.ts`, `schemas/appointment.ts`, `__fixtures__/` | **M-B0 only** — not the client | Each schema parses a fixture captured from the dev API and rejects a field of the wrong type. `rating` must accept `null`; `description` and `area` must accept `""` |
| 2 | **M-C1** | Sign-in for customer and for salon staff. **No partner sign-up anywhere** | `POST /api/v1/auth/login` | `signin/SignInScreen.tsx`, `signin/useSignIn.ts`, tests | M-B2, M-B3b | Wrong password, locked account, rate-limited and offline each show a distinct message from `messageFor`; a test asserts no sign-up affordance exists for staff |
| 3 | **M-C5** | Registration, email verification, resend, forgot and reset password | `POST /api/v1/customer/register`, `POST /api/v1/auth/email/verify`, `POST /api/v1/auth/email/resend`, `POST /api/v1/auth/password/forgot`, `POST /api/v1/auth/password/reset` | `register/**`, `password/**` | M-C1 | All five complete against the dev API, including a resent verification mail |
| 4 | **M-C2b** | Customer landing and the session-expiry experience on customer screens | `GET /api/v1/session` | `session/CustomerLanding.tsx` | **M-C2a (mine, lands M2 week 1)** | After sign-in the customer lands in `(customer)`; an expired session returns to sign-in and then back to the same screen |
| 5 | **M-C3** | Account states: unverified email, pending partner, disabled account, revoked session | `GET /api/v1/session`, `POST /api/v1/auth/email/resend` | `states/**` | M-C2b | Each state has a screen saying what is wrong and the one action available |
| 6 | **M-C4** | Logout and cache clearing | `POST /api/v1/auth/logout` | `signin/useSignOut.ts` | M-C2b | Signing in as a second account shows none of the first account's data; a test asserts `queryClient.clear()` ran and SecureStore is empty |
| — | *M2 ends* | | | | | |
| 7 | **M-D1** | Salon discovery list: paged, pull to refresh, search by name and city | `GET /public/salons` | `discovery/DiscoveryScreen.tsx`, `discovery/useSalons.ts` | M-B3c; **degrades, never blocks** — see section 4 | Loading, empty, error and offline states all render through `QueryView`; the list is virtualised; a 200-salon fixture scrolls without a dropped frame |
| 8 | **M-D2** | Salon detail: services, stylists, hours, contact | `GET /public/salons/{id}` **(gap B1 — M-A3)** | `salon/SalonDetailScreen.tsx` | M-A3 landing; fallback in section 4 | One request fills the screen; a salon with `rating: null` and `description: ""` still looks finished |
| 9 | **M-D3** | Service and stylist selection | *(no call — fields from M-D2's response)* | `salon/ServicePicker.tsx`, `salon/StylistPicker.tsx` | M-D2 | Price and duration are rendered from `price` and `minutes` as returned; a test asserts no arithmetic on either; money in rupees |
| 10 | **M-D4** | Date and slot picking | `POST /api/v1/booking/availability` — body `{salon_id, service_ids[], stylist_id?, date}`, returns `[{id, start, end}]` | `booking/SlotPicker.tsx`, `booking/useAvailability.ts` | M-D3 | Slots render only from the response; a test asserts the device generates no slot; the first and last slot of a day are correct in India time |
| 11 | **M-D5a** | Hold, with the 120-second countdown | `POST /api/v1/booking/holds` — body includes the screen's `request_id`; returns `{id, expires_at, total, currency}` | `booking/useHold.ts`, `booking/HoldTimer.tsx` | M-D4 | The countdown is driven by `expires_at`, not by a local 120; at zero the screen returns to the slot picker having kept the salon, services and date |
| 12 | **M-D5b** | Confirm, release and every recovery path | `POST /api/v1/booking/confirm` (`{hold_id, request_id}`), `POST /api/v1/booking/release` (`{hold_id}`) | `booking/ConfirmScreen.tsx`, `booking/useConfirm.ts` | M-D5a | A confirmation renders only from the returned `AppointmentResponse`; an expired hold, a slot taken by someone else (409) and a lost connection each have a path back; leaving the flow releases the hold |
| — | *M3 ends — the milestone is a real booking* | | | | | |
| 13 | **M-D6** | My appointments and cancellation — **moved to M4, see section 4** | `GET /api/v1/customer/appointments`, `POST /api/v1/booking/cancel` | `appointments/**` | M-C2b | Past and upcoming separated; the cancel button is driven by the response's `can_cancel`, never by a local date rule |
| 14 | **M-D7** | Profile and delete account — **moved to M4** | `GET`/`PATCH /api/v1/customer/profile`, `DELETE /api/v1/account` | `profile/**` | M-C2b | Editing persists; deletion warns clearly and signs out |

`can_reschedule` is present in `AppointmentResponse`, but **there is no reschedule route**
(gap B6). Kavya does not render a reschedule action in v1, whatever that field says.

### 3.3 Manoj — M1 to M3 (partner and stylist)

Manoj has no work at all in M1 to M3 as `MOBILE_TASKS.md` stands. That is a scheduling
mistake, not a real constraint: **every partner and stylist endpoint is already available —
the audit records no gap against any of them.** Everything below is read-only, needs no
backend unblocker, and front-loads M4 and M5.

| # | Id | What | Endpoint (method and path) | Files under `<app>/src/features/` | Waits for | Proven by |
|---|---|---|---|---|---|---|
| 1 | **M-E1a** | Zod schemas and fixtures for every partner and stylist shape | *(shapes for)* `GET /api/v1/partner/dashboard`, `/appointments`, `/customers`, `/calendar`, `/stylist-calendar`, `/working-hours`, `/holidays`, `/stylists`, `/services`, `/categories`, `/salon`, and `GET /api/v1/stylist/dashboard`, `/appointments`, `/calendar`, `/availability`, `/profile` | `partner/schemas/**`, `stylist/schemas/**`, `__fixtures__/` | **M-B0 only** | Each schema parses a dev-API fixture and rejects a wrong type; a fixture exists for an **empty** salon (no bookings, no stylists, no services); `month_booked_value` parses as a decimal string, never a float |
| 2 | **M-E1c** | Partner dashboard figures | `GET /api/v1/partner/dashboard` — returns `today_count`, `next_7_days_count`, `month_completed`, `month_cancelled`, `month_no_show`, `month_booked_value`, `currency: "INR"` | `partner/dashboard/DashboardScreen.tsx`, `usePartnerDashboard.ts` | M-C2a, M-B2b | Figures match the web portal for the same salon on the same day; `month_booked_value` renders in rupees with no arithmetic on the device; a brand-new salon shows zeroes, not a blank screen |
| 3 | **M-E1b** | Today's bookings list for a salon | `GET /api/v1/partner/appointments` | `partner/appointments/TodayScreen.tsx`, `useTodayAppointments.ts` | M-E1c | Counts and the day's list match the web portal for the same salon on the same day; empty, error, offline and 403 all render through `QueryView`; **a test asserts no salon or tenant id is sent in the request** |
| 4 | **M-E3a** | Calendar, day view | `GET /api/v1/partner/calendar` | `partner/calendar/DayView.tsx` | M-E1b | A day with no bookings shows an empty state, not a blank grid; the first and last slot of a day land on the right day in India time |
| 5 | **M-E3b** | Calendar week view and the per-stylist calendar | `GET /api/v1/partner/calendar`, `GET /api/v1/partner/stylist-calendar` | `partner/calendar/WeekView.tsx`, `partner/calendar/StylistCalendar.tsx` | M-E3a | Week boundaries are correct; switching stylist refetches under a distinct query key; a month with no bookings is an empty state |
| — | *M2 ends* | | | | | |
| 6 | **M-E4a** | Opening hours and holidays, **read-only** | `GET /api/v1/partner/working-hours`, `GET /api/v1/partner/holidays` | `partner/hours/HoursScreen.tsx` | M-E3a | Renders a salon with no holidays set; times in India time |
| 7 | **M-E8a** | Stylist's own dashboard, appointments, calendar and availability, **read-only** | `GET /api/v1/stylist/dashboard` (`today_count`, `next_7_days_count`), `GET /api/v1/stylist/appointments`, `GET /api/v1/stylist/calendar`, `GET /api/v1/stylist/availability` | `stylist/**` | M-C2a | A STYLIST session sees only their own day; a test asserts a stylist cannot read `/api/v1/partner/*` and that a 403 renders the permission-denied state |
| 8 | **M-E7a** | Salon profile and plan, **read-only** | `GET /api/v1/partner/salon`, partner billing GET | `partner/profile/SalonProfileScreen.tsx` | M-E1b | The plan screen has no control that can change billing; a test asserts no POST or PATCH exists in the module |
| 9 | **M-E1d** | The salon's customers, **read-only** | `GET /api/v1/partner/customers` — id, name, email, appointment count, last appointment | `partner/customers/CustomersScreen.tsx` | M-E1b | Virtualised list; a salon with no customers shows an empty state; **a test asserts another salon's customers are never rendered** — this is the screen with the most personal data in the partner app |
| — | *M3 ends — M4 then starts from screens that already render* | | | | | |

Writes — `POST`/`PATCH` on working hours, holidays, stylists, services, categories and salon
profile (M-E4b, M-E5, M-E6, M-E7b) — stay in M4 and M5 as planned. Read before write is
deliberate: a read-only screen cannot corrupt a live salon's schedule while we are still
learning the contract.

**M-E2 (booking detail and status actions) is unparked**, on terms Arjun confirmed on 24 Dec
and recorded in the audit (`6a97bf0`). It is a write, so it **stays in M4** where
`MOBILE_TASKS.md` already has it; it is not pulled into M3. The terms are not Manoj's to
interpret:

- `PATCH /api/v1/partner/appointments/{appointment_id}/status` is **`TENANT_ADMIN` only**
  (`_owner = allow(Role.TENANT_ADMIN)`).
- The **only** accepted values are `completed` and `no_show`. Anything else is a 422 from the
  route itself.
- **A stylist cannot change a status.** Do not build that control into any stylist screen,
  and do not render it for a STYLIST session on a shared component. M-E8a stays read-only.
- The M4 acceptance criterion therefore needs two tests: the action is absent for a STYLIST
  session, **and** it is refused by the API if forced.

### 3.4 Sneha — M1 to M3 (QA; she reports to Arjun, so these are requests, not assignments)

| # | Id | What | Files | Waits for | Proven by |
|---|---|---|---|---|---|
| 1 | **M-F1a** | Fixture and `testID` conventions, agreed with me before the developers write tests | `src/test/conventions.md`, `e2e/` skeleton | M-B0 | Both developers use the same fixture layout, so one mock layer serves both trees |
| 2 | **M-F1** | The mock API layer and the documented component and integration pattern | `src/test/**` | M-B3b | A new screen is tested with no network; the pattern is written down |
| 3 | **M-F1b** | Negative-path fixtures the developers will not think of: 401, 403, 409 on a taken slot, 429 with `Retry-After`, a malformed body, flight mode mid-request | `src/test/fixtures/errors.ts` | M-F1 | Each fixture drives a distinct `QueryView` branch |
| 4 | **M-F2a** | Device matrix fixed, and physical iPhone access confirmed | `docs/sprints/mobile/` | — | Two Android phones and one iPhone named, with OS versions |
| 5 | **M-F2b** | First end-to-end pass on the booking flow, including hold expiry and a slot taken between picking and confirming | `e2e/` | M-D5b | Run on a real device, with steps, expected, actual and a screenshot path |

---

## 4. Changes to `MOBILE_TASKS.md` — **all six accepted by Arjun, 24 Dec**

None of these changes scope, a date or a milestone. Each removes a blockage or a
cross-dependency.

1. **Split M-C2.** `MOBILE_TASKS.md` gives "session restore and role-aware navigation" to
   Kavya, but navigation and session storage are mine under `MOBILE_PLAN.md` section 6 and
   my own brief. More importantly, **every one of Manoj's screens waits on it** — leaving it
   with Kavya makes Manoj wait on Kavya for two sprints. I take **M-C2a** (role-gated route
   tree, session bootstrap), Kavya keeps **M-C2b** (the customer landing and the expiry
   experience). This is the single change that makes the two queues independent.
2. **Give Manoj M1 to M3 work.** As written he starts in M4 while every endpoint he needs
   has been available since the audit. Pulling the read-only partner and stylist screens
   forward costs nothing, blocks nobody, and means M4 begins with screens that already
   render instead of with a blank folder.
3. **Move M-D6 and M-D7 to M4.** M3 as written is eight customer tasks in two weeks for one
   developer, and the M3 milestone is "a real booking made from a phone". Appointments and
   profile are not on that path. Kavya is otherwise idle in M4 — it is Manoj's sprint — so
   this costs no calendar time and makes M3 credible.
4. **M-D1 moves from M2 to M3**, because it waits on Vikram's M-A4 paging and Kavya has five
   auth tasks in M2 already.
5. **M-D1 and M-D2 degrade instead of blocking.** If M-A3 or M-A4 slip, Kavya still builds
   both against today's unpaged `GET /public/salons`: discovery renders the first 50 of the
   full list client-side, and salon detail selects its salon from that same response. Both
   screens call `listSalons()` / `getSalon(id)` in **my** client layer, so when the new
   routes land only those two functions change and neither screen is touched. This is a
   deliberate, ugly, temporary fallback and it is not what ships — it exists so that a
   backend slip costs us a day, not a sprint.
6. **Read before write for Manoj.** Partner writes stay in M4 and M5.

---

## 5. Questions for Arjun — answered 24 Dec

Arjun answered all seven on 24 Dec and amended the audit (`6a97bf0`). Recorded here as asked
and answered, because the answers are the reason several rows above read as they do.

### Settled

| # | Question | Answer |
|---|---|---|
| 2 | App root folder | **Decided: top-level `mobile/` with its own lockfile**, not inside `frontend/` (D2). **App name and package identifier are still open** and still block M-B1 on day 2. |
| 3 | The two routes missing from the audit | **Confirmed and the audit is corrected.** `GET /api/v1/partner/dashboard`, `PATCH /api/v1/partner/appointments/{appointment_id}/status` (**`TENANT_ADMIN` only**, `completed` and `no_show` only, otherwise 422, **stylists cannot**), plus `GET /api/v1/partner/customers` and `GET /api/v1/stylist/dashboard`. M-E2 unparked on those terms; gap **B10 downgraded** — this month's booked value already exists, only history and breakdowns are missing. |
| 4 | Paging shape | **Follow `app/core/paging.py`**: `limit` default 50, between 1 and 100, plus an opaque base64 `cursor`. The management lists already use it; a second paging style in one API would be a defect. M-A4 is specified that way, so `qk.salons.list` and M-B3c stand as written. |
| 5 | The 120-second hold | **Fixed at 120 for v1.** It is `HOLD_SECONDS` in `booking/repository.py` and shared with the web, so it is not a mobile-side decision. Build the countdown and the recovery paths; if M6 real-device testing shows 120 s is too short on a phone, propose a change **with that evidence**. |

### Answered since, and what is still open

| # | Question | Where it stands |
|---|---|---|
| 1 | **B3, the session model** | **Answered — decision D4: a refresh endpoint is being added**, with the token rotating on each use, a long idle window for app sessions, an absolute cap, and every session revocable. Vikram implements it as M-A1; **Rahul reviews it before it merges**. The web keeps its one-hour behaviour. For the mobile side this is the better of the two outcomes in 1.7 and it costs no screen work: the store gains `refresh()`, the client retries a single 401 once after a successful refresh, and **1.7's no-refresh behaviour stays as the backstop**, because a rotated or revoked token still ends a session mid-use. |
| 6 | **B4, rate limiting an untrusted device** | Also with Rahul. **Assume no device identifier for now**, and leave the client able to add one request header later without touching a single screen. That is already true of `apiRequest`: headers are built inside the client, and no screen constructs one. |
| 7 | **A physical iPhone** | Unknown; with the Product Owner. **M-B1 is re-gated: Android is the gate, iPhone sign-off follows.** I will not sign off an iPhone criterion I have not seen run, so M1 closes on the Android result and the iPhone line stays open until a device exists. |

| **Still blocking** | **Who** | **When it is needed** |
|---|---|---|
| App name and package identifier | Product Owner | **M1 day 2** — M-B1 cannot start without them, and the `mobile/` folder is not created until they arrive |
