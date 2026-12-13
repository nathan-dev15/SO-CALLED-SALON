# Sprint 3 preparation: invitation and password reset email

**Author:** Surya. **Date:** 2026-12-14. **Status:** proposal for Arjun. Documents only: no code changed, no tests run.

Based on [BACKEND_API_DESIGN.md](../../BACKEND_API_DESIGN.md) (4.4, 8, 9, 14), [DATABASE_DESIGN.md](../../DATABASE_DESIGN.md) and a reading of `backend/` on `origin/development` at `f829c93`. Database findings come from reading the migrations and tests; nothing was run.

## 1. What exists and what is missing

| Need | Today | Missing |
|---|---|---|
| One-time tokens | Table `identity.one_time_tokens`: hash, expiry, `used_at`, one unused token per account, kind and membership. API inserts without a hash; worker sets hash and expiry | Code to issue, replace and consume |
| Outbox | `messaging.email_outbox` with `status`, `attempts` (maximum 5), `next_attempt_at`; `enqueue_email` in [outbox.py](../../../backend/app/db/outbox.py) | Nothing reads it |
| Worker | DB login `salon_worker` and its grants; database tests for locking and the hash update | `app/jobs/` does not exist |
| Sending | Nothing | `app/integrations/`, templates, sender, settings |
| Token helpers | `new_token`, `hash_token` in [security.py](../../../backend/app/core/security.py) (256 bits, SHA-256) | None |
| Endpoints | Sign-in, sign-out, session only | `forgot`, `reset`, `invitations/accept`, admin create salon and resend, invite on stylist create |
| Session revocation | One session, or surplus sessions | Revoke all sessions of an account |
| Rate limits | Limiter and sign-in limits in [rate_limit.py](../../../backend/app/core/rate_limit.py) | Forgot, reset, accept and invitation limits |
| Settings | `WORKER_DATABASE_URL` is used by the bootstrap only | Web base URL, sender address, provider settings |

### Blockers: the grants do not allow onboarding

From migrations 0002 to 0004; a new migration is needed (Karthik).

| ID | Problem | Effect |
|---|---|---|
| B1 | Only `salon_tenant` may insert `salon.memberships`, and only invited stylists. `salon_platform` has `SELECT` only | The Super Admin cannot create an owner |
| B2 | `salon_auth` sees only `active` memberships and cannot update any | Accept cannot activate an invited membership. `salon_tenant` could activate a stylist, never an owner |

Proposed: `salon_platform` may insert `role='owner', status='invited'`; `salon_auth` may read invited memberships and change `invited` to `active`, nothing else.

Not a blocker: `salon_platform` cannot insert tokens, but the admin connection can switch to `salon_auth`, which can insert the account, token and outbox row.

## 2. Flows

### Issue (API, one transaction)

1. Lock on the account (`advisory_lock`), so two requests cannot collide on the unused-token index.
2. Delete any unused token of the same account, kind and membership, expired ones included (its outbox row is deleted by cascade).
3. Insert the token row without a hash, then `enqueue_email` with `event_id` = token id.

The API never sees the raw token or builds a link.

### Worker

1. Claim one due `pending` row with `FOR UPDATE SKIP LOCKED`, setting the tenant context of that row (none for a reset).
2. In that transaction: new token, store hash and expiry, add one attempt, move `next_attempt_at` forward; commit. The link is valid before it leaves.
3. Send outside any transaction.
4. Mark `sent`. On error keep `pending` with backoff (proposed 1, 5, 15, 60 minutes); after the fifth attempt, or a permanent refusal, mark `failed`.

| Case | Behaviour |
|---|---|
| Token used or replaced, recipient disabled or anonymised | `skipped` |
| Worker dies after the provider accepted | Sent again. The new token replaces the hash, so **only the newest email's link works** |
| Provider idempotency key | Use row id **plus attempt number**. Row id alone (M9) is wrong for link mails: a provider would reject or ignore the retry and leave the user with a dead link. Plain SMTP has no such key |
| Row left at 5 attempts by a crash | Mark `failed`; never add a sixth (the database refuses it) |
| Logs | Row id, kind, attempt, result. Never address, token, link or body |

### Lifetime, resend, limits

Lifetime starts when the worker sends. Values are those of the approved design.

| Kind | Lifetime | Resend | Limit |
|---|---|---|---|
| Password reset | 30 min | Call `forgot` again | 3 per hour per email, 10 per hour per IP |
| Owner invitation | 72 h | `POST /api/v1/admin/tenants/{id}/invite`; 409 once accepted | 20 per hour per tenant |
| Stylist invitation | 72 h | `PATCH /partner/stylists` with a changed email. No resend for an unchanged address exists | 20 per hour per tenant |
| Reset, accept (consume) | n/a | n/a | 10 per hour per IP |

- A new link ends the old one as soon as it is requested.
- `forgot` always answers 202. Queue nothing for an unknown, disabled, anonymised, still invited or Super Admin account. The Super Admin check must come first: the database refuses that insert, which would become a 500.
- Per-IP limits work only when the web app sends the BFF key and client IP, so these calls must be server actions.

### Consume

One transaction: the conditional update on `used_at`, set the password, mark the account verified (and active for an invitation), activate the membership (accept only), revoke all sessions, write an audit event. A 409 (already active at another salon) rolls back, so the link stays usable. Two parallel uses: exactly one succeeds. Accept also refuses (422) a membership that is no longer `invited`.

## 3. Answers to the frontend preparation

[FRONTEND_PREP.md](https://github.com/nathan-dev15/SoCalledSalon/blob/docs/S3-prep-frontend/docs/sprints/sprint-03/FRONTEND_PREP.md) (branch `docs/S3-prep-frontend`), section 5.

**A1, link format: agreed as proposed.**

| Item | Answer |
|---|---|
| Invitation | `<WEB_BASE_URL>/invitation/accept#token=<token>` (owner and stylist alike) |
| Reset | `<WEB_BASE_URL>/password/reset#token=<token>` |
| Token | 43 characters, `A-Z a-z 0-9 - _`. No email, role or other parameter |
| Reading it | A fragment never reaches the server: a small client component reads it, removes it with `history.replaceState` and passes it to the server action |
| Using it | Only on submit, never on page load, so mail scanners cannot spend it. Missing or malformed token: show "invalid link" without calling the API |
| `WEB_BASE_URL` | Worker setting; `https` outside development; never taken from a request |

Additions to the F2 table: accept can also return 429. A bad or expired link and a refused password are both 422, so I propose error code `invalid_link` for the link and `validation_error` for the password.

**Related points.** Q4: see sections 4 and 6; testers can read the link from the development mail folder. Q3 (owner email typo): changing to an unused address is possible with today's account grants; an address that already has an account needs another membership grant (the same applies to a stylist email change). A2 (`owner_status`): the data is readable by `salon_platform`.

## 4. Local development without a provider

| Choice | Proposal |
|---|---|
| Interface | `EmailSender.send(message)`; tests use a fake |
| `EMAIL_SENDER=file` | Writes each message to `backend/.mail/` (to be added to `.gitignore`). Refused unless `APP_ENV` is `development` or `test`. The console shows the file name only, never the link |
| `EMAIL_SENDER=smtp` | Standard library `smtplib`; no new package. Works with most providers and with a local catcher such as Mailpit (optional, free) |
| Settings | `EMAIL_SENDER`, `EMAIL_FROM`, `WEB_BASE_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `WORKER_DATABASE_URL`. The worker refuses to start if a needed one is missing |
| Run | `python -m app.jobs.email_worker`, polling every 5 s (proposed) |

## 5. Proposed tasks

All tasks: tests written and passing, no token, password or address in logs.

| ID | Task | Owner | Depends on | Acceptance criteria | Tests |
|---|---|---|---|---|---|
| EM-01 | Migration for B1, B2 | Karthik | none | The two roles can do exactly what section 1 proposes; upgrade and downgrade work | DB: allowed cases, refused cases (other role, other status, platform admin account) |
| EM-02 | Sender interface, file and SMTP senders, two templates | Surya | Q2 for the sender name | Link format as A1; salon name in the invitation; file sender refused in production | Unit: rendered link and text, escaping, header injection in names, settings errors, SMTP timeout |
| EM-03 | Outbox worker | Surya | EM-02 | Section 2 worker rules | Integration: success, retry, fifth failure, skipped, two workers, crash after send, database down; only the newest link works |
| EM-04 | Token issue and consume, `forgot`, `reset`, revoke all, limits | Vikram | none | Section 2; same answer for any address; 30 min expiry | Unit and integration: unknown, invited, Super Admin, expired, reused, replaced, parallel use and parallel forgot, 429 |
| EM-05 | `invitations/accept`, issue and resend for owner and stylist | Vikram | EM-01, EM-04; tenant and stylist endpoints | Activates the right membership only; 409 keeps the link; resend ends the old link; duplicate create sends one mail | Integration: owner, stylist, expired, reused, other tenant, already active, deactivated while invited, parallel accept, invitation limit |
| EM-06 | Real provider configuration and one delivery check | Surya | Q1, Q2, EM-03 | A real message arrives and passes SPF and DKIM; secrets only in the environment | Manual, recorded |

Booking emails, email verification and the token clean-up job stay in Phase 4. `backend/app/modules/` is Vikram's, so EM-04 and EM-05 are listed for him; I supply the sender and worker.

## 6. Questions for the Product Owner

| No. | Question | Recommendation |
|---|---|---|
| Q1 | Which email provider (design Q10)? Any paid plan needs your approval | Build on SMTP and the file sender now; start on a free tier |
| Q2 | Do you own a domain, and what sender address and name? Real delivery normally needs a verified domain (cost not checked) | `no-reply@<your domain>` |
| Q3 | Until a provider exists, is reading links from the development mail folder enough for testers? It does not serve remote testers (UAT) | Yes for Sprint 3 |
| Q4 | A still-invited person who uses "Forgot password" gets no email. Accept that? They need the invitation resent | Yes |
| Q5 | An expired stylist invitation cannot be resent without changing the address. Add a resend action for owners? Needs a frontend button | Yes |
| Q6 | A failed delivery is visible only in logs. Is resend enough for release 1? | Yes |
| Q7 | The worker is a second, always running process. To include when hosting is chosen (design Q11) | Note only |

### Provider options

Looked up 2026-12-14, in USD, excluding tax. Confirm before choosing.

| Option | Free | Paid | Note |
|---|---|---|---|
| [Resend](https://resend.com/pricing) | 3,000 a month, 100 a day | 20 a month for 50,000 | Idempotency keys kept 24 h |
| [Brevo](https://help.brevo.com/hc/en-us/articles/208589409) | 300 a day | About 9 a month (**not confirmed**: from a search summary, the pricing page did not load) | SMTP included |
| [Amazon SES](https://aws.amazon.com/ses/pricing/) | Credits for new AWS accounts only | 0.10 per 1,000 without a plan | Cheapest by volume; more setup |
| [Postmark](https://postmarkapp.com/pricing) | 100 a month | 15 a month from 10,000 | Free tier suits testing only |
| Existing Google Workspace mailbox | Part of the subscription (**price not checked**) | n/a | [2,000 messages a day](https://knowledge.workspace.google.com/admin/gmail/gmail-sending-limits-in-google-workspace); a personal Gmail account's limit was not checked |

Invitation and reset volume will be small; Phase 4 booking emails could pass 100 a day. A provider receives names and email addresses; legal duties in India are still unchecked (business rule 14).
