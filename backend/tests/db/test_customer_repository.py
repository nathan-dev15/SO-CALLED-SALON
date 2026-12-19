"""T2: customer registration, verification and profile against real roles.

Grant-level proof that a customer cannot change `email` (D-018 rule 10) already lives in
`test_isolation.py::test_a_customer_changes_only_their_own_name_and_phone`. These tests cover
the repository functions this module adds: real rows, real roles, real constraints.
"""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting

import pytest
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_token, new_token
from app.db.models import EmailKind, UserStatus
from app.db.roles import DbRole
from app.db.session import Scope, advisory_lock_text
from app.modules.customer import repository as repo


def _register_new(api, email: str, name: str):
    """The check-then-create half of `CustomerService.register`, for a brand-new email."""
    with api.transaction(DbRole.AUTH) as session:
        advisory_lock_text(session, "register", email)
        existing = repo.find_user_for_registration(session, email)
        if existing is not None:
            return existing.id
        return repo.create_user(session, email=email, name=name, phone="")


def test_create_user_registers_credential_token_and_outbox_row(api, data):
    with api.transaction(DbRole.AUTH) as session:
        user_id = repo.create_user(session, email="alice@example.test", name="Alice", phone="")
        repo.upsert_credential(session, user_id=user_id, password_hash="$argon2id$fake$hash")
        token_id = repo.issue_verification_token(session, user_id=user_id)
        repo.enqueue_verification_email(session, user_id=user_id, token_id=token_id)

    assert data.scalar(
        "SELECT status FROM identity.users WHERE id = %s", (user_id,)
    ) == UserStatus.INVITED
    assert data.scalar(
        "SELECT count(*) FROM identity.credentials WHERE user_id = %s", (user_id,)
    ) == 1
    assert data.scalar(
        "SELECT kind FROM identity.one_time_tokens WHERE id = %s", (token_id,)
    ) == "email_verification"
    assert data.scalar(
        "SELECT kind FROM messaging.email_outbox WHERE token_id = %s", (token_id,)
    ) == EmailKind.EMAIL_VERIFICATION


def test_create_user_rejects_a_duplicate_email_at_the_database(api, data):
    with api.transaction(DbRole.AUTH) as session:
        repo.create_user(session, email="dup@example.test", name="Alice", phone="")
    with pytest.raises(IntegrityError) as caught:
        with api.transaction(DbRole.AUTH) as session:
            repo.create_user(session, email="DUP@example.test", name="Bob", phone="")
    assert isinstance(caught.value.orig, UniqueViolation)


def test_parallel_registrations_for_a_new_email_create_only_one_user(api, data):
    """The advisory lock serialises the race; the loser finds the winner's row, not a 23505."""
    email = "race@example.test"
    with ThreadPoolExecutor(1) as other:
        with api.transaction(DbRole.AUTH) as session:
            advisory_lock_text(session, "register", email)
            second = other.submit(_register_new, api, email, "Second")
            with pytest.raises(StillWaiting):
                second.result(timeout=0.5)  # blocked on the lock the first holder has

            assert repo.find_user_for_registration(session, email) is None
            first_id = repo.create_user(session, email=email, name="First", phone="")
        # Released on commit: the second call now proceeds and sees the committed row.
        second_id = second.result(timeout=5)

    assert second_id == first_id  # found the existing row; created nothing
    assert data.scalar(
        "SELECT count(*) FROM identity.users WHERE lower(email) = %s", (email,)
    ) == 1


def test_find_user_for_registration_matches_case_insensitively(api, data):
    with api.transaction(DbRole.AUTH) as session:
        user_id = repo.create_user(session, email="Case@Example.test", name="A", phone="")

    with api.transaction(DbRole.AUTH) as session:
        found = repo.find_user_for_registration(session, "case@example.test")
    assert found is not None
    assert found.id == user_id
    assert found.status == UserStatus.INVITED
    assert not found.verified


def test_find_user_for_registration_unknown_email_is_none(api):
    with api.transaction(DbRole.AUTH) as session:
        assert repo.find_user_for_registration(session, "nobody@example.test") is None


def test_reissuing_a_verification_token_deletes_the_old_one_and_its_outbox_row(api, data):
    """`issue_verification_token` (via `app.db.tokens.issue_token`) replaces, not updates.

    This is the design that avoids needing an `UPDATE` grant on `messaging.email_outbox`,
    which only the email worker holds: the old row is deleted and cascades.
    """
    with api.transaction(DbRole.AUTH) as session:
        user_id = repo.create_user(session, email="super@example.test", name="A", phone="")
        old_token = repo.issue_verification_token(session, user_id=user_id)
        repo.enqueue_verification_email(session, user_id=user_id, token_id=old_token)

    with api.transaction(DbRole.AUTH) as session:
        new_token_id = repo.issue_verification_token(session, user_id=user_id)
        repo.enqueue_verification_email(session, user_id=user_id, token_id=new_token_id)

    assert new_token_id != old_token
    assert data.scalar(
        "SELECT count(*) FROM identity.one_time_tokens WHERE id = %s", (old_token,)
    ) == 0
    assert data.scalar(
        "SELECT count(*) FROM messaging.email_outbox WHERE token_id = %s", (old_token,)
    ) == 0
    assert data.scalar(
        "SELECT count(*) FROM identity.one_time_tokens WHERE user_id = %s"
        " AND kind = 'email_verification' AND used_at IS NULL",
        (user_id,),
    ) == 1


def test_verify_email_round_trip_consumes_once_and_activates(api, data):
    with api.transaction(DbRole.AUTH) as session:
        user_id = repo.create_user(session, email="verify@example.test", name="A", phone="")
        token_id = repo.issue_verification_token(session, user_id=user_id)
    raw = new_token()
    data.connection.execute(
        "UPDATE identity.one_time_tokens SET token_hash = %s,"
        " expires_at = clock_timestamp() + interval '1 hour' WHERE id = %s",
        (hash_token(raw), token_id),
    )

    with api.transaction(DbRole.AUTH) as session:
        consumed_by = repo.consume_verification_token(session, token_hash=hash_token(raw))
        assert consumed_by == user_id
        repo.mark_user_verified(session, user_id=user_id)

    # A second attempt to consume the same token loses the race.
    with api.transaction(DbRole.AUTH) as session:
        assert repo.consume_verification_token(session, token_hash=hash_token(raw)) is None

    assert data.scalar(
        "SELECT status FROM identity.users WHERE id = %s", (user_id,)
    ) == UserStatus.ACTIVE
    assert data.scalar(
        "SELECT email_verified_at IS NOT NULL FROM identity.users WHERE id = %s", (user_id,)
    )


def test_consume_verification_token_unknown_hash_is_none(api):
    with api.transaction(DbRole.AUTH) as session:
        assert repo.consume_verification_token(session, token_hash=hash_token("nope")) is None


def test_consume_verification_token_expired_is_none_and_leaves_it_unused(api, data):
    with api.transaction(DbRole.AUTH) as session:
        user_id = repo.create_user(session, email="expired@example.test", name="A", phone="")
        token_id = repo.issue_verification_token(session, user_id=user_id)
    raw = new_token()
    data.connection.execute(
        "UPDATE identity.one_time_tokens SET token_hash = %s,"
        " expires_at = clock_timestamp() - interval '1 second' WHERE id = %s",
        (hash_token(raw), token_id),
    )

    with api.transaction(DbRole.AUTH) as session:
        assert repo.consume_verification_token(session, token_hash=hash_token(raw)) is None
    assert data.scalar(
        "SELECT used_at IS NULL FROM identity.one_time_tokens WHERE id = %s", (token_id,)
    )


# ---------------------------------------------------------------------------
# Profile: real role `salon_customer`, real row security
# ---------------------------------------------------------------------------


def test_find_profile_returns_only_the_callers_own_row(api, data):
    mine = data.user(name="Mine", status="active")
    other = data.user(name="Other", status="active")

    with api.transaction(DbRole.CUSTOMER, Scope(user_id=mine)) as session:
        row = repo.find_profile(session, user_id=mine)
        assert row is not None and row.name == "Mine"
        assert repo.find_profile(session, user_id=other) is None


def test_update_profile_changes_name_and_phone_only(api, data):
    mine = data.user(name="Old Name", status="active")

    with api.transaction(DbRole.CUSTOMER, Scope(user_id=mine)) as session:
        updated = repo.update_profile(session, user_id=mine, name="New Name", phone="999")

    assert (updated.name, updated.phone) == ("New Name", "999")
    assert updated.email == data.scalar(
        "SELECT email FROM identity.users WHERE id = %s", (mine,)
    )
    assert data.scalar("SELECT name FROM identity.users WHERE id = %s", (mine,)) == "New Name"


def test_update_profile_cannot_reach_another_customers_row(api, data):
    mine = data.user(name="Mine", status="active")
    other = data.user(name="Other", status="active")

    with api.transaction(DbRole.CUSTOMER, Scope(user_id=mine)) as session:
        with pytest.raises(AssertionError):
            repo.update_profile(session, user_id=other, name="Hijacked", phone="")

    assert data.scalar("SELECT name FROM identity.users WHERE id = %s", (other,)) == "Other"
