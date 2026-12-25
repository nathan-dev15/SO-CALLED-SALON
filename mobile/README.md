# SO-CALLED SALON — mobile app

React Native + Expo. Android and iOS, Customer and Salon Partner, on the existing backend.

This folder is deliberately **outside** `frontend/`, with its own lockfile (decision D2), so
no mobile change can affect the web build.

## Running it

```bash
cd mobile
npm install
cp .env.example .env.local     # then set EXPO_PUBLIC_API_URL
npm start                      # open in Expo Go
```

`EXPO_PUBLIC_API_URL` is the only variable, and it is the only one there should be: a base
URL is not a secret, but anything else in the bundle would be public. No BFF key, no API key
and no signing material belongs in this app.

## Checks

| Command | What it proves |
|---|---|
| `npm run typecheck` | TypeScript strict, no `any` |
| `npm run lint` | `eslint-config-expo` |
| `npm test` | Jest via `jest-expo` |
| `npm run check` | All three, in order |

## Layout, and who owns what

No folder has two owners. See `docs/MOBILE_WORK_SPLIT.md` for the full map.

| Path | Owner |
|---|---|
| `src/app/` — the Expo Router route tree | Deepak |
| `src/lib/api/` — the typed client and the error union | Deepak |
| `src/lib/session/` — SecureStore and the session store | Deepak |
| `src/lib/query/` — QueryClient and the key factory | Deepak |
| `src/lib/tour/` — guided-tour anchors | Deepak |
| `src/ui/` — theme and base components | Deepak |
| `src/features/customer/**` | Kavya |
| `src/features/partner/**`, `src/features/stylist/**` | Manoj |
| `src/test/`, `e2e/` | Sneha |
| `app.json`, `package.json`, `tsconfig.json`, lint and test config | Deepak |

Kavya and Manoj use the shared layer; they do not change it. If one needs changing, ask
Deepak. Nobody adds a dependency without asking.

## Rules that are not style preferences

- **Only endpoints `docs/MOBILE_API_MAPPING.md` records as available.** Never invent one.
  If a screen needs something absent, stop and report it as a gap.
- **The backend is the authority** on availability, prices, permissions and tenancy. The
  device never computes a slot or a price, and never shows a confirmation the API did not
  return.
- **The booking hold is 120 seconds**, fixed, and the countdown is driven by the response's
  `expires_at` rather than a local constant.
- **The token lives in Expo SecureStore only.** Never AsyncStorage, never a log, never an
  error message, never a prop.
- **Every screen that calls the API renders all eight states** — use `QueryView`, which
  implements them once. A bare spinner is a defect.
- Times in India time, money in rupees, 44 px minimum tap target, every control labelled.
