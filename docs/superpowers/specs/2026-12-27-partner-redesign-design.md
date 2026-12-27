# Salon owner portal redesign (design only)

Status: approved by the Product Owner on 2026-12-27, option A. Nothing is built.

## Why

The Super Admin portal has been redesigned. The salon owner portal still uses one plain page for
almost every screen. Owners should get the same look.

## Goals

- Every owner screen and the owner sign-in page follow the Super Admin design.
- Everything an owner can do today, they can still do.
- Works on a phone.

## Not included

- No backend or database changes.
- No search, filters, sorting or numbered pages. Lists keep "Next page".
- No new actions (no delete buttons, no customer editing, no category editing).
- The stylist portal, the customer site and Super Admin look and behave as they do today.

## Approaches considered

| Approach | Gives | Costs |
|---|---|---|
| **A. Design only** (chosen) | Same look | Lists stay without search or filters |
| B. Design plus server lists | Same behaviour as Super Admin | Backend work on five endpoints |

The Product Owner first asked for B, then chose A. B can be a later plan.

## One fix inside the frontend

The customers API takes `limit` and `offset`, but the screen sends a cursor the API does not read,
and the API sends no next-page marker. A salon with more than 50 customers sees only 50. The
screen will page with `offset`. No backend change.

## Screens

Menu: Home (Overview); Bookings (Appointments, Appointment calendar, Stylist calendar); Salon
(Salon profile, Branches, Categories, Services); Team (Stylists, Working hours, Stylist day off,
Holidays); Business (Customers, Subscription). An item shows only with its read permission. The
profile menu shows the owner's name and Sign out.

| Screen | Layout |
|---|---|
| Sign in | Super Admin sign-in style; same fields and messages |
| Overview | Six metric cards |
| Appointments | Table with status badges; Mark complete and No show on rows that are confirmed and ended |
| Services, Branches, Working hours, Holidays | Table; add and edit in a side panel |
| Stylists | Table with add, edit, resend invitation and deactivate (asks first) |
| Customers, Categories | Read-only table |
| Salon profile | One card with Edit; delete-account panel below |
| Appointment and Stylist calendar | Restyled week view |
| Stylist day off | Stylist picker and day-off card |
| Subscription | Plan summary card |

Every screen keeps the suspended-salon banner and its messages. Add and edit show only with write
permission. No inline styles (content security policy).
