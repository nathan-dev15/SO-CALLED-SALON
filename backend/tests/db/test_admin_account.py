"""A Super Admin's own account, run against the real grants and row security."""

from uuid import uuid4

import pytest

from app.core.caller import Caller
from app.core.errors import AppError
from app.core.secretbox import SecretBox
from app.core.security import hash_password, verify_password
from app.modules.identity import admin_account
from app.modules.identity.service import AdminAccess

OLD, NEW = "the old passphrase 1", "the new passphrase 2"
CALLER = Caller(app=None, client_ip=None, peer_ip=None, request_id=None)


class _NoLimit:
    def count(self, attempts):
        pass


def _make(su, data, box, secret="JBSWY3DPEHPK3PXP"):
    user_id = data.user()
    su.execute("INSERT INTO identity.platform_admins (user_id) VALUES (%s)", (user_id,))
    su.execute(
        "INSERT INTO identity.credentials (user_id, password_hash) VALUES (%s, %s)"
        " ON CONFLICT (user_id) DO UPDATE SET password_hash = excluded.password_hash",
        (user_id, hash_password(OLD)),
    )
    su.execute(
        "INSERT INTO identity.mfa_factors (user_id, secret_encrypted, confirmed_at)"
        " VALUES (%s, %s, now())",
        (user_id, box.encrypt(secret, owner=str(user_id))),
    )
    return user_id


def _session(su, user_id, token: bytes):
    su.execute(
        "INSERT INTO identity.sessions (token_hash, user_id, role, audience, mfa_verified,"
        " expires_at) VALUES (%s, %s, 'SUPER_ADMIN', 'admin', true, now() + interval '1 hour')",
        (token, user_id),
    )


def _hash_of(su, user_id) -> str:
    return su.execute(
        "SELECT password_hash FROM identity.credentials WHERE user_id = %s", (user_id,)
    ).fetchone()[0]


def _live(su, user_id) -> int:
    return su.execute(
        "SELECT count(*) FROM identity.sessions WHERE user_id = %s AND revoked_at IS NULL",
        (user_id,),
    ).fetchone()[0]


@pytest.fixture
def box():
    return SecretBox("A" * 43)


@pytest.fixture
def access(admin, box):
    return AdminAccess(database=admin, secrets=box, idle_seconds=900, require_admin_key=False)


def _change(access, user_id, *, current=OLD, keep=b"k" * 32):
    admin_account.change_password(
        access, _NoLimit(), 0.0, user_id, current_password=current, new_password=NEW,
        otp="123456", keep_token_hash=keep, caller=CALLER,
    )


def test_changes_only_its_own_password_and_ends_the_other_sessions(
    access, su, data, box, monkeypatch
):
    monkeypatch.setattr(admin_account, "matching_step", lambda *a: 7)
    me, other = _make(su, data, box), _make(su, data, box)
    before = _hash_of(su, other)
    _session(su, me, b"k" * 32)
    _session(su, me, b"o" * 32)

    _change(access, me)

    assert verify_password(NEW, _hash_of(su, me))
    assert _hash_of(su, other) == before
    assert _live(su, me) == 1
    with pytest.raises(AppError):  # the same code cannot be used twice
        _change(access, me, current=NEW)


def test_a_wrong_current_password_changes_nothing(access, su, data, box, monkeypatch):
    monkeypatch.setattr(admin_account, "matching_step", lambda *a: 7)
    me = _make(su, data, box)
    with pytest.raises(AppError) as refused:
        _change(access, me, current="not my password at all")
    assert refused.value.status_code == 422
    assert verify_password(OLD, _hash_of(su, me))


def test_profile_and_picture_are_saved_for_the_caller_only(access, su, data, box):
    me, other = _make(su, data, box), _make(su, data, box)
    admin_account.save_profile(access, me, name="Ada", phone="+91 9", caller=CALLER)
    assert admin_account.read(access, me)["name"] == "Ada"
    assert admin_account.read(access, other)["name"] != "Ada"

    theirs = uuid4()
    su.execute(
        "INSERT INTO files.uploads (id, user_id, original_name, content_type, s3_key, size, status)"
        " VALUES (%s, %s, 'p', 'image/png', %s, 10, 'ready')",
        (theirs, other, f"SCPRO/{theirs.hex}"),
    )
    with pytest.raises(AppError):
        admin_account.set_picture(access, me, theirs, caller=CALLER)
    admin_account.set_picture(access, other, theirs, caller=CALLER)
    assert admin_account.read(access, other)["picture_upload_id"] == str(theirs)
