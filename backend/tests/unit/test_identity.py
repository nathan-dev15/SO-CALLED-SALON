"""Identity pieces that need no database: caller, TOTP, secrets, scope, request checks."""

import base64
import secrets
from uuid import uuid4

import pyotp
import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.requests import Request

from app.api.access import access_rules, allow, bearer_token
from app.api.scope import scope_of
from app.api.services import build_services
from app.core.caller import BffApp, identify
from app.core.config import ConfigurationError, Environment, Settings
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.rate_limit import LOGIN_ACCOUNT, LOGIN_IP, RateLimiter
from app.core.secretbox import SecretBox
from app.main import create_app
from app.modules.identity.memberships import NoMemberships
from app.modules.identity.principal import Principal
from app.modules.identity.schemas import LoginRequest
from app.modules.identity.totp import STEP_SECONDS, matching_step, new_secret, provisioning_uri

WEB_KEY, ADMIN_KEY = "web-key-" + "w" * 32, "admin-key-" + "a" * 32
NOW = 1_800_000_015.0  # in the middle of a time step


def caller(key=None, ip=None, peer="10.0.0.1"):
    return identify(
        supplied_key=key,
        supplied_ip=ip,
        peer_ip=peer,
        request_id="r1",
        web_key=WEB_KEY,
        admin_key=ADMIN_KEY,
    )


@pytest.mark.parametrize(("key", "app"), [(WEB_KEY, BffApp.WEB), (ADMIN_KEY, BffApp.ADMIN)])
def test_a_matching_key_names_the_app_and_trusts_the_address(key, app):
    who = caller(key, " 203.0.113.7 ")
    assert (who.app, who.client_ip, who.source_ip) == (app, "203.0.113.7", "203.0.113.7")


@pytest.mark.parametrize("key", [None, "", "wrong", WEB_KEY[:-1], "é"])
def test_without_the_key_the_supplied_address_is_ignored(key):
    who = caller(key, "203.0.113.7")
    assert (who.app, who.client_ip, who.source_ip) == (None, None, "10.0.0.1")


@pytest.mark.parametrize("ip", ["not-an-ip", "1.2.3.4, 5.6.7.8", "fe80::1%eth0", "", None])
def test_a_bad_address_is_dropped(ip):
    assert caller(WEB_KEY, ip, peer="testclient").source_ip is None


def test_totp_accepts_one_step_of_drift_and_no_more():
    secret = new_secret()
    step = int(NOW // STEP_SECONDS)
    for offset in (-1, 0, 1):
        code = pyotp.TOTP(secret).at((step + offset) * STEP_SECONDS)
        assert matching_step(secret, code, NOW) == step + offset
    for offset in (-2, 2):
        code = pyotp.TOTP(secret).at((step + offset) * STEP_SECONDS)
        assert matching_step(secret, code, NOW) is None


@pytest.mark.parametrize("code", [None, "", "12345", "1234567", "abcdef", "12345 ", "１２３４５６"])
def test_totp_refuses_anything_but_six_digits(code):
    assert matching_step(new_secret(), code, NOW) is None


def test_the_provisioning_uri_names_the_account_and_issuer():
    uri = provisioning_uri("JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP", "admin@example.test")
    assert uri.startswith("otpauth://totp/SO-CALLED%20SALON:admin%40example.test?")
    assert "secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP" in uri


def key() -> str:
    return secrets.token_urlsafe(32)


def test_a_stored_secret_is_encrypted_and_bound_to_its_account():
    box, owner = SecretBox(key()), str(uuid4())
    stored = box.encrypt("JBSWY3DPEHPK3PXP", owner=owner)
    assert b"JBSWY3DPEHPK3PXP" not in stored
    assert stored != box.encrypt("JBSWY3DPEHPK3PXP", owner=owner)  # fresh nonce
    assert box.decrypt(stored, owner=owner) == "JBSWY3DPEHPK3PXP"
    for other_box, other_owner, data in (
        (box, str(uuid4()), stored),
        (SecretBox(key()), owner, stored),
        (box, owner, stored[:-1] + bytes([stored[-1] ^ 1])),
    ):
        with pytest.raises(InvalidTag):
            other_box.decrypt(data, owner=other_owner)


@pytest.mark.parametrize(
    "bad", ["", "short", base64.urlsafe_b64encode(b"x" * 16).decode(), "é" * 43]
)
def test_a_malformed_encryption_key_stops_the_start(bad):
    with pytest.raises(ValueError, match="MFA_ENCRYPTION_KEY") as caught:
        SecretBox(bad)
    assert not bad or bad not in str(caught.value)


def test_a_short_rate_limit_key_stops_the_start():
    settings = Settings(
        environment=Environment.TEST,
        database_url="postgresql+psycopg://u:p@localhost:1/none",
        rate_limit_hmac_key="short",
    )
    with pytest.raises(ValueError, match="RATE_LIMIT_HMAC_KEY"):
        build_services(settings)


def test_admin_sign_in_is_off_without_the_admin_pool_or_the_key():
    services = build_services(
        Settings(environment=Environment.TEST, database_url="postgresql+psycopg://u:p@h:1/d")
    )
    assert services.admin is None
    assert services.identity is not None
    services.dispose()


def test_rate_limit_keys_are_keyed_and_separate_per_limit():
    first, second = RateLimiter(None, b"one" * 11), RateLimiter(None, b"two" * 11)
    subject = "person@example.test"
    digest = first.key_hash(LOGIN_ACCOUNT, subject)
    assert len(digest) == 32
    assert subject.encode() not in digest
    assert digest != first.key_hash(LOGIN_IP, subject)
    assert digest != second.key_hash(LOGIN_ACCOUNT, subject)


@pytest.mark.parametrize(
    ("header", "token"),
    [
        ("Bearer abc", "abc"),
        ("bearer  abc ", "abc"),
        ("Basic abc", None),
        ("Bearer", None),
        ("Bearer " + "x" * 513, None),
        ("", None),
    ],
)
def test_bearer_token(header, token):
    scope = {"type": "http", "headers": [(b"authorization", header.encode())]}
    assert bearer_token(Request(scope)) == token


def test_scope_comes_from_the_principal_for_each_role():
    user, tenant, stylist = uuid4(), uuid4(), uuid4()
    owner = scope_of(Principal(user, Role.TENANT_ADMIN, tenant_id=tenant))
    assert (owner.user_id, owner.tenant_id, owner.stylist_id) == (user, tenant, None)
    own = scope_of(Principal(user, Role.STYLIST, tenant_id=tenant, stylist_id=stylist))
    assert (own.tenant_id, own.stylist_id) == (tenant, stylist)
    for role in (Role.CUSTOMER, Role.SUPER_ADMIN):
        alone = scope_of(Principal(user, role, tenant_id=tenant, stylist_id=stylist))
        assert (alone.user_id, alone.tenant_id, alone.stylist_id) == (user, None, None)


@pytest.mark.parametrize(
    "principal",
    [
        Principal(uuid4(), Role.TENANT_ADMIN),
        Principal(uuid4(), Role.STYLIST, tenant_id=uuid4()),
        Principal(uuid4(), Role.STYLIST, stylist_id=uuid4()),
    ],
)
def test_a_staff_session_without_its_scope_is_refused(principal):
    with pytest.raises(AppError) as caught:
        scope_of(principal)
    assert caught.value.status_code == 403


def test_owner_and_stylist_cannot_sign_in_without_a_membership_source():
    directory = NoMemberships()
    for role in (Role.TENANT_ADMIN, Role.STYLIST):
        assert directory.find_active(None, uuid4(), role) is None


def test_super_admin_is_allowed_only_on_admin_and_session_routes(app):
    admin_only = allow(Role.SUPER_ADMIN)  # for the type
    for method, path, declared in access_rules(app):
        rule = next(iter(declared))
        if isinstance(rule, type(admin_only)) and Role.SUPER_ADMIN in rule.roles:
            assert path == "/api/v1/session" or path.startswith("/api/v1/admin/"), path


def test_login_body_is_normalised_but_the_password_is_not_trimmed():
    body = LoginRequest(email="  Person@Example.TEST ", password=" secret ", role="CUSTOMER")
    assert (body.email, body.password, body.otp) == ("person@example.test", " secret ", None)


@pytest.mark.parametrize(
    "change",
    [
        {"email": "a\u0000@b.test"},
        {"email": "   "},
        {"password": ""},
        {"password": "x" * 257},
        {"otp": "1" * 13},
        {"role": "OWNER"},
        {"tenant_id": str(uuid4())},
    ],
)
def test_login_body_refuses(change):
    with pytest.raises(ValidationError):
        LoginRequest(**{"email": "a@b.test", "password": "p", "role": "CUSTOMER", **change})


def test_without_a_database_sign_in_is_unavailable_and_logout_needs_no_token():
    client = TestClient(create_app(Settings(environment=Environment.TEST)))
    body = {"email": "a@b.test", "password": "p", "role": "CUSTOMER"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 503
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/session").status_code == 401


@pytest.mark.parametrize(("raw", "seconds"), [(None, 900), ("60", 60)])
def test_admin_idle_timeout_setting(raw, seconds):
    env = {"APP_ENV": "test", **({"ADMIN_IDLE_SECONDS": raw} if raw else {})}
    assert Settings.from_env(env).admin_idle_seconds == seconds


@pytest.mark.parametrize("raw", ["0", "3601", "-1", "abc", "²"])
def test_admin_idle_timeout_is_checked(raw):
    with pytest.raises(ConfigurationError):
        Settings.from_env({"APP_ENV": "test", "ADMIN_IDLE_SECONDS": raw})
