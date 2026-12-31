r"""`app/jobs/cleanup_worker.py` against the real `salon_worker` login (D-018 rule 8).

T6's claimed "Done" status ("`cleanup_worker.py` releases expired holds and purges 90-day
sent emails; 32 email worker unit tests pass") had no test anywhere in this repo that called
`release_expired_holds` or `purge_sent_emails` against a real database connection, let alone
the real `salon_worker` login the worker actually runs as in production -- this was the
thinnest DB-level coverage in the booking/email area before this file was added. It was
written expecting both tests to fail (see git history for the original, audit-only version
of this docstring), and they did, for two separate reasons:

- `release_expired_holds` did `UPDATE booking.holds SET status='released', updated_at=now()
  WHERE ...` against grants that gave `salon_worker` only SELECT and DELETE on that table
  (migrations/versions/0007_booking.py), never UPDATE -- permission-denied on every run.
  Fixed by migrations/versions/0010_worker_cleanup_grants.py (scoped UPDATE (status,
  updated_at), policy EXPIRING_HOLD).
- Even with that grant, the function's docstring wrongly claimed stylist claims for the hold
  were "removed by the FK CASCADE on the hold row's status update" -- `ON DELETE CASCADE`
  only fires on a DELETE of the referenced row, never on an UPDATE of one of its columns, so
  an expired hold's slot stayed permanently claimed. Fixed in `release_expired_holds` itself:
  it now deletes the matching `stylist_claims` rows directly, using the DELETE grant
  `salon_worker` already had on that table (migrations/versions/0007_booking.py, EXPIRED_CLAIM)
  -- no new grant was needed for this part.
- `purge_sent_emails` did `DELETE FROM messaging.email_outbox WHERE status='sent' AND
  sent_at < cutoff` against grants that gave `salon_worker` only SELECT and a column-limited
  UPDATE on that table (migrations/versions/0002_identity_audit_outbox.py), never DELETE --
  same failure mode. Fixed by migration 0010 (DELETE, policy status='sent').

Both tests below now pass.

A third, separate risk worth flagging even though it is not asserted directly below:
`CleanupWorker.run_once()` wraps each call in `try: ... except Exception: logger.error(...)`.
That means in production this does not crash and does not alert -- it silently does nothing,
forever, every poll, while looking "up". A worker that only logs and never raises on a
permission error is much harder to notice than one that crashes.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.db.session import Database
from app.jobs.cleanup_worker import purge_sent_emails, release_expired_holds
from tests.db.conftest import Data
from tests.db.salon_data import make_salon

from .conftest import People


@pytest.fixture
def salon(su):
    return make_salon(Data(su))


@pytest.fixture
def customer(su):
    return People(su).add()


@pytest.fixture
def worker_database(database):
    connection = Database(database.url("WORKER_DATABASE_URL"))
    yield connection
    connection.dispose()


def test_release_expired_holds_frees_the_hold_and_its_claim(su, salon, customer, worker_database):
    """An expired active hold should become non-active and its stylist claim should be gone
    afterwards -- otherwise the slot it claimed stays blocked forever, and a hold that never
    actually expires (from the stylist's point of view) defeats the entire "120 second hold"
    design.
    """
    start = datetime.now(UTC) + timedelta(hours=4)
    end = start + timedelta(minutes=30)
    hold_id = uuid4()
    with su.transaction():
        su.execute(
            "INSERT INTO booking.holds"
            " (id, tenant_id, customer_id, branch_id, stylist_id, starts_at, ends_at,"
            " expires_at, total, status, request_id, request_hash)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, now() - interval '1 minute', 300,"
            " 'active', %s, 'h')",
            (hold_id, salon.tenant, customer.id, salon.branch, salon.stylist, start, end, uuid4()),
        )
        su.execute(
            "INSERT INTO booking.stylist_claims"
            " (tenant_id, stylist_id, during, booking_key, hold_id, expires_at)"
            " VALUES (%s, %s, tstzrange(%s, %s, '[)'), %s, %s, now() - interval '1 minute')",
            (salon.tenant, salon.stylist, start, end, hold_id, hold_id),
        )

    with worker_database.transaction() as session:
        released = release_expired_holds(session)
    assert released >= 1  # the database is shared: other tests' holds may have expired too

    status = su.execute(
        "SELECT status FROM booking.holds WHERE id = %s", (hold_id,)
    ).fetchone()
    assert status is not None and status[0] != "active", (
        "the expired hold is still 'active' -- release_expired_holds did not actually change it"
    )

    claim = su.execute(
        "SELECT 1 FROM booking.stylist_claims WHERE hold_id = %s", (hold_id,)
    ).fetchone()
    assert claim is None, (
        "the expired hold's stylist claim still exists -- the slot it claimed is still "
        "blocked even though the hold itself expired"
    )


def test_purge_sent_emails_deletes_only_old_sent_rows(su, customer, worker_database):
    """Sent emails older than 90 days should be gone; a recent sent email and a pending one
    must survive.
    """
    old_sent = uuid4()
    recent_sent = uuid4()
    pending = uuid4()
    with su.transaction():
        for event_id, status, sent_at in (
            (old_sent, "sent", "now() - interval '91 days'"),
            (recent_sent, "sent", "now() - interval '1 day'"),
            (pending, "pending", "NULL"),
        ):
            su.execute(
                f"INSERT INTO messaging.email_outbox"
                f" (user_id, kind, event_id, status, sent_at)"
                f" VALUES (%s, 'account_exists', %s, %s, {sent_at})",
                (customer.id, event_id, status),
            )

    with worker_database.transaction() as session:
        purged = purge_sent_emails(session)
    assert purged == 1

    remaining = {
        row[0]
        for row in su.execute("SELECT event_id FROM messaging.email_outbox").fetchall()
    }
    assert old_sent not in remaining, "the 91-day-old sent email was not purged"
    assert recent_sent in remaining, "purge_sent_emails deleted a sent email that is not old"
    assert pending in remaining, "purge_sent_emails deleted a row that was never sent"
