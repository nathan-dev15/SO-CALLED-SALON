# SO-CALLED SALON — Frontend foundation

Phase 1 scaffold, not a production application. Two separate Next.js apps with shared UI. No backend source or verified OpenAPI contract was available. Session endpoint and role response are provisional; no authentication cookies are issued by this scaffold. All protected routes fail closed. No real listings or bookings are fabricated.

## Run
Install Node 22 and pnpm 10. From `frontend/` run `pnpm install`, copy each app `.env.example` to `.env.local`, then `pnpm dev`. Web: localhost:3000; admin: localhost:3001. Generate a private entry token locally with `node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"` and set ADMIN_ENTRY_TOKEN only in the admin environment. Visit the admin host followed by the token. Never commit or log this token. This is an opaque random path, not encryption or authentication.

## Next
Verify backend OpenAPI contract, implement login/MFA and secure host-only cookies, API BFF, CSRF protection, permission-driven navigation, live discovery, booking, owner calendar and separate stylist calendar. Deploy admin behind an access gateway where practical; redact secret paths from logs and set no-referrer headers. Enforce roles and tenant ownership in FastAPI.

Dependencies were not installed or compiled in the generation environment. Run `pnpm build` and `pnpm typecheck` in `frontend/` after installation.

## Phase 4
See PHASE4.md for booking routes, provisional contracts and integration limitations.

## Quality tools
- Python lint (Ruff, MIT): in `backend/`, `pip install -r requirements-dev.txt`, then `python -m ruff check .`
- Secret scan (Gitleaks, MIT): `python scripts/gitleaks.py` scans the whole git history, redacted. It downloads the pinned release into the git-ignored `.tools/` folder and verifies its checksum.
- Accessibility (axe-core, MPL-2.0): in `frontend/`, `pnpm exec playwright test accessibility.spec.ts`. It fails on serious or critical violations that are not in `e2e/accessibility-baseline.ts`.
