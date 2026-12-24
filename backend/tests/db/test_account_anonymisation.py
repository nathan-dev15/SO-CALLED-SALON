"""Migration 0013: `salon_auth` may turn a row into the anonymised shape, and nothing else."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.security import hash_password
from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.account import repository

ANONYMISE = (
    "UPDATE identity.users SET name = :name, email = NULL, phone = '', status = 'anonymised',"
    " email_verified_at = NULL, anonymised_at = now() WHERE id = :id"
)


def _row(data, user_id):
    return data.connection.execute(
        "SELECT status, email, name, phone, anonymised_at FROM identity.users WHERE id = %s",
        (user_id,),
    ).fetchone()


def test_the_account_service_anonymises_a_person(api, data):
    user_id = data.user(name="Asha Verma")
    data.connection.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)",
        (user_id, hash_password("a-long-test-password")),
    )
    with api.transaction(DbRole.AUTH, Scope(user_id=user_id)) as session:
        assert repository.anonymise_user(session, user_id)
        repository.delete_credentials(session, user_id)
        repository.delete_one_time_tokens(session, user_id)
    status, email, name, phone, anonymised_at = _row(data, user_id)
    assert (status, email, name, phone) == ("anonymised", None, "Deleted account", "")
    assert anonymised_at is not None
    assert data.scalar(
        "SELECT count(*) FROM identity.credentials WHERE user_id = %s", (user_id,)
    ) == 0


def test_a_second_deletion_finds_nothing_to_do(api, data):
    user_id = data.user()
    with api.transaction(DbRole.AUTH, Scope(user_id=user_id)) as session:
        assert repository.anonymise_user(session, user_id)
    with api.transaction(DbRole.AUTH, Scope(user_id=user_id)) as session:
        assert not repository.anonymise_user(session, user_id)


@pytest.mark.parametrize("name", ["Asha Verma", "Someone else", ""])
def test_the_sign_in_role_cannot_anonymise_into_any_other_shape(api, data, name):
    """Only the fixed placeholder passes: the policy, not just the table checks, refuses."""
    user_id = data.user(name="Asha Verma")
    with pytest.raises(DBAPIError):
        with api.transaction(DbRole.AUTH, Scope(user_id=user_id)) as session:
            session.execute(text(ANONYMISE), {"id": user_id, "name": name})
    assert _row(data, user_id)[0] == "active"


def test_the_sign_in_role_cannot_change_an_anonymised_row_again(api, data):
    user_id = data.user()
    with api.transaction(DbRole.AUTH, Scope(user_id=user_id)) as session:
        assert repository.anonymise_user(session, user_id)
    with api.transaction(DbRole.AUTH, Scope(user_id=user_id)) as session:
        changed = session.execute(
            text("UPDATE identity.users SET status = 'active', email = 'back@example.test'"
                 " WHERE id = :id"),
            {"id": user_id},
        ).rowcount
    assert changed == 0
    assert _row(data, user_id)[0] == "anonymised"


def test_a_customer_still_cannot_anonymise_themselves_directly(api, data):
    user_id = data.user()
    with pytest.raises(DBAPIError):
        with api.transaction(DbRole.CUSTOMER, Scope(user_id=user_id)) as session:
            session.execute(
                text("UPDATE identity.users SET status = 'anonymised' WHERE id = :id"),
                {"id": user_id},
            )
