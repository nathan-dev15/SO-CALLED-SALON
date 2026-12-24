# WhatsApp booking: can customers book through WhatsApp, with or without AI?

Written by Nisha (Business Analyst and Research) for Shanmuga, through Arjun. Date: 2026-12-24 (all sources below were read on this date). Status: draft for decision. Nothing here is needed for launch on 2026-12-25 and nothing in the launch must change. This is research, not legal advice. Short on time: read sections 1 and 7; the rest is the evidence behind them.

## 1. Decision and answer

**Decision for the Product Owner:** should we let customers book (and be reminded) through WhatsApp, with or without AI, and what do we build first?

**Answer.** Yes, it is feasible, and I found nothing that blocks it. Customers can book through WhatsApp in two ways: a scripted booking form inside WhatsApp (called a Flow, no AI), or a chat with an AI assistant. The form is the safer way. The AI assistant is possible but is the weakest first choice: it takes the longest to build (about 15 working weeks, my estimate), carries the most security risk, and Meta's rule on AI gives Meta discretion we cannot predict. WhatsApp message fees are small: at 2,000 bookings a month they come to about ₹600 to ₹2,400 including GST, before any provider fee. AI token cost is smaller than the message fees if we use a small model. Meta's own AI agent costs roughly 30 to 40 times more per message. **Build first: confirmations and reminders on WhatsApp (Option D, about 4 to 5 weeks), then booking by Flow (Option B, about 10 weeks in all, so about 5 to 6 more once D exists).** Hold the AI options until real data shows customers need free text.

Terms used below.

| Term | Plain meaning |
|---|---|
| Template message | Pre-approved text we may send at any time to a customer who has agreed to hear from us. Three kinds: marketing, utility (booking confirmations, reminders), authentication (codes). |
| Service message, service window | A free-form reply. Allowed only in the 24 hours after the customer last wrote to us. |
| Flow | Meta's built-in form inside WhatsApp (pick service, day, time, confirm). No AI. |
| Webhook | A web address of ours that Meta calls when a customer writes to us. |
| Provider (BSP) | A company that resells WhatsApp access and tools. Optional. |
| Tech Provider | Our platform holds the Meta app and signs salons up with their own numbers. |

## 2. Evidence

VERIFIED means read on an official Meta or Anthropic page. UNVERIFIED means a blog, vendor or news page, an inference, or a page I could not read. Base for Meta developer pages: `https://developers.facebook.com/documentation/business-messaging/whatsapp/` (written "WA/" below).

| # | Fact | Source address | Status |
|---|---|---|---|
| 1 | Since 2025-07-01 Meta charges per delivered business-to-customer message. Customer-to-business messages are free. | WA/pricing.md | VERIFIED |
| 2 | Free-form replies only inside the 24-hour window after the customer's last message. Outside it only approved templates. Messaging people first needs their opt-in. | WA/pricing.md, WA/messages/send-messages.md, WA/getting-opt-in.md | VERIFIED |
| 3 | From 2026-10-01 the first 1,000 service messages a month per business phone number are free; later ones are charged. Without a payment method, messages after the free 1,000 are not delivered. | WA/pricing.md | VERIFIED |
| 4 | Utility messages sent inside an open window were free until 2026-09-30 and are charged from 2026-10-01. Some blogs still say free. | WA/pricing.md | VERIFIED |
| 5 | India rates per delivered message, in rupees: marketing 0.8631, utility 0.115, authentication 0.115, service 0.115. No volume discount on marketing or service; utility discounts start only above 25 million messages a month. Meta says India's INR rates do not change on 2027-01-01. | Meta's own pricing page data: `https://whatsappbusiness.com/wp-json/wab/v1/pricing?market=IN&currency=INR&category=Utility` (same with Marketing, Authentication, Service); WA/pricing.md | VERIFIED. The rate-card CSV and PDF files could not be opened (the text shows link names, not addresses). Blogs and one vendor page give the same numbers. |
| 6 | Tax: Meta's pricing page says nothing about GST. Vendors say the rates are before 18% GST. | `https://www.interakt.shop/whatsapp-business-api/whatsapp-business-api-pricing/`, `https://whautomate.com/whatsapp-business-api-india` | UNVERIFIED. I assume 18% on top. |
| 7 | "Eligible" means solution providers and directly integrated businesses whose Sold-To country in Meta Billing Hub is India. They must move every messaging account to INR by 2026-12-31. From 2027-01-01 Meta no longer delivers messages from their non-INR accounts. Currency is picked when the account is created and cannot be changed. | WA/pricing.md | VERIFIED. Whether our new account counts as eligible: UNVERIFIED (Meta's help article could not be read). Safe action: choose INR when creating it. |
| 8 | Template review is automatic plus manual and takes up to 24 hours. Meta's own utility example is a "reservation confirmation", and "confirm, update or cancel a transaction" is a utility use. Reminders are not named; Meta decides the category and may re-label. | WA/templates/template-review.md, WA/templates/template-categorization.md, WA/templates/utility-templates/utility-templates.md | VERIFIED (confirmations). UNVERIFIED (reminders count as utility). |
| 9 | A new account may message 250 different customers per rolling 24 hours outside a service window. Business verification (or good-quality sending) lifts it to 2,000, then higher automatically. The limit is shared by all numbers in the account. | WA/messaging-limits.md | VERIFIED |
| 10 | Phone number: must be ours, able to get an SMS or voice call, with country code. A number already on WhatsApp must be deleted first. A salon's WhatsApp Business app number can stay in the app through "coexistence" (app version 2.24.17 or later, 20 messages per second cap). Display name is set at registration and checked against Meta's guidelines when the limit rises; it can be rejected. | WA/business-phone-numbers/phone-numbers.md, WA/display-names.md, WA/embedded-signup/onboarding-business-app-users.md | VERIFIED. How long display-name approval takes: UNVERIFIED. |
| 11 | Tech Provider route: verify our business, pass App Review (two videos, two advanced permissions). Tech Providers have no credit line, so each salon adds its own payment method and Meta bills the salon. At first only 10 new salon accounts per 7 days; 200 after verification. | WA/solution-providers/get-started-for-tech-providers.md, WA/solution-providers/overview.md, WA/embedded-signup/overview.md | VERIFIED. How long verification and review take: UNVERIFIED. |
| 12 | Business verification: documents needed in India and time taken. | `https://www.facebook.com/business/help/2058515294227817` (page text not readable) | UNVERIFIED |
| 13 | Meta signs each webhook call (`X-Hub-Signature-256`). Failed deliveries are retried for up to 7 days, so duplicates must be dropped. | WA/webhooks/create-webhook-endpoint.md | VERIFIED |
| 14 | Flows: Meta publishes a "Book an Appointment" Flow template and a sample endpoint. Flow data is encrypted (we upload a public key) and signed. Our endpoint must answer within 10 seconds (aim for under 1 second); a slow endpoint gets the Flow limited to 10 messages an hour, then blocked. A Meta blog of 2024-02-27 describes the same template (seen only in a search result). | WA/flows/guides/implementingyourflowendpoint.md, WA/flows/guides/healthmonitoring.md, WA/flows/reference/error-codes.md | VERIFIED |
| 15 | No separate fee for Flows appears on the pricing page. A Flow travels inside a message, so I infer it is priced as that message. | WA/pricing.md | UNVERIFIED (inference) |
| 16 | Meta Business Agent (Meta's AI agent on our number, a message type since 2026-07-01): $2.00 per million tokens, usually 20,000 to 25,000 tokens per message, so about 4 to 5 US cents (about ₹3.7 to ₹4.6) per message. No free tier, no volume discount, charged even in free-entry windows. | WA/pricing.md | VERIFIED |
| 17 | The agent can call our own APIs through "connectors" (one API key or one OAuth client credential per connector, or none). Meta lists "Scheduling: appointment booking, availability" as an example. Whether it can pass each customer's identity to our API: not stated. | `https://developers.facebook.com/documentation/meta-business-agent/capabilities`, `.../reference/configure/connectors` | VERIFIED (what the docs say). Per-customer identity: UNVERIFIED. |
| 18 | Availability in India: docs require "an eligible country" and list none. Indian press of 2026-07-07 says it was announced for India with a waitlist and can book appointments. | `https://developers.facebook.com/documentation/meta-business-agent/overview`, `https://www.fonearena.com/blog/486979/whatsapp-meta-business-agent-india-24-7-customer-interactions.html` | UNVERIFIED for us. Check with Meta's Eligibility call. |
| 19 | Meta's terms, section 4.7 "AI Providers" (modified 2026-09-23): providers of AI technology may not use the platform to offer that AI when it is the primary function, as Meta decides in its sole discretion. A business may use an AI provider as its supplier, but may not let WhatsApp data train, improve or build any AI model, except fine-tuning a model for its own exclusive use. Nothing in the terms speaks to a business using AI to serve its own customers. | `https://www.facebook.com/legal/Meta-Terms-for-WhatsApp-Business-Platform` | VERIFIED, with a limit: the page only opened through a summarising reader (two reads agreed), so I could not copy the exact words. A lawyer must read the original. |
| 20 | Meta's pricing page says a service message "can be powered by a 3rd-party AI solution or people". | WA/pricing.md | VERIFIED |
| 21 | Meta's business policy (updated 2026-01-01): automation is allowed in the service window if people can reach a human by a "prompt, clear, and direct" route. Opt-in is needed before messaging. | `https://whatsappbusiness.com/policy/` | VERIFIED |
| 22 | AI model prices per million tokens: Haiku 5.5 $0.10 in, $0.50 out (prompts up to 100,000 tokens); Sonnet 5.5 $2 in, $10 out. Any other supplier could be used. | `https://platform.claude.com/docs/en/about-claude/pricing` | VERIFIED |
| 23 | Exchange rate: about ₹92.42 per US dollar on 2026-12-21. I use ₹92.5. | Deccan Herald report, found by search | UNVERIFIED (news) |
| 24 | Provider fees: one vendor publishes ₹2,499 and ₹4,999 a month, before GST, with 0% markup on Meta's rates. Others do not publish. | `https://whautomate.com/whatsapp-business-api-india` | UNVERIFIED (vendor claim, not a quote) |
| 25 | India's data protection Rules were notified on 2025-11-13. Notice, consent, security and erasure duties apply from 2027-05-13. | `https://www.barandbench.com/law-firms/view-point/meity-notifies-final-digital-personal-data-protection-rules-2025` | UNVERIFIED (secondary source; the Gazette was not read) |

## 3. Four options

Effort is **my estimate**, in working weeks for one developer, not counting Meta's waiting time, legal review or the security review. How I got it: I listed the work packages below in days, added them up for each option, and added 30% for tests and review (our rules need success, 401, 403 and other-customer tests for every new route). A developer on the team should check the days before we commit.

| Work package | Days | In options |
|---|---|---|
| P1 Meta set-up: app, number, templates | 2 | all |
| P2 Opt-in records, web checkbox, STOP handling, erasure | 4 | all |
| P3 WhatsApp outbox, sending worker, three templates in India time | 6 | all |
| P4 Reminder job (none exists today) | 3 | all |
| P5 Webhook receiver: signature, duplicate check, queue | 3 | A, B, C |
| P6 Link a phone number to an account, on the web and in chat | 5 | A, B, C |
| P7 Chat state, and a layer that calls the existing booking functions | 6 | A, B, C |
| P8 Flow screens and encrypted data endpoint | 6 | B, C |
| P9 Small AI helper (reads free text, never books), guard rails, tests | 8 | C |
| P10 AI assistant with booking tools, memory, defences against trick messages, human hand-off, test chats in English and Tamil | 25 | A |
| P11 Abuse limits, on/off switch, runbook | 2 for D, 3 for the rest | all |

Totals before the 30%: D 17 days, B 38, C 46, A 57. With 30%: D 22 days, B 49, C 60, A 74 (5 days a week).

| Option | What the customer sees | Effort (my estimate) | Meta fees a month at 2,000 bookings (section 4) | Main risks | Needs from the Product Owner |
|---|---|---|---|---|---|
| **A** Free-form AI assistant that books | Writes "haircut tomorrow evening near Adyar"; the assistant finds slots and books. | 14 to 20 weeks | ₹2,388, plus AI ₹1,230 (small model) | The AI books the wrong thing; trick messages ("ignore your rules"); Meta's AI rule is discretionary (item 19); needs a lawyer's sign-off; many test chats; Tamil quality unknown. | Lawyer sign-off on Meta's terms and the AI supplier's data terms; AI budget; languages; who handles complaints. |
| **B** Scripted booking with Flows and buttons, no AI | Taps "Book", fills a form (salon, service, day, time), taps confirm. | 9 to 12 weeks | ₹1,303 | Phone-to-account link friction; Flow endpoint must answer fast; customers who type free text get a menu. | Pilot salons; platform number or salon numbers (who pays Meta); template wording. |
| **C** Flow plus a small AI helper | Writes free text; the helper fills the form; the customer taps confirm. The AI never books. | 11 to 14 weeks | ₹1,574, plus AI ₹104 (small model) | As B, plus the item 19 question (lower, because the AI only reads); a wrong guess is caught on the confirm screen. | As B, plus languages. |
| **D** Confirmations and reminders only, plus the existing share link | Books on the website as today; gets a WhatsApp confirmation and a reminder. | 4 to 5 weeks | ₹624 | Reminders may be re-labelled marketing (7.5 times the price); wrong or recycled numbers; opt-in must be clean. | Company details for Meta, GSTIN, payment card, a new dedicated phone number, approve three template texts and the privacy notice. |

Two more ways, not researched in depth: a plain "chat with the salon" link that opens the salon's own WhatsApp (needs no build, but staff book by hand and our calendar is bypassed, so double bookings); and A with Meta's own agent instead of our AI (no AI code, but about ₹3.7 to ₹4.6 per message, availability in India unconfirmed, and its connector uses one business-wide key, which does not fit our per-customer security, items 17 and 18). The existing "Share on WhatsApp" link is a `wa.me/?text=` link on branch `origin/feat/P8-marketing-home` (commit `84721a4`, not merged when I read it); it needs no Meta account and has no fee.

## 4. Cost model (rupees a month)

**Formula.** Billable messages = (service messages minus 1,000 free) + utility messages. Meta fee = billable messages x ₹0.115. GST = 18% of the fee. Worked example, Option B at 2,000 bookings: service 4 x 2,000 = 8,000, minus 1,000 free = 7,000; utility 1.3 x 2,000 = 2,600; (7,000 + 2,600) x 0.115 = ₹1,104.00; GST ₹198.72; total ₹1,302.72. Option D at 2,000: 2.3 x 2,000 = 4,600 x 0.115 = ₹529.00; GST ₹95.22; total ₹624.22.

**Inputs.** Verified: rates (item 5), 1,000 free per number (3), model prices (22). **Guesses** (ESTIMATE): messages we send per booking: D 2.3 utility (1 confirmation, 1 reminder, 0.3 change notices); B 4 service + 1.3 utility; C 5 service + 1.3 utility; A 8 service + 1.3 utility. AI tokens per booking: A 40,000 in and 1,500 out; C 3,000 in and 200 out; both x 1.4 for chats that are abandoned. GST 18% (item 6). ₹92.5 per US dollar (item 23). All bookings use WhatsApp (an upper bound). One platform number. Reminders count as utility.

| Option | 500 bookings | 2,000 bookings | 10,000 bookings |
|---|---|---|---|
| D Meta fees incl. GST | ₹156 | ₹624 | ₹3,121 |
| B Meta fees incl. GST | ₹224 | ₹1,303 | ₹7,056 |
| C Meta fees incl. GST | ₹292 | ₹1,574 | ₹8,413 |
| A Meta fees incl. GST | ₹495 | ₹2,388 | ₹12,484 |
| C AI tokens, small model (Haiku 5.5) | ₹26 | ₹104 | ₹518 |
| C AI tokens, mid model (Sonnet 5.5) | ₹518 | ₹2,072 | ₹10,360 |
| A AI tokens, small model | ₹308 | ₹1,230 | ₹6,151 |
| A AI tokens, mid model | ₹6,151 | ₹24,605 | ₹123,025 |
| A with Meta's agent (8 messages x 25,000 tokens x $2 per million = $0.40, about ₹37 a booking), before tax, replaces the service fee and our AI | ₹18,500 | ₹74,000 | ₹370,000 |

AI per booking, small model, Option A: (40,000 x 1.4 = 56,000 in) x $0.10 / 1,000,000 = $0.0056; (1,500 x 1.4 = 2,100 out) x $0.50 / 1,000,000 = $0.00105; total $0.00665 = ₹0.615; x 2,000 = ₹1,230.

**Provider fee (optional).** Going direct to Meta has no provider fee, and Meta's pricing page lists no platform fee (item 1). If we use a provider: one vendor's public plans are ₹2,499 or ₹4,999 a month before GST, so ₹2,949 or ₹5,899 with GST. That is more than the Meta fees at 2,000 bookings or fewer. Other providers: not known.

**What moves the numbers.** (1) If Meta labels the reminders (one per booking) as marketing at ₹0.8631 each, Option D at 2,000 bookings becomes about ₹2,390, not ₹624. (2) With one number per salon (Tech Provider route), each number has its own 1,000 free service messages: Option B at 2,000 bookings across 40 salons would be about ₹353. But Meta then bills each salon, not us, so the Product Owner must decide who pays. (3) Without GST every Meta figure is about 15% lower. (4) The 250-customer daily limit (item 9) is tight at 10,000 bookings a month (about 333 customers a day), so business verification is needed early.

## 5. Integration map: what a WhatsApp channel touches

Today's facts are from the code at this branch's tree (read only). Database head here is migration 0019.

| Area | What exists today | What a WhatsApp channel needs |
|---|---|---|
| Booking routes | Five booking POST routes (`backend/app/modules/booking/router.py:57-150`) all require a signed-in customer (`:37`). The rules live in `backend/app/modules/booking/service.py`: availability `:88`, hold `:178`, confirm `:404`, release `:653`, cancel `:679`. | A new webhook route that calls the same service functions as the customer database role, never a copy of the rules, and never a role that skips row-level security (CLAUDE.md). A webhook has no customer session, which breaks the principle "caller built from the session record, never from the request" (`backend/app/modules/identity/principal.py:9`). That needs a deliberate, reviewed exception. |
| Customer identity | `phone` is free text, up to 30 characters, not unique, not verified, no format check (`backend/app/db/models/identity.py:47`, `backend/migrations/versions/0002_identity_audit_outbox.py:31,39`). Sign-up needs an email and a 12-character password (`backend/app/modules/customer/schemas.py:16-19`). Email may be empty in the model (`identity.py:45`), used today for closed accounts. | A verified, cleaned-up (international format), unique phone number per account. A link step that proves the WhatsApp number and the web account are one person (for example a code shown on the signed-in web page and sent from the phone). A decision on customers who have no email. |
| Sessions | One hour long, at most 5 per account (`backend/app/modules/identity/service.py:40-41`). | Do not open a session per message. Call the service layer with the linked customer's id. |
| The 2-minute hold | Fixed 120 seconds (`backend/app/modules/booking/repository.py:37,322`). A new hold cancels the customer's old one (`service.py:320`). A repeat with the same request id returns the stored hold, even one that has expired but not yet been cleaned (`service.py:214-228`). | In chat people reply after minutes. So take the hold only when the customer taps the final "Confirm", and confirm in the same server step, a few seconds apart. If the slot went meanwhile, answer "that time was just taken, here are others". Make the request id from Meta's message id, so a redelivered webhook never books twice. |
| Rules a bot must explain | Cancel or change only until 2 hours before start (`service.py:41-44`). Bookable 60 days ahead (`service.py:76-81`). No online payment today (`docs/sprints/sprint-08/MARKETING_SITE_PLAN.md:14`). | Same texts in chat as on the web. |
| Limits | Per account: availability 60 a minute, hold 10 a minute, confirm and cancel 20 a minute (`backend/app/core/rate_limit.py:51-53`). The per-address limit is skipped when no trusted address arrives (`rate_limit.py:56`, `backend/app/core/caller.py`); Meta calls us directly, not through the web app. | Limits per sending number and for the whole channel, an AI cost cap, and a kill switch. |
| Messages out | Email only: a queue table written in the same transaction as the booking (`backend/app/db/models/messaging.py:17-82`, `backend/app/db/outbox.py:34`, `backend/app/modules/booking/service.py:529`), sent by `backend/app/jobs/email_worker.py`. No reminders exist (`docs/REQUIREMENTS.md:355`). Email shows the time as raw UTC (`docs/EMAIL_GO_LIVE.md` section 2.3). | A matching WhatsApp queue and worker, templates that show India time, and a reminder job. A failed message must never undo a booking and is retried (`docs/REQUIREMENTS.md:361`). |
| On/off switch | `BOOKING_ENABLED` hides web pages only; the API has no such switch (`docs/RELEASE_CONFIG.md:163-165`). | Its own backend switch, off by default. |
| Account closure | Closing an account blanks the phone (`backend/app/modules/account/repository.py:48`). | Also delete the phone link, consent records, chat state and logs. |
| New database objects (after 0019) | none | Tables for linked phones, consent, the WhatsApp queue, chat state and received-message ids, each with row-level security and grants (Karthik, Vikram). |
| Web screens | `BOOKING_ENABLED` gates booking pages. | Opt-in checkbox at booking, "Connect WhatsApp" in the profile, a "Book on WhatsApp" button. |

**Questions for Ananya and Rahul.**
1. Is a signed webhook enough to act as a customer? Numbers are recycled and SIMs are swapped. Meta offers an optional "identity change check": a hash we store and send back, and Meta refuses to deliver if the customer's identity changed (`WA/business-phone-numbers/phone-numbers.md`, VERIFIED). Should cancelling need a fresh code?
2. Webhook: check the signature on the raw body in constant time, drop duplicates, answer fast, process later. Flow endpoint: where is the private key kept, and who rotates it (one key per account)?
3. Options A and C: the AI must never choose ids, never see another customer's data, and never confirm by itself; confirmation is a button tap checked on the server. How do we test trick messages?
4. Row-level security: prove another customer's appointment id returns "not found" through this channel.
5. What personal data goes to Meta and to the AI supplier, and where is it processed?
6. Logs: no phone numbers and no message text. Retention of chat state.
7. Spam and cost attacks: holds used up on purpose, AI cost run-up, signup floods.
8. A stop word ("STOP") must switch off messages at once, including utility ones, if the customer asks.

## 6. Privacy and consent: points for a lawyer

This is not legal advice. A phone number is personal data under India's data protection law.

1. Which duties apply when. Per item 25 the main duties start 2027-05-13. We would launch before then, so build to them now. Lawyer to confirm the dates from the Gazette.
2. Consent notice: plain words, one purpose each (booking updates, reminders, any marketing later), name of the business, how to withdraw, and withdrawing as easy as agreeing. Meta's own policy also needs opt-in that names the business (item 21). Keep a record of who agreed to what, and when.
3. Who is responsible for the customer's data: we, the salon, or both? What do we promise the salon?
4. Contracts and transfers abroad: Meta, any provider, and any AI supplier handle phone numbers and messages. Check the AI supplier's terms on training and storage, because Meta's terms bar using WhatsApp data to train AI models (item 19).
5. Erasure and retention: how long we keep chat state, logs and consent proof, and what happens when the customer deletes the account.
6. Meta terms section 4.7: read the exact words. Is an AI assistant for a booking platform "the primary functionality" (item 19)? Plain-words view (not a ruling): a scripted bot or Flow involves no AI technology, so 4.7 does not seem to touch it. An AI assistant that only books salon appointments is a tool for our own service, not a general AI product, so it looks outside the target of the rule. But Meta decides in its sole discretion, so the risk of account action cannot be ruled out.
7. Whether any other Indian rule on commercial messages applies to WhatsApp templates: not known; ask.

## 7. Recommendation and plan

**Recommendation: D first, then B, and decide on AI later.** D is cheap, needs no AI, answers a gap (appointment reminders are listed as missing and still undecided, `docs/REQUIREMENTS.md:355`), and builds the parts every other option needs: Meta account, templates, consent records and the queue. B then adds booking with the least risk. A free-text assistant is a bet on a need we have not measured.

| Phase | When | What | Gate to move on |
|---|---|---|---|
| 0 | Launch week to week 2 | Decisions below. Meta business verification and an account created in INR. Lawyer review of section 6 (and evidence item 19). Measure from launch: how many customers book and how many give a phone number. | Lawyer's go; Meta account approved; template texts approved. |
| 1 | About 5 weeks | Option D, behind its own switch, with a few pilot salons. | Reminders arrive; no opt-out or wrong-number problems; fees match section 4. |
| 2 | About 6 more weeks (10 in all) | Option B (Flow booking) for pilot salons in one city. | Share of bookings made through WhatsApp; failed Flows; customers who typed free text and got stuck (the Product Owner sets the thresholds). |
| 3 | After phase 2 | Option C only if many customers type free text. Option A only after a lawyer's sign-off and a security review of the AI. | Product Owner decision. |

**Decisions the Product Owner must make.**
1. Do we proceed with D after launch? (Recommended: yes.)
2. One platform number or a number per salon? Who pays Meta: us or each salon?
3. Do we have a GSTIN and a card for Meta billing? Which company name goes to Meta for verification?
4. A new dedicated phone number for WhatsApp (not a personal one).
5. Direct to Meta or through a provider (provider fee, section 4)?
6. Languages for messages and Flows: English only, or Tamil too? Today's requirement says notifications are in English (`docs/REQUIREMENTS.md:362`).
7. Opt-in wording and who owns the privacy notice (legal).
8. Pilot salons and cities.
9. Whether AI is wanted at all, and the budget and risk we accept.

## 8. What I could not confirm

- The exact India rate-card files (CSV, PDF). I used Meta's pricing-page data instead (item 5).
- GST on Meta's fees: whether it is added, at what rate, and who files it (items 6 and 24). Ask Meta billing or an accountant.
- Whether our new account counts as "eligible" for the INR rule, and what Meta's help article on India billing says, which I could not read (item 7).
- Business verification time and Indian documents; Tech Provider review time; display-name approval time (items 10 to 12). Check in Meta Business Suite and WhatsApp Manager when we start.
- Whether reminders are accepted as utility (item 8). Submit one template and read the category Meta assigns.
- The exact words of Meta's section 4.7 (read only through a summarising reader), and any list of countries it excepts.
- Whether Meta Business Agent is open to us in India and can pass each customer's identity to our API (items 17 and 18).
- Any provider's real fee for our volume; Flows pricing in practice (item 15); Flow language support.
- The Gazette text and dates of the data protection Rules (item 25).
- The exchange rate on the day we pay (item 23).
