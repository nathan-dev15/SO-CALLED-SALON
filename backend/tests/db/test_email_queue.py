"""`claim_due_email` and `record_email_result`, on the worker login."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.core.security import hash_token, new_token
from app.db.outbox import claim_due_email, enqueue_email, record_email_result
from app.db.roles import DbRole
from app.db.session import Scope
from app.db.tokens import issue_token

LIFETIMES = {"invitation": timedelta(hours=72), "password_reset": timedelta(minutes=30)}
LEASE = timedelta(minutes=5)


@pytest.fixture(autouse=True)
def empty_outbox(su):
    su.execute("DELETE FROM messaging.email_outbox")


def queue(api, user, tenant=None):
    with api.transaction(DbRole.AUTH, Scope()) as session:
        enqueue_email(session, kind="account_exists", event_id=uuid4(), user_id=user,
                      tenant_id=tenant)


def claim_in(session, token_hash=None):
    return claim_due_email(
        session, token_hash=token_hash or hash_token(new_token()), lifetimes=LIFETIMES,
        lease=LEASE,
    )


def claim(worker, token_hash=None):
    with worker.transaction() as session:
        return claim_in(session, token_hash)


def reset_link(api, user):
    with api.transaction(DbRole.AUTH) as session:
        token = issue_token(session, user_id=user, kind="password_reset")
        enqueue_email(session, kind="password_reset", event_id=token, user_id=user,
                      token_id=token)
    return token


def token_row(data, token) -> tuple:
    """(hash, minutes until expiry)."""
    hashed, minutes = data.connection.execute(
        "SELECT token_hash, round(extract(epoch FROM expires_at - clock_timestamp()) / 60)::int"
        " FROM identity.one_time_tokens WHERE id = %s",
        (token,),
    ).fetchone()
    return (None if hashed is None else bytes(hashed)), minutes


def record(worker, email, outcome, **options):
    with worker.transaction() as session:
        record_email_result(session, email_id=email.email_id, outcome=outcome, **options)


def row(data, email) -> tuple:
    """(status, attempts, sent, minutes until the next attempt)."""
    return data.connection.execute(
        "SELECT status, attempts, sent_at IS NOT NULL,"
        " round(extract(epoch FROM next_attempt_at - clock_timestamp()) / 60)::int"
        " FROM messaging.email_outbox WHERE id = %s",
        (email.email_id,),
    ).fetchone()


def make_due(data, email) -> None:
    data.connection.execute(
        "UPDATE messaging.email_outbox SET next_attempt_at = now() - interval '1 second'"
        " WHERE id = %s",
        (email.email_id,),
    )


def test_a_claim_counts_the_attempt_and_returns_what_sending_needs(api, worker, data):
    user, tenant = data.user(name="Asha"), data.tenant()
    queue(api, user, tenant)
    with worker.transaction() as session:
        email = claim_in(session)
        assert session.connection().exec_driver_sql(
            "SELECT app.current_tenant_id()"
        ).scalar_one() == tenant
    assert (email.kind, email.attempt, email.user_id, email.tenant_id) == (
        "account_exists", 1, user, tenant,
    )
    assert (email.recipient, email.recipient_name, email.recipient_status) == (
        f"{user.hex}@example.test", "Asha", "active",
    )
    assert email.salon_name == f"Salon {tenant.hex[:8]}"
    assert email.token_used is False
    assert user.hex not in repr(email)
    assert row(data, email) == ("pending", 1, False, 5)
    assert claim(worker) is None


def test_a_claim_stores_the_link_hash_with_its_lifetime(api, worker, data):
    token = reset_link(api, data.user())
    first, second = hash_token(new_token()), hash_token(new_token())
    email = claim(worker, first)
    assert (email.token_id, email.token_used, email.salon_name) == (token, False, None)
    assert token_row(data, token) == (first, 30)
    make_due(data, email)
    assert claim(worker, second).attempt == 2
    assert token_row(data, token) == (second, 30)  # only the newest link works


def test_an_invitation_gets_its_own_lifetime_and_the_salon_name(api, worker, data):
    user, tenant = data.user(status="invited"), data.tenant()
    membership = data.membership(tenant, user=user, status="invited")
    with api.transaction(DbRole.AUTH) as session:
        token = issue_token(session, user_id=user, kind="invitation", membership_id=membership)
        enqueue_email(session, kind="invitation", event_id=token, user_id=user,
                      tenant_id=tenant, token_id=token)
    email = claim(worker)
    assert email.salon_name == f"Salon {tenant.hex[:8]}"
    assert token_row(data, token)[1] == 72 * 60


def test_a_used_token_keeps_its_hash(api, worker, data):
    token = reset_link(api, data.user())
    data.connection.execute(
        "UPDATE identity.one_time_tokens SET used_at = now() WHERE id = %s", (token,)
    )
    assert claim(worker).token_used is True
    assert token_row(data, token) == (None, None)


def test_the_oldest_due_row_comes_first_and_later_ones_wait(api, worker, data):
    first, second, later = data.user(), data.user(), data.user()
    for user in (first, second, later):
        queue(api, user)
    for user, offset in ((first, "-2 minutes"), (second, "-1 minute"), (later, "1 hour")):
        data.connection.execute(
            "UPDATE messaging.email_outbox SET next_attempt_at = now() + %s::interval"
            " WHERE user_id = %s",
            (offset, user),
        )
    assert [claim(worker).user_id, claim(worker).user_id] == [first, second]
    assert claim(worker) is None


def test_two_workers_never_take_the_same_row(api, worker, data):
    queue(api, data.user())
    queue(api, data.user())
    with worker.transaction() as one:
        first = claim_in(one)
        with worker.transaction() as two:
            second = claim_in(two)
            with worker.transaction() as three:
                assert claim_in(three) is None
    assert first.email_id != second.email_id


@pytest.mark.parametrize("outcome", ["sent", "failed", "skipped"])
def test_a_final_outcome_is_stored_and_not_changed_again(api, worker, data, outcome):
    queue(api, data.user())
    email = claim(worker)
    record(worker, email, outcome)
    assert row(data, email)[:3] == (outcome, 1, outcome == "sent")
    record(worker, email, "retry")
    record(worker, email, "failed" if outcome != "failed" else "sent")
    assert row(data, email)[0] == outcome


def test_retry_uses_the_backoff_or_the_given_time_and_counts_nothing(api, worker, data):
    queue(api, data.user())
    for attempt, minutes in enumerate((1, 5, 15, 60), start=1):
        email = claim(worker)
        assert email.attempt == attempt
        record(worker, email, "retry")
        assert row(data, email) == ("pending", attempt, False, minutes)
        record(worker, email, "retry", next_attempt_at=datetime.now(UTC) + timedelta(hours=3))
        assert row(data, email) == ("pending", attempt, False, 180)
        make_due(data, email)
    last = claim(worker)
    record(worker, last, "retry")
    assert row(data, last)[:3] == ("failed", 5, False)
    make_due(data, last)
    assert claim(worker) is None


def test_with_no_attempt_left_the_claim_writes_nothing(api, worker, data):
    token = reset_link(api, data.user())
    first = hash_token(new_token())
    email = claim(worker, first)
    data.connection.execute(
        "UPDATE messaging.email_outbox SET attempts = 5,"
        " next_attempt_at = now() - interval '1 hour' WHERE id = %s",
        (email.email_id,),
    )
    before = row(data, email)
    stuck = claim(worker)
    assert (stuck.email_id, stuck.attempt) == (email.email_id, 6)
    assert row(data, email) == before
    assert token_row(data, token) == (first, 30)
    record(worker, stuck, "failed")
    assert row(data, email)[:2] == ("failed", 5)
    assert claim(worker) is None


def test_an_anonymised_recipient_has_no_address_and_is_skipped(api, worker, data):
    user = data.user()
    queue(api, user)
    data.connection.execute(
        "UPDATE identity.users SET status = 'anonymised', email = NULL, phone = '',"
        " anonymised_at = now() WHERE id = %s",
        (user,),
    )
    email = claim(worker)
    assert (email.recipient, email.recipient_status) == (None, "anonymised")
    record(worker, email, "skipped")
    assert row(data, email)[:2] == ("skipped", 1)


def test_a_claim_leaves_an_account_alone_while_its_link_is_replaced(api, worker, data):
    """The other lock order would deadlock with the cascade from the token to the row."""
    user = data.user()
    reset_link(api, user)
    with api.transaction(DbRole.AUTH) as session:
        newer = issue_token(session, user_id=user, kind="password_reset")
        assert claim(worker) is None  # does not wait, and takes no row lock
        enqueue_email(session, kind="password_reset", event_id=newer, user_id=user,
                      token_id=newer)
    assert claim(worker).token_id == newer


def test_a_rolled_back_claim_leaves_the_row_due(api, worker, data):
    queue(api, data.user())
    with pytest.raises(RuntimeError), worker.transaction() as session:
        claim_in(session)
        raise RuntimeError
    assert claim(worker).attempt == 1


def test_an_unknown_outcome_is_refused(api, worker, data):
    queue(api, data.user())
    email = claim(worker)
    with pytest.raises(ValueError):
        record(worker, email, "bounced")
