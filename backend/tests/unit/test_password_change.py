"""A temporary password lets its owner do one thing: replace it."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api.access import access_rules, allow
from app.core.caller import Caller
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.security import hash_password
from app.db.roles import DbRole
from app.modules.identity import password_change
from app.modules.identity.principal import Principal

from .fakes import Database, Limiter


def _request():
    return SimpleNamespace(state=SimpleNamespace())


def test_a_temporary_password_is_refused_everywhere_else():
    owner = Principal(user_id=uuid4(), role=Role.TENANT_ADMIN, must_change_password=True)
    with pytest.raises(AppError) as refusal:
        allow(Role.TENANT_ADMIN)(_request(), owner)
    assert (refusal.value.status_code, refusal.value.code) == (403, "password_change_required")
    assert allow(Role.TENANT_ADMIN, temporary=True)(_request(), owner) is owner


def test_only_the_session_and_the_change_are_open_to_it(app):
    open_to_it = {
        (method, path)
        for method, path, rules in access_rules(app)
        if any(getattr(rule, "temporary", False) for rule in rules)
    }
    assert open_to_it == {("GET", "/api/v1/session"), ("POST", "/api/v1/auth/password/change")}


@pytest.mark.parametrize(("headers", "status"), [({}, 401)])
def test_the_route_needs_a_session(client, headers, status):
    body = {"current_password": "Current-pass-123", "new_password": "Another-pass-456"}
    assert client.post("/api/v1/auth/password/change", json=body, headers=headers).status_code == (
        status
    )


def test_a_super_admin_has_no_use_for_it(app):
    rules = {path: rules for _, path, rules in access_rules(app)}
    (rule,) = rules["/api/v1/auth/password/change"]
    assert Role.SUPER_ADMIN not in rule.roles


def _service(monkeypatch, current="Current-pass-123"):
    done = []
    monkeypatch.setattr(
        password_change.repository, "find_password_hash", lambda s, u: hash_password(current)
    )
    monkeypatch.setattr(
        password_change.repository, "replace_password", lambda s, u, h: done.append("password")
    )
    monkeypatch.setattr(
        password_change.repository, "revoke_all_sessions", lambda s, u: done.append("sessions")
    )
    monkeypatch.setattr(password_change, "record_event", lambda s, **kw: done.append(kw["action"]))
    service = password_change.PasswordChange(Database(DbRole.AUTH), Limiter())
    return service, done


CALLER = Caller(request_id="r1")


def test_a_change_ends_every_session(monkeypatch):
    service, done = _service(monkeypatch)
    service.change(uuid4(), "Current-pass-123", "Another-pass-456", CALLER)
    assert done == ["password", "sessions", "auth.password_changed"]


@pytest.mark.parametrize(
    ("current", "new", "code"),
    [
        ("Current-pass-123", "Current-pass-123", "same_password"),
        ("Wrong-pass-12345", "Another-pass-456", "wrong_credentials"),
    ],
)
def test_a_refused_change_writes_nothing(monkeypatch, current, new, code):
    service, done = _service(monkeypatch)
    with pytest.raises(AppError) as refusal:
        service.change(uuid4(), current, new, CALLER)
    assert (refusal.value.status_code, refusal.value.code) == (422, code)
    assert done == []
