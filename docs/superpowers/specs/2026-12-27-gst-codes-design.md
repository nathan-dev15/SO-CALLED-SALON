# GST codes

**Date:** 2026-12-27. **Asked by:** Product Owner.

## Intent

The Super Admin keeps the list of GST service codes and rates, and says which one applies to each service category. Salon owners do nothing.

## Scope

- A `platform` table of GST codes: code (6 digits, unique), name, description, rate (percent, 0 to 100, two decimals), ITC allowed (yes/no), used for (`salon_service` or `platform_fee`), active.
- Super Admin API: list, add, edit and delete under `/api/v1/admin/gst-codes`, with its own read and write permissions.
- Super Admin page "GST codes" under Commercial, in the shared list design.
- Service categories get an optional GST code. Only active `salon_service` codes are offered. A code in use cannot be deleted.

**Not in scope:** calculating or showing GST on bookings, invoices or subscriptions.

## Seed

| Code | Name | Rate | ITC | Used for |
|---|---|---|---|---|
| 999721 | Hairdressing and barber services | 5 | No | salon_service |
| 999722 | Cosmetic treatment, manicuring and pedicuring | 5 | No | salon_service |
| 999723 | Physical well-being services (spa, massage, steam) | 5 | No | salon_service |
| 999729 | Other beauty treatment services | 5 | No | salon_service |
| 998314 | Information technology design and development (SaaS / platform fees) | 18 | Yes | platform_fee |
| 998315 | Hosting and IT infrastructure provisioning | 18 | Yes | platform_fee |

Rates and code choice are editable and should be confirmed by the business's accountant. Public sources disagree on which of 998314 and 998315 covers SaaS.

## Approaches

- **One code per service category (chosen):** the Super Admin decides once; no owner error.
- **Owner picks per service:** flexible, but owners can choose wrongly.
- **List only:** smallest, but the codes apply to nothing.
