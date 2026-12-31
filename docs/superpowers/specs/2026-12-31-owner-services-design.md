# Owner "Services & pricing": list and CRUD (2026-12-31)

Requested by the Product Owner with a screenshot: service, category, price, duration, customer group,
stylists and status, with search, a filter, sorting, pages, Add and Edit, in the redesigned look.

## Decisions
- Built on `feat/owner-availability`: "stylists of a service" is `salon.stylist_service_exclusions`
  (0043) seen from the service's side. One table, so this page and the Availability page always agree.
- There is no delete. Bookings point at services and the owner's role holds no DELETE (0004). A service
  is deactivated: customers can no longer book it, bookings already made stay. It can be activated again.
- The list is the Super Admin list, moved to `@salon/ui/list`, so both portals use one copy.
- Not in this change: reading or writing Excel files (awaiting the Product Owner), and showing the
  customer group to customers.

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
