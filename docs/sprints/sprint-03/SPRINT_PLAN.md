# Sprint 3 plan: salons and catalogue

Branch `sprint/03-catalogue`. Started 2026-12-14 (D-016). **Exit:** an invited owner sets up a salon that appears publicly after approval.

## Tasks

Full criteria and tests are in the preparation notes of this folder.

| ID | Task | Developer | Waits for | Note |
|---|---|---|---|---|
| S3-DB-01..03 (includes EM-01) | Migrations 0005, 0006 and database helpers | Karthik | | DATABASE_PREP |
| EM-02, EM-03 | Email sender and outbox worker | Surya | S3-DB-03 for wiring the worker | EMAIL_PREP |
| FE3-07, FE3-04a, FE3-06 | Nonce script policy, marketplace states, hide Phase 4 features | Priya | | MARKETPLACE_PREP |
| EM-04 | Forgot and reset password | Vikram | | EMAIL_PREP |
| S3-BE-01 | Tenant, catalogue and public endpoints (design section 7) | Vikram | S3-DB-01 | contract below |
| EM-05 | Accept and resend invitations | Vikram | S3-DB-03, S3-BE-01 | |
| FE3-01, FE3-02 | Invitation and reset pages, admin Salons screen | Ananya | Endpoints for the end-to-end check only | FRONTEND_PREP |
| FE3-03 | Owner and stylist screens | Meera | Endpoints for the end-to-end check only | FRONTEND_PREP |
| FE3-04b, FE3-04c | Real public salon list, address and phone | Priya with Vikram | S3-BE-01 | |
| D-017-BE | Deactivate stylist, resend stylist invite and correct invited owner email | Vikram | | Backend contract in `dd23a5f` |
| D-017-OWNER | Stylist deactivation and invitation resend in the owner portal | Meera | D-017-BE, RESP-1 | Validate role, allowed states and request shape |
| D-017-ADMIN | Invited owner email correction and approval withdrawal confirmation | Ananya | D-017-BE, RESP-1 | Validate input, error states and confirmation behavior |
| FE3-05 | Exit journey | Ananya | All above | |

## Contract (frozen for parallel work)

The API design, sections 6 and 7, with these decisions. A developer who needs a change asks Arjun.

- Links: `<web>/invitation/accept#token=...` and `<web>/password/reset#token=...`; the token is consumed only on submit. A bad or expired link answers 422 with code `invalid_link`; a bad password is a normal 422; both routes may answer 429.
- `GET /public/salons`: `name` is the tenant name; `description` is the branch's, else the tenant's; `rating` is always present as `null`; `price` is a JSON number; missing text is `""`; services without an active category are left out; `address` and `phone` are added.
- Admin tenant list adds `owner_status`: `invited` or `active`.
- `PATCH /partner/stylists` accepts an unchanged email for an active stylist.
- Seeded categories: Hair, Skin, Nails, Spa, Grooming, each with a description. No admin category routes in this sprint.

## Defaults taken for the Product Owner's open questions (change any)

Owner may add themself as a stylist; no stylist email correction (deactivate and invite again); a deactivated, once-accepted stylist's name and email stay visible to the owner; service and branch names unique within a salon; salons may share a name; the owner's email can be changed only before acceptance; show address and phone publicly; hide booking, sign-up, customer sign-in and later-phase screens until their phase; hide empty description, specialty and bio; email goes to a local file sender, no paid provider.

## Shared machine

- Codex QA runs on `development` meanwhile. **No developer starts Docker Compose, dev servers or Playwright**, so ports 3000, 3001, 8000, 8100, 55432 and 55433 stay free. Unit tests, typecheck and build are allowed.
- The database tests create `socalled_test`, so each backend developer needs their own server: Karthik native PostgreSQL (5432); Surya a `socalled-surya` container on 55434; Vikram a `socalled-vikram` container on 55435.
- Only Karthik writes migrations.

## Codex continuation

Use `integration/S3-trial` as the review checkout. This continuation starts at `343cae3`, which includes the D-017 invitation update at `56df5af`. Keep the frozen contract above. [Handoff and evidence](CONTINUATION.md)

### FE3-04c — Public salon contact details

- Owner and scope — Priya, marketplace parsing and the public salon detail page on `feat/FE3-04c-public-contact`.
- Dependency — FE3-04b already points the web app at the public catalogue. The backend supplies the contact fields.
- Acceptance criteria — Show the published address and phone on the salon detail page when supplied. Keep legacy and sample catalogue entries usable when the fields are absent.
- Required tests — Marketplace parsing and salon detail tests, then frontend type check and build on the combined trial.

### FE3-05 — Invitation to public listing

- Owner and scope — Ananya, a dedicated real-stack Playwright configuration and test on `feat/FE3-05-live-exit`.
- Dependencies — Approved tenant and catalogue APIs, owner and admin screens, and a disposable local stack with a file sender and an MFA-enabled fixture admin.
- Acceptance criteria — Admin creates a pending salon. The owner accepts the email invitation, updates the active primary branch, adds a categorized service and adds themselves as a stylist. Approval makes the salon publicly discoverable. Confirm the pending salon is absent before approval and allow for cache expiry afterward.
- Required tests — Type check and collect the isolated test during development. Record the browser result against the real database, worker and apps at the integration gate.

Arjun reviews the Sprint 3 submissions and records integration results. Shanmuga confirms the move to `development`. Divya and Rahul verify the integrated sprint from that branch. [Branch and QA rules](../../BRANCHING.md)
