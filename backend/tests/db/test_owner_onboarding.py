"""Migration 0037: email codes, temporary passwords and the two functions around them."""

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from psycopg.errors import CheckViolation

from app.core.errors import AppError
from app.core.permissions import Role
from app.db import tokens as token_storage
from app.db.outbox import claim_due_email
from app.db.roles import DbRole
from app.modules.identity import repository
from app.modules.identity.actor import Actor
from app.modules.identity.email_codes import EmailCodes
from app.modules.identity.invitations import Invitations
from tests.unit.fakes import Limiter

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


# ── Email codes ──────────────────────────────────────────────────────────────


class _Codes:
    """The service on the real admin login, with a fake limiter and the worker's side."""

    def __init__(self, admin, worker, su):
        self.su = su
        self.worker = worker
        self.limiter = Limiter()
        self.service = EmailCodes(admin, Invitations(token_storage), self.limiter)
        self.admin_id = self._admin()

    def _admin(self):
        user = uuid4()
        self.su.execute(
            "INSERT INTO identity.users (id, email, name, status)"
            " VALUES (%s, %s, 'Admin', 'active')",
            (user, f"admin-{user.hex}@example.com"),
        )
        return user

    def actor(self, admin_id=None):
        principal = SimpleNamespace(
            user_id=admin_id or self.admin_id, role=Role.SUPER_ADMIN, tenant_id=None
        )
        return Actor(None, principal, SimpleNamespace(request_id=None, source_ip=None))

    def ask(self, email):
        return self.service.request(self.actor(), email=email, name="Asha")

    def send(self, code="246810"):
        """What the worker does to the newest queued code."""
        with self.worker.transaction() as session:
            return claim_due_email(
                session, token_hash=b"0" * 32, lifetimes={}, lease=timedelta(minutes=5),
                code=code,
            )

    def state(self, code_id):
        return self.su.execute(
            "SELECT attempts, verified_at IS NOT NULL, used_at IS NOT NULL"
            " FROM identity.email_codes WHERE id = %s",
            (code_id,),
        ).fetchone()

    def use(self, admin, code_id, email, requested_by=None):
        with admin.transaction(DbRole.AUTH) as session:
            return self.service.verified_account(
                session, code_id=code_id, email=email, requested_by=requested_by or self.admin_id
            )


@pytest.fixture
def codes(admin, worker, su):
    su.execute("DELETE FROM messaging.email_outbox")
    return _Codes(admin, worker, su)


def _email():
    return f"owner-{uuid4().hex}@example.com"


def _refusal(call) -> int:
    with pytest.raises(AppError) as caught:
        call()
    return caught.value.status_code


def test_the_emailed_code_verifies_the_address_once(codes, admin):
    email = _email()
    code_id = codes.ask(email)
    claimed = codes.send("246810")
    assert (claimed.kind, claimed.token_used, claimed.recipient) == (
        "owner_email_code", False, email,
    )
    codes.service.verify(codes.actor(), code_id, "246810")
    assert codes.state(code_id) == (1, True, False)
    assert codes.use(admin, code_id, email) == claimed.user_id
    assert _refusal(lambda: codes.use(admin, code_id, email)) == 422


def test_wrong_tries_are_kept_and_the_sixth_is_refused(codes):
    code_id = codes.ask(_email())
    codes.send("246810")
    for _ in range(5):
        assert _refusal(lambda: codes.service.verify(codes.actor(), code_id, "000000")) == 422
    assert codes.state(code_id) == (5, False, False)
    assert _refusal(lambda: codes.service.verify(codes.actor(), code_id, "246810")) == 429


def test_an_expired_or_unsent_code_is_refused(codes):
    code_id = codes.ask(_email())
    verify = lambda: codes.service.verify(codes.actor(), code_id, "246810")  # noqa: E731
    assert _refusal(verify) == 422  # the worker has not sent it
    codes.send("246810")
    codes.su.execute(
        "UPDATE identity.email_codes SET expires_at = now() - interval '1 second' WHERE id = %s",
        (code_id,),
    )
    assert _refusal(verify) == 422


def test_a_new_send_replaces_the_earlier_code(codes):
    email = _email()
    first = codes.ask(email)
    codes.send("111111")
    second = codes.ask(email)
    codes.send("222222")
    assert _refusal(lambda: codes.service.verify(codes.actor(), first, "111111")) == 422
    codes.service.verify(codes.actor(), second, "222222")


def test_another_admin_and_another_address_are_refused(codes, admin):
    email = _email()
    code_id = codes.ask(email)
    codes.send("246810")
    other = codes._admin()
    assert _refusal(lambda: codes.service.verify(codes.actor(other), code_id, "246810")) == 404
    codes.service.verify(codes.actor(), code_id, "246810")
    assert _refusal(lambda: codes.use(admin, code_id, _email())) == 422
    assert _refusal(lambda: codes.use(admin, code_id, email, requested_by=other)) == 422


def test_a_verification_lasts_thirty_minutes(codes, admin):
    email = _email()
    code_id = codes.ask(email)
    codes.send("246810")
    codes.service.verify(codes.actor(), code_id, "246810")
    codes.su.execute(
        "UPDATE identity.email_codes SET verified_at = now() - interval '31 minutes'"
        " WHERE id = %s",
        (code_id,),
    )
    assert _refusal(lambda: codes.use(admin, code_id, email)) == 422


def test_an_address_already_at_a_business_gets_no_code(codes, data):
    user = data.user()
    email = _email()
    codes.su.execute("UPDATE identity.users SET email = %s WHERE id = %s", (email, user))
    data.membership(data.tenant(), user=user, role="stylist", status="active")
    assert _refusal(lambda: codes.ask(email)) == 409


def test_sending_is_counted_against_the_address(codes):
    email = _email()
    codes.ask(email)
    assert codes.limiter.counted == [("email_code.send", email)]
