"""Cleanup worker grants: flip expired holds, purge old sent emails.

T6's `cleanup_worker.py` was written to two designs that are both sound and already
documented (BOOKING_SCENARIOS.md's "confirm repeated after the hold was purged (kept 24h)"
semantics for holds; TASK_QUEUE.md / SPRINT_PLAN.md's "sent emails deleted after 90 days"
(rule 8) for the outbox), but the grants `salon_worker` needs to run either statement were
never added:

* `release_expired_holds` runs `UPDATE booking.holds SET status='released', updated_at=now()
  WHERE status='active' AND expires_at <= now()`. 0007 gave `salon_worker` only SELECT and
  DELETE on `booking.holds` (both scoped to `OLD_HOLD`, the 24h-later purge window) -- no
  UPDATE grant at all. The status flip happens in a different, earlier window (expired but
  not yet 24h old), so the UPDATE policy uses its own predicate, `EXPIRING_HOLD`, rather than
  reusing `OLD_HOLD`.

  Proved against real PostgreSQL, in two stages, that the UPDATE grant and its own policy are
  not enough by themselves:
  1. With only the UPDATE policy added, the worker's own `UPDATE ... WHERE status='active'
     AND expires_at <= now()` -- run directly, no ORM involved -- updated zero rows. An
     UPDATE's row scan is also governed by whatever SELECT policies apply, and the only one
     that did, `holds_salon_worker_select`'s `OLD_HOLD`, hid the row (it is nowhere near 24h
     past expiry) before the UPDATE policy was ever consulted.
  2. Adding a second, OR'd SELECT policy on `EXPIRING_HOLD` let the UPDATE find the row, but
     then failed with "new row violates row-level security policy": PostgreSQL also checks
     the *new* row against the applicable SELECT policies, and a row the UPDATE just flipped
     to 'released' satisfies neither `OLD_HOLD` (not 24h old) nor `EXPIRING_HOLD` itself
     (no longer 'active'). The SELECT policy's predicate was changed to `HOLD_PAST_EXPIRY`,
     time-only, so it stays true for the same row both before and after the flip.
  `holds_salon_worker_select`'s own `OLD_HOLD` policy is untouched and still in force (OR'd
  with the new one); this only widens what `salon_worker` may additionally see.
* `purge_sent_emails` runs `DELETE FROM messaging.email_outbox WHERE status='sent' AND
  sent_at < now() - interval '90 days'`. 0002 gave `salon_worker` SELECT and a column-limited
  UPDATE on `messaging.email_outbox`, but no DELETE grant at all.

Revision ID: 0010
Revises: 0009
"""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

# Only an active hold whose expiry has passed -- never an already-released or still-live one.
# Distinct from 0007's OLD_HOLD (the 24h-later purge window used for SELECT/DELETE). Used as
# the UPDATE policy's USING: which existing rows the worker may flip.
EXPIRING_HOLD = "status = 'active' AND expires_at <= clock_timestamp()"
# The one new state release_expired_holds ever writes; narrower than EXPIRING_HOLD because the
# row no longer satisfies "status = 'active'" once the worker has flipped it. The UPDATE
# policy's WITH CHECK.
RELEASED_HOLD = "status = 'released'"
# Time only, deliberately without a status test: the SELECT policy that lets the UPDATE's row
# scan find the row before the flip, and keeps seeing the same row (now 'released') after it,
# so the new row still passes an applicable SELECT policy. A superset of EXPIRING_HOLD and of
# 0007's OLD_HOLD; OR'd with both, it only widens what salon_worker may see, never narrows it.
HOLD_PAST_EXPIRY = "expires_at <= clock_timestamp()"

# Matches 0002's existing salon_worker policies on this table (plain status test, no extra
# time predicate duplicated in row security -- the 90 day cutoff stays in the worker's SQL).
SENT_EMAIL = "status = 'sent'"

# (table, command, name, using, check). Commands without a policy are refused.
POLICIES = (
    # A second, OR'd SELECT policy: UPDATE can only touch what a SELECT policy also lets the
    # role see, both before and after the flip, and the existing holds_salon_worker_select
    # (OLD_HOLD) is the wrong window here.
    ("booking.holds", "SELECT", "holds_salon_worker_select_expiring", HOLD_PAST_EXPIRY, None),
    ("booking.holds", "UPDATE", "holds_salon_worker_update", EXPIRING_HOLD, RELEASED_HOLD),
    ("messaging.email_outbox", "DELETE", "email_outbox_salon_worker_delete", SENT_EMAIL, None),
)

GRANTS = (
    "UPDATE (status, updated_at) ON booking.holds TO salon_worker",
    "DELETE ON messaging.email_outbox TO salon_worker",
)


def _run(statement: str) -> None:
    # Driver-level execution, so `:` and `%` in the SQL are not read as parameters.
    op.get_bind().exec_driver_sql(statement, execution_options={"no_parameters": True})


def upgrade() -> None:
    for table, command, name, using, check in POLICIES:
        statement = f"CREATE POLICY {name} ON {table} FOR {command} TO salon_worker"
        if using:
            statement += f" USING ({using})"
        if check:
            statement += f" WITH CHECK ({check})"
        _run(statement)
    for grant in GRANTS:
        _run(f"GRANT {grant}")


def downgrade() -> None:
    _run("REVOKE UPDATE (status, updated_at) ON booking.holds FROM salon_worker")
    _run("REVOKE DELETE ON messaging.email_outbox FROM salon_worker")
    _run("DROP POLICY holds_salon_worker_update ON booking.holds")
    _run("DROP POLICY holds_salon_worker_select_expiring ON booking.holds")
    _run("DROP POLICY email_outbox_salon_worker_delete ON messaging.email_outbox")
