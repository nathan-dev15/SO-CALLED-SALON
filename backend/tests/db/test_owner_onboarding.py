"""Migration 0037: email codes, temporary passwords and the two functions around them."""

from uuid import uuid4

from psycopg.errors import CheckViolation

from app.db.roles import DbRole
from app.modules.identity import repository

from .test_salon_isolation import refused, run, values

_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2g"


def _code(su, user, requested_by):
    code_id = uuid4()
    su.execute(
        "INSERT INTO identity.email_codes (id, user_id, requested_by) VALUES (%s, %s, %s)",
        (code_id, user, requested_by),
    )
    return code_id


def test_platform_cannot_read_code_hashes(admin):
    refused(admin, DbRole.PLATFORM, "SELECT code_hash FROM identity.email_codes")


def test_the_worker_cannot_mark_a_code_verified(worker, data):
    refused(worker, None, "UPDATE identity.email_codes SET verified_at = now()")


def test_a_temporary_expiry_needs_must_change(api, data):
    user = data.user()
    refused(
        api,
        DbRole.AUTH,
        "INSERT INTO identity.credentials (user_id, password_hash, temporary_expires_at)"
        " VALUES (:user, :hash, now())",
        error=CheckViolation,
        user=user,
        hash=_HASH,
    )


def test_activate_new_owner_only_touches_invited_owners(api, data, su):
    tenant = data.tenant()
    person, other = data.user(), data.user()
    su.execute(
        "UPDATE identity.users SET email_verified_at = now() WHERE id IN (%s, %s)",
        (person, other),
    )
    owner = data.membership(tenant, user=person, role="owner", status="invited")
    stylist = data.membership(tenant, user=other, role="stylist", status="invited")
    call = "SELECT salon.activate_new_owner(:membership)"
    assert values(api, DbRole.AUTH, call, membership=stylist) == [False]
    assert values(api, DbRole.AUTH, call, membership=owner) == [True]
    assert values(api, DbRole.AUTH, call, membership=owner) == [False]


def test_only_the_platform_may_ask_about_a_temporary_password(admin, api, data):
    user = data.user()
    run(
        api,
        DbRole.AUTH,
        "INSERT INTO identity.credentials (user_id, password_hash, must_change,"
        " temporary_expires_at) VALUES (:user, :hash, true, now())",
        user=user,
        hash=_HASH,
    )
    call = "SELECT identity.has_temporary_password(:user)"
    assert values(admin, DbRole.PLATFORM, call, user=user) == [True]
    assert values(admin, DbRole.PLATFORM, call, user=data.user()) == [False]
    refused(api, DbRole.TENANT, call, user=user)


def _temporary_account(data, su, expires: str):
    user = data.user()
    email = f"owner-{uuid4().hex}@example.com"
    su.execute(
        "UPDATE identity.users SET email = %s, email_verified_at = now() WHERE id = %s",
        (email, user),
    )
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash, must_change,"
        " temporary_expires_at) VALUES (%s, %s, true, now() + %s::interval)",
        (user, _HASH, expires),
    )
    return user, email


def test_an_expired_temporary_password_cannot_be_used(api, data, su):
    _, live = _temporary_account(data, su, "1 hour")
    _, dead = _temporary_account(data, su, "-1 second")
    with api.transaction(DbRole.AUTH) as session:
        assert repository.find_account(session, live).usable
        assert not repository.find_account(session, dead).usable


def test_replacing_a_password_ends_the_temporary_state(api, data, su):
    """What a password reset does: it writes through the same function."""
    user, email = _temporary_account(data, su, "-1 second")
    with api.transaction(DbRole.AUTH) as session:
        repository.replace_password(session, user, _HASH)
        assert repository.find_account(session, email).usable
    state = su.execute(
        "SELECT must_change, temporary_expires_at FROM identity.credentials WHERE user_id = %s",
        (user,),
    ).fetchone()
    assert state == (False, None)
