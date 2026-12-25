# Project-wide notification system — design for approval

Prepared by Arjun for Product Owner approval, 2026-12-25. **Nothing here is
built yet.** This is the architecture, the visual design, the helper API, the
message catalogue and the page-by-page map the PO asked to see first.

Scope: one shared system in `packages/ui`, consumed by every web portal and by
the mobile app, replacing the ad-hoc `role="alert"` banners now scattered
across ~11 files (`suspended-banner.tsx`, `delete-account-panel.tsx`,
`booking/wizard.tsx`, `management/page.tsx`, `uploads/files-panel.tsx`, …).

---

## 0. The two decisions that shape everything

**A. No toast library. We build it.**
Our production CSP is `style-src 'self'` with no `'unsafe-inline'`
(`packages/ui/csp.ts:15`). Every mainstream toast library — `sonner`,
`react-hot-toast`, `react-toastify`, `notistack` — positions and animates its
toasts with injected inline `style=` attributes or an injected `<style>` tag.
Both are blocked by that policy in production; the toasts would render in the
wrong place or not animate, and the CSP test (`csp.test.ts`) asserts no
`[style]` nodes exist. So the dependency verdict is **reject all of them**;
build a small, class-styled system on our own design tokens instead. This is
not more work than fighting a library's inline styles, and it is the only
route that passes CSP. (Continues the `TECH_STACK_REVIEW.md` method:
name the package, the licence, why free isn't enough here, the replacement.)

**B. Two layers that must not be conflated.**

| Layer | What it is | State | Backend |
|---|---|---|---|
| **Ephemeral feedback** | toast, inline field error, confirmation dialog, page error state, loading toast, banner | lives in the client for seconds | **none — buildable now** |
| **Persistent notifications** | the bell, the notification centre, unread counts, history, real-time | outlives the page; per user | **needs a schema that does not exist** |

There is **zero** notification table in the backend today (confirmed:
`backend/app/db/models/` has no notification model). So §6 (notification
centre) and the "real-time" / "notification centre" cells of §5 are
**deferred** behind a new backend task, exactly like offers and rewards were.
Everything else ships now. Keeping the layers separate is itself a requirement
the brief states ("Keep temporary UI feedback separate from persistent
business notifications") and the architecture enforces it: different packages,
different providers, no shared store.

---

## 1. Component architecture

All under `@salon/ui`, one new folder `packages/ui/feedback/`:

```
packages/ui/feedback/
  tokens.css            status colours, radius, shadow, durations, z-index,
                        keyframes — all as CSS custom properties + classes
  toast.tsx             ToastProvider · ToastContainer · useToast()
  toast-store.ts        the queue: add/dismiss, de-dup, max-visible, timers
  alert.tsx             StatusAlert (the inline/banner block)
  inline-error.tsx      InlineError (one field) + field-error plumbing
  confirm.tsx           ConfirmProvider · ConfirmDialog · useConfirm()
  page-error.tsx        PageErrorState (full-panel, with Retry)
  icons.tsx             the five status SVGs, one sizing contract
  types.ts              Status, ToastOptions, ConfirmOptions, …
  index.ts              the public surface
```

Deferred, added only when its backend lands (new folder, so it can't block
the above):

```
packages/ui/notifications/     NotificationBell · NotificationCenter · store
```

**Providers.** Each app mounts exactly **two** providers once, in its root
layout, wrapping everything:

```tsx
// apps/web/app/layout.tsx  and  apps/admin/app/layout.tsx
<ToastProvider>
  <ConfirmProvider>
    {children}
  </ConfirmProvider>
</ToastProvider>
```

A page never creates its own provider and never imports a toast library.
That is how "do not implement separate alert logic on individual pages" is
enforced: there is one queue, one container, one dialog mount.

**Why context + hook, not a global singleton `toastHelper.success(...)`.**
The brief's example `toastHelper.success("…")` is a module-level call. In a
React Server Components app (Next 16) a module singleton can't reach the React
tree that renders the toast, and it breaks server/client boundaries. We give
the same ergonomics through a hook:

```tsx
const toast = useToast();
toast.success('Changes saved.');
```

For the handful of non-component call sites (a plain `.ts` helper), the store
exposes an imperative `toast` object that the provider binds on mount — same
method names, so call sites read identically. Both documented in one place.

---

## 2. Visual design

Tokens come from the design system (S09-01, Priya) and the prototype. Status
colours are new and defined here, chosen for AA contrast on both the ivory and
the ink surfaces:

| Status | Accent | Surface (light) | Icon | aria-live |
|---|---|---|---|---|
| success | `#18754D` (prototype `--green`) | `#E7F3EC` | check in a circle | polite |
| error | `#AD3838` (prototype `--danger`) | `#FBE9E7` | X in a circle | assertive |
| failed | `#AD3838` | `#FBE9E7` | triangle-slash | assertive |
| warning | `#785417` on `#F6EACD` (prototype `.pill.warn`) | `#FBF2DD` | triangle-! | polite |
| info | `#1E5A8A` | `#E7F0F8` | i in a circle | polite |
| loading | `--sage` | `#EEF1EC` | spinner (reduced-motion → static dots) | polite |

"Error" and "failed" are the same palette by design — users don't parse two
reds differently; the icon and wording carry the distinction (failed = a named
operation didn't complete; error = something broke). I'll keep both helper
methods since the brief asks for them, but they map to one visual family.

**Icons.** Lightweight inline SVG, one 20×20 contract (toast/alert) and 24×24
(dialog), `currentColor` so they inherit the accent. Custom PNG/WebP supported
via an optional `icon` prop that takes a node, but the default set is SVG so
there's nothing to download. `img-src 'self' data: blob:` already allows a
custom raster icon.

**Shape & motion.** `--radius:20px` cards, the prototype's
`box-shadow:0 2px 10px #171c19xx`, 44px min touch target on every button.
Entrance/exit animation is **CSS keyframes in `tokens.css`** (slide-in-right +
fade), applied by class — never inline style, or CSP blocks it. All motion
wrapped in `@media (prefers-reduced-motion: no-preference)`; reduced-motion
users get an instant appear/disappear and a static loading indicator.

**Toast position.** Desktop: top-right, stacked, newest on top, max 3 visible
(rest queue). Mobile (≤650px): **top, full-width inset 12px**, below the
header, so it never covers the bottom tab bar (the prototype's bottom nav) or
a primary action. Position is a token (`--toast-anchor`) so the Super Admin
theme can move it later.

**Light/dark.** Every colour is a CSS custom property; dark values live beside
light under `[data-theme="dark"]`. Components reference only the variables, so
dark mode and the future Super Admin theme are a variable swap with **no
component rewrite** — which is also how §7 is satisfied without blocking on it.

---

## 3. Helper API

```ts
type Status = 'success' | 'error' | 'failed' | 'warning' | 'info' | 'loading';

interface ToastOptions {
  title?: string;
  description?: string;
  icon?: ReactNode;           // overrides the default status icon
  duration?: number | null;   // ms; null = sticky; default per status (below)
  action?: { label: string; onClick: () => void };
  dedupeKey?: string;         // same key within the window → not shown twice
}

// useToast() returns:
interface ToastApi {
  success(msg: string | ToastOptions): string;   // returns the toast id
  error(msg: string | ToastOptions): string;
  failed(msg: string | ToastOptions): string;
  warning(msg: string | ToastOptions): string;
  info(msg: string | ToastOptions): string;
  loading(msg: string | ToastOptions): string;
  // loading → settled, one call, animated in place:
  promise<T>(p: Promise<T>, msgs: {
    loading: string; success: string | ((v: T) => string); error: string | ((e: unknown) => string);
  }): Promise<T>;
  dismiss(id?: string): void;  // no id → dismiss all
  update(id: string, patch: ToastOptions & { status?: Status }): void;
}
```

Default durations: success 4 s, info 5 s, warning 6 s, error/failed sticky
until dismissed (an error the user didn't read is worse than clutter),
loading sticky until `update`/`dismiss`.

```ts
// useConfirm() — returns a promise, so call sites read top-to-bottom:
const confirm = useConfirm();
const ok = await confirm({
  title: 'Suspend this salon?',
  description: 'Customers will stop seeing it immediately.',
  confirmLabel: 'Suspend', tone: 'destructive',
  onConfirm: async () => { await suspend(id); },   // dialog shows a loading state while this runs
});
```

`ConfirmDialog` traps focus, closes on `Esc`/overlay click (never for a
destructive action mid-run), returns focus to the trigger, and renders
`role="alertdialog"`. No native `confirm()` anywhere.

**API-error handling, in one place.** A single `describeApiError(res, body)`
maps our one error envelope `{error:{code,message,request_id}}` to a safe,
human message and never renders `error.message` verbatim (the same rule the
admin sign-in now follows). It attaches `request_id` as a quiet "Reference:"
line. 429 → a "slow down" warning with the `Retry-After` seconds; 5xx → "try
again shortly". Raw backend exceptions are never shown. Call sites do
`toast.error(describeApiError(res, body))`.

---

## 4. Message catalogue

One file, `packages/ui/feedback/messages.ts`, so copy is consistent and
translatable later. Sample (full catalogue built with the owning teams):

| Key | Status | Text |
|---|---|---|
| `booking.created` | success | Appointment booked. We've emailed your confirmation. |
| `booking.failed` | failed | We couldn't book that slot. Please pick another time. |
| `slot.unavailable` | warning | That time was just taken. Choose another slot. |
| `record.saved` | success | Saved. |
| `record.deleted` | success | Deleted. |
| `salon.created` | success | Salon created. |
| `salon.suspended` | success | Salon suspended. It's now hidden from customers. |
| `tenant.approved` | success | Registration approved. |
| `api.unreachable` | error | We can't reach the server right now. Check your connection and try again. |
| `api.rate_limited` | warning | Too many attempts. Try again in {seconds} seconds. |
| `session.expiring` | warning | Your session ends soon. Save your work. |
| `page.load_failed` | — | We couldn't load this page. (PageErrorState + Retry) |
| `registration.pending` | info | Your salon is awaiting approval. We'll email you when it's live. |

Rules baked in: no raw exceptions, no IDs except the reference line, present
tense, say what to do next, no blame.

---

## 5. Page-by-page usage map

The brief's §5 table, resolved to our components and routes. "Component"
names what to call; "now?" says whether it ships this sprint.

| Scenario | Component | Now? |
|---|---|---|
| Record created / updated | `toast.success` | ✅ |
| API request failed | `toast.error(describeApiError(…))` | ✅ |
| Form validation failed | `InlineError` on the field | ✅ |
| Delete / suspend / reject | `useConfirm({tone:'destructive'})` | ✅ |
| Booking completed | success toast + the booking-detail confirmation already in `booking/wizard.tsx` | ✅ |
| Slot unavailable | `toast.warning('slot.unavailable')` | ✅ |
| Page failed to load | `PageErrorState` with Retry | ✅ |
| Subscription expiring | persistent `StatusAlert` banner (warning), dismissible per session | ✅ (copy only; billing data exists) |
| New appointment received | toast **+ notification centre** | ⏳ centre deferred; toast part needs a push/poll source, also deferred |
| Background operation running | `toast.loading` → `toast.promise` | ✅ |
| Registration pending approval | inline `StatusAlert` (info) banner | ✅ |

Portals to wire (the brief's §9), all through the two providers:
Super Admin, Salon Owner (which covers the "Salon Admin" staff view — there is
no separate `SALON_ADMIN` role; the four roles are CUSTOMER, TENANT_ADMIN,
STYLIST, SUPER_ADMIN), Stylist, Customer, plus auth, registration and booking.
Live queue, wallet, referral and theme-management screens don't exist yet, so
they adopt the system when they're built — the provider will already be in
their layout.

---

## 6. Notification centre (deferred — needs a backend)

Plan, so it's ready when the schema lands:

- **Backend task (new, assign Karthik/Vikram):** a `messaging.notifications`
  table — `id, user_id, tenant_id?, kind, title, body, link, read_at,
  created_at` — with RLS so a user reads only their own; endpoints
  `GET /notifications` (paged, unread count in a header), `POST
  /notifications/{id}/read`, `POST /notifications/read-all`. Real-time is a
  later layer (SSE or poll-on-focus); **start with poll-on-focus**, it needs
  no new infra and degrades gracefully.
- **Frontend:** `NotificationBell` (unread badge) in each portal header,
  `NotificationCenter` panel (list, read/unread, mark-(all-)read, timestamp in
  `en-IN`, click → `link`). Role-based because the query is user-scoped by RLS.
- Kept in `packages/ui/notifications/`, a different provider, a different
  store — never mixed with the ephemeral toast queue.

Until that exists, the bell is simply not rendered. No fake data.

---

## 7. Dynamic theme integration (depends on S09-08)

Every component reads status colour, radius, shadow, typography, animation
duration and toast position **only** from CSS custom properties. When S09-08
ships `GET /theme.css` (the Super Admin theme), those properties are
overridden at the document root and the whole system re-skins with **no
component change**. Two guarantees hold regardless of theme:

- **Contrast floor:** status accents are validated to AA against their
  surface; the theme layer may shift hue but a clamp keeps contrast ≥ 4.5:1.
- **Status recognisability:** the icon set is not themeable, so success is
  always a check and error always an X even if a theme makes the colours
  unusual.

Building against tokens now means theming is additive later, not a rewrite —
so this section is satisfied in structure today and in data when S09-08 lands.

---

## 8. Accessibility & robustness (required throughout)

- Toasts render in an `aria-live` region — `polite` for success/info/warning,
  `assertive` for error/failed — so a screen reader announces them without
  stealing focus.
- `StatusAlert` is `role="alert"`; `ConfirmDialog` is `role="alertdialog"`
  with focus trap and restore.
- Full keyboard path: dialogs operable and dismissible by keyboard; toast
  action and close reachable by Tab.
- `prefers-reduced-motion: reduce` → no slide/spin.
- **De-duplication:** `dedupeKey` (defaults to status+text) suppresses a
  repeat within a 4 s window, so three identical failed API responses raise
  one toast, not three.
- Timers pause on hover/focus and when the tab is hidden.
- Strongly typed: `Status` is a union, no `any`, Zod stays at the API edge.

---

## 9. Dependencies & cost

- **Runtime packages added: none.** Entirely custom on React + our tokens.
- One optional **dev**-only consideration: a focus-trap utility. I'd write the
  ~30 lines ourselves rather than add `focus-trap-react` (MIT, fine licence)
  to avoid another dependency to track; happy to add it if you'd rather.
  *(licence note unverified only in the sense that package licences change —
  current npm page shows MIT; confirm at install time.)*
- No bundle-size or recurring-cost impact. No fonts, no CDN.

---

## 10. What I need approved

1. **Build custom, reject the toast libraries** (CSP forces this).
2. **The two-layer split** — ship ephemeral feedback now, defer the
   notification centre behind a new `messaging.notifications` backend task.
3. **The status palette and the error=failed consolidation** in §2.
4. **The hook-based API** (`useToast`/`useConfirm`) rather than a module
   singleton, with the imperative binding for non-component call sites.
5. **Default durations** (errors sticky) in §3.
6. Whether to write the focus-trap ourselves (my recommendation) or add
   `focus-trap-react`.

On approval I'll turn this into a `writing-plans` task doc (TDD, task-by-task)
and slot it into the sprint-09 wave table — it's a natural **Priya** task
since it lives entirely in `packages/ui`, sequenced right after S09-01 so it
builds on the real tokens, and it unblocks consistent feedback across every
screen the other waves touch.
