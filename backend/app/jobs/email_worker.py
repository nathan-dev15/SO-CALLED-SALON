"""Sends the queued account emails: `python -m app.jobs.email_worker`.

For each row: claim it and store the hash of a new link token (committed), send outside any
transaction, then record the result. A worker that dies after sending sends again with a new
token, so only the newest email's link works. Logs carry the row id, kind, attempt and result,
never an address, token, link or body.
"""

import logging
import secrets
import signal
import sys
import threading
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import ArgumentError

from app.core.config import ConfigurationError
from app.core.logging import configure_logging
from app.core.security import hash_token, new_token
from app.db.envfile import load_env
from app.db.models.messaging import MAX_ATTEMPTS, EmailKind
from app.db.outbox import CODE_LIFETIME, RETRY_DELAYS
from app.db.session import Database
from app.integrations.mail import templates
from app.integrations.mail.sender import EmailSender, OutgoingEmail, SendError
from app.jobs.db_outbox import DatabaseOutbox
from app.jobs.outbox import ClaimedEmail, Outbox, Outcome
from app.jobs.settings import WorkerSettings, build_sender

LINK_LIFETIMES: Mapping[str, timedelta] = {
    EmailKind.INVITATION: timedelta(hours=72),
    EmailKind.PASSWORD_RESET: timedelta(minutes=30),
    # 24 h per BACKEND_API_DESIGN.md 4.4 ("Email verification | 24 h").
    EmailKind.EMAIL_VERIFICATION: timedelta(hours=24),
}
BOOKING_KINDS = frozenset(
    {
        EmailKind.BOOKING_CONFIRMED,
        EmailKind.BOOKING_RESCHEDULED,
        EmailKind.BOOKING_CANCELLED,
    }
)
# Messages with no link: nothing to store or expire, only text to send.
NOTICE_KINDS = frozenset(
    {
        EmailKind.ACCOUNT_EXISTS,
        EmailKind.SALON_REJECTED,
        EmailKind.SALON_APPROVED,
        EmailKind.OWNER_EMAIL_CODE,
    }
)
# How long a claimed row is hidden from other workers: well above the time one send can take.
LEASE = timedelta(minutes=5)
POLL_SECONDS = 5.0
NO_LONGER_WANTED = ("disabled", "anonymised")

logger = logging.getLogger("app.jobs.email_worker")


class EmailWorker:
    def __init__(
        self,
        outbox: Outbox,
        sender: EmailSender,
        web_base_url: str,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        token_factory: Callable[[], str] = new_token,
    ) -> None:
        self._outbox = outbox
        self._sender = sender
        self._web_base_url = web_base_url
        self._clock = clock
        self._token_factory = token_factory

    def run_once(self) -> bool:
        """Handle one due row. False when there is none."""
        # Made before the claim so that the claim can store its hash. Unused if not needed.
        token = self._token_factory()
        code = f"{secrets.randbelow(10**6):06d}"
        email = self._outbox.claim(
            token_hash=hash_token(token), lifetimes=LINK_LIFETIMES, lease=LEASE, code=code
        )
        if email is None:
            return False
        outcome, reason = self._deliver(email, token, code)
        next_attempt_at = None
        if outcome == "retry":
            next_attempt_at = self._clock() + RETRY_DELAYS[email.attempt - 1]
        logger.log(
            logging.WARNING if outcome in ("retry", "failed") else logging.INFO,
            "email %s kind=%s attempt=%d result=%s reason=%s",
            email.email_id,
            email.kind,
            email.attempt,
            outcome,
            reason,
        )
        self._outbox.record(
            email_id=email.email_id, outcome=outcome, next_attempt_at=next_attempt_at
        )
        return True

    def run(self, stop: threading.Event, poll_seconds: float = POLL_SECONDS) -> None:
        """Work until `stop` is set, waiting only when nothing is due or something failed."""
        while not stop.is_set():
            try:
                worked = self.run_once()
            except Exception as error:
                # The type only: a database error message can carry values.
                logger.error("email worker cycle failed: %s", type(error).__name__)
                worked = False
            if not worked:
                stop.wait(poll_seconds)

    def _deliver(self, email: ClaimedEmail, token: str, code: str) -> tuple[Outcome, str]:
        is_booking = email.kind in BOOKING_KINDS
        if not is_booking and email.kind not in LINK_LIFETIMES and email.kind not in NOTICE_KINDS:
            return "failed", "unsupported_kind"
        if not is_booking and email.token_used:
            return "skipped", "token_used"
        if email.recipient is None or email.recipient_status in NO_LONGER_WANTED:
            return "skipped", "recipient_unavailable"
        if email.attempt > MAX_ATTEMPTS:
            return "failed", "attempts_exhausted"
        try:
            self._sender.send(self._render(email, email.recipient, token, code))
        except SendError as error:
            return self._after_error(email, error.reason, permanent=error.permanent)
        except Exception as error:
            return self._after_error(email, type(error).__name__, permanent=False)
        return "sent", "accepted"

    def _after_error(
        self, email: ClaimedEmail, reason: str, *, permanent: bool
    ) -> tuple[Outcome, str]:
        final = permanent or email.attempt >= MAX_ATTEMPTS
        return ("failed" if final else "retry"), reason

    def _render(
        self, email: ClaimedEmail, recipient: str, token: str, code: str
    ) -> OutgoingEmail:
        if email.kind == EmailKind.OWNER_EMAIL_CODE:
            return templates.owner_email_code(
                to=recipient, name=email.recipient_name, code=code, valid_for=CODE_LIFETIME
            )
        if email.kind == EmailKind.BOOKING_CONFIRMED:
            return templates.booking_confirmed(
                to=recipient,
                name=email.recipient_name,
                salon_name=email.salon_name,
                snapshot=email.snapshot,
            )
        if email.kind == EmailKind.BOOKING_RESCHEDULED:
            return templates.booking_rescheduled(
                to=recipient,
                name=email.recipient_name,
                salon_name=email.salon_name,
                snapshot=email.snapshot,
            )
        if email.kind == EmailKind.BOOKING_CANCELLED:
            return templates.booking_cancelled(
                to=recipient,
                name=email.recipient_name,
                salon_name=email.salon_name,
                snapshot=email.snapshot,
            )
        if email.kind == EmailKind.SALON_REJECTED:
            return templates.salon_rejected(
                to=recipient, name=email.recipient_name, salon_name=email.salon_name
            )
        if email.kind == EmailKind.SALON_APPROVED:
            return templates.salon_approved(
                to=recipient, name=email.recipient_name, salon_name=email.salon_name
            )
        if email.kind == EmailKind.ACCOUNT_EXISTS:
            return templates.account_exists(to=recipient, name=email.recipient_name)
        valid_for = LINK_LIFETIMES[email.kind]
        if email.kind == EmailKind.INVITATION:
            return templates.invitation(
                to=recipient,
                name=email.recipient_name,
                salon_name=email.salon_name,
                url=templates.link(self._web_base_url, templates.INVITATION_PATH, token),
                valid_for=valid_for,
            )
        if email.kind == EmailKind.PASSWORD_RESET:
            return templates.password_reset(
                to=recipient,
                name=email.recipient_name,
                url=templates.link(self._web_base_url, templates.PASSWORD_RESET_PATH, token),
                valid_for=valid_for,
            )
        if email.kind == EmailKind.EMAIL_VERIFICATION:
            return templates.email_verification(
                to=recipient,
                name=email.recipient_name,
                url=templates.link(
                    self._web_base_url, templates.EMAIL_VERIFICATION_PATH, token
                ),
                valid_for=valid_for,
            )
        # Unreachable while LINK_LIFETIMES and this dispatch are kept in step: `_deliver`
        # already refused any kind not in LINK_LIFETIMES or BOOKING_KINDS. Raising here
        # instead of silently falling through to another kind's template is the point:
        # a kind added to LINK_LIFETIMES without a branch here must fail loudly.
        raise ValueError(f"no template wired for email kind {email.kind!r}")


def build_outbox(database_url: str) -> Outbox:
    """The outbox on the worker login. No connection is made until the first claim."""
    try:
        return DatabaseOutbox(Database(database_url))
    except (ArgumentError, ValueError):
        # `from None`: the parser's message repeats the URL, password included.
        raise ConfigurationError("WORKER_DATABASE_URL is not a database URL") from None


def main(
    env: Mapping[str, str] | None = None,
    *,
    outbox_factory: Callable[[str], Outbox] = build_outbox,
    stop: threading.Event | None = None,
) -> int:
    try:
        settings = WorkerSettings.from_env(load_env() if env is None else env)
        configure_logging(settings.log_level)
        outbox = outbox_factory(settings.worker_database_url)
    except ConfigurationError as error:
        print(f"email worker: {error}", file=sys.stderr)
        return 2
    worker = EmailWorker(outbox, build_sender(settings), settings.web_base_url)
    if stop is None:
        stop = threading.Event()
        for signal_number in (signal.SIGINT, signal.SIGTERM):
            signal.signal(signal_number, lambda *_: stop.set())
    logger.info("email worker started")
    worker.run(stop)
    logger.info("email worker stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
