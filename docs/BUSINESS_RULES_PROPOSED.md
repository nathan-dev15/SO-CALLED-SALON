# Business rules for the new backend

**Status: approved by Shanmuga on 2026-12-13.** Numbers match [REQUIREMENTS.md section 8](REQUIREMENTS.md#8-open-business-decisions-tbd-register). The design is written against these; changing one changes the design.

| No. | Topic | Proposed default |
|---|---|---|
| 1 | Existing backend | Not available. Build a replacement (approved 2026-12-13) |
| 2 | Tenant | A tenant is a salon business with one or more branches. One owner account per business; a person has one login and can be staff at several businesses |
| 3 | Roles | Super Admin, salon owner, stylist, customer. No receptionist or branch manager in the first release |
| 4 | Categories | One global list managed by Super Admin; salons pick from it and name their own services |
| 5 | Payment | Pay at the salon. No online payment in the first release |
| 6 | Subscriptions | Super Admin records plan and status by hand (trial, active, suspended). A suspended salon takes no new bookings. No automatic billing |
| 7 | Cancel and reschedule | Customer may do either until 2 hours before the start. No fee. Owner can mark no-show |
| 8 | Appointment statuses | confirmed, completed, cancelled, no_show. A 120-second hold is stored separately and is not an appointment |
| 9 | Notifications | Email only: booking confirmed, rescheduled, cancelled |
| 10 | Onboarding | Super Admin creates the salon and invites the owner; the salon is hidden until approved |
| 11 | Stylists per booking | One stylist does all services in one booking |
| 12 | Calendar freshness | On page load and manual refresh; no live push |
| 13 | Targets | Design for 100 salons and 50 people booking the same slot at once. Response-time targets not set |
| 14 | Data protection | Store the minimum: name, email, phone, bookings. Deletion on request anonymises past bookings. Legal obligations in India have not been checked |

Currency is INR and business dates are India time, as the frontend already assumes.

## Design decisions approved on 2026-12-13

1. Each branch is listed as its own salon.
2. The owner's staff screen is hidden in the first release.
3. Services get a category field; owners cannot create categories.
4. The owner marks appointments completed or no-show.
5. A suspended salon is hidden and takes no bookings; cancellation still works.
6. 15-minute slots, 60 minutes' notice, up to 60 days ahead, no gap between bookings.
7. A staff member works for one business for now. This narrows rule 2.
8. A stylist sees the customer's first name only.
9. New customers verify their email before signing in.
10. A salon with upcoming appointments cannot be closed, nor a stylist with them deactivated.

Email provider, hosting and trial length are still to be decided.
