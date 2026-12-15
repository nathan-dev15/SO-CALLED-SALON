# Phase 3 database preparation

**Author:** Karthik. **Date:** 2026-12-14. **Status:** proposal for Arjun and Shanmuga. No migration, code or test was written or run. The findings come from reading migrations 0001 to 0004 on `development` (f829c93).

Phase 3 starts only after Phase 2 passes QA (D-015).

## 1. Needed for Phase 3, against 0001 to 0004

| Area | Already there | Missing |
|---|---|---|
| Stylist invitation | Owner inserts invited stylist memberships and stylist rows; `salon_auth` creates accounts, tokens and invitation email | Nowhere to keep the email the owner typed. The gaps in section 2 |
| Owner membership | `salon_platform` creates tenants and branches and reads memberships | **No role can insert an owner membership** |
| Acceptance | `salon_auth` sets passwords, verifies email, consumes tokens, revokes sessions | **No role can activate a membership**; `salon_auth` cannot even see an invited one |
| Onboarding and approval | `salon_platform` writes tenants, approval, plan, subscription status and the first branch. Unapproved and suspended salons are hidden | Nothing, apart from the owner membership |
| Password reset | Tokens, single use, session revocation, outbox kind, rate limits | No grant. Token helpers in `app/db` |
| Email sending | Worker reads the outbox, recipient, tenant and branch; sets the link hash and the send status | No grant. Helper to claim due rows (`FOR UPDATE SKIP LOCKED`) |
| Salon, branches | Owner reads, inserts and updates | No length or non-empty check on names |
| Services, categories | Owner and Super Admin grants | **No categories exist.** An uncategorised service is never listed, so no salon can show services. Name checks |
| Stylists | Own profile update, branch links, deactivation flag | Deactivating does not disable the membership (section 3). Name checks |
| Hours, holidays, availability | Tables, overlap constraints and grants are complete | Nothing. "Refuse a holiday over appointments" needs the booking tables |
| Public marketplace | `salon_public` reads listed salons, active branches, categorised services, safe stylist columns | Only the category seed |

## 2. Fix: activation and account details before acceptance

Today an owner can set an invited stylist membership to `active` (which also blocks that person from any other business), and the policy `users_salon_tenant_select_members` shows the account's email, name and phone for any membership, whatever its status.

Proposed for migration 0005:

| Change | Detail |
|---|---|
| Columns on `salon.memberships` | `accepted_at timestamptz` (null until accepted); `invited_email text` (what the owner typed, shown on the stylists screen) |
| Owner cannot activate | Restrictive update policy: `role = 'stylist' AND (status <> 'active' OR user_id = app.current_user_id())`. The second part covers an owner listing themself (question 1) |
| Owner cannot fake acceptance | Restrictive insert policy also requires `accepted_at IS NULL`. No update grant on the column |
| Details only after acceptance | The users policy requires `m.accepted_at IS NOT NULL`. Testing the status is not enough: an owner could set an invited row to `disabled` and then read the account |
| Only way to activate | `salon.accept_invitation(token_hash)`, `SECURITY DEFINER`, fixed `search_path`, executable by `salon_auth` only. It consumes a live invitation token, then sets that user's `invited` membership to `active` with `accepted_at`. Any failure rolls both back. Being active elsewhere raises `23P01` (409) |
| Function prerequisites | `salon_owner` policies for select and update on `one_time_tokens` and update on `memberships` (row security is forced) |
| Re-enabling a stylist | `disabled` to `invited`, then a new link and a new acceptance |
| Existing rows | Set `accepted_at` on active memberships, with a `salon_owner` update policy in place first, or forced row security updates nothing |

`salon_auth` cannot write a token hash (only the worker can), so the API cannot make a usable link by itself. The function needs the review required by design 3.3.

Same migration, owner onboarding: `salon_platform` gets `INSERT` and `UPDATE (status)` on memberships, limited by restrictive policies to `role = 'owner'`, status `invited` or `disabled`, and `accepted_at IS NULL` on insert. The admin pool creates the account and token by switching to `salon_auth`.

## 3. Fix: deactivating a stylist disables the membership

An `AFTER UPDATE OF active` trigger on `salon.stylists`, when `active` turns false, sets that stylist membership to `disabled`. It runs with the caller's rights, so no new privilege. The owner membership of an owner who is also a stylist is not touched. The API also revokes that membership's sessions (design 4.2).

## 4. Proposed tasks

Design section 8 gives 0005 to booking and 0006 to the category seed. Phase 3 needs its changes first, so booking moves to 0007 (record in the decision log).

| ID | Task (developer) | Depends | Acceptance criteria | Required tests (real PostgreSQL) |
|---|---|---|---|---|
| S3-DB-01 | Migration 0005: sections 2 and 3, owner onboarding grants, models (Karthik) | Phase 2 QA; approval of this note | Owner cannot activate or see details before acceptance; an accepted invitation activates exactly once; platform creates only invited owner memberships; deactivation disables the membership | Owner `UPDATE` to active refused; insert with `accepted_at` refused; invited and invited-then-disabled accounts invisible, accepted ones visible; accept with valid, used, expired, replaced, wrong-kind and disabled-membership tokens; two parallel accepts give one success; active elsewhere gives `23P01` and the token stays unused; `salon_tenant` and `salon_public` cannot run the function; platform cannot create stylist or active memberships; deactivation blocks sign-in lookup, owner-stylist keeps owner access; Super Admin still refused; other tenant untouched; upgrade, downgrade, no drift |
| S3-DB-02 | Migration 0006: seed Hair, Skin, Nails, Spa, Grooming; name checks (1 to 120) (Karthik) | S3-DB-01 | The five categories exist after upgrade; empty and over-long names refused | Seed present, visible to public and owner; each check; upgrade and downgrade. The seed needs a `salon_owner` insert policy because row security is forced |
| S3-DB-03 | `app/db` helpers: issue or replace a token, consume it, accept an invitation, claim due emails, record the result (Karthik) | S3-DB-01 | No raw token stored; a newer link replaces the older; two workers never take the same row | Parallel issue for one account (advisory lock, no `23505`); parallel consume gives one success; two workers, no duplicate; fifth failure ends as `failed`; anonymised recipient `skipped` |

Handovers, to be planned by Arjun:

| Work | Must hold | Tests |
|---|---|---|
| Invitations, reset, onboarding APIs (Vikram) | Same answer whether or not an email has an account, including Super Admin addresses; an existing account's name and email unchanged; acceptance sets the password and revokes all sessions in the same transaction; a disabled or anonymised account cannot accept | Integration, including two tenants |
| Email worker (Surya) | Sets the hash before sending; tenant context per item | Database and integration |
| Salon, catalogue, hours, marketplace APIs (Vikram) | A branch is listed only with a city, a stylist and an active service in an active category | Integration and contract |

S3-DB-01 changes what existing fixtures may assume: active memberships in `tests/db` (mine) and `tests/integration` (Vikram's) will need `accepted_at`.

## 5. Questions for Shanmuga

| No. | Question | Proposed |
|---|---|---|
| 1 | May an owner add themself as a stylist without accepting an email invitation? | Yes |
| 2 | May the owner correct the email of a stylist who has not accepted? The design says yes, but it needs a new database permission to move the stylist to another account | No in Phase 3: deactivate and invite again |
| 3 | After a stylist who had accepted is deactivated, may the owner still see their name and email? | Yes |
| 4 | Refuse two services, or two branches, with the same name in one business? | Services yes, branches yes |
| 5 | What makes a new salon a duplicate for the Super Admin? Nothing in the database prevents two with one name | Allow same names; refuse only an owner email that already owns or works at a business |
| 6 | May the Super Admin replace a salon's owner after acceptance? | Not in Phase 3; only before acceptance |
| 7 | Email provider and sender domain (still undecided) | Needed before the Phase 3 exit check; development can use a local test sender |
