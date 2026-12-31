# Owner "Services & pricing": list and CRUD (2026-12-31)

Requested by the Product Owner with a screenshot: service, category, price, duration, customer group,
stylists and status, with search, a filter, sorting, pages, Add and Edit, in the redesigned look.

## Decisions
- Built on `feat/owner-availability`: "stylists of a service" is `salon.stylist_service_exclusions`
  (0043) seen from the service's side. One table, so this page and the Availability page always agree.
- There is no delete. Bookings point at services and the owner's role holds no DELETE (0004). A service
  is deactivated: customers can no longer book it, bookings already made stay. It can be activated again.
- The list is the Super Admin list, moved to `@salon/ui/list`, so both portals use one copy.
- Not in this change: showing the customer group to customers.

## Excel template and bulk upload (Product Owner approved 2026-12-31)
The page gains "Download Excel template" and an "Import from Excel" flow beside "Add service".

- **Template** `GET /services/template` -> an `.xlsx` whose first row is the exact column names —
  `Service name, Price, Duration (minutes), Category, Customer group, Stylists` — each with a cell
  comment explaining its format, and data-validation dropdowns on the Category column (the salon's active
  categories, held on a hidden sheet so a long list still fits) and the Customer group column
  (`Everyone, Men, Women, Kids`) for the first 500 data rows. Stylists is free text: stylist names
  separated by commas, blank meaning every stylist. Permission `services.write`.
- **Preview** `POST /services/import/preview` (multipart `file`) -> `{total, valid, invalid,
  adding:[{row, name, price, duration_minutes, category, customer_group, stylists}], problems:[{row,
  messages:[…]}]}`. Never inserts. `row` is the 1-based spreadsheet row number.
- **Commit** `POST /services/import` (multipart `file`) -> `{added}` when the file is clean; otherwise
  422 `import_has_problems` (the file changed since preview — re-check). Inserts all-or-nothing in one
  transaction under the `catalog` lock; every inserted service is one `service.created` audit row.
- **Add-only.** Upload never edits or deactivates an existing service. A row whose name matches an
  existing service (active or deactivated, case-insensitive) is a problem, not an update.
- **Safety.** `.xlsx` only (sniffed `PK\x03\x04`, not the name or Content-Type); at most 2 MiB; at most
  500 data rows; empty, corrupt, wrong-header or non-spreadsheet files are refused with a clear message,
  never a stack trace. Parsed read-only with a hard row cap so a crafted file cannot exhaust memory.
- **Per-row validation** reuses the same rules as Add: name 1–120 chars no NUL, price `0`–`99999999.99`,
  duration 1–1440 whole minutes, Category must be an active category, Customer group one of the four
  (blank = Everyone), Stylists must name active stylists (blank = every stylist; an unknown or
  ambiguous name is a problem). A name repeated within the file is a problem on the later row.

## Database
`0045`: `salon.services.customer_group text NOT NULL DEFAULT 'everyone'`, CHECK in
`everyone, men, women, kids`; `UPDATE (customer_group)` to `salon_tenant`.

## API (`/api/v1/partner/services`, permissions unchanged)
- `GET ?search&status=active|inactive&category&customer_group&sort&desc&limit&cursor` ->
  `{rows, next_cursor?, total, all_total, options{status, category, customer_group}}`. Inactive services
  are now listed too. `search` matches the name or the category.
  `sort`: `name` (default), `category`, `price`, `duration`, `customer_group`, `stylists`, `status`, `recent`.
  Row values: `name, price, duration_minutes, category, customer_group, active, stylists` ("Arun, Kumar")
  and `stylist_ids` (joined with `,`). Only active stylists count.
- `GET /choices` -> `{categories: [name], stylists: [{id, name}]}`: what the form offers.
- `POST {values: {name, price, duration_minutes, category, customer_group?, stylist_ids?}}`.
  `stylist_ids` left out means every stylist; an empty list means nobody yet, so not bookable.
- `PATCH {id, values}`: any of the above, and `active`. What is left out stays.
- Refusals: 404 a service of another salon; 409 `service_name_taken`, or `service_name_inactive` when a
  deactivated service holds the name; 422 a bad value, an unknown category, a repeated or unknown stylist.

## Rules
1. Names are unique in the salon ignoring case, deactivated ones included. A repeated Add is a 409.
2. Writes take the salon's `catalog` lock, then each stylist's lock in ascending id order: the order of
   the booking engine, so the two cannot deadlock.
3. A stylist who joins later performs every service until told otherwise (0043). Inactive stylists keep
   what is stored for them.
4. Changing stylists, price or duration never changes a booking already made.
5. Every real change is one `audit.events` row with the new values; saving without a change writes none.
