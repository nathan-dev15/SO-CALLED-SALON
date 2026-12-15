"""`app.db.tokens`: issue or replace, and use once."""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting
from uuid import uuid4

import pytest

from app.core.security import hash_token, new_token
from app.db.outbox import enqueue_email
from app.db.roles import DbRole
from app.db.tokens import consume_token, issue_token


def issue(api, user, kind="password_reset", membership=None):
    with api.transaction(DbRole.AUTH) as session:
        token = issue_token(session, user_id=user, kind=kind, membership_id=membership)
        enqueue_email(session, kind=kind, event_id=token, user_id=user, token_id=token)
    return token


def consume(api, raw: str, kind="password_reset"):
    with api.transaction(DbRole.AUTH) as session:
        return consume_token(session, token_hash=hash_token(raw), kind=kind)


def tokens_of(data, user) -> set:
    return {
        row[0]
        for row in data.connection.execute(
            "SELECT id FROM identity.one_time_tokens WHERE user_id = %s", (user,)
        ).fetchall()
    }


def test_a_new_link_replaces_the_unused_one_and_its_email(api, data):
    user = data.user()
    first = issue(api, user)
    second = issue(api, user)
    assert tokens_of(data, user) == {second}
    mails = data.connection.execute(
        "SELECT token_id FROM messaging.email_outbox WHERE user_id = %s", (user,)
    ).fetchall()
    assert mails == [(second,)] and first != second
    assert data.connection.execute(
        "SELECT token_hash, expires_at, used_at FROM identity.one_time_tokens WHERE id = %s",
        (second,),
    ).fetchone() == (None, None, None)  # the worker makes the link


def test_used_tokens_and_other_kinds_and_memberships_are_kept(api, data):
    user = data.user()
    used = data.token(user, token_hash=hash_token(new_token()), expires="1 hour")
    data.connection.execute(
        "UPDATE identity.one_time_tokens SET used_at = now() WHERE id = %s", (used,)
    )
    one, two = data.membership(user=user, status="invited"), data.membership(
        user=user, status="invited"
    )
    kept = {
        used,
        issue(api, user),
        issue(api, user, "email_verification"),
        issue(api, user, "invitation", one),
        issue(api, user, "invitation", two),
    }
    assert tokens_of(data, user) == kept


def test_parallel_requests_for_one_account_both_succeed(api, data):
    user = data.user()
    with ThreadPoolExecutor(1) as other:
        with api.transaction(DbRole.AUTH) as session:
            issue_token(session, user_id=user, kind="password_reset")
            second = other.submit(issue, api, user)
            with pytest.raises(StillWaiting):
                second.result(timeout=0.5)  # waits for the account lock
        newest = second.result(timeout=5)  # no unique violation
    assert tokens_of(data, user) == {newest}


def test_a_live_token_is_used_once(api, data):
    user, raw = data.user(), new_token()
    data.token(user, token_hash=hash_token(raw), expires="1 hour")
    assert consume(api, raw, "email_verification") is None  # wrong kind
    row = consume(api, raw)
    assert (row.user_id, row.membership_id) == (user, None)
    assert consume(api, raw) is None


def test_expired_unknown_and_unsent_tokens_are_refused(api, data):
    raw = new_token()
    data.token(data.user(), token_hash=hash_token(raw), expires="-1 second")
    assert consume(api, raw) is None
    assert consume(api, new_token()) is None
    issue(api, data.user())  # has no hash yet
    assert consume(api, str(uuid4())) is None


def test_parallel_use_gives_one_success(api, data):
    raw = new_token()
    data.token(data.user(), token_hash=hash_token(raw), expires="1 hour")
    with ThreadPoolExecutor(1) as other:
        with api.transaction(DbRole.AUTH) as session:
            assert consume_token(session, token_hash=hash_token(raw), kind="password_reset")
            second = other.submit(consume, api, raw)
            with pytest.raises(StillWaiting):
                second.result(timeout=0.5)
        assert second.result(timeout=5) is None
