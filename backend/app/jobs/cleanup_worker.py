"""Periodic cleanup: expire stale holds and purge old sent emails.

Run via `python -m app.jobs.cleanup_worker`.

Operations (each in its own transaction, logged):
  - release_expired_holds: Set active holds whose `expires_at` has passed to 'released';
    StylistClaim rows for holds are removed by the FK CASCADE on the hold row's status update
    (they reference holds.id with ondelete=CASCADE in hold_items; stylist_claims reference
    hold_id with ondelete=CASCADE too).
  - purge_sent_emails: Delete email_outbox rows with status='sent' and sent_at older than
    90 days (rule 8: clean-up job removes sent emails after 90 days).
"""

import logging
import signal
import sys
import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, update

from app.core.logging import configure_logging
from app.db.envfile import load_env
from app.db.models.booking import Hold, HoldStatus
from app.db.models.messaging import EmailOutbox, EmailStatus
from app.db.session import Database

POLL_SECONDS = 60.0
EMAIL_PURGE_AGE = timedelta(days=90)

logger = logging.getLogger("app.jobs.cleanup_worker")


def release_expired_holds(session) -> int:
    """Mark active holds whose expires_at has passed as released.

    Stylist claims attached to those holds are deleted automatically by the
    ON DELETE CASCADE on stylist_claims.hold_id.
    """
    result = session.execute(
        update(Hold.__table__)
        .where(
            Hold.__table__.c.status == HoldStatus.ACTIVE,
            Hold.__table__.c.expires_at <= func.now(),
        )
        .values(status=HoldStatus.RELEASED, updated_at=func.now())
    )
    return result.rowcount


def purge_sent_emails(session) -> int:
    """Delete sent email_outbox rows older than EMAIL_PURGE_AGE (90 days)."""
    cutoff = datetime.now(UTC) - EMAIL_PURGE_AGE
    result = session.execute(
        delete(EmailOutbox.__table__).where(
            EmailOutbox.__table__.c.status == EmailStatus.SENT,
            EmailOutbox.__table__.c.sent_at < cutoff,
        )
    )
    return result.rowcount


class CleanupWorker:
    def __init__(self, database: Database) -> None:
        self._database = database

    def run_once(self) -> None:
        """Run one cleanup cycle (expired holds + old emails)."""
        try:
            with self._database.transaction() as session:
                released = release_expired_holds(session)
            if released:
                logger.info("cleanup: released %d expired hold(s)", released)
        except Exception as error:
            logger.error("cleanup: release_expired_holds failed: %s", type(error).__name__)

        try:
            with self._database.transaction() as session:
                purged = purge_sent_emails(session)
            if purged:
                logger.info("cleanup: purged %d sent email row(s)", purged)
        except Exception as error:
            logger.error("cleanup: purge_sent_emails failed: %s", type(error).__name__)

    def run(self, stop: threading.Event, poll_seconds: float = POLL_SECONDS) -> None:
        """Run cleanup in a loop until `stop` is set."""
        while not stop.is_set():
            self.run_once()
            stop.wait(poll_seconds)


def main(env=None, *, stop: threading.Event | None = None) -> int:


    env = load_env() if env is None else env
    database_url = (env.get("WORKER_DATABASE_URL") or "").strip()
    if not database_url:
        print("cleanup worker: Missing required settings: WORKER_DATABASE_URL", file=sys.stderr)
        return 2

    log_level = (env.get("LOG_LEVEL") or "INFO").upper()
    configure_logging(log_level)

    try:
        database = Database(database_url)
    except Exception:
        print("cleanup worker: WORKER_DATABASE_URL is not a database URL", file=sys.stderr)
        return 2

    worker = CleanupWorker(database)
    if stop is None:
        stop = threading.Event()
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: stop.set())
    logger.info("cleanup worker started")
    worker.run(stop)
    logger.info("cleanup worker stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
