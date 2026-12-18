"""The email worker on the real worker login, with rows queued as the API queues them (EM-03).

Only the sending is faked. Links are used through the reset endpoint and `accept_invitation`.
"""

import logging
import re
import threading
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

from app.core.permissions import Role
from app.core.security import hash_token
from app.db import tokens
from app.db.models.identity import TokenKind
from app.db.models.messaging import EmailKind
from app.db.outbox import enqueue_email
from app.db.roles import DbRole
from app.db.session import Database, api_database
from app.integrations.mail.file_sender import FileEmailSender
from app.integrations.mail.sender import SendError
from app.jobs import email_worker
from app.jobs.db_outbox import DatabaseOutbox
from app.jobs.email_worker import EmailWorker
from app.main import create_app
from app.modules.identity.invitations import Invitations

from .conftest import log_in

FORGOT = "/api/v1/auth/password/forgot"
RESET = "/api/v1/auth/password/reset"
NEW_PASSWORD = "a replacement passphrase"
BASE_URL = "https://salon.example"


class Sender:
    """Records messages. `during` runs inside `send`; `error` is raised instead of accepting."""

    def __init__(self, error: Exception | None = None, during=None):
        self.error = error
        self.during = during
        self.sent = []

    def send(self, message):
        if self.during:
            self.during(message)
        if self.error:
            raise self.error
        self.sent.append(message)


class DiesBeforeRecording(DatabaseOutbox):
    """The process ends after the provider accepted and before the result is stored."""

    def record(self, **result):
        raise SystemExit


class StopWhenIdle(threading.Event):
    def __init__(self, waits=1):
        super().__init__()
        self.waited = 0
        self._waits = waits

    def wait(self, timeout=None):
        self.waited += 1
        if self.waited >= self._waits:
            self.set()
        return self.is_set()


@pytest.fixture(autouse=True)
def empty_outbox(su):
    su.execute("DELETE FROM messaging.email_outbox")


@pytest.fixture
def worker_database(database):
    connection = Database(database.url("WORKER_DATABASE_URL"))
    yield connection
    connection.dispose()


@pytest.fixture
def make_worker(worker_database):
    def make(sender, outbox_class=DatabaseOutbox):
        return EmailWorker(outbox_class(worker_database), sender, BASE_URL)

    return make


@pytest.fixture
def client(settings, clock, su):
    application = create_app(settings, clock=clock)
    yield TestClient(application)
    application.state.services.dispose()


@pytest.fixture
def api(database):
    connection = api_database(database.url("DATABASE_URL"))
    yield connection
    connection.dispose()


def forgot(client, person) -> None:
    assert client.post(FORGOT, json={"email": person.email}).status_code == 202


def reset(client, token) -> int:
    return client.post(RESET, json={"token": token, "password": NEW_PASSWORD}).status_code


def token_in(message) -> str:
    return re.search(r"#token=([A-Za-z0-9_-]{43})\n", message.text).group(1)


def rows(su) -> list[tuple]:
    """(status, attempts, sent, minutes until the next attempt), oldest first."""
    return su.execute(
        "SELECT status, attempts, sent_at IS NOT NULL,"
        " round(extract(epoch FROM next_attempt_at - clock_timestamp()) / 60)::int"
        " FROM messaging.email_outbox ORDER BY created_at"
    ).fetchall()


def make_due(su) -> None:
    su.execute(
        "UPDATE messaging.email_outbox SET next_attempt_at = now() - interval '1 second'"
        " WHERE status = 'pending'"
    )


def stored_link(su, person) -> tuple:
    """(hash, minutes until expiry) of the account's newest token."""
    hashed, minutes = su.execute(
        "SELECT token_hash, round(extract(epoch FROM expires_at - clock_timestamp()) / 60)::int"
        " FROM identity.one_time_tokens WHERE user_id = %s ORDER BY created_at DESC LIMIT 1",
        (person.id,),
    ).fetchone()
    return (None if hashed is None else bytes(hashed)), minutes


def test_a_reset_link_is_sent_recorded_and_works(client, su, people, make_worker, caplog):
    person = people.add(name="Asha Verma")
    forgot(client, person)
    sender = Sender()
    worker = make_worker(sender)
    caplog.set_level(logging.DEBUG)

    assert worker.run_once()

    [message] = sender.sent
    token = token_in(message)
    assert message.to == person.email
    assert f"{BASE_URL}/password/reset#token={token}" in message.text
    assert stored_link(su, person) == (hash_token(token), 30)
    assert [row[:3] for row in rows(su)] == [("sent", 1, True)]
    assert not worker.run_once()
    for secret in (person.email, token, "Asha Verma", BASE_URL):
        assert secret not in caplog.text
    assert reset(client, token) == 204
    assert log_in(client, person.email, Role.CUSTOMER, password=NEW_PASSWORD).status_code == 200


def test_an_invitation_names_the_salon_and_can_be_accepted(
    api, su, people, memberships, make_worker
):
    person = people.add(status="invited", verified=False)
    tenant_id = uuid.uuid4()
    membership = memberships.add(person.id, Role.STYLIST, tenant_id, status="invited")
    su.execute("UPDATE salon.tenants SET name = 'Glow' WHERE id = %s", (tenant_id,))
    with api.transaction(DbRole.AUTH) as session:
        Invitations(tokens).send(
            session,
            user_id=person.id,
            membership_id=membership.membership_id,
            tenant_id=tenant_id,
        )
    sender = Sender()

    assert make_worker(sender).run_once()

    [message] = sender.sent
    token = token_in(message)
    assert message.subject == "Your invitation to Glow"
    assert f"{BASE_URL}/invitation/accept#token={token}" in message.text
    assert stored_link(su, person) == (hash_token(token), 72 * 60)
    assert rows(su)[0][0] == "sent"
    with api.transaction(DbRole.AUTH) as session:
        accepted = tokens.accept_invitation(session, token_hash=hash_token(token))
    assert accepted == (person.id, membership.membership_id)


def test_an_email_verification_link_is_sent_recorded_and_works(api, su, people, make_worker):
    """Regression for the missing LINK_LIFETIMES/template entry (S4-T10 Bug 1): queued exactly
    as a real registration would (`issue_token` + `enqueue_email`, never raw SQL), the real
    `EmailWorker`/`DatabaseOutbox` must actually deliver it, not fail as `unsupported_kind`.
    """
    person = people.add(verified=False)
    with api.transaction(DbRole.AUTH) as session:
        token_id = tokens.issue_token(session, user_id=person.id, kind=TokenKind.EMAIL_VERIFICATION)
        enqueue_email(
            session,
            kind=EmailKind.EMAIL_VERIFICATION,
            event_id=token_id,
            user_id=person.id,
            token_id=token_id,
        )
    sender = Sender()

    assert make_worker(sender).run_once()

    [message] = sender.sent
    token = token_in(message)
    assert message.to == person.email
    assert message.subject == "Verify your email"
    assert f"{BASE_URL}/verify-email#token={token}" in message.text
    assert stored_link(su, person) == (hash_token(token), 24 * 60)
    assert [row[:3] for row in rows(su)] == [("sent", 1, True)]

    with api.transaction(DbRole.AUTH) as session:
        consumed = tokens.consume_token(
            session, token_hash=hash_token(token), kind=TokenKind.EMAIL_VERIFICATION
        )
    assert consumed.user_id == person.id


def test_the_claim_and_link_are_committed_before_sending(client, su, people, make_worker):
    person = people.add()
    forgot(client, person)
    seen = []

    def during(message):
        # Another connection: only committed data is visible.
        seen.append((rows(su)[0], stored_link(su, person)[0] == hash_token(token_in(message))))
        assert not make_worker(Sender()).run_once()  # the lease hides the row

    make_worker(Sender(during=during)).run_once()

    assert seen == [(("pending", 1, False, 5), True)]
    assert rows(su)[0][0] == "sent"


def test_a_failed_send_is_retried_later_with_a_new_link(client, su, people, make_worker):
    person = people.add()
    forgot(client, person)
    failed_links = []
    failing = Sender(SendError("TimeoutError"), during=lambda m: failed_links.append(token_in(m)))

    assert make_worker(failing).run_once()
    assert rows(su) == [("pending", 1, False, 1)]
    assert not make_worker(Sender()).run_once()  # not due yet

    make_due(su)
    sender = Sender()
    assert make_worker(sender).run_once()

    assert [row[:3] for row in rows(su)] == [("sent", 2, True)]
    assert reset(client, failed_links[0]) == 422
    assert reset(client, token_in(sender.sent[0])) == 204


def test_the_fifth_failure_ends_the_row(client, su, people, make_worker):
    forgot(client, people.add())
    worker = make_worker(Sender(SendError("TimeoutError")))
    for attempt, minutes in enumerate((1, 5, 15, 60), start=1):
        assert worker.run_once()
        assert rows(su) == [("pending", attempt, False, minutes)]
        make_due(su)

    assert worker.run_once()

    assert [row[:3] for row in rows(su)] == [("failed", 5, False)]
    make_due(su)
    assert not worker.run_once()


def test_a_permanent_refusal_ends_the_row_at_once(client, su, people, make_worker):
    forgot(client, people.add())
    make_worker(Sender(SendError("recipient_refused", permanent=True))).run_once()
    assert [row[:3] for row in rows(su)] == [("failed", 1, False)]


def test_a_row_left_at_five_attempts_is_failed_without_sending(
    client, su, people, make_worker
):
    forgot(client, people.add())
    su.execute("UPDATE messaging.email_outbox SET attempts = 5")
    sender = Sender()

    assert make_worker(sender).run_once()

    assert [row[:3] for row in rows(su)] == [("failed", 5, False)]
    assert not sender.sent


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE identity.users SET status = 'disabled' WHERE id = %s",
        "UPDATE identity.users SET status = 'anonymised', email = NULL, phone = '',"
        " anonymised_at = now() WHERE id = %s",
        "UPDATE identity.one_time_tokens SET used_at = now() WHERE user_id = %s",
    ],
    ids=["disabled", "anonymised", "token used"],
)
def test_a_link_no_longer_wanted_is_skipped(client, su, people, make_worker, change):
    person = people.add()
    forgot(client, person)
    su.execute(change, (person.id,))
    sender = Sender()

    assert make_worker(sender).run_once()

    assert [row[:3] for row in rows(su)] == [("skipped", 1, False)]
    assert not sender.sent


def test_two_workers_send_different_rows_at_the_same_time(client, su, people, make_worker):
    first, second = people.add(), people.add()
    forgot(client, first)
    forgot(client, second)
    both_sending = threading.Barrier(2, timeout=20)
    senders = [Sender(during=lambda _: both_sending.wait()) for _ in range(2)]
    threads = [threading.Thread(target=make_worker(sender).run_once) for sender in senders]

    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    assert sorted(m.to for s in senders for m in s.sent) == sorted([first.email, second.email])
    assert [row[:3] for row in rows(su)] == [("sent", 1, True)] * 2


def test_several_workers_send_every_row_exactly_once(client, su, people, make_worker):
    recipients = [people.add() for _ in range(12)]
    for person in recipients:
        forgot(client, person)
    senders = [Sender() for _ in range(3)]

    def drain(worker):
        while worker.run_once():
            pass

    threads = [threading.Thread(target=drain, args=(make_worker(s),)) for s in senders]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)

    assert sorted(m.to for s in senders for m in s.sent) == sorted(p.email for p in recipients)
    assert [row[:2] for row in rows(su)] == [("sent", 1)] * 12


def test_after_a_crash_it_is_sent_again_and_only_the_newest_link_works(
    client, su, people, make_worker
):
    forgot(client, people.add())
    sender = Sender()
    with pytest.raises(SystemExit):
        make_worker(sender, DiesBeforeRecording).run_once()
    assert [row[:2] for row in rows(su)] == [("pending", 1)]

    make_due(su)
    assert make_worker(sender).run_once()

    older, newer = (token_in(message) for message in sender.sent)
    assert older != newer
    assert [row[:2] for row in rows(su)] == [("sent", 2)]
    assert reset(client, older) == 422
    assert reset(client, newer) == 204


def test_a_newer_request_ends_the_link_already_sent(client, su, people, make_worker):
    person = people.add()
    sender = Sender()
    forgot(client, person)
    make_worker(sender).run_once()

    forgot(client, person)
    older = token_in(sender.sent[0])
    assert reset(client, older) == 422  # ended by the request, before anything is sent
    make_worker(sender).run_once()

    assert reset(client, older) == 422
    assert reset(client, token_in(sender.sent[1])) == 204


def test_a_link_replaced_during_the_send_leaves_only_the_new_row(
    client, su, people, make_worker
):
    person = people.add()
    forgot(client, person)
    sender = Sender(during=lambda _: forgot(client, person))

    assert make_worker(sender).run_once()

    assert [row[:3] for row in rows(su)] == [("pending", 0, False)]
    assert reset(client, token_in(sender.sent[0])) == 422


def test_an_unreachable_database_does_not_stop_the_worker(database, caplog):
    url = make_url(database.url("WORKER_DATABASE_URL")).set(port=1)
    unreachable = Database(url.render_as_string(hide_password=False))
    stop = StopWhenIdle(waits=2)

    EmailWorker(DatabaseOutbox(unreachable), Sender(), BASE_URL).run(stop)

    unreachable.dispose()
    assert stop.waited == 2
    assert "email worker cycle failed: OperationalError" in caplog.text
    assert url.password not in caplog.text


def test_main_connects_and_writes_the_link_to_a_file(
    database, client, su, people, tmp_path, monkeypatch
):
    monkeypatch.setattr(email_worker, "configure_logging", lambda level: None)
    monkeypatch.setattr(
        email_worker,
        "build_sender",
        lambda settings: FileEmailSender(settings.email_from, tmp_path),
    )
    forgot(client, people.add())
    env = {
        "APP_ENV": "test",
        "EMAIL_SENDER": "file",
        "EMAIL_FROM": "no-reply@salon.example",
        "WEB_BASE_URL": BASE_URL,
        "WORKER_DATABASE_URL": database.url("WORKER_DATABASE_URL"),
    }

    assert email_worker.main(env, stop=StopWhenIdle()) == 0

    [written] = tmp_path.iterdir()
    assert f"{BASE_URL}/password/reset#token=".encode() in written.read_bytes()
    assert [row[:3] for row in rows(su)] == [("sent", 1, True)]
