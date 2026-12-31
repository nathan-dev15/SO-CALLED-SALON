# Choose each stylist's branch (in Availability)

Status: draft plan, waiting for Product Owner approval.

## Problem
A stylist works at one branch. The backend can set it (`PATCH /partner/stylists`, value `branch`),
and customer booking offers a stylist only at that branch, but no owner screen has the choice. New
stylists therefore land in the primary branch and stay there.

## What the owner gets
- Availability: beside the selected stylist, "Works at" with a list of active branches.
- Choosing another branch asks to confirm, then moves the stylist. The picker follows.
- A branch with no stylists says so and offers to move one there.
- One branch per stylist. Weekly hours and leave go with the stylist.

## Rules
- A move is refused while the stylist has future confirmed bookings at the current branch; the
  screen lists them. Nothing is cancelled or moved for the customer.
- Choosing the branch the stylist is already in changes nothing and logs nothing.
- The button is disabled while saving; a second request cannot apply twice (the same per-stylist
  lock as the other availability saves).
- Logged in `audit.events` as `stylist.branch_changed` with the old and new branch ids.
- Customers holding a slot at the old branch at that moment: confirm refuses it.

## Backend
`PUT /api/v1/partner/availability/{stylist_id}/branch` `{branch_id}` -> `{changed}`; 404 unknown
stylist or branch, 409 bookings at the current branch. `POST .../check` also accepts `{branch_id}`
and returns those bookings. Owner only, permission `tenant_admin.stylists.write`. No migration.

## Tasks (after stage 1 is joined)
| Who | Work |
|---|---|
| Vikram | Route, conflict check, lock, log, tests |
| Surya | Confirm re-checks the stylist is still in the held branch |
| Meera | "Works at" control, confirm step, empty-branch state, tests |
| Rahul, Divya | Security check and testing with stage 1 |

## Not included
Several branches per stylist, hours per branch, services per stylist (stage 3).
