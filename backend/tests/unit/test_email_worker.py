import logging
import re
import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.security import hash_token
from app.integrations.mail.sender import SendError
from app.jobs import email_worker
from app.jobs.db_outbox import DatabaseOutbox
from app.jobs.email_worker import (
    LEASE,
    LINK_LIFETIMES,
    EmailWorker,
    build_outbox,
    main,
)
from app.jobs.outbox import ClaimedEmail

NOW = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
BASE_URL = "https://salon.example"
ADDRESS = "asha@example.com"
INVITATION = ClaimedEmail(
    email_id=uuid4(),
    kind="invitation",
    attempt=1,
    recipient=ADDRESS,
    recipient_name="Asha",
    recipient_status="invited",
    salon_name="Glow",
)
RESET = replace(
    INVITATION, kind="password_reset", recipient_status="active", salon_name=None
)
VERIFICATION = replace(
    INVITATION, kind="email_verification", recipient_status="active", salon_name=None
)


class FakeOutbox:
    def __init__(self, *rows, record_error: Exception | None = None):
        self.rows = list(rows)
        self.claims: list[dict] = []
        self.results: list[tuple] = []
        self.record_error = record_error

    def claim(self, **arguments):
        self.claims.append(arguments)
        if not self.rows:
            return None
        row = self.rows.pop(0)
        if isinstance(row, Exception):
            raise row
        return row

    def record(self, *, email_id, outcome, next_attempt_at=None):
        if self.record_error:
            raise self.record_error
        self.results.append((email_id, outcome, next_attempt_at))


class FakeSender:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.sent = []

    def send(self, message):
        if self.error:
            raise self.error
        self.sent.append(message)


def handle(row, error=None):
    outbox, sender = FakeOutbox(row), FakeSender(error)
    assert EmailWorker(outbox, sender, BASE_URL, clock=lambda: NOW).run_once()
    [(email_id, outcome, next_attempt_at)] = outbox.results
    assert email_id == row.email_id
    return outbox, sender, outcome, next_attempt_at


def token_in(message) -> str:
    return re.search(r"#token=([A-Za-z0-9_-]+)", message.text).group(1)


@pytest.mark.parametrize(
    ("row", "path", "lifetime"),
    [
        (INVITATION, "/invitation/accept", "72 hours"),
        (RESET, "/password/reset", "30 minutes"),
        (VERIFICATION, "/verify-email", "24 hours"),
    ],
)
def test_the_sent_link_matches_the_hash_given_to_the_claim(row, path, lifetime):
    outbox, sender, outcome, next_attempt_at = handle(row)
    [message] = sender.sent
    token = token_in(message)
    assert len(token) == 43
    assert f"{BASE_URL}{path}#token={token}" in message.text
    assert lifetime in message.text
    [claim] = outbox.claims
    assert re.fullmatch(r"\d{6}", claim.pop("code"))
    assert claim == {
        "token_hash": hash_token(token), "lifetimes": LINK_LIFETIMES, "lease": LEASE
    }
    assert (outcome, next_attempt_at) == ("sent", None)


def test_the_email_code_is_sent_and_never_logged(caplog):
    row = replace(INVITATION, kind="owner_email_code", salon_name=None)
    with caplog.at_level(logging.INFO):
        outbox, sender, outcome, _ = handle(row)
    code = outbox.claims[0]["code"]
    [message] = sender.sent
    assert code in message.text and code in message.html
    assert "10 minutes" in message.text and "http" not in message.text
    assert outcome == "sent" and code not in caplog.text


def test_lifetimes_are_those_of_the_design():
    assert LINK_LIFETIMES == {
        "invitation": timedelta(hours=72),
        "password_reset": timedelta(minutes=30),
        "email_verification": timedelta(hours=24),
    }


def test_nothing_due():
    outbox, sender = FakeOutbox(), FakeSender()
    assert not EmailWorker(outbox, sender, BASE_URL).run_once()
    assert not outbox.results and not sender.sent


@pytest.mark.parametrize(("attempt", "minutes"), [(1, 1), (2, 5), (3, 15), (4, 60)])
def test_a_failure_is_retried_with_backoff(attempt, minutes):
    _, _, outcome, next_attempt_at = handle(
        replace(RESET, attempt=attempt), SendError("TimeoutError")
    )
    assert (outcome, next_attempt_at) == ("retry", NOW + timedelta(minutes=minutes))


@pytest.mark.parametrize("error", [SendError("TimeoutError"), RuntimeError("boom")])
def test_the_fifth_failure_is_final(error):
    _, _, outcome, next_attempt_at = handle(replace(RESET, attempt=5), error)
    assert (outcome, next_attempt_at) == ("failed", None)


def test_a_permanent_refusal_is_final_at_once():
    _, _, outcome, _ = handle(RESET, SendError("recipient_refused", permanent=True))
    assert outcome == "failed"


def test_an_unexpected_error_is_retried():
    _, _, outcome, _ = handle(RESET, RuntimeError("boom"))
    assert outcome == "retry"


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (replace(RESET, token_used=True), "skipped"),
        (replace(RESET, recipient=None), "skipped"),
        (replace(RESET, recipient_status="disabled"), "skipped"),
        (replace(INVITATION, recipient_status="anonymised"), "skipped"),
        (replace(RESET, attempt=6), "failed"),  # left at five attempts by a crash
        (replace(RESET, kind="unknown_kind_xyz"), "failed"),  # truly unknown kinds
    ],
)
def test_rows_that_must_not_be_sent(row, expected):
    _, sender, outcome, next_attempt_at = handle(row)
    assert (outcome, next_attempt_at) == (expected, None)
    assert not sender.sent


BOOKING_SNAPSHOT = {
    "starts_at": "2026-12-20T10:00:00+05:30",
    "ends_at": "2026-12-20T11:00:00+05:30",
    "services": ["Haircut"],
    "total": "500.00",
}
BOOKING_CONFIRMED = replace(
    INVITATION,
    kind="booking_confirmed",
    recipient_status="active",
    snapshot=BOOKING_SNAPSHOT,
)


@pytest.mark.parametrize(
    "kind",
    ["booking_confirmed", "booking_rescheduled", "booking_cancelled"],
)
def test_booking_email_is_sent_without_a_token(kind):
    row = replace(BOOKING_CONFIRMED, kind=kind)
    _, sender, outcome, _ = handle(row)
    assert outcome == "sent"
    assert len(sender.sent) == 1
    msg = sender.sent[0]
    assert "2026-12-20" in msg.text or "Haircut" in msg.text or "500" in msg.text


REJECTED = replace(
    INVITATION, kind="salon_rejected", recipient_status="active", salon_name="Glow"
)
APPROVED = replace(
    INVITATION, kind="salon_approved", recipient_status="active", salon_name="Glow"
)
ACCOUNT_EXISTS = replace(
    INVITATION, kind="account_exists", recipient_status="active", salon_name=None
)


def test_a_rejection_names_the_salon_and_carries_no_link():
    _, sender, outcome, _ = handle(REJECTED)
    assert outcome == "sent"
    [message] = sender.sent
    assert message.to == ADDRESS
    assert "Glow" in message.subject and "not approved" in message.subject
    assert "http" not in message.text and "token" not in message.text.lower()
    assert "<a " not in message.html


def test_an_approval_names_the_salon_and_carries_no_link():
    _, sender, outcome, _ = handle(APPROVED)
    assert outcome == "sent"
    [message] = sender.sent
    assert message.to == ADDRESS
    assert "Glow" in message.subject and "approved" in message.subject
    assert "not approved" not in message.subject
    assert "http" not in message.text and "token" not in message.text.lower()
    assert "<a " not in message.html


def test_a_rejection_with_html_in_the_salon_name_is_escaped():
    _, sender, _, _ = handle(replace(REJECTED, salon_name="<b>Glow</b>\nBcc: x@evil.test"))
    [message] = sender.sent
    assert "<b>" not in message.html
    assert "\n" not in message.subject  # no header injection


def test_account_exists_is_sent_instead_of_failing_as_an_unsupported_kind():
    _, sender, outcome, _ = handle(ACCOUNT_EXISTS)
    assert outcome == "sent"
    assert "already have" in sender.sent[0].text
    assert "http" not in sender.sent[0].text


@pytest.mark.parametrize("row", [REJECTED, APPROVED, ACCOUNT_EXISTS])
def test_notices_are_not_sent_to_a_gone_recipient(row):
    for gone in (replace(row, recipient=None), replace(row, recipient_status="anonymised")):
        _, sender, outcome, _ = handle(gone)
        assert outcome == "skipped" and not sender.sent


def test_a_resend_after_a_crash_carries_a_new_token():
    """The worker dies between sending and recording; the row is claimed again."""
    sender = FakeSender()
    dying = FakeOutbox(RESET, record_error=ConnectionError())
    with pytest.raises(ConnectionError):
        EmailWorker(dying, sender, BASE_URL).run_once()
    EmailWorker(FakeOutbox(replace(RESET, attempt=2)), sender, BASE_URL).run_once()
    first, second = sender.sent
    assert token_in(first) != token_in(second)


@pytest.mark.parametrize(
    "error",
    [None, SendError("TimeoutError"), RuntimeError(f"could not reach {ADDRESS}")],
)
def test_logs_hold_the_row_and_result_but_no_address_token_link_or_body(caplog, error):
    caplog.set_level(logging.DEBUG)
    worker = EmailWorker(
        FakeOutbox(INVITATION), FakeSender(error), BASE_URL, token_factory=lambda: "T0KEN"
    )
    worker.run_once()
    assert str(INVITATION.email_id) in caplog.text
    assert "kind=invitation attempt=1 result=" in caplog.text
    for secret in (ADDRESS, "T0KEN", "salon.example", "Asha", "Glow"):
        assert secret not in caplog.text
    assert ADDRESS not in repr(INVITATION) and "Asha" not in repr(INVITATION)


class StopWhenIdle(threading.Event):
    """Records each wait and ends the loop after `waits` of them."""

    def __init__(self, waits=1):
        super().__init__()
        self.waited: list[float] = []
        self._waits = waits

    def wait(self, timeout=None):
        self.waited.append(timeout)
        if len(self.waited) >= self._waits:
            self.set()
        return self.is_set()


def test_the_loop_drains_due_rows_and_then_waits():
    outbox, stop = FakeOutbox(RESET, INVITATION), StopWhenIdle()
    EmailWorker(outbox, FakeSender(), BASE_URL).run(stop, poll_seconds=5)
    assert len(outbox.results) == 2
    assert stop.waited == [5]


def test_the_loop_survives_a_database_failure_and_logs_only_its_type(caplog):
    outbox = FakeOutbox(ConnectionError(f"password for {ADDRESS}"), RESET)
    stop = StopWhenIdle(waits=2)
    EmailWorker(outbox, FakeSender(), BASE_URL).run(stop)
    assert len(outbox.results) == 1
    assert "ConnectionError" in caplog.text
    assert ADDRESS not in caplog.text


def test_the_loop_waits_after_a_failed_record():
    stop = StopWhenIdle()
    outbox = FakeOutbox(RESET, record_error=ConnectionError())
    EmailWorker(outbox, FakeSender(), BASE_URL).run(stop)
    assert stop.waited == [email_worker.POLL_SECONDS]


ENV = {
    "APP_ENV": "test",
    "EMAIL_SENDER": "file",
    "EMAIL_FROM": "no-reply@salon.example",
    "WEB_BASE_URL": BASE_URL,
    "WORKER_DATABASE_URL": "postgresql+psycopg://worker:db-secret@localhost/x",
}


@pytest.fixture
def quiet_logging(monkeypatch):
    """Keep `main` from replacing the handlers of the test process."""
    monkeypatch.setattr(email_worker, "configure_logging", lambda level: None)


def test_main_refuses_to_start_with_a_missing_setting(capsys):
    assert main({**ENV, "EMAIL_FROM": ""}) == 2
    assert "EMAIL_FROM" in capsys.readouterr().err


def test_main_refuses_a_bad_database_url_without_repeating_it(capsys, quiet_logging):
    assert main({**ENV, "WORKER_DATABASE_URL": "not a url db-secret"}) == 2
    error = capsys.readouterr().err
    assert "WORKER_DATABASE_URL" in error and "db-secret" not in error


def test_the_outbox_is_the_database_one_on_a_login_without_roles():
    outbox = build_outbox(ENV["WORKER_DATABASE_URL"])  # makes no connection
    assert isinstance(outbox, DatabaseOutbox)
    assert not outbox._database.roles


def test_main_runs_the_worker_until_stopped(quiet_logging):
    outbox, urls, stop = FakeOutbox(), [], StopWhenIdle()

    def factory(url):
        urls.append(url)
        return outbox

    assert main(ENV, outbox_factory=factory, stop=stop) == 0
    assert urls == [ENV["WORKER_DATABASE_URL"]]
    assert len(outbox.claims) == 1
