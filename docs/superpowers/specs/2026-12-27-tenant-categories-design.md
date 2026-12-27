# Tenant categories — design

Approved by the Product Owner on 2026-12-27. Added to release 1 of owner onboarding.

## Intent

The Super Admin keeps a list of business types (Unisex Salon, Spa and so on) and picks one for
each tenant when creating it. This is separate from **Service categories**, which group services.

## Behaviour

- **Platform → Tenant categories**, following the Product Owner's screenshot: heading
  "Tenant categories", text "Business types you can choose when adding a tenant.", "Add category",
  a search box, a status filter (All statuses, Active, Inactive), a count, and a table of
  Category, Tenants, Order, Status, Actions (Edit, Delete). Listed by order, then name.
- Add and edit use a pop-up with name, order (whole number) and status. Names are unique
  whatever their capitals. A new category's order defaults to the largest one plus 10.
- Delete works only for a category no tenant uses; otherwise the answer says to set it inactive.
- **Create tenant** has a required Category dropdown of the active categories in order.
- The category of an existing tenant is blank until the Super Admin edits it. The edit pop-up
  offers the same dropdown. An inactive category a tenant already has stays on that tenant.

## Seeded list, in steps of 10

Unisex Salon, Beauty Parlour (Ladies), Men's Salon / Barber Shop, Spa, Massage Centre,
Makeup Artist (Solo), Bridal Makeup Studio, Hair Stylist (Solo), Nail Studio,
Skin & Beauty Clinic, Tattoo Studio, Mehndi Artist, Kids Salon, Home Service Beautician,
Ayurveda & Wellness Centre, Beauty Academy.

## Approaches

1. **A list of its own (chosen):** table `platform.tenant_categories` and
   `salon.tenants.category_id`.
2. A "type" column on Service categories: less code, but mixes two meanings in one list and
   screen.
3. A fixed list in code: no CRUD, which the request asks for.

## Not included

Showing the category on the public website or filtering the tenant list by it.
