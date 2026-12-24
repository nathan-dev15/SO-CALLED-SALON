# Mobile store compliance and India's data protection law

**The decision this supports:** what must SO-CALLED SALON prepare, and who must prepare it, before Apple and Google will accept our mobile app, and what does Indian law require of that app?

**Written:** 2026-12-24 · Nisha (Business Analyst and Research) · for the Product Owner, through Arjun
**App this is about:** the React Native app planned in `docs/MOBILE_PLAN.md` (branch `docs/P9-mobile-plan`) — Android and iOS, a customer side and a salon-owner side, submission to both stores planned for **2 April 2027**
**Every outside page in this document was read on 2026-12-24 (IST).**

---

## How to read this document

Four labels are used, and they are not the same thing:

- **VERIFIED** — I read it on the official page of the company or the government that makes the rule, and the address and date are given.
- **ESTIMATE** — my own working-out from a verified fact. The reasoning is shown so it can be checked.
- **ASSUMPTION** — something I took for granted about our own product or plans.
- **UNVERIFIED** — I could not confirm it. Each one says how to settle it.

A term is explained the first time it appears.

**This is not legal advice.** I have read the law and quoted it. I am not a lawyer and the team does not have one. Section 4 marks the four places where one is genuinely needed.

---

## 1. The short answer

Neither store will accept this app until we have written things we do not have today. The single
biggest gap is that **SO-CALLED SALON has no privacy policy page at all** — there is no privacy
policy, and no terms page, anywhere in the web app (searched `frontend/apps/web` on 2026-12-24: no
file mentions a privacy policy, and `app/sitemap.ts` lists no legal page). Both stores require a
working, public privacy policy address before the first submission, and Apple additionally requires
the same link to appear inside the app. That one document is on the critical path for both stores.

The good news is that our account-deletion work is already done and, as far as I can tell, already
satisfies both stores. `DELETE /api/v1/account` asks for the person's password, cancels their future
bookings, then erases their name, e-mail address, phone number, sign-in credentials and one-time
tokens and signs them out everywhere
(`backend/app/modules/account/router.py:24-64`, `backend/app/modules/account/service.py:30-160`,
`backend/app/modules/account/repository.py:40-64`). Apple asks for a deletion path that starts in the
app and removes the account record and personal data; this does that. Google additionally asks for a
**web address** where someone who has already uninstalled the app can ask for the same thing, and we
do not have a page that is clearly that.

On Indian law the position is more comfortable than it looks, and the dates matter. The Digital
Personal Data Protection Act, 2023 was passed in 2023 but almost none of it was switched on until
November 2025, and the duties that bite a booking app — the privacy notice, consent, the rights of
the person whose data it is, children's data, and naming a contact for complaints — **come into force
eighteen months after 14 November 2025, which is about 14 May 2027**. That is roughly six weeks
*after* the planned store submission. So on submission day these duties will probably still not be
law. They will become law weeks later, while the app is live. The sensible conclusion is to build
them in from the start rather than retrofit them in mid-2027.

One duty does need a real decision rather than a document. Under Indian law a "child" is anyone under
**eighteen**, and processing a child's personal data needs verifiable consent from a parent. A salon
is not on the list of businesses the Rules exempt. Either we keep under-18s off the app, or we build
parental consent. That choice belongs to the Product Owner and should be checked by a lawyer.

---

## 2. Apple's App Store

### 2.1 The App Privacy questionnaire

**VERIFIED.** Apple requires every app to answer a privacy questionnaire in App Store Connect, and the
answers are shown on the store page as a "privacy label". Apple's page says plainly: *"This
information is required to submit new apps and app updates to the App Store."* Apple also requires us
to answer for our third-party partners — any outside software kit we bundle counts as ours.
Source: https://developer.apple.com/app-store/app-privacy-details/ (read 2026-12-24).

The questionnaire asks, for each kind of data: do you collect it, is it **linked to the person's
identity**, is it used for **tracking**, and what for. Apple's own words for "linked" are data tied
*"to the user's identity (via their account, device, or other details)"*, and Apple says information
that privacy laws call personal data is considered linked. Everything our app collects sits behind a
sign-in and is attached to an account, so **everything we declare is "Data Linked to You"**. Same
source.

"Tracking" has a narrow meaning at Apple: joining our data about a person with outside data for
targeted advertising, or handing data to a data broker. We do neither, so the answer to the tracking
question is no, and we do not need Apple's tracking-permission prompt. Same source.

Here is what I believe we would declare. The data types and category names below are Apple's exact
ones, taken from the page above (VERIFIED). Which of them our app falls into is my own working-out
(ESTIMATE), because Apple's list has no type called "booking history" and we have to choose the
closest honest fit.

| Apple category | Apple data type | Do we collect it? | Why | Purpose to declare |
|---|---|---|---|---|
| Contact Info | **Name** | Yes | Customers and salon owners give a name at sign-up | App Functionality |
| Contact Info | **Email Address** | Yes | It is the sign-in identifier and gets verification and booking mail | App Functionality |
| Contact Info | **Phone Number** | Yes | Stored on the person's profile | App Functionality |
| Identifiers | **User ID** | Yes | Every account has an internal identifier | App Functionality |
| Purchases | **Purchase History** | Probably yes | The app shows service prices and an appointment total (`backend/app/modules/account/service.py:36-52` passes a booking `total`). Even though no money changes hands inside the app, a record of services booked and their price reads as transaction history | App Functionality |
| Usage Data | **Product Interaction** | Only if we add analytics | Not in version 1 | Analytics, if ever |
| Diagnostics | **Crash Data**, **Performance Data** | Only if we add a crash reporter | Not in version 1 | App Functionality |

**Purposes.** Apple's purpose list is Third-Party Advertising, Developer's Advertising or Marketing,
Analytics, Product Personalization, App Functionality, Other Purposes (VERIFIED, same source). Apple
defines App Functionality as including *authentication, enabling features, fraud prevention, security,
uptime, crash minimization, scalability, performance, or customer support*. Everything in version 1 is
App Functionality. Nothing is advertising.

**ESTIMATE, and the honest caveat on Purchase History.** Apple does not define its data types on the
public page in enough detail to settle whether an unpaid booking with a price counts as Purchase
History. Over-declaring is safe; under-declaring is a submission risk and a possible removal. My
advice is to declare it and say why in our own notes. **Whoever fills the form must read Apple's
in-console definitions on the day and record the final answers**, because the form is the record, not
this table.

**One useful detail (VERIFIED):** answers can be changed in App Store Connect at any time without
shipping an app update. So a wrong answer is fixable, but a missing form blocks submission.

### 2.2 What the privacy policy address must contain

**VERIFIED.** Two separate Apple requirements.

First, the App Privacy page lists *"Privacy Policy (Required): The URL to your publicly accessible
privacy policy."* (https://developer.apple.com/app-store/app-privacy-details/, read 2026-12-24).

Second, review guideline 5.1.1(i) requires the link both in the store metadata **and inside the app
"in an easily accessible manner"**, and sets out what the policy must say. Apple's wording, from
https://developer.apple.com/app-store/review/guidelines/ (read 2026-12-24), is that the policy must
clearly and explicitly:

- identify what data the app or service collects, how it collects it, and **all** uses of that data;
- confirm that any third party we share user data with — analytics tools, advertising networks,
  third-party software kits, and any parent or related company that will have access — will give that
  data the same or equal protection as our own policy promises;
- explain our **data retention and deletion policies**, and describe **how a person can withdraw
  consent and ask for their data to be deleted**.

Read against our plan, that means the policy cannot be a generic template. It has to name the
specific facts: that a salon owner and their stylists can see their own customers' names, phone
numbers and appointments; that cancelled appointment records stay attached to an anonymised person
after deletion; and how long logs are kept. Those are facts about our system, so the mobile team and
Arjun have to supply them and the Product Owner has to approve the wording.

**One more consent rule (VERIFIED, 5.1.1(ii)):** apps that collect user or usage data must get
consent, and must give *"an easily accessible and understandable way to withdraw consent"*. That is an
in-app screen, not only a sentence in a policy.

### 2.3 Account deletion — does our endpoint satisfy Apple?

**VERIFIED (Apple's rule).** Guideline 5.1.1(v): *"If your app supports account creation, you must
also offer account deletion within the app."* Apple's support page expands this
(https://developer.apple.com/support/offering-account-deletion-in-your-app/, read 2026-12-24):

- Deletion must **start in the app**. It may finish on a website, and if it does, the app must link
  directly to the page where the person completes it.
- Deleting must remove **the account record and the associated personal data**, not just hide it.
  Apple says *"only offering to temporarily deactivate or disable an account is insufficient"*.
  Offering deactivation as an *extra* choice is fine.
- Where the law requires us to keep some data, we must follow that law and **tell people what will
  and will not be kept**: *"If local laws or regulations require you to maintain some data, let
  people know."*
- Outside highly regulated industries, we may not make people phone, e-mail or chat with support to
  delete an account. A salon is not a highly regulated industry under guideline 5.1.1(ix), whose list
  is banking and financial services, healthcare, gambling, legal cannabis, air travel and crypto
  exchanges — so **the support-flow route is not open to us**.
- Apple's page does not state a date when this took effect.

**My reading of our endpoint: it satisfies the rule, with one condition.** This is an ESTIMATE from
reading the code, not a statement from Apple.

What the code does (VERIFIED by reading it, 2026-12-24): `DELETE /api/v1/account` for a customer,
`DELETE /api/v1/partner/account` for an owner and `DELETE /api/v1/stylist/account` for a stylist
(`backend/app/modules/account/router.py:24-64`). Each asks for the account's own password first
(`service.py:77-89`) — the person must prove it is them, and guesses are rate limited. Then future
bookings are cancelled, holds released, and the person is anonymised: name replaced with a
placeholder, e-mail set to empty, phone emptied, sign-in credentials and one-time links deleted, and
every session revoked (`service.py:30-38, 93-115`, `repository.py:40-64`). No identifier of the person
is taken as a parameter — it is always the signed-in account, so one person cannot delete another's.

Why that meets Apple's test: it is a real deletion of the account record and of the personal data, not
a deactivation, and it can be driven entirely from inside the app with no website and no support call.

**The condition.** The appointment rows themselves stay, attached to an anonymised person — the
service file says so in its own opening lines (`service.py:1-14`). That is a retention choice, and
Apple permits retention required by law provided we disclose it. So the endpoint satisfies the rule
**only if** the privacy policy and the in-app deletion screen say what is kept and why. If they are
silent, we have a disclosure gap, not a deletion gap. Section 4.8 below shows that Indian law may in
fact *require* a minimum retention, which is the justification to write down.

**What the mobile team still has to build:** a delete-account screen in both the customer and the
owner experience, with a password field, a clear statement of consequences, and a plain explanation of
what survives. The web app already has one to copy the wording from
(`frontend/apps/web/features/account/delete-account-panel.tsx`).

### 2.4 Two Apple rules worth knowing before anyone changes the sign-in design

**VERIFIED**, both from https://developer.apple.com/app-store/review/guidelines/ (read 2026-12-24).

- **Guideline 4.8.** If an app uses a third-party or social sign-in (Google, Facebook and the like) for
  the person's main account, it must *also* offer an equivalent service that limits collection to name
  and e-mail, lets people keep their e-mail address private, and does not collect app interactions for
  advertising without consent. Apple expressly exempts an app that *"exclusively uses your company's
  own account setup and sign-in systems"*. Our app is e-mail and password on our own backend, so **4.8
  does not apply today**. It would apply the day anyone adds "Sign in with Google", and would then
  force us to add Sign in with Apple as well. That is a scope decision, not a detail.
- **Guideline 5.1.2(i).** An app *"may not require users to enable system functionalities (such as push
  notifications, location services, tracking) in order to access functionality, content, use the app"*.
  Relevant when push notifications arrive: the app must work for someone who says no.

---

## 3. Google Play

### 3.1 The Data safety form

**VERIFIED.** Google requires a Data safety form, filled in on the **App content** page in Play
Console, and shows its answers on the store listing. Every app on a closed, open or production track
must complete it — including apps that collect nothing, which must still give a privacy policy link.
Apps only on an internal testing track are exempt, an exemption Google dates to 24 October 2022.
Google's page states: *"After July 20, 2022, all apps will be required to have completed an accurate
Data safety form."*
Source: https://support.google.com/googleplay/android-developer/answer/10787469 (read 2026-12-24).

For each kind of data the form asks (VERIFIED, same source): is it **collected** (sent off the device),
**shared**, or both; is it processed only **ephemerally** (held in memory and discarded, which cannot be
claimed for advertising or profiles); is it **required or optional**; and what for. Google's purposes
include *App functionality, Analytics, Developer communications, Advertising or marketing, Fraud
prevention, security, and compliance, Personalization* and *Account management*. Across the whole app
it also asks whether all collected data is **encrypted in transit** and whether users **can request data
deletion**.

What I believe we declare. Category and type names are Google's exact ones (VERIFIED); the mapping is
my working-out (ESTIMATE).

| Google category | Google data type | Collected | Shared | Required? | Purposes |
|---|---|---|---|---|---|
| Personal info | **Name** | Yes | No | Required | App functionality, Account management |
| Personal info | **Email address** | Yes | No | Required | App functionality, Account management, Developer communications (verification and booking mail) |
| Personal info | **Phone number** | Yes | No | Optional if the profile field is optional | App functionality, Account management |
| Personal info | **User IDs** | Yes | No | Required | App functionality, Account management |
| App activity | **Other actions** | Yes | No | Required | App functionality — the record of bookings made and cancelled |
| Financial info | **Purchase history** | Probably yes | No | Required | App functionality — see the Apple note in 2.1; the same judgement applies |
| App info and performance | **Crash logs**, **Diagnostics** | Only if we add a crash reporter | — | — | Not in version 1 |

**Two answers that need a straight fact from Arjun, not a guess from me.**

1. *Is all collected data encrypted in transit?* The app will talk to our API over the public internet.
   The answer should be yes, but it has to be true of **every** call, including any image or mail
   service. **UNVERIFIED** — I did not inspect the deployed configuration, and I am not permitted to run
   anything. To settle it: Arjun or Rahul confirms that the production API is HTTPS-only with no plain
   HTTP fallback, and records that as the evidence for the form.
2. *Is any of it shared?* "Shared" at Google means transferred to another company. A salon owner seeing
   their own customers is not sharing — they are users of our service, not another company. But our
   mail provider and our database host are. **UNVERIFIED** whether Google counts those as service
   providers (normally excluded) for our exact set-up. To settle it: read the "shared" definition in
   the console on the day, and list our processors first so the question can be answered once.

**A rule that is easy to trip over (VERIFIED):** Google requires the Data safety answers to stay
accurate and **consistent with the privacy policy**, including for third-party software kits.
Source: https://support.google.com/googleplay/android-developer/answer/10144311 (read 2026-12-24). So
the policy and the form must be written together, not months apart.

### 3.2 Google's privacy policy requirement

**VERIFIED**, from the User data policy,
https://support.google.com/googleplay/android-developer/answer/10144311 (read 2026-12-24). Google is
more prescriptive than Apple about the mechanics:

- The link goes in **the designated field in Play Console**, and a privacy policy link or text must
  also be **inside the app**.
- The address must be **active, publicly accessible and not geofenced**, and **must not be a PDF**.
- It must be **clearly labelled as a privacy policy**, and must name either the entity shown in the
  store listing or the app itself.
- It must cover: who the developer is and **a privacy contact**; the types of personal and sensitive
  data accessed, collected, used and shared, and with whom; how data is handled securely; and a **data
  retention and deletion policy**.
- An app that accesses no personal data still needs one.

Read together with Apple's 5.1.1(i), one well-written policy satisfies both stores. It must be a real
web page on a domain we control, it must name SO-CALLED SALON as it appears on the listings, and it
must give a contact address for privacy questions. That contact address is the same one Indian law
requires (section 4.6 below) — write it once.

### 3.3 Account and data deletion, including from outside the app

**VERIFIED**, from https://support.google.com/googleplay/android-developer/answer/13327111 (read
2026-12-24). Google's requirement has three parts, and we currently meet one and a half.

1. **An in-app path.** Apps that let people create an account *"must also allow users to request for
   their account to be deleted"*, and must *"provide users with an in-app path to delete their app
   accounts and associated data"*, placed somewhere prominent such as account settings. The mobile
   team's delete screen covers this. ✔ once built.
2. **A web link, and this is the gap.** We must also *"provide a web link resource where users can
   request app account deletion and associated data deletion"*. Google's stated reason is that some
   people have already uninstalled the app or cannot reach the in-app screen, so the web resource must
   let them ask **without being sent back to the app**. The link must load without error, be relevant
   to the request, and reference our app or developer name as it appears on Google Play. The address is
   entered in the **Data safety form** in Play Console.
3. **Answer the Data deletion questions** in the Data safety form. Google's own timeline: announced
   April 2023; the deadline to answer was **7 December 2023**, with an extension available to **31 May
   2024**; after that date non-compliant apps *"may face further enforcement, such as removal from
   Google Play"*. For a new app in 2027 this simply means the questions must be answered at
   submission.

On scope and retention, Google also says (VERIFIED, same page): deleting an account means deleting the
user data associated with it, covering everything the Data safety section lists as collected; an app
*"may need to retain certain data for legitimate reasons"* such as security, fraud prevention or
regulatory compliance, and in that case we *"must clearly inform users about your data retention
practices,"* for example in the privacy policy; data must be removed from our own servers and any
processor asked to do the same; and requests should be completed *"within a reasonably quick period of
time"*.

**What this means for us (ESTIMATE).** Our deletion is immediate and in one transaction, so the timing
test is easily met. The in-app path is a build task. The missing piece is a public web page. Our web
app does have a signed-in delete panel at `/account/profile`
(`frontend/apps/web/features/account/delete-account-panel.tsx`) and that is a web resource rather than
the app, so it arguably already satisfies part 2 — but it requires a working sign-in, and someone who
has forgotten their password or whose account is in an odd state cannot use it. The safer and cheaper
answer is **a public page, no sign-in needed, that explains how to delete an account, links to the
signed-in panel for people who can sign in, and gives a privacy contact address for everyone else**.
That is one page, and it also carries the retention disclosure both stores want. I recommend it.

**UNVERIFIED:** whether Google's reviewers accept a sign-in-gated page on its own. Google's text does
not say. To settle it without guessing: build the public page, which removes the question entirely.

---

## 4. Permissions in version 1

**ASSUMPTION, taken from `docs/MOBILE_PLAN.md` section 2:** version 1 has no camera, no location
(nearby and map search are explicitly out), no contacts, no photos and no push notifications.

### 4.1 What we therefore do not have to declare

- **Apple.** No Location, Contacts, User Content or Sensitive Info entries in the App Privacy
  questionnaire, because we collect none of them (the category list is at
  https://developer.apple.com/app-store/app-privacy-details/, read 2026-12-24). No purpose strings in
  the app's settings file for camera, location or contacts, because iOS only demands a purpose string
  when the app actually asks for that resource. No App Tracking Transparency prompt, because we do not
  meet Apple's definition of tracking (section 2.1). Guideline 5.1.1(iii) also tells us this is the
  right posture, not merely a permitted one: apps *"should only request access to data relevant to the
  core functionality"*.
- **Google.** No Location, Contacts, Photos and videos, Messages, Calendar or Audio files entries in the
  Data safety form, and no sensitive-permission justification, because we declare none of those
  permissions. Google's User data policy lists location, contacts, SMS and call data, health data,
  microphone, camera and the list of installed apps as the sensitive set
  (https://support.google.com/googleplay/android-developer/answer/10144311, read 2026-12-24).

**A practical warning, and it is the one thing in this section that will actually cost someone an
afternoon.** Expo's build system merges permissions from the libraries we install, so the app can end
up declaring a permission nobody asked for. **Before the first upload, someone must read the final
merged Android manifest and the final iOS settings file and confirm the list is what we expect.** A
permission in the file that the app never uses is still a permission Google will ask us to justify.
That is a task for Deepak, and it belongs in the release phase (phase 7).

### 4.2 What push notifications would add later

Push is gap B7 in the plan and is out of version 1. When it arrives it is not a free addition:

- **Android (VERIFIED).** Android 13 (API level 33) introduced a runtime permission,
  `POST_NOTIFICATIONS`. It must be declared in the manifest **and** requested at runtime, and on a new
  install *"your app's notifications are off by default"*.
  Source: https://developer.android.com/develop/ui/views/notifications/notification-permission (read
  2026-12-24). Google's guidance is to ask in context, after the person has seen why it helps.
- **iOS.** A notification authorisation prompt, plus an Apple Push Notification service key — which
  requires the paid Apple Developer Program the plan already budgets for.
- **Both stores' forms change.** A push token identifies a device, so expect **Device or other IDs** on
  Google's form and **Device ID** on Apple's, with the purpose App functionality. ESTIMATE from the two
  category lists cited above; confirm against the in-console definitions when the time comes.
- **Apple's 5.1.2(i)** forbids requiring push to be enabled in order to use the app (VERIFIED, section
  2.4). The app must work for someone who declines.
- **Indian law.** Reminders about an appointment are part of the service. Marketing messages are a
  different purpose and would need their own consent (section 4.3). Do not merge the two behind one
  switch.

---

## 5. India's Digital Personal Data Protection Act and Rules

This is the part where the dates do the work, so the dates come first.

### 5.1 What is law today, and what is not

The Act was passed on 11 August 2023, but section 1(2) says it comes into force on dates the Central
Government appoints by notification, and different dates may be appointed for different provisions
(VERIFIED — gazette text of the Act, read 2026-12-24 at
https://prsindia.org/files/bills_acts/bills_parliament/2023/Digital_Personal_Data_Protection_Act,_2023.pdf,
which is the signed Gazette of India copy; the same text is published by the Ministry of Electronics
and Information Technology at
https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf).

For two years no such notification existed. On 13 November 2025 the Ministry issued **G.S.R. 843(E)**,
which appoints three dates. I read the gazette notification itself, hosted by the Ministry, on
2026-12-24: https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf
(it is also mirrored at https://egazette.gov.in/WriteReadData/2025/267647.pdf). **VERIFIED, quoting its
structure:**

| From | Which parts of the Act | What they are about |
|---|---|---|
| the date of publication | section 1(2), section 2, sections 18–26, 35, 38–43, section 44(1) and (3) | definitions, and setting up the Data Protection Board of India |
| one year after publication | section 6(9), section 27(1)(d) | registration of Consent Managers — not us |
| **eighteen months after publication** | **sections 3–5, section 6(1)–(8) and (10), sections 7–10, sections 11–17**, section 27 except (1)(d), sections 28–34, 36, 37, section 44(2) | **notice, consent, the duties of a business holding data, children's data, and every right of the person whose data it is** |

The Digital Personal Data Protection Rules, 2025 (**G.S.R. 846(E)**, also dated 13 November 2025) stage
themselves the same way. Rule 1(2)–(4), which I read in the Ministry's own copy at
https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf (read 2026-12-24):
rules 1, 2 and 17 to 21 on publication; **rule 4** one year after; **rules 3, 5 to 16, 22 and 23
eighteen months after**.

**So, plainly: today, 24 December 2026, the privacy-notice duty, the consent duty, the rights of the
individual, the children's-data duty and the duty to name a grievance contact are NOT yet in force.**
What is in force is the machinery — definitions, and a Data Protection Board that exists and can take
complaints once the duties begin.

**The eighteen-month date.** The notifications are dated **13 November 2025**. The Press Information
Bureau's own backgrounder, dated 17 November 2025, says the Rules were *"notified on 14 November
2025"* (read 2026-12-24 at https://pib.gov.in/PressReleasePage.aspx?PRID=2190655 — I could not open
this page directly, so I read the Bureau's published document at
https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf, and the
Ministry's press release at https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014). Both gazette
files carry a publication signature timestamped **14 November 2025**. Since both notifications measure
their periods from *the date of publication of this Gazette*, not from the date on the notification,
**the eighteen-month date is 14 May 2027**, and the one-year date is 14 November 2026 (now past).

**Where sources disagree, and which I trust.** Several law-firm summaries give 13 May 2027, because
they count from the 13 November date printed on the notification. I trust **14 May 2027**: the
operative words are "date of publication", the Bureau says 14 November, and the publication signature
on both files says 14 November. The one-day difference changes nothing we would do. I have **not**
found an official page that states the resulting calendar date in so many words — **UNVERIFIED** to
that extent. To settle it beyond doubt a lawyer would read the Gazette's publication record.

**What this means for the plan.** Store submission is planned for **2 April 2027**
(`docs/MOBILE_PLAN.md` section 5). The duties begin around **14 May 2027**, roughly six weeks later,
while the app is in review or newly live. Building them afterwards would mean reworking the sign-up
screen, the consent wording and the rights screens on a live app. Building them now costs very little
extra, because almost all of it is text and two screens. **My recommendation: build to the Act as
though it were already in force.** That is also what both stores want anyway, so the work is not
wasted either way.

### 5.2 Are we even covered by it?

**ESTIMATE, and I am confident.** Yes. The Act governs a "Data Fiduciary" — the entity that decides
why and how personal data is processed. SO-CALLED SALON decides that for customer accounts, so we are
a Data Fiduciary. The people whose data it is — customers, owners, stylists — are "Data Principals".
Our database host and mail provider are "Data Processors" working on our behalf. Definitions read in
the Act's section 2 on 2026-12-24.

**We are almost certainly not a "Significant Data Fiduciary"** (VERIFIED mechanism, section 10 of the
Act): that status only applies when the Central Government notifies a business or class of business as
one, based on volume and sensitivity of data and other factors. It is not something you become by
growing. The practical consequence is large and in our favour: the heavier duties in rule 13 —
a yearly independent audit, a Data Protection Impact Assessment, verification of our algorithms, and
possible restrictions on moving data out of India — **do not apply to us unless and until the
Government names us**. Nor must we appoint a formal Data Protection Officer, which section 10(2)(a)
requires only of a Significant Data Fiduciary.

### 5.3 Notice

**VERIFIED** — section 5 of the Act, and rule 3 of the Rules, both read 2026-12-24 in the sources above.
In force from about 14 May 2027.

Every request for consent must be accompanied or preceded by a notice telling the person: the personal
data and the purpose it will be processed for; how to exercise their rights under section 6(4) (the
right to withdraw consent) and section 13; and how to complain to the Data Protection Board.

Rule 3 makes that concrete and is the one to hand to whoever writes the screen. The notice must:

- **stand on its own** — understandable "independently of any other information" we provide. It cannot
  be a clause buried in the terms of service;
- give, in clear and plain language, enough detail for specific and informed consent, including **at the
  minimum** (a) an **itemised description** of the personal data and (b) the purposes, with a **specific
  description of the goods or services** being provided;
- give the particular link to our website or app, and a description of any other means, by which the
  person may **withdraw consent "with the ease of doing so being comparable to that with which such
  consent was given"**, **exercise their rights**, and **complain to the Board**.

**Language, and this matters here.** Section 5(3) requires the person be given the option to access the
notice **in English or any language in the Eighth Schedule to the Constitution**. Tamil is in the Eighth
Schedule. For a product sold to salons in Tamil Nadu, **an English-only notice is a poor fit even where
it is arguably lawful**, and a Tamil version is the obvious call. ESTIMATE on the business point;
VERIFIED on the legal text. Section 6(3) repeats the language option for the consent request itself.

### 5.4 Consent

**VERIFIED** — section 6 of the Act. In force from about 14 May 2027.

Consent must be *"free, specific, informed, unconditional and unambiguous with a clear affirmative
action"*, and must be **limited to the personal data necessary for the stated purpose**. The Act's own
illustration is close to home: a telemedicine app that asks for both service data and the phone contact
list gets valid consent only for the service data, because the contact list is not necessary. Our
version 1 asks for nothing unnecessary, which is exactly right.

Also required:

- Any part of a consent that infringes the Act is invalid to that extent. You cannot ask someone to
  waive their right to complain.
- Every consent request must carry **the contact details of a Data Protection Officer, where applicable,
  or of any other person authorised to answer the individual's questions** (section 6(3)). Since we are
  not a Significant Data Fiduciary, "any other person" is us — but a named contact must appear **on the
  consent screen**, not only in the policy.
- **Withdrawal must be as easy as giving** (section 6(4)). In practice: if consent is a tick box at
  sign-up, withdrawal cannot be an e-mail to support.
- On withdrawal we must stop processing within a reasonable time and cause our processors to stop
  (section 6(6)), though the person bears the consequences and past processing stays lawful
  (section 6(5)).
- If a dispute arises, **the burden of proof is on us** to show that notice was given and consent
  obtained (section 6(10)). That means the app must **record** what text was shown and when it was
  agreed to — a small database table, designed once, not a screenshot in someone's folder. This is the
  one genuinely technical consequence in this section and it should go into the mobile backlog now.

### 5.5 The rights of the person whose data it is

**VERIFIED** — sections 11 to 14 of the Act, and rule 14 of the Rules. In force from about 14 May 2027.

| Right | What we must do |
|---|---|
| **Access** (s.11) | Give a summary of the personal data being processed and the processing activities; and the **identities of all other Data Fiduciaries and Data Processors** the data has been shared with, with a description of what was shared |
| **Correction, completion, updating** (s.12(2)) | On request, correct what is inaccurate, complete what is incomplete, update what has changed |
| **Erasure** (s.12(3)) | On request, erase — *"unless retention of the same is necessary for the specified purpose or for compliance with any law for the time being in force"* |
| **Grievance redressal** (s.13) | Provide *"readily available means"* to raise a grievance, and respond within the prescribed period. The person must use our process **before** going to the Board |
| **Nomination** (s.14) | Let someone nominate another individual to exercise their rights if they die or become incapable |

Rule 14 adds the practical duties: **prominently publish on our website or app** the means by which a
request is made and any identifier (such as a username) we will need to recognise the person; and
publish our grievance system, with responses **within a reasonable period not exceeding ninety days**,
backed by technical and organisational measures to actually meet it. The Press Information Bureau's
plain-language summary of the same rule says Data Fiduciaries *"must respond to such requests within
ninety days"* (read 2026-12-24, source in 5.1).

**What we already have, and what is missing.** Access is partly served by the profile screen, and
erasure by the delete-account endpoint. **Nomination does not exist anywhere in the product**, nor does
a grievance channel, nor a way to hand someone the list of processors their data went to. None is
urgent before 14 May 2027, but **nomination is the one nobody will remember**, so it should be written
into the backlog today, not discovered in April 2027.

### 5.6 The contact for grievances

**VERIFIED** — section 8(9) and 8(10) of the Act, and rule 9 of the Rules. In force from about 14 May
2027.

Section 8(9) requires us to publish the business contact information of a Data Protection Officer, if
applicable, **or a person who is able to answer** the individual's questions about processing. Section
8(10) requires an effective mechanism to redress grievances. Rule 9 says where and how: *"prominently
publish on its website or app"*, **and mention it in every response** to a request made under the rights
above.

So this is one e-mail address, published in three places — the website, the app, and every reply — plus
someone who actually reads it. **We are not required to appoint a formal Data Protection Officer**
(5.2), so a monitored address and a named responsible person is enough. That decision — which address,
and who answers it — belongs to the Product Owner and nobody else can make it.

### 5.7 Children

This is the section the team should read twice.

**VERIFIED.** Section 2(f) of the Act: a *"child" means an individual who has not completed the age of
eighteen years*. Not thirteen. Section 9 then requires, before processing any personal data of a child,
**verifiable consent of the parent or lawful guardian**; forbids processing *"likely to cause any
detrimental effect on the well-being of a child"*; and forbids **tracking, behavioural monitoring of
children, and targeted advertising directed at children**.

Rule 10 says what "verifiable" means in practice: we must take appropriate technical and organisational
measures to obtain the parent's consent and **observe due diligence that the person identifying
themselves as the parent is an adult who is identifiable** — by reference to identity and age details we
already reliably hold, or details the parent provides voluntarily, including through a Digital Locker
service. The rule carries four worked examples of exactly this flow.

**Is a salon exempt? No.** The Fourth Schedule lists the businesses and purposes exempted from section
9(1) and 9(3). Part A covers clinical establishments, mental health establishments, healthcare and
allied healthcare professionals, educational institutions, crèches and child day-care centres, and
transport engaged by them. Part B covers legal duties in a child's interest, government subsidies and
services, **creating a user account for e-mail**, locating a child in the interest of their safety,
keeping harmful content away from a child, and the due diligence of confirming someone is *not* a child.
**A salon booking app is on neither list.** I read both parts in full on 2026-12-24.

**The choice this forces (ESTIMATE on consequences, VERIFIED on the law).** From about 14 May 2027,
either:

- **(a) Keep under-18s off the app.** Ask for date of birth or a self-declaration at sign-up, refuse
  accounts for under-18s, and say so in the terms. Cheap — one field and one check. The cost is real
  though: a sixteen-year-old cannot book a haircut, and salons do serve them. Note that Fourth Schedule
  Part B item 6 expressly permits the processing needed to confirm someone is **not** a child, so the
  age check itself is clearly allowed.
- **(b) Build verifiable parental consent.** A parent identifies themselves, we check they are an
  identifiable adult, and the child's account hangs off that consent. This is a substantial build — new
  screens, new data, new rules, and an identity check we have never done. Weeks, not days.
- **(c) Let a parent book for a child under their own account**, storing no account for the child. The
  child's name still appears in an appointment, which is still a child's personal data, so this reduces
  the problem without removing it.

**I recommend (a) for version 1, with (c) considered and a lawyer asked about it**, and (b) only if the
Product Owner decides under-18 customers matter commercially. Whichever is chosen, it changes the
sign-up screen, so it must be decided before the mobile team builds sign-up in phase 2 (week of 8
January 2027) — not at submission.

**This needs a lawyer.** Whether an appointment booked by a parent that names a child counts as
processing the child's personal data, and whether a self-declaration of age is enough "due diligence"
for a salon, are not questions I can answer from the text. Both affect the design.

### 5.8 Security, breach reporting and how long we must keep things

**VERIFIED** — rules 6, 7 and 8 of the Rules, and section 8(5)–(7) of the Act. In force from about
14 May 2027.

- **Security (rule 6).** Minimum measures are named: encryption, obfuscation, masking or virtual tokens;
  access control; **logs and monitoring**, with those logs and personal data retained **one year** for
  detecting and investigating unauthorised access; backups; **contract terms with every processor**
  requiring the same safeguards. The contract point reaches our database host and mail provider and is a
  paperwork task, not a code task.
- **Breach reporting (rule 7).** On becoming aware of a personal data breach we must tell **each affected
  person without delay**, through their account or a channel they registered, in plain language: what
  happened, what it means for them, what we are doing, what they can do, and a contact. We must tell the
  **Board without delay**, and give full details **within seventy-two hours**. There is no "it was
  small" exception in the text. This needs a written procedure before launch, because nobody drafts one
  calmly at 2 a.m.
- **Erasure after inactivity (rule 8(1), Third Schedule).** Good news: this does **not** apply to us. The
  Third Schedule's three-year erasure duty is limited to an e-commerce entity with **not less than two
  crore registered users in India**, an online gaming intermediary with not less than fifty lakh, or a
  social media intermediary with not less than two crore. We are nowhere near.
- **Minimum retention (rule 8(3)) — and this one cuts against deletion.** The rule says a Data Fiduciary
  *shall retain* personal data, associated traffic data and other logs **for a minimum period of one
  year** from the date of processing, for the purposes in the Seventh Schedule. The illustration printed
  under the rule is blunt: an e-book platform *"must retain the order details, personal data, and logs of
  the processing ... for at least one year from the date of the transaction, **even if X deletes her
  account**"*.
- Against that, section 8(7)(a) of the Act requires erasure once consent is withdrawn or the purpose is
  served, *"unless retention is necessary for compliance with any law"*.

**This is the clearest place where the position is not settled, and I will not pretend otherwise.**
Rule 8(3) is drafted to serve Seventh Schedule purposes, and the Seventh Schedule lists only State
purposes — national security, functions under law, and assessing who should be named a Significant Data
Fiduciary. Whether a one-year floor therefore applies to every business, or only to those in the Third
Schedule classes, is being argued over. The illustration points one way; the Seventh Schedule points the
other. **UNVERIFIED and genuinely open.** It matters to us directly, because our deletion anonymises the
person but keeps the appointment rows — if rule 8(3) applies broadly, that retention is not merely
permitted, it is **required**, and both stores' "tell users what you keep" clauses then have a clean
justification to point at. **A lawyer should settle this**, and the answer goes straight into the
privacy policy. Until then, disclose the retention honestly and do not promise total erasure.

### 5.9 Data stored outside India

**VERIFIED** — section 16 of the Act. In force from about 14 May 2027. The Central Government may, by
notification, restrict transfer of personal data to a named country or territory. The default is
therefore permission, not prohibition: transfer is allowed unless a country has been restricted.

**UNVERIFIED:** whether any country has been restricted, and where our customer data physically sits. The
project's notes refer to a Supabase cloud database, and I have neither inspected the configuration nor
am I permitted to. To settle it: Karthik or Arjun states the hosting region in writing, and someone
checks the Ministry's notifications page for any restriction notified since 14 November 2025. If data
sits in India, the question disappears. **Note also** that rule 13(4) can require a Significant Data
Fiduciary to keep certain data inside India — another reason that status is worth watching, though it
does not apply to us today (5.2).

---

## 6. The checklist

Every item below must exist before the first submission to either store, unless marked otherwise.
Dates are the latest I would leave them, working back from the 2 April 2027 submission in
`docs/MOBILE_PLAN.md`.

### 6.1 Documents and web pages

| # | What | Who owns it | Why | By |
|---|---|---|---|---|
| 1 | **Privacy policy, as a real web page** on a domain we control — not a PDF, not geofenced, publicly reachable, clearly labelled, naming SO-CALLED SALON as the stores show it | **Product Owner** approves; **Arjun** supplies the facts | Required by Apple 5.1.1(i) and Google's User data policy. **Nothing else on this list can be finished without it** | **Feb 2027** |
| 2 | Inside that policy: what data we collect, how, and every use; that salon owners and their stylists see their own customers' details; our processors and that they protect data equally; **retention and deletion**, including that anonymised appointment records remain; how to withdraw consent and ask for deletion; **a privacy contact address** | Arjun drafts, Product Owner approves | Apple 5.1.1(i) and Google both enumerate these | with #1 |
| 3 | **Public account-deletion page** — no sign-in required; explains the steps, links to the signed-in panel, gives the contact address | **Arjun** (web app) | Google requires a web link where someone who uninstalled can request deletion | **Mar 2027** |
| 4 | **Terms of service**, including the age rule chosen in #12 | Product Owner | Not a store requirement by itself, but the age rule has to live somewhere | Feb 2027 |
| 5 | **Privacy contact address** that a person actually monitors, published on the website, in the app, and in every reply to a rights request | **Product Owner** (decides); Arjun publishes | DPDP s.8(9) and rule 9; also Google's "privacy contact" | Feb 2027 |
| 6 | **Breach response procedure** — who is told, in what words, within seventy-two hours to the Board | Arjun, reviewed by Rahul | DPDP rule 7 | before launch |
| 7 | **Processor contract terms** with the database host and mail provider covering security safeguards | Product Owner | DPDP rule 6(1)(f) | before 14 May 2027 |

### 6.2 Store forms and console fields

| # | What | Who owns it | Why | By |
|---|---|---|---|---|
| 8 | **Apple App Privacy questionnaire** — answers per section 2.1, every type "Linked to You", tracking = no, purpose = App Functionality; final answers checked against the in-console definitions and recorded | **Deepak**, from Arjun's data facts | Apple: *"required to submit new apps and app updates"* | with first submission |
| 9 | **Google Data safety form** — answers per section 3.1, including encryption-in-transit and the Data deletion questions, and the deletion URL from #3 | **Deepak**, from Arjun's data facts | Mandatory for any app on a closed, open or production track | with first submission |
| 10 | **Privacy policy URL in both consoles**, and consistency between the two forms and the policy | Deepak | Google requires the form and policy to agree | with #8, #9 |
| 11 | **Store accounts opened and paid** — decision P1 in the mobile plan | **Product Owner** | No submission without them; Apple's organisation enrolment has no predictable length | **week 1, Jan 2027** |

### 6.3 Screens the mobile team must build

| # | What | Who owns it | Why | By |
|---|---|---|---|---|
| 12 | **Age rule at sign-up** — option (a), (b) or (c) in section 5.7, decided by the Product Owner, then built | **Product Owner** decides; **Kavya** builds | DPDP s.9 and rule 10; changes the sign-up screen, so it cannot wait | **decide by 8 Jan 2027** |
| 13 | **Delete-account screen** in both the customer and owner experiences — password field, consequences, and what is kept | **Kavya** (customer), **Manoj** (owner) | Apple 5.1.1(v) in-app path; Google in-app path | phase 3 / 4 |
| 14 | **Privacy policy reachable inside the app**, in an easily accessible place | **Deepak** | Apple 5.1.1(i) requires it in the app, not only the store listing; Google requires a link or text in the app | phase 1 |
| 15 | **Consent notice at sign-up** — standalone, plain language, itemised data, specific purpose, and links to withdraw consent, exercise rights and complain to the Board; English and Tamil | **Kavya**, wording from Arjun and the Product Owner | DPDP s.5 and rule 3; also Apple 5.1.1(ii) | phase 2 |
| 16 | **A record of which consent text was shown and when it was agreed** | **Deepak** with **Vikram** (needs a backend table) | DPDP s.6(10) puts the burden of proof on us | phase 2 |
| 17 | **Withdraw-consent path**, as easy as giving consent was | Kavya | DPDP s.6(4); Apple 5.1.1(ii) | phase 3 |
| 18 | **Rights screens** — see my data, correct it, raise a grievance, **nominate someone** | Kavya and Manoj; **nomination needs a backend design from Vikram** | DPDP ss.11–14, rule 14. Nomination exists nowhere in the product today | may follow launch, before 14 May 2027 |
| 19 | **Audit the final merged Android manifest and iOS settings file** and confirm no unexpected permission | **Deepak** | A permission we declare but never use invites a Google justification request | phase 7, before first upload |
| 20 | **Confirm every API call is HTTPS, no plain-HTTP fallback**, and record the evidence | **Rahul**, with Arjun | Needed to answer Google's encryption-in-transit question truthfully | before #9 |

### 6.4 Questions for a lawyer

Four, and no more. They are listed in priority order.

1. **Children (5.7).** Does an appointment that names a child, booked on a parent's account, count as
   processing the child's personal data? Is a self-declaration of age enough due diligence for a salon
   under rule 10? *This one blocks a build decision in January 2027.*
2. **Minimum retention (5.8).** Does rule 8(3)'s one-year floor apply to every Data Fiduciary, or only to
   the Third Schedule classes? The answer decides what our privacy policy and deletion screen promise.
3. **Deletion wording (2.3, 3.3).** Does anonymising a person while keeping their appointment records
   satisfy "delete the account and associated data" for both stores and for section 8(7)? The engineering
   is done; only the wording is at risk.
4. **The eighteen-month date (5.1).** Confirm 14 May 2027 against the Gazette's publication record.

---

## 7. Evidence table

Every row read on **2026-12-24 (IST)**.

| # | Fact | Source | Verified? |
|---|---|---|---|
| 1 | App Privacy answers are required to submit; data types and categories; "linked"; "tracking"; purposes; privacy policy URL required | https://developer.apple.com/app-store/app-privacy-details/ | VERIFIED |
| 2 | Guideline 5.1.1(i)–(v) privacy policy contents, consent and withdrawal, data minimisation, account deletion in app; 5.1.2(i); 5.1.4 children; 4.8 login services; 5.1.1(ix) regulated fields | https://developer.apple.com/app-store/review/guidelines/ | VERIFIED |
| 3 | Deletion must start in the app, may finish on the web with a direct link; deactivation alone insufficient; tell people what is retained; no support-call-only route | https://developer.apple.com/support/offering-account-deletion-in-your-app/ | VERIFIED |
| 4 | Data safety form: data types, the per-type questions, purposes, mandatory for closed/open/production tracks, 20 July 2022 wording, internal-testing exemption 24 Oct 2022 | https://support.google.com/googleplay/android-developer/answer/10787469 | VERIFIED |
| 5 | Privacy policy must be in Play Console **and** in the app; active, public, non-geofenced, not a PDF; contents incl. privacy contact and retention/deletion; prominent disclosure and consent; sensitive permission list; form must match the policy | https://support.google.com/googleplay/android-developer/answer/10144311 | VERIFIED |
| 6 | Account deletion: in-app path, **web link resource**, Data deletion questions in the Data safety form; retention for legitimate reasons must be disclosed; dates Apr 2023, 7 Dec 2023, 31 May 2024 | https://support.google.com/googleplay/android-developer/answer/13327111 | VERIFIED |
| 7 | `POST_NOTIFICATIONS` runtime permission, Android 13 / API 33, manifest + runtime, notifications off by default on new installs | https://developer.android.com/develop/ui/views/notifications/notification-permission | VERIFIED |
| 8 | DPDP Act 2023 text: s.1(2) commencement, s.2(f) "child" = under 18, s.5 notice, s.6 consent, s.8 obligations incl. 8(7) erasure, 8(9) contact and 8(10) grievances, s.9 children, s.10 Significant Data Fiduciary, ss.11–14 rights, s.16 transfer abroad | Gazette of India copy at https://prsindia.org/files/bills_acts/bills_parliament/2023/Digital_Personal_Data_Protection_Act,_2023.pdf ; Ministry's copy at https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf | VERIFIED |
| 9 | **G.S.R. 843(E)**, 13 Nov 2025 — the three commencement dates for the Act, incl. eighteen months for ss.3–5, 6(1)–(8),(10), 7–10, 11–17 | https://www.meity.gov.in/static/uploads/2025/11/c56ceae6c383460ca69577428d36828b.pdf (mirrored at https://egazette.gov.in/WriteReadData/2025/267647.pdf) | VERIFIED |
| 10 | **G.S.R. 846(E)**, DPDP Rules 2025 — rule 1(2)–(4) staging; rule 3 notice; rule 6 safeguards; rule 7 breach and 72 hours; rule 8 retention incl. 8(3) and its illustration; rule 9 contact; rule 10 verifiable parental consent; rule 13 Significant Data Fiduciary; rule 14 rights and ninety days; Third Schedule thresholds; Fourth Schedule exemptions; Seventh Schedule purposes | https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf | VERIFIED |
| 11 | Rules notified **14 November 2025**; eighteen-month phased compliance; ninety-day response; verifiable parental consent; contact for queries | Press Information Bureau backgrounder, 17 Nov 2025: https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf and https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014 | VERIFIED |
| 12 | Our delete-account endpoints exist, require the password, cancel future bookings, anonymise name/e-mail/phone, delete credentials and tokens, revoke sessions; appointment rows remain | `backend/app/modules/account/router.py:24-64`, `backend/app/modules/account/service.py:1-14, 30-38, 77-160`, `backend/app/modules/account/repository.py:40-64` | VERIFIED (read-only) |
| 13 | **No privacy policy or terms page exists** in the web app | searched `frontend/apps/web` for "privacy": no match; `app/sitemap.ts` lists no legal page | VERIFIED (read-only) |
| 14 | A signed-in delete panel exists on the web | `frontend/apps/web/features/account/delete-account-panel.tsx`, reached from `app/account/profile/page.tsx` | VERIFIED (read-only) |

### Sources I could not open, and what I did instead

- `pib.gov.in/PressReleasePage.aspx?PRID=2190655` and the Ministry's own web pages refused automated
  reading (HTTP 403). I read the Bureau's published document and the Ministry's gazette files directly
  instead, both listed above. No fact in this document rests on a page I could not read.
- **No law-firm summary, news article or blog is cited as the source of any requirement in this
  document.** Several were surfaced while searching; where they disagreed with the gazette text, the
  gazette text is what I used, and section 5.1 says so.

---

## 8. What I could not confirm

| What | Why it matters | How to settle it |
|---|---|---|
| **The exact calendar date** the eighteen-month duties begin — 13 or 14 May 2027 | Nothing in the plan changes either way, but a compliance date should be exact | A lawyer checks the Gazette's publication record. My reading is **14 May 2027** (section 5.1) |
| Whether **rule 8(3)'s one-year minimum retention** applies to every business or only the Third Schedule classes | Decides whether our retained appointment records are required or merely permitted, and what the policy promises | Lawyer question 2 |
| Whether **every API call is HTTPS** with no plain-HTTP fallback | Google's Data safety form asks it directly and the answer must be true | Rahul and Arjun confirm in writing (checklist #20) |
| Whether **our database host and mail provider count as "shared"** on Google's form | A wrong answer is a policy violation | Read the in-console definition on the day, with the processor list to hand |
| **Where customer data physically sits** | Section 16 and any future transfer restriction | Karthik or Arjun states the hosting region; check the Ministry's notifications |
| Whether **any country has been restricted** under section 16 since 14 Nov 2025 | Would change where we may host | Check the Ministry's notifications page and the Gazette |
| Whether Google accepts a **sign-in-gated** deletion page as the required web link | Could mean a rejection late in review | Avoid the question: build the public page (checklist #3) |
| The exact App Privacy / Data safety **type for an unpaid booking with a price** | Over-declaring is safe; under-declaring risks removal | Read both consoles' in-form definitions when filling them, and record the answers |
| Apple's **current fee in rupees** | Budget | The mobile plan already flags this; it shows at enrolment. I did not sign up for anything and will not |

---

## 9. Decisions the Product Owner has to make

1. **The age rule (section 5.7).** Keep under-18s off the app, or build verifiable parental consent, or
   let parents book for children. **This changes the sign-up screen, so it is needed by 8 January
   2027** — before the mobile team builds authentication. My recommendation: keep under-18s off version
   1, and ask the lawyer about parent-booked appointments.
2. **Who owns the privacy contact address**, and which address it is. One person, monitored, published in
   three places.
3. **Whether to get a lawyer, and when.** Four questions, listed in 6.4. The first blocks a build
   decision in six weeks; the rest can wait until March 2027.
4. **Who writes the privacy policy.** It needs facts only Arjun and the mobile team have, and approval
   only the Product Owner can give. It is the single item on this list that blocks everything else, so it
   should start in February 2027 at the latest.
5. **Whether to build to the Act now or later.** My recommendation is **now**: the duties arrive about
   six weeks after submission, almost all of the work is text and two screens, and both stores want most
   of it regardless.
6. **Store accounts (P1 in the mobile plan).** Already with the Product Owner. Nothing on this list can be
   submitted without them, and Apple's organisation enrolment has no predictable length.

---

## 10. A proposal for the requirements baseline

Not a change I can make — `docs/REQUIREMENTS_BASELINE.md` is not mine. I propose these to Arjun:

- Add **consent capture with an auditable record** (checklist #16) as a backend requirement. Section
  6(10) of the Act puts the burden of proof on us, and this cannot be retrofitted onto accounts created
  earlier.
- Add **nomination** (section 5.5) to the backlog as a known, dated gap. It exists nowhere in the product
  and nobody will remember it in 2027.
- Record the **age rule** as a product rule once the Product Owner decides, because it governs both the
  web and the mobile sign-up, not mobile alone.
- Record that **appointment records survive account deletion** as a stated, disclosed retention rule
  rather than an implementation detail living in one source file's comment.
