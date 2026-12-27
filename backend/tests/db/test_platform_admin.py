"""Super Admin accounts are out of reach of the sign-in role, and app sign-in can tell them apart.

`salon_api` and `salon_auth` get one yes or no answer, `identity.is_platform_admin`, and no
read access to `identity.platform_admins`.
"""

from uuid import uuid4

import pytest
from psycopg.errors import InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.security import hash_password
from app.db.identity import is_platform_admin
from app.db.roles import DbRole

POOLS = ["api", "admin"]  # both logins can take salon_auth


@pytest.fixture
def people(data, su):
    """A Super Admin and an ordinary account, each with a password."""
    ids = {"admin": data.user(), "customer": data.user()}
    for user in ids.values():
        su.execute(
            "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)",
            (user, hash_password("the original password")),
        )
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (ids["admin"],))
    return ids


def changed(database, statement: str, **parameters) -> int:
    with database.transaction(DbRole.AUTH) as session:
        return session.execute(text(statement), parameters).rowcount


def refused(database, statement: str, role=DbRole.AUTH, **parameters) -> None:
    with pytest.raises(DBAPIError) as caught, database.transaction(role) as session:
        session.execute(text(statement), parameters)
    assert isinstance(caught.value.orig, InsufficientPrivilege), caught.value.orig


@pytest.mark.parametrize("pool", POOLS)
def test_sign_in_can_tell_a_platform_admin_apart(request, people, pool):
    with request.getfixturevalue(pool).transaction(DbRole.AUTH) as session:
        assert is_platform_admin(session, people["admin"]) is True
        assert is_platform_admin(session, people["customer"]) is False
        assert is_platform_admin(session, uuid4()) is False


def test_the_answer_gives_no_read_access(api, people):
    refused(api, "SELECT user_id FROM identity.platform_admins")


@pytest.mark.parametrize(
    "role", [DbRole.PUBLIC, DbRole.TENANT, DbRole.STYLIST, DbRole.CUSTOMER, DbRole.RATELIMIT]
)
def test_only_the_sign_in_role_may_ask(api, people, role):
    refused(api, "SELECT identity.is_platform_admin(:id)", role, id=people["admin"])


def test_the_definer_functions_are_narrow_and_have_a_fixed_search_path(su):
    """The sign-in answer, invitation acceptance, the temporary password of a new owner,
    closures and the two admin and member triggers.
    """
    rows = su.execute(
        "SELECT p.oid::regprocedure::text, p.proconfig, pg_get_userbyid(p.proowner),"
        " pg_get_function_result(p.oid),"
        " ARRAY(SELECT pg_get_userbyid(a.grantee)::text FROM aclexplode(p.proacl) a"
        "       WHERE a.grantee <> p.proowner)"
        " FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace"
        " WHERE p.prosecdef AND n.nspname = ANY(ARRAY['app', 'identity', 'salon', 'booking',"
        " 'platform', 'audit', 'messaging'])"
        ' ORDER BY p.oid::regprocedure::text COLLATE "C"'
    ).fetchall()
    path = ["search_path=pg_catalog, pg_temp"]
    # What the closure functions return: the bookings they cancelled, for the cancellation emails.
    CLOSURE_ROWS = (
        "TABLE(out_appointment_id uuid, out_customer_id uuid,"
        " out_starts_at timestamp with time zone, out_ends_at timestamp with time zone,"
        " out_total numeric)"
    )
    assert rows == [
        ("booking.check_appointment_claim()", path, "salon_owner", "trigger", []),
        ("booking.reject_platform_admin_customer()", path, "salon_owner", "trigger", []),
        ("identity.has_temporary_password(uuid)", path, "salon_owner", "boolean",
         ["salon_platform"]),
        ("identity.is_platform_admin(uuid)", path, "salon_owner", "boolean", ["salon_auth"]),
        ("identity.reject_member_as_platform_admin()", path, "salon_owner", "trigger", []),
        ("salon.accept_invitation(bytea)", path, "salon_owner",
         "TABLE(user_id uuid, membership_id uuid)", ["salon_auth"]),
        ("salon.activate_new_owner(uuid)", path, "salon_owner", "boolean", ["salon_auth"]),
        ("salon.cancel_future_appointments(uuid,uuid)", path, "salon_owner", CLOSURE_ROWS, []),
        ("salon.close_own_salon()", path, "salon_owner", CLOSURE_ROWS, ["salon_tenant"]),
        ("salon.is_bookable_tenant(uuid)", path, "salon_owner", "boolean", ["salon_customer"]),
        ("salon.leave_as_stylist()", path, "salon_owner", CLOSURE_ROWS, ["salon_stylist"]),
        ("salon.reject_platform_admin_membership()", path, "salon_owner", "trigger", []),
    ]


@pytest.mark.parametrize("pool", POOLS)
@pytest.mark.parametrize(
    "change",
    ["status = 'disabled'", "email = 'taken@example.test'", "name = 'X'", "phone = '9'",
     "email_verified_at = now()"],
)
def test_the_sign_in_role_cannot_change_a_platform_admin_account(
    request, people, su, pool, change
):
    database = request.getfixturevalue(pool)
    query = "SELECT * FROM identity.users WHERE id = %s"
    before = su.execute(query, (people["admin"],)).fetchone()
    assert changed(database, f"UPDATE identity.users SET {change} WHERE id = :id",
                   id=people["admin"]) == 0
    assert su.execute(query, (people["admin"],)).fetchone() == before


@pytest.mark.parametrize("pool", POOLS)
def test_the_sign_in_role_cannot_change_or_remove_a_platform_admin_password(
    request, people, data, pool
):
    database = request.getfixturevalue(pool)
    query = "SELECT password_hash FROM identity.credentials WHERE user_id = %s"
    before = data.scalar(query, (people["admin"],))
    new = hash_password("an attacker password")
    assert changed(database, "UPDATE identity.credentials SET password_hash = :h"
                   " WHERE user_id = :id", h=new, id=people["admin"]) == 0
    assert changed(database, "DELETE FROM identity.credentials WHERE user_id = :id",
                   id=people["admin"]) == 0
    assert data.scalar(query, (people["admin"],)) == before


def test_the_sign_in_role_cannot_give_a_platform_admin_a_password(api, data, su):
    admin = data.user()  # no credentials yet
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (admin,))
    refused(
        api,
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (:id, :h)",
        id=admin, h=hash_password("an attacker password"),
    )


NEW_SESSION = (
    "INSERT INTO identity.sessions (token_hash, user_id, role, audience, expires_at)"
    " VALUES (sha256(gen_random_uuid()::text::bytea), :id, 'CUSTOMER', 'app',"
    " now() + interval '1 hour')"
)


@pytest.mark.parametrize("pool", POOLS)
def test_a_platform_admin_gets_no_app_session(request, people, pool):
    database = request.getfixturevalue(pool)
    refused(database, NEW_SESSION, id=people["admin"])
    assert changed(database, NEW_SESSION, id=people["customer"]) == 1


@pytest.mark.parametrize("kind", ["password_reset", "email_verification"])
def test_a_platform_admin_gets_no_one_time_link(api, people, kind):
    refused(
        api,
        "INSERT INTO identity.one_time_tokens (user_id, kind) VALUES (:id, :kind)",
        id=people["admin"], kind=kind,
    )


def test_becoming_a_platform_admin_ends_existing_sessions(operator, api, data):
    user = data.user()
    session_id = data.session(user)
    with operator.transaction() as session:
        session.execute(
            text("INSERT INTO identity.platform_admins (user_id) VALUES (:id)"), {"id": user}
        )
    query = "SELECT revoked_at IS NOT NULL FROM identity.sessions WHERE id = %s"
    assert data.scalar(query, (session_id,)) is True
    refused(api, "UPDATE identity.sessions SET revoked_at = NULL WHERE id = :id", id=session_id)


def test_a_revoked_admin_session_cannot_be_revived_but_a_live_one_can_be_revoked(
    api, people, data
):
    session_id = data.session(people["admin"], audience="admin")
    revoke = "UPDATE identity.sessions SET revoked_at = clock_timestamp() WHERE id = :id"
    assert changed(api, revoke, id=session_id) == 1  # logout works from either pool
    refused(api, "UPDATE identity.sessions SET revoked_at = NULL WHERE id = :id", id=session_id)


def test_ordinary_accounts_are_unaffected(api, people, data):
    customer = people["customer"]
    assert changed(api, "UPDATE identity.users SET status = 'disabled' WHERE id = :id",
                   id=customer) == 1
    assert changed(api, "UPDATE identity.credentials SET password_hash = :h WHERE user_id = :id",
                   h=hash_password("another long password"), id=customer) == 1
    assert changed(api, "INSERT INTO identity.one_time_tokens (user_id, kind)"
                   " VALUES (:id, 'password_reset')", id=customer) == 1
    assert changed(api, "DELETE FROM identity.credentials WHERE user_id = :id", id=customer) == 1
