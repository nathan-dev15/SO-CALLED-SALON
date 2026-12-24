# SO-CALLED SALON: Requirements

Version 0.1 (draft, not yet approved). Date: 2026-12-13.

Related: [ARCHITECTURE.md](ARCHITECTURE.md), [API_CONTRACT.md](API_CONTRACT.md), [PROJECT_AUDIT.md](PROJECT_AUDIT.md), [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md).

## How to read this document

**Status** describes the frontend in `frontend/`. The backend, database and migrations are not in the repository, so server behaviour is **Unverified for every requirement**.

| Status | Meaning |
|---|---|
| Implemented | Frontend code exists and works as far as it could be checked. Not verified end to end |
| Partial | Exists but incomplete or defective |
| Missing | No implementation in the repository |
| Unverified | Depends entirely on the absent backend or on deployment |
| TBD | A business decision is still needed |

**Source** says where a requirement comes from: **B** = product owner brief, **R** = repository (code or phase notes), **P** = proposed by this document and awaiting approval.

The requirements were written from the briefs and the repository only. Prototype or spreadsheet files outside the repository were not used.

## 1. Product vision and business objectives

**Vision.** A multi-tenant marketplace where customers find salons nearby and book services with a chosen stylist, and where each salon runs its services, people and calendar in its own isolated workspace.

| ID | Business objective | Source | Success measure |
|---|---|---|---|
| BO-1 | Customers can discover salons and book without phoning | B | TBD |
| BO-2 | Salon owners manage branches, services, staff and appointments in one place | B | TBD |
| BO-3 | The platform operator earns subscription revenue from salons | B | TBD |
| BO-4 | No salon can see or change another salon's data | B | No cross-tenant access in isolation tests |
| BO-5 | The platform is built on free and open-source software | B | Dependency licence check passes |

Target market, launch cities and growth targets are TBD. The code assumes India (INR prices, Asia/Kolkata time).

## 2. Users and portals

| Role in code | Person | Portal | Application |
|---|---|---|---|
| none | Visitor | Public marketplace | `frontend/apps/web` |
| `CUSTOMER` | Customer | Account and booking | `frontend/apps/web` |
| `TENANT_ADMIN` | Salon owner | Partner portal | `frontend/apps/web` |
| `STYLIST` | Stylist | Stylist portal | `frontend/apps/web` |
| `SUPER_ADMIN` | Platform operator | Administration | `frontend/apps/admin` (separate) |

Receptionist and branch manager roles are TBD.

## 3. Constraints

| ID | Constraint | Source | Status |
|---|---|---|---|
| CON-1 | Stack: FastAPI, PostgreSQL, PostGIS, Next.js, TypeScript, Tailwind CSS, Zustand, TanStack Query | B | Frontend only |
| CON-2 | Theme: Obsidian `#20231f`, Lime `#d9f76e`, Ivory `#faf9f2` (supporting sage `#e9eccf`, olive `#63752b`) | B, R | Implemented as literal values |
| CON-3 | All application content in English | B | Implemented. Language of salon-supplied content is TBD |
| CON-4 | No Super Admin navigation or links in public, customer, owner or stylist portals | B | Implemented |
| CON-5 | Free and open-source dependencies ([policy](ARCHITECTURE.md#20-free-and-open-source-dependency-policy)) | B | Current packages comply |
| CON-6 | Extend the existing code; no rewrite | B | |

## 4. Functional requirements

### 4.1 Public marketplace and location-based discovery (MKT)

| ID | Requirement | Source | Status |
|---|---|---|---|
| MKT-1 | Visitors browse salons without signing in | B, R | Implemented |
| MKT-2 | Search by service or salon name and by city; filter by category; sort by price or rating. Filters are kept in the URL | R | Implemented |
| MKT-3 | Find salons near the visitor's location, with distance, radius filter and distance sort | B | Missing (no coordinates, geolocation or geo query) |
| MKT-4 | Salon page shows description, services, prices, durations and stylists | R | Implemented |
| MKT-5 | Stylist page shows specialty and biography | R | Implemented |
| MKT-6 | Categories are managed as data, not fixed in code | P | Missing (five values fixed in code) |
| MKT-7 | Results are paginated and searched on the server | P | Missing |
| MKT-8 | Ratings and reviews | TBD | Rating display only; no way to collect |

**Acceptance criteria**

- [ ] A visitor can search by city and service and open a matching salon.
- [ ] With location permission, results show distance and sort nearest first. Without it, city search still works.
- [ ] Only approved, active salons appear (approval rules TBD).
- [ ] One invalid or unknown-category record does not hide other salons. *(Fails today: audit B2.)*
- [ ] Loading, empty and error states are shown.
- [ ] No sample data appears in production.

### 4.2 Customer registration, authentication and profile (AUTH)

| ID | Requirement | Source | Status |
|---|---|---|---|
| AUTH-1 | Register with name, email, optional phone and password | R | Implemented |
| AUTH-2 | Sign in and sign out with email and password, separately per role | R | Implemented |
| AUTH-3 | View and edit profile | R | Implemented |
| AUTH-4 | Verify email before first booking | P | Missing. Whether it is required is TBD |
| AUTH-5 | Reset a forgotten password | P | Missing |
| AUTH-6 | Return to the page the user came from after sign-in | P | Missing |
| AUTH-7 | Social or phone OTP sign-in | TBD | Missing |
| AUTH-8 | Account deletion and data export | TBD | Missing |

**Acceptance criteria**

- [ ] A password shorter than 12 or longer than 128 characters is rejected.
- [ ] A wrong password and an unknown email give the same message.
- [ ] Repeated failed attempts are rate limited.
- [ ] An expired session leads to the correct sign-in page. *(Fails today: 404.)*
- [ ] A failed submit keeps the typed values. *(Fails today.)*
- [ ] Changing the email address requires re-verification (rule TBD).

### 4.3 Service selection and appointment booking (BKG)

| ID | Requirement | Source | Status |
|---|---|---|---|
| BKG-1 | Booking requires a signed-in customer | R | Implemented |
| BKG-2 | Select 1 to 20 different services in one booking | B, R | Implemented |
| BKG-3 | Choose a date and see available slots in India time | B, R | Partial (past dates are selectable) |
| BKG-4 | Show total duration and price breakdown before holding | P | Missing (total appears only after the hold) |
| BKG-5 | Choose a branch when a salon has several | B | Missing |
| BKG-6 | Price and availability are decided by the server | R | Unverified |
| BKG-7 | Book for another person or add notes | TBD | Missing |

**Acceptance criteria**

- [ ] Changing services, stylist or date clears previously found slots.
- [ ] Offered slots fit the combined duration of all selected services.
- [ ] No slot is offered outside working hours, on a holiday or over an existing booking or live hold.
- [ ] Past dates and times cannot be booked. The furthest bookable date is TBD.
- [ ] "No available slots" is shown clearly.

### 4.4 Stylist selection and availability (STL)

| ID | Requirement | Source | Status |
|---|---|---|---|
| STL-1 | Choose a specific stylist or "any available" | B, R | Implemented |
| STL-2 | Offer only stylists who perform all selected services at the chosen branch | P | Missing (no service or branch link) |
| STL-3 | With "any available", the server assigns one stylist and the confirmation names them | P | Missing |
| STL-4 | Whether different services in one booking may use different stylists | TBD | Missing |

**Acceptance criteria**

- [ ] Slots for a chosen stylist exclude that stylist's bookings, holds, time off and non-working hours.
- [ ] The confirmed appointment shows the assigned stylist. *(Today the appointment data has no stylist field.)*
- [ ] A deactivated stylist is not offered; existing appointments are handled by a defined rule (TBD).

### 4.5 120-second temporary booking hold (HLD)

| ID | Requirement | Source | Status |
|---|---|---|---|
| HLD-1 | Choosing a slot reserves it exclusively for 120 seconds | B, R | Frontend implemented; enforcement Unverified |
| HLD-2 | Show a countdown; block confirmation after expiry | R | Partial (depends on the client clock) |
| HLD-3 | The customer can release the hold early | R | Implemented |
| HLD-4 | Retried requests do not create duplicate holds or bookings | R | Frontend sends `request_id`; Unverified |
| HLD-5 | Limit concurrent holds per customer | P | Unverified. Limit TBD |

**Acceptance criteria**

- [ ] Of many simultaneous requests for one stylist and time, exactly one gets a hold.
- [ ] After 120 seconds the slot is offered to others without manual action.
- [ ] Confirming an expired hold fails with a clear message and no booking.
- [ ] The countdown is right even if the device clock is wrong. *(Fails today.)*

### 4.6 Confirmation, cancellation and rescheduling (LCY)

| ID | Requirement | Source | Status |
|---|---|---|---|
| LCY-1 | Confirm a live hold and receive a booking reference | B, R | Implemented |
| LCY-2 | View upcoming and past appointments | B, R | Partial (one unsorted, unpaged list) |
| LCY-3 | Cancel when the server says it is allowed, after a confirmation prompt | B, R | Implemented |
| LCY-4 | Reschedule; keep the old appointment until the new one is confirmed | B, R | Partial (services and stylist are not preselected) |
| LCY-5 | Cancellation window, fees and refund rules | TBD | Missing |
| LCY-6 | Appointment statuses and allowed transitions | TBD | Status is free text |
| LCY-7 | No-show handling | TBD | Missing |

**Acceptance criteria**

- [ ] Confirming twice produces one appointment.
- [ ] A cancelled appointment frees its slot and stays in history.
- [ ] A failed or abandoned reschedule leaves the original unchanged.
- [ ] A customer can act only on their own appointments.
- [ ] Customer, salon and stylist see the change (notification rules TBD).

### 4.7 Salon owner dashboard (OWN)

| ID | Requirement | Source | Status |
|---|---|---|---|
| OWN-1 | Overview of key figures for the owner's salon | B | Partial (shows whatever metrics the server returns) |
| OWN-2 | Which figures: bookings today, revenue, utilisation, cancellations | TBD | |
| OWN-3 | Filter by branch and date range | P | Missing |
| OWN-4 | Navigation shows only permitted screens | R | Implemented |

**Acceptance criteria**

- [ ] Figures cover only the owner's tenant and match the underlying appointments.
- [ ] Each figure has a written definition (TBD).
- [ ] An owner without a screen's read permission cannot open it.

### 4.8 Salon profile and branch management (SAL)

| ID | Requirement | Source | Status |
|---|---|---|---|
| SAL-1 | Edit salon name, address and phone | R | Partial (also offers "Add record") |
| SAL-2 | Edit city, area and description used by the marketplace | P | Missing |
| SAL-3 | Create and edit branches | B, R | Partial (name, address, phone only) |
| SAL-4 | Record each branch's map location | B | Missing |
| SAL-5 | Images | TBD | Missing |
| SAL-6 | Deactivate a branch | P | Missing |
| SAL-7 | Salon owner sign-up and platform approval | TBD | Missing |

**Acceptance criteria**

- [ ] Every salon field the marketplace shows can be edited by the owner.
- [ ] A salon has exactly one profile. *(Fails today: audit B3.)*
- [ ] A saved branch location appears correctly in distance search.
- [ ] Deactivating a branch stops new bookings and defines what happens to existing ones (TBD).

### 4.9 Services, categories, pricing and duration (SVC)

| ID | Requirement | Source | Status |
|---|---|---|---|
| SVC-1 | Create and edit services with name, price and duration | B, R | Implemented |
| SVC-2 | Assign each service to a category | B | Missing |
| SVC-3 | Manage salon categories (name, description) | R | Implemented, but unused by services |
| SVC-4 | Relationship between global categories (admin) and salon categories | TBD | Three unconnected definitions today |
| SVC-5 | Price or duration variation by branch or stylist | TBD | Missing |
| SVC-6 | Deactivate a service | P | Missing |
| SVC-7 | Tax handling and whether prices include tax | TBD | Missing |

**Acceptance criteria**

- [ ] Price is zero or more; duration is a positive whole number of minutes.
- [ ] A new service with a category appears in the marketplace without developer work.
- [ ] Changing a price does not change already confirmed appointments.

### 4.10 Stylist and staff management (STF)

| ID | Requirement | Source | Status |
|---|---|---|---|
| STF-1 | Add and edit stylists (name, email) | B, R | Partial |
| STF-2 | Edit specialty and biography | P | Missing |
| STF-3 | Assign services and branches to stylists | P | Missing |
| STF-4 | Add and edit staff with a role | B, R | Partial (role is free text) |
| STF-5 | Invite a new stylist or staff member to set a password | P | Missing |
| STF-6 | Deactivate access | P | Missing |

**Acceptance criteria**

- [ ] Roles come from a fixed list, and an owner cannot grant platform roles.
- [ ] A deactivated person cannot sign in and existing sessions end.
- [ ] A person's record belongs to exactly one tenant unless multi-salon staff are approved (TBD).

### 4.11 Working hours, holidays and availability (AVL)

| ID | Requirement | Source | Status |
|---|---|---|---|
| AVL-1 | Set salon working hours by day | B, R | Partial (day is free text; one row per range) |
| AVL-2 | Set hours per branch, with breaks | P | Missing |
| AVL-3 | Record holidays and closures | B, R | Partial (salon-wide, single dates) |
| AVL-4 | Stylist sets weekly availability | B, R | Partial |
| AVL-5 | Date-specific time off and leave approval | TBD | Missing |

**Acceptance criteria**

- [ ] Days are chosen from the seven weekdays; end is after start; ranges do not overlap.
- [ ] Closures remove slots immediately.
- [ ] Adding a closure over existing bookings warns and lists them (handling TBD).

### 4.12 Owner calendars (CAL)

The owner portal has **two separate calendars**.

| ID | Requirement | Source | Status |
|---|---|---|---|
| CAL-1 | **Appointment calendar**: all the salon's appointments by time | B | Partial (weekly list, read only) |
| CAL-2 | **Stylist calendar**: appointments and availability side by side per stylist | B | Partial (grouped list; no availability; idle stylists hidden) |
| CAL-3 | Day and week views with previous, next and today | P | Missing (date picker only) |
| CAL-4 | Filter by branch and stylist | P | Partial (stylist only) |
| CAL-5 | Open an appointment and confirm, reschedule, cancel, complete or mark no-show | P | Missing |
| CAL-6 | Create walk-in or phone bookings | P | Missing |
| CAL-7 | Changes by others appear without manual reload | B | Missing. Required freshness TBD |

**Acceptance criteria**

- [ ] The two calendars are separate screens with separate permissions. *(Met.)*
- [ ] Every active stylist appears in the stylist calendar, including those with no bookings.
- [ ] Times display in the salon's time zone.
- [ ] All appointments in the range are shown, none lost to pagination.
- [ ] Owners see only their tenant's appointments.

### 4.13 Stylist portal and personal calendar (STY)

| ID | Requirement | Source | Status |
|---|---|---|---|
| STY-1 | Personal calendar of the stylist's own appointments | B | Partial (weekly list; scoping Unverified) |
| STY-2 | Dashboard and appointment list | R | Partial (generic, read only) |
| STY-3 | Edit own name and phone | R | Partial (also offers "Add record") |
| STY-4 | Manage own availability | B, R | Partial |
| STY-5 | Update status of own appointments | TBD | Missing |
| STY-6 | Which customer details a stylist may see | TBD | |

**Acceptance criteria**

- [ ] A stylist never receives another stylist's appointments, even by editing a request.
- [ ] A stylist cannot open owner screens. *(Met in frontend.)*
- [ ] New and changed bookings appear within the agreed freshness time.

### 4.14 Customer management (CUS)

| ID | Requirement | Source | Status |
|---|---|---|---|
| CUS-1 | Owner lists the salon's customers | B, R | Partial (read only, no search) |
| CUS-2 | View a customer's visit history with this salon | P | Missing |
| CUS-3 | Search, notes and preferences | TBD | Missing |
| CUS-4 | Consent for marketing messages | TBD | Missing |

**Acceptance criteria**

- [ ] A salon sees only customers who have booked with it, and only history with it.
- [ ] Contact details are visible only to permitted roles.

### 4.15 Subscription plans and billing (SUB)

| ID | Requirement | Source | Status |
|---|---|---|---|
| SUB-1 | Operator creates and edits plans (name, price, billing interval) | B, R | Implemented (interval is a select: monthly or yearly) |
| SUB-2 | Owner sees the current subscription | B, R | Partial (read only) |
| SUB-3 | Choose, change and cancel a plan | B | Missing |
| SUB-4 | Invoices, renewals, failed payments | B | Missing |
| SUB-5 | Plan limits, trial period, grace period, suspension | TBD | Missing |

**Acceptance criteria**

- [ ] A plan change takes effect by a written rule (TBD) and is recorded.
- [ ] Plan limits are enforced by the server.
- [ ] Suspension rules state what a salon and its customers can still do (TBD).

### 4.16 Payments (PAY)

No payment is collected today, and the booking screen says so.

| ID | Requirement | Source | Status |
|---|---|---|---|
| PAY-1 | Whether customers pay online, at the salon, or a deposit | TBD | Missing |
| PAY-2 | Payment provider (subscriptions and bookings) | TBD | Missing |
| PAY-3 | Card data is entered only on the provider's hosted or embedded form | P | Missing |
| PAY-4 | Refunds and reconciliation | TBD | Missing |
| PAY-5 | Paid-required bookings stay disabled until the server enforces payment | R | Holds (no payment exists) |

**Acceptance criteria** (apply once PAY-1 is decided)

- [ ] A booking that needs payment is confirmed only after the server verifies it.
- [ ] Repeated payment callbacks have one effect.
- [ ] The platform stores no card numbers.

### 4.17 Notifications (NTF)

| ID | Requirement | Source | Status |
|---|---|---|---|
| NTF-1 | Notify on registration, confirmation, change and cancellation | B | Missing |
| NTF-2 | Appointment reminders | TBD | Missing |
| NTF-3 | Channels: email, SMS, messaging app, push | TBD | Missing |
| NTF-4 | User preferences and opt-out | TBD | Missing |

**Acceptance criteria**

- [ ] A failed notification does not undo a booking and is retried.
- [ ] Messages are in English and contain no secrets.
- [ ] Recipients, timing and templates are approved (TBD).

### 4.18 Super Admin portal (ADM)

| ID | Requirement | Source | Status |
|---|---|---|---|
| ADM-1 | Separate application and deployment | B | Partial (separate app; no deployment configuration) |
| ADM-2 | Private randomised entry URL | B, R | Implemented |
| ADM-3 | MFA is mandatory | B | Partial (trusts the server's `mfa_verified`) |
| ADM-4 | MFA enrollment and recovery | P | Missing |
| ADM-5 | View tenants; approve and suspend | B | Partial (view only) |
| ADM-6 | View users and subscriptions | R | Partial (read only) |
| ADM-7 | Manage plans and global categories | R | Partial (no delete) |
| ADM-8 | View audit logs and reports | R | Partial (generic table) |
| ADM-9 | Platform settings | R | Partial (read only) |

**Acceptance criteria**

- [ ] The public build contains no admin screen or link. *(Met.)*
- [ ] Without the correct entry token the login page returns 404. *(Met.)*
- [ ] No admin access is possible without completed MFA, including by calling the API directly.
- [ ] Every admin change is recorded with who, what and when.

### 4.19 Role-based access and permissions (RBAC)

| ID | Requirement | Source | Status |
|---|---|---|---|
| RBAC-1 | Four roles (section 2) | R | Implemented |
| RBAC-2 | Read and write permission per screen | R | Implemented; names are provisional |
| RBAC-3 | The server enforces every role and permission | B | Unverified |
| RBAC-4 | Owners manage their staff's permissions | B | Missing |
| RBAC-5 | Custom roles | TBD | Missing |

**Acceptance criteria**

- [ ] A written role and permission matrix is approved.
- [ ] Hiding a menu item is never the only control.
- [ ] Removing a permission takes effect on the next request.

### 4.20 Multi-tenant data isolation (TEN)

| ID | Requirement | Source | Status |
|---|---|---|---|
| TEN-1 | Definition of a tenant: one salon business with its branches (proposed) | P | TBD |
| TEN-2 | Tenant scope comes from the authenticated session, never from the request | R | Frontend sends no tenant id; server Unverified |
| TEN-3 | Every read and write is tenant scoped | B | Unverified |
| TEN-4 | Customers are platform-wide and visible to a salon only through their bookings with it | P | TBD |

**Acceptance criteria**

- [ ] Automated tests try every tenant-owned resource with another tenant's id and get 403 or 404.
- [ ] Lists, reports, calendars and exports contain only the caller's tenant.
- [ ] Caches never serve one tenant's data to another.

## 5. Business rules and validation

"Frontend" means checked in `frontend/apps/`. Every rule also needs server enforcement, which is Unverified.

| ID | Rule | Source | Frontend |
|---|---|---|---|
| BR-1 | A hold lasts 120 seconds | B, R | Displayed from `expires_at` |
| BR-2 | A stylist cannot have overlapping bookings or holds | R | Server only |
| BR-3 | The server's price is authoritative | R | Displayed only |
| BR-4 | A booking has 1 to 20 distinct services | R | Checked |
| BR-5 | Repeating a request with the same `request_id` has one effect | R | Sent |
| BR-6 | The old appointment is kept until its replacement is confirmed | R | Server only |
| BR-7 | Currency is INR | R | Checked on holds |
| BR-8 | Times are shown in Asia/Kolkata; salons in other time zones are TBD | R | Applied |
| BR-9 | Password 12 to 128 characters | R | Checked at registration |
| BR-10 | Name 1 to 120; valid email; phone up to 30 characters | R | Checked |
| BR-11 | Price zero or more; duration a positive integer | R | Checked |
| BR-12 | Management text fields up to 500 characters, not blank | R | Checked |
| BR-13 | Super Admin requires MFA | B | Partly checked |
| BR-14 | Sample data is development only and cannot be booked | R | Enforced |
| BR-15 | Cancellation and reschedule limits | TBD | Follows server flags |
| BR-16 | Minimum notice and furthest advance booking | TBD | Not checked |
| BR-17 | Buffer time between appointments | TBD | Not checked |

## 6. Non-functional requirements

All numeric targets are **proposed** and need approval.

| ID | Area | Requirement | Status |
|---|---|---|---|
| NFR-1 | Security | HTTPS everywhere; HttpOnly, Secure, SameSite cookies; security headers including CSP and HSTS; rate limiting | Partial |
| NFR-2 | Security | No secrets in source, logs or browser code | Met in repository |
| NFR-3 | Performance | 95th percentile: pages interactive within 2.5 s on 4G, API reads within 500 ms | Not measured |
| NFR-4 | Scalability | Initial number of salons, bookings per day and concurrent users | TBD |
| NFR-5 | Availability | 99.5% monthly; backup with tested restore; recovery targets TBD | Missing |
| NFR-6 | Reliability | Booking is correct under concurrent load | Unverified |
| NFR-7 | Accessibility | WCAG 2.1 AA, keyboard operable | Not assessed |
| NFR-8 | Usability | Responsive on phones, tablets and desktops; consistent theme | Not visually tested |
| NFR-9 | Localisation | English content; INR; configurable time zone later | Partial |
| NFR-10 | Privacy | Data minimisation, consent, retention and deletion. Applicable law TBD; India's Digital Personal Data Protection Act 2023 is a likely candidate to confirm with legal advice | Missing |
| NFR-11 | Auditability | Record sign-ins and every privileged or booking change | Unverified |
| NFR-12 | Observability | Structured logs, error tracking, health checks, alerts | Missing |
| NFR-13 | Maintainability | Type checked, linted, tested in CI | Partial (types only, and the build fails today) |
| NFR-14 | Compatibility | Current two versions of Chrome, Edge, Safari and Firefox | Not tested |

**Acceptance criteria:** each NFR has an automated check or a recorded test before launch.

## 7. Phase-wise implementation status

Phases 5 to 8 are recorded together in [PHASE5-8.md](../PHASE5-8.md). Which work belonged to which of those four phases is TBD.

| Phase | Intended scope | Delivered in frontend | Outstanding |
|---|---|---|---|
| 1 | Two apps, shared UI, fail-closed routes ([README](../README.md)) | Done | Build currently fails |
| 2 | Sign-in, session, sign-out, MFA flag ([PHASE2](../PHASE2.md)) | Done | Real contract, rate limits, MFA enrollment and recovery |
| 3 | Home, discovery, salon and stylist pages ([PHASE3](../PHASE3.md)) | Done with defects | Geo search, pagination, category handling |
| 4 | Registration, booking, hold, cancel, reschedule, profile ([PHASE4](../PHASE4.md)) | Done with defects | Server guarantees, verification, payments |
| 5–8 | Owner, calendars, stylist and admin screens ([PHASE5-8](../PHASE5-8.md)) | Partial: generic list and edit screens, weekly agendas | Workflows, actions, branch support, billing, permissions |
| Backend (all phases) | API, database, migrations | Missing from repository | Everything |

No phase is complete end to end.

## 8. Open business decisions (TBD register)

| No. | Decision | Blocks |
|---|---|---|
| 1 | Is there an existing backend? | Everything server side |
| 2 | Tenant definition, and can one person own or work in several salons? | Data model, TEN |
| 3 | Role and permission matrix, including receptionist or branch manager | RBAC, STF |
| 4 | Category model: global, per salon or both | SVC, MKT |
| 5 | Payment model and provider | PAY, BKG |
| 6 | Subscription plans, limits, trial and suspension | SUB, ADM |
| 7 | Cancellation, reschedule, no-show and notice rules | LCY |
| 8 | Appointment statuses | LCY, CAL |
| 9 | Notification channels and events | NTF |
| 10 | Salon onboarding and approval | SAL, ADM |
| 11 | One or several stylists per multi-service booking | STL, BKG |
| 12 | Calendar freshness target | CAL |
| 13 | Volumes, availability and performance targets | NFR |
| 14 | Data protection obligations and retention | NFR-10 |

## 9. Reconciliation with the Product Owner baseline

[REQUIREMENTS_BASELINE.md](REQUIREMENTS_BASELINE.md) was provided on 2026-12-13. Both files are drafts until the Product Owner says which takes precedence.

| Baseline | IDs here |
|---|---|
| FR-01 public homepage | MKT-1 (no homepage requirement here) |
| FR-02, FR-03 role access and tenant isolation | RBAC-3, TEN-3 |
| FR-04 to FR-07 dashboard and calendars | OWN-1, CAL-1, CAL-2, STY-1 |
| FR-08, FR-09 services and availability | SVC-1, STL-2, AVL-1 to AVL-4 |
| FR-10 to FR-12 booking, conflicts, lifecycle | BKG, HLD, BR-2, LCY |
| FR-13, FR-14 Super Admin | ADM, CON-4 |

| Difference | Baseline | Here |
|---|---|---|
| Accessibility target | WCAG 2.2 AA | WCAG 2.1 AA (NFR-7) |
| Calendar views | Day, week and month | Day and week (CAL-3) |
| Conflict prevention | Approved capacity and exclusive resources | No stylist overlap (BR-2) |
| Homepage | dasalon.com as inspiration only, no copied assets | Not stated |
| Nearby salon search | Not stated | Required (MKT-3) |
