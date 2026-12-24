# Privacy policy — draft for Product Owner approval

**Status:** DRAFT. Not published. Written 2026-12-24 by Arjun from the data model, not from a template.
**Every fact below was checked against the code.** Where a fact is not mine to supply it is marked
`[[ ]]` — those are the only blanks, and the page cannot go live with any of them unfilled.
**A lawyer should read this before publication.** It is written to be accurate, not to be legal advice.

---

## Privacy policy

Last updated: `[[DATE OF PUBLICATION]]`

`[[LEGAL ENTITY NAME]]` runs SO-CALLED SALON, a service for finding salons and booking
appointments. This page explains exactly what we keep about you, why, who can see it, and how to
have it removed. We have tried to write it in plain language rather than legal language.

### What we collect

**When you create an account**

- Your name.
- Your email address. We use it to sign you in, to confirm your bookings and to let you reset your
  password. We send a verification message to confirm it is yours.
- Your phone number, if you give one. This is optional, and the salon you book with can see it so
  they can reach you about your appointment.
- Your password. We never store your password itself — only a one-way scrambled form of it, from
  which the password cannot be recovered. Nobody at `[[LEGAL ENTITY NAME]]` can see or tell you
  your password.

**When you book an appointment**

- Which salon, which service, which stylist if you chose one, and the date and time.
- The status of that appointment, including whether it was completed, cancelled or missed.

**If you work at a salon** (as an owner or a stylist), we also keep which salon you belong to and
what you are allowed to do there. Salon staff are added by the salon through an invitation; staff
cannot sign themselves up.

**While you use the service**

- A security record of significant actions on your account — what changed, when, and **the internet
  address (IP address) the request came from**. We keep this so that we can investigate if an
  account is misused.
- Counts of repeated actions such as sign-in attempts, so that we can block automated abuse. These
  counts are stored as irreversible one-way codes: **that record contains no email address and no
  IP address**, only a code we cannot turn back into either.

### What we do not collect

We want to be specific about this, because many apps do collect these and we do not:

- **No location.** We never ask for or record where you are.
- **No access to your camera, microphone, photos or contacts.**
- **No advertising identifiers, and no advertising.** We do not sell or share your details with
  advertisers, data brokers or anyone else for marketing.
- **No third-party tracking or analytics scripts** on our website. The site loads no outside
  scripts and no outside fonts.
- **No payment details.** You do not pay us for an appointment. You pay the salon directly, and no
  card or bank details pass through our service at all.

### Why we keep it

Only for these reasons: to let you sign in; to make, change and cancel bookings; to tell you and
the salon about those bookings; to confirm your email address and let you reset your password; to
keep the service secure and stop abuse; and to meet obligations the law places on us.

### Who can see it

- **The salon you book with** sees your name, your contact details and the appointments you have
  made with them. It sees nothing about appointments you have made with any other salon. This
  separation is enforced by the database itself, not only by the application.
- **Other salons see nothing about you.**
- **`[[EMAIL PROVIDER NAME]]`** sends our emails, so it handles your email address and the contents
  of those messages.
- **`[[HOSTING AND DATABASE PROVIDER NAME]]`** stores the information on our behalf, in
  `[[COUNTRY OR REGION WHERE DATA IS STORED]]`.
- Otherwise, nobody. We do not sell your information, and we do not share it except where the law
  requires it of us.

### How long we keep it

- While your account is open, we keep what is described above.
- **After you delete your account**, the appointment records remain, but with your name, email
  address and phone number removed, so that a salon keeps an accurate history of its own business
  without that history identifying you.
- Security records, including IP addresses, are kept for `[[RETENTION PERIOD FOR SECURITY RECORDS]]`.

> **Note for the Product Owner, not for the published page:** there is currently **no automatic
> deletion of old records** anywhere in the system. Whatever period you choose above has to be
> implemented before this sentence is true. Do not publish a period we do not actually honour.

### Deleting your account

You can delete your account yourself, from your account settings, and you will be asked for your
password first. When you do:

- Your name, email address and phone number are erased.
- Your sign-in credentials and all your signed-in sessions are removed, so the account can no
  longer be used.
- Your past appointments remain with the salon, no longer linked to you by name or contact details.

If you cannot sign in and want your account deleted, write to `[[PRIVACY CONTACT EMAIL]]` and we
will do it for you.

### Your rights

You can ask us to show you what we hold about you, to correct anything that is wrong, or to delete
your account. Write to `[[PRIVACY CONTACT EMAIL]]` and we will reply within
`[[RESPONSE TIME, e.g. 30 days]]`.

If you are not satisfied with how we have handled your request, you may complain to the Data
Protection Board of India.

`[[GRIEVANCE OFFICER NAME AND CONTACT — required once the relevant provisions of the Digital
Personal Data Protection Act come into force, expected around May 2027; confirm the exact date with
a lawyer]]`

### Children

`[[CHILDREN CLAUSE — needs the age decision and a lawyer. Under the Digital Personal Data
Protection Act a child is anyone under 18, and our research found no exemption covering salon
bookings. The two options are: (a) state that the service is not for people under 18 and enforce it
at sign-up, or (b) obtain and record verifiable consent from a parent. Arjun recommends (a) for
version 1. Do not publish this page with this blank.]]`

### Changes

If we change this policy we will update the date at the top. If the change is significant we will
tell you by email.

### Contact

`[[LEGAL ENTITY NAME]]`
`[[POSTAL ADDRESS]]`
Privacy questions: `[[PRIVACY CONTACT EMAIL]]`
Anything else: `[[SUPPORT EMAIL — the SUPPORT_EMAIL value already configured for the site]]`

---

## What the Product Owner must supply

| # | Blank | Why only you can fill it |
|---|---|---|
| 1 | Legal entity name | The registered name of the business that is responsible |
| 2 | Postal address | Both app stores and the Act expect a real address |
| 3 | Privacy contact email | Where access, correction and deletion requests arrive |
| 4 | Support email | Confirm the `SUPPORT_EMAIL` already set for the site is right for this |
| 5 | Email provider name | Named because it handles your customers' email addresses |
| 6 | Hosting and database provider, and where data is stored | The Act and the store forms both ask |
| 7 | Retention period for security records | **And we must then build the deletion that honours it** |
| 8 | Response time for requests | 30 days is the common commitment |
| 9 | The children clause | Needs the under-18 decision and a lawyer |
| 10 | Grievance officer | Needed before the Act's main duties start |
