"""Gap B4: per-IP rate limiting for an internet-facing, keyless caller.

Implements the B4 section of docs/security/MOBILE_SESSION_REVIEW.md (Rahul). The three
problems closed here:

- six per-IP limits used to be *skipped* for a caller with no BFF key (G9);
- a failed authentication was counted against nothing (G11);
- IPv6 was bucketed by the exact address, so a client rotates inside its /64 for free (G12).

A trusted BFF (the web) keeps its tight numbers and its vouched address; a keyless caller is
metered on the peer the gateway forwarded, with the loosened numbers in section 2.2.
"""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from starlette.requests import Request

from app.api.access import current_principal
from app.core.caller import Caller, identify, rate_limit_subject
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.rate_limit import (
    ACCEPT_IP,
    ACCEPT_IP_KEYLESS,
    AUTH_FAILED_IP,
    FORGOT_IP,
    FORGOT_IP_KEYLESS,
    LOGIN_IP,
    LOGIN_IP_KEYLESS,
    PUBLIC_IP,
    PUBLIC_IP_KEYLESS,
    REGISTRATION_IP,
    REGISTRATION_IP_KEYLESS,
    RESET_IP,
    RESET_IP_KEYLESS,
)
from app.modules.customer.service import CustomerService
from app.modules.identity.invitations import InvitationAcceptance
from app.modules.identity.password_reset import PasswordReset
from app.modules.identity.principal import Principal
from app.modules.identity.service import IdentityService
from app.modules.salons.public import PublicListing
from tests.unit.fakes import Database

WEB_KEY = "web-key-" + "w" * 32
PEER = "198.51.100.4"  # a plausible mobile client, straight off the internet
VOUCHED = "203.0.113.7"  # an address a trusted BFF forwarded
PASSWORD = "a long enough passphrase"


def caller(*, key=None, client_ip=None, peer=PEER) -> Caller:
    return identify(
        supplied_key=key,
        supplied_ip=client_ip,
        peer_ip=peer,
        request_id="r1",
        web_key=WEB_KEY,
        admin_key=None,
    )


class Recorder:
    """A limiter that records the Limit objects it is asked to count, so a test can assert
    both the dimension (name, subject) and the number (maximum). Optionally raises 429 after
    recording, which stops a service before it reaches the database or an Argon2 hash."""

    def __init__(self, raise_429: bool = False) -> None:
        self.checks: list[tuple] = []
        self._raise = raise_429

    def count(self, checks):
        self.checks.extend(checks)
        if self._raise:
            raise AppError(429, headers={"Retry-After": "60"})
        return []

    def give_back(self, counted):  # pragma: no cover - success path not exercised here
        pass

    @property
    def names(self) -> list[str]:
        return [limit.name for limit, _ in self.checks]

    def limit(self, name):
        return next(limit for limit, _ in self.checks if limit.name == name)

    def subject(self, name):
        return next(subject for limit, subject in self.checks if limit.name == name)


# ---------------------------------------------------------------------------
# Caller: which address a per-IP limit counts against
# ---------------------------------------------------------------------------


def test_a_keyless_caller_is_bucketed_on_the_peer_not_the_forwarded_header():
    assert caller().trusted is False
    assert caller().limit_ip == PEER


def test_a_trusted_bff_keeps_its_vouched_address():
    who = caller(key=WEB_KEY, client_ip=VOUCHED, peer="10.0.0.1")
    assert who.trusted is True
    assert who.limit_ip == VOUCHED


@pytest.mark.parametrize("forged", ["1.2.3.4", VOUCHED])
def test_a_keyless_caller_cannot_forge_its_bucket_with_x_client_ip(forged):
    """A forged X-Client-IP is ignored: the bucket follows the peer, whether the forged
    value is some random address or a syntactically valid one belonging to someone else."""
    who = caller(client_ip=forged, peer=PEER)
    assert who.limit_ip == PEER != forged


def test_ipv6_is_bucketed_by_64_so_an_address_cannot_rotate_inside_its_block():
    one = caller(peer="2001:db8:abcd:1::1").limit_ip
    two = caller(peer="2001:db8:abcd:1:ffff:ffff:ffff:ffff").limit_ip
    other = caller(peer="2001:db8:abcd:2::1").limit_ip
    assert one == two == "2001:db8:abcd:1::/64"
    assert other == "2001:db8:abcd:2::/64" != one


def test_rate_limit_subject_leaves_ipv4_and_audit_addresses_whole():
    assert rate_limit_subject("203.0.113.7") == "203.0.113.7"
    # The full address stays available for audit; only the limit subject is grouped.
    assert caller(peer="2001:db8:abcd:1::1").source_ip == "2001:db8:abcd:1::1"


# ---------------------------------------------------------------------------
# Login (the G9 endpoint with no per-IP limit at all for a keyless caller)
# ---------------------------------------------------------------------------


def _login(who: Caller, limiter: Recorder) -> None:
    service = IdentityService(Database(), limiter, None, None, lambda: 0.0)
    with pytest.raises(AppError):  # Recorder raises 429 before any database work
        service.sign_in(email="a@b.test", password="x", role=Role.CUSTOMER, otp=None, caller=who)


def test_keyless_login_is_now_limited_per_ip_at_the_loosened_number():
    limiter = Recorder(raise_429=True)
    _login(caller(), limiter)
    assert limiter.names == ["login.account_ip", "login.ip.keyless", "login.account"]
    assert limiter.subject("login.ip.keyless") == PEER
    assert limiter.limit("login.ip.keyless") is LOGIN_IP_KEYLESS
    assert limiter.limit("login.ip.keyless").maximum == 300


def test_web_login_is_unchanged_tight_number_on_the_vouched_address():
    limiter = Recorder(raise_429=True)
    _login(caller(key=WEB_KEY, client_ip=VOUCHED, peer="10.0.0.1"), limiter)
    assert limiter.subject("login.account_ip") == f"a@b.test\x00{VOUCHED}"
    assert limiter.limit("login.ip") is LOGIN_IP
    assert limiter.limit("login.ip").maximum == 30


# ---------------------------------------------------------------------------
# The other four G9 endpoints: keyless now counts, web unchanged
# ---------------------------------------------------------------------------


def test_keyless_forgot_password_is_now_limited_per_ip():
    limiter = Recorder(raise_429=True)
    with pytest.raises(AppError):
        PasswordReset(Database(), limiter, None).request("a@b.test", caller())
    assert limiter.subject("forgot.ip.keyless") == PEER
    assert limiter.limit("forgot.ip.keyless") is FORGOT_IP_KEYLESS
    assert limiter.limit("forgot.ip.keyless").maximum == 60


def test_web_forgot_password_keeps_its_tight_number():
    limiter = Recorder(raise_429=True)
    who = caller(key=WEB_KEY, client_ip=VOUCHED)
    with pytest.raises(AppError):
        PasswordReset(Database(), limiter, None).request("a@b.test", who)
    assert limiter.subject("forgot.ip") == VOUCHED
    assert limiter.limit("forgot.ip") is FORGOT_IP


def test_keyless_password_reset_is_now_limited_per_ip():
    limiter = Recorder(raise_429=True)
    with pytest.raises(AppError):
        PasswordReset(Database(), limiter, None).reset("token", PASSWORD, caller())
    assert limiter.subject("reset.ip.keyless") == PEER
    assert limiter.limit("reset.ip.keyless") is RESET_IP_KEYLESS
    assert limiter.limit("reset.ip.keyless").maximum == 60


def test_web_password_reset_keeps_its_tight_number():
    limiter = Recorder(raise_429=True)
    who = caller(key=WEB_KEY, client_ip=VOUCHED)
    with pytest.raises(AppError):
        PasswordReset(Database(), limiter, None).reset("token", PASSWORD, who)
    assert limiter.limit("reset.ip") is RESET_IP


def test_keyless_invitation_accept_is_now_limited_per_ip():
    limiter = Recorder(raise_429=True)
    with pytest.raises(AppError):
        InvitationAcceptance(Database(), limiter, None).accept("token", PASSWORD, caller())
    assert limiter.subject("accept.ip.keyless") == PEER
    assert limiter.limit("accept.ip.keyless") is ACCEPT_IP_KEYLESS
    assert limiter.limit("accept.ip.keyless").maximum == 60


def test_web_invitation_accept_keeps_its_tight_number():
    limiter = Recorder(raise_429=True)
    who = caller(key=WEB_KEY, client_ip=VOUCHED)
    with pytest.raises(AppError):
        InvitationAcceptance(Database(), limiter, None).accept("token", PASSWORD, who)
    assert limiter.limit("accept.ip") is ACCEPT_IP


def test_keyless_public_listing_is_now_limited_per_ip():
    limiter = Recorder(raise_429=True)
    with pytest.raises(AppError):
        PublicListing(None, limiter, lambda: 0.0).salons(caller())
    assert limiter.subject("public.ip.keyless") == PEER
    assert limiter.limit("public.ip.keyless") is PUBLIC_IP_KEYLESS
    assert limiter.limit("public.ip.keyless").maximum == 600


def test_web_public_listing_keeps_its_tight_number():
    limiter = Recorder(raise_429=True)
    who = caller(key=WEB_KEY, client_ip=VOUCHED)
    with pytest.raises(AppError):
        PublicListing(None, limiter, lambda: 0.0).salons(who)
    assert limiter.limit("public.ip") is PUBLIC_IP


# ---------------------------------------------------------------------------
# Registration (G10): the global-bucket self-DoS, loosened for keyless callers
# ---------------------------------------------------------------------------


def test_keyless_registration_is_not_the_five_per_hour_global_self_dos():
    """G10/2.1: registration.ip at 5/h collapses to five sign-ups an hour for the whole app
    once it sits behind a proxy. A keyless caller now uses the loosened 60/h bucket on its
    own peer address instead."""
    limiter = Recorder(raise_429=True)
    with pytest.raises(AppError):
        CustomerService(Database(), limiter, lambda: 0.0).register(
            email="a@b.test", name="A", phone="", password=PASSWORD, caller=caller()
        )
    assert limiter.subject("registration.ip.keyless") == PEER
    assert limiter.limit("registration.ip.keyless") is REGISTRATION_IP_KEYLESS
    assert limiter.limit("registration.ip.keyless").maximum == 60


def test_web_registration_keeps_its_tight_number():
    limiter = Recorder(raise_429=True)
    who = caller(key=WEB_KEY, client_ip=VOUCHED)
    with pytest.raises(AppError):
        CustomerService(Database(), limiter, lambda: 0.0).register(
            email="a@b.test", name="A", phone="", password=PASSWORD, caller=who
        )
    assert limiter.subject("registration.ip") == VOUCHED
    assert limiter.limit("registration.ip") is REGISTRATION_IP


# ---------------------------------------------------------------------------
# Failed authentication counted against the keyless IP (G11)
# ---------------------------------------------------------------------------


class _FailingIdentity:
    def authenticate(self, token, caller):
        raise AppError(401, headers={"WWW-Authenticate": "Bearer"})


class _OkIdentity:
    def __init__(self, principal):
        self._principal = principal

    def authenticate(self, token, caller):
        return self._principal


def _request(app, *, peer=PEER, key=None):
    headers = [(b"authorization", b"Bearer guessed-token")]
    if key:
        headers.append((b"x-bff-key", key.encode()))
    scope = {
        "type": "http",
        "method": "GET",
        "headers": headers,
        "client": (peer, 1234),
        "app": app,
        "state": {},
    }
    return Request(scope)


def _app_with(identity, limiter, *, settings=None):
    app = SimpleNamespace()
    app.state = SimpleNamespace(
        services=SimpleNamespace(identity=identity, limiter=limiter),
        settings=settings or SimpleNamespace(bff_key_web=None, bff_key_admin=None),
    )
    return app


def test_a_failed_authentication_from_a_keyless_peer_is_counted():
    limiter = Recorder()
    app = _app_with(_FailingIdentity(), limiter)
    with pytest.raises(AppError) as caught:
        current_principal(_request(app))
    assert caught.value.status_code == 401
    assert limiter.names == ["auth.failed_ip"]
    assert limiter.subject("auth.failed_ip") == PEER
    assert limiter.limit("auth.failed_ip") is AUTH_FAILED_IP
    assert limiter.limit("auth.failed_ip").maximum == 60


def test_a_successful_authentication_is_not_counted_as_a_failure():
    limiter = Recorder()
    principal = Principal(user_id=uuid4(), role=Role.CUSTOMER)
    app = _app_with(_OkIdentity(principal), limiter)
    assert current_principal(_request(app)) is principal
    assert "auth.failed_ip" not in limiter.names
    assert limiter.names == ["account.read"]


def test_a_failed_authentication_from_a_trusted_bff_is_not_counted():
    """The web and admin BFFs are trusted; only keyless callers are metered on failure."""
    limiter = Recorder()
    settings = SimpleNamespace(bff_key_web=WEB_KEY, bff_key_admin=None)
    app = _app_with(_FailingIdentity(), limiter, settings=settings)
    with pytest.raises(AppError):
        current_principal(_request(app, key=WEB_KEY))
    assert limiter.checks == []
