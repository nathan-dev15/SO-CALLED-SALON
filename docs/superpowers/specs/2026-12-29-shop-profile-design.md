# Shop profile (salon owner portal)

**Asked by:** Product Owner, 2026-12-29, with a screenshot. He chose to start without further design
questions, so lines marked *(our call)* are the team's defaults. Branches as a module come later.

## What the owner gets

`/partner/salon`, titled **Shop profile**, lead "Control what customers see in the marketplace."
Two columns (one on a phone):

- **Business details** card, edited in place, one full-width "Save changes" button. Fields in order:
  logo, banner, shop name, category, address, area, city, state, PIN code, phone, available chairs,
  description.
- **Marketplace preview** card: banner (a neutral drawing when none), logo, shop name, category,
  "area, city", and **Preview listing**, which opens `/salons/{listing_id}`. When the shop is not listed
  yet, say so and what is missing in general terms (approval, a city, a service, a stylist) instead.

The close-account panel stays below. An owner without write permission sees the values, not the form.

## Decisions

- Chairs are shown only; they never limit a booking *(our call)*.
- Location is text. No map: that needs an outside map service *(our call)*.
- Logo and banner: JPEG or PNG, up to 5 MiB, through the existing upload flow. The browser also refuses a
  logo under 200x200 px and a banner under 1200x400 px *(our call)*; the server enforces type, size and
  that the file is a real image, not the dimensions.
- An image is uploaded when chosen and attached when the form is saved. Each can be removed.
- The owner may choose any active business category. A retired one the shop already has is kept until changed.
- `address`, `phone`, `description`, `chairs`, category and images belong to the salon (`salon.tenants`).
  `city`, `area`, `state`, `postal_code` belong to its primary branch, as city and area do today.

## Contract (frozen; ask the Team Lead to change it)

### Database, migration `0041_shop_profile.py` (down_revision `0040`)

`salon.tenants` gains `logo_upload_id uuid NULL`, `banner_upload_id uuid NULL` (no foreign key, like
`identity.users.avatar_upload_id`) and `chairs integer NOT NULL DEFAULT 0`, CHECK 0..200; 0 = not stated.

- `salon_tenant`: UPDATE on `tenants(logo_upload_id, banner_upload_id, chairs, category_id)` and on
  `branches(state, postal_code)`; SELECT on `platform.tenant_categories(id, name, active, position)` with a
  select policy `true`.
- `salon_public`: SELECT on `tenants(logo_upload_id, banner_upload_id)`.
- Row security stays forced; an owner still reaches only their own tenant. No other role gains anything.

### `GET /api/v1/partner/salon` (existing, `tenant_admin.salon.read`)

One row; every key always present: `name, address, phone, city, area, state, postal_code, description`
(text, `""` when empty), `chairs` (integer, 0 = not stated), `category_id, category` (`""` when none),
`logo_upload_id, banner_upload_id` (`""` when none), `listing_id` (primary branch id, `""` when none).

### `PATCH /api/v1/partner/salon` (existing, `tenant_admin.salon.write`)

`{id, values}`, any of: the text fields above; `postal_code` `""` or six digits not starting with 0;
`chairs` 0..200, a whole number; `category_id` a uuid; `logo_upload_id`, `banner_upload_id` a uuid or `""`
to remove. Answers the row. 422 `category_not_available` (unknown, or retired and not the stored one);
422 `image_not_available` unless the file is the caller's own, ready, and an image. One audit event.
Branch routes keep their fields.

### `GET /api/v1/partner/salon/categories` (new, `tenant_admin.salon.read`)

`ModuleData` rows `{id, values: {name}}`, active business categories by position then name.
Frontend variable `TENANT_ADMIN_SALON_CATEGORIES_PATH`.

### `GET /public/salons` and `/public/salons/{id}`

Each salon also carries `logo_url` and `banner_url`: text, or `null` when none or unreadable. A missing
image never fails the list, and the images are read in one query, not one per salon.

### Images in the browser (CSP is `img-src 'self'`)

- Owner: `/partner/salon-image/{logo|banner}`, session required, streams the caller's own salon's image.
- Marketplace: `/salon-image/{salon id}/{logo|banner}`, looks the address up from the public salon.
- Both follow `app/category-image/[id]/route.ts`: JPEG/PNG only, `redirect: 'error'`, a time limit, 404
  otherwise. Neither accepts a URL or an upload id from the browser.

## Tasks

| Task | Owner | Branch | Files |
|---|---|---|---|
| SP-1 | Karthik | `feat/SP-1-db` | migration 0041, `backend/tests/db/` |
| SP-2 | Vikram | `feat/SP-2-api` | `modules/salons/`, the category and upload reads it needs, unit tests, `docs/API_CONTRACT.md` |
| SP-3 | Meera | `feat/SP-3-owner` | `apps/web/features/partner/`, `app/partner/`, `features/management/config.ts`, `apps/web/.env.example` |
| SP-4 | Priya | `feat/SP-4-market` | `apps/web/features/marketplace/`, `app/salons/`, `app/salon-image/` |
| SP-5 | Divya | none, reports only | functional QA on the running app |
| SP-6 | Rahul | none, reports only | security review of the merged branch |

At most three agents at once. Task branches merge into `feat/shop-profile` after review; merging that into
`development` needs the Product Owner.
