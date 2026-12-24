"""Sign-in limits: counted before the password check, given back on success (design 9)."""

import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.caller import BffApp, Caller
from app.core.errors import AppError
from app.core.permissions import Role
from app.core.rate_limit import LOGIN_ACCOUNT, LOGIN_IP, LOGIN_IP_KEYLESS, PUBLIC_IP_KEYLESS
from app.modules.identity import service

from .conftest import PASSWORD, bearer, caller_headers, log_in, token_for

# Every limit here is counted within one window, whatever the time of the run.
pytestmark = pytest.mark.usefixtures("frozen_rate_limit_clock")

WRONG = "not the right password"


def address(number: int) -> str:
    return f"203.0.113.{number}"


def nobody() -> str:
    return f"nobody-{uuid.uuid4().hex}@example.test"


@pytest.fixture
def attempt(client, settings):
    def send(email, *, ip=None, password=WRONG, headers=None):
        return log_in(
            client,
            email,
            "CUSTOMER",
            password=password,
            headers=headers or caller_headers(settings, ip=ip),
        )

    return send


def counts(su) -> list[int]:
    return [row[0] for row in su.execute("SELECT count FROM identity.rate_limits").fetchall()]


def test_five_failures_per_account_and_address(attempt, people):
    person = people.add()
    assert [attempt(person.email, ip=address(1)).status_code for _ in range(5)] == [401] * 5

    blocked = attempt(person.email, ip=address(1), password=PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert blocked.headers["Retry-After"] == "450"  # the rest of the frozen window
    # Another address is not affected: there is no permanent or account-wide lock yet.
    assert attempt(person.email, ip=address(2), password=PASSWORD).status_code == 200


def test_one_address_cannot_use_up_the_accounts_wider_limit(attempt, people):
    person = people.add()
    for _ in range(30):
        attempt(person.email, ip=address(1))
    assert attempt(person.email, ip=address(2), password=PASSWORD).status_code == 200


def test_twenty_failures_per_account_from_any_address(attempt, people):
    person = people.add()
    for number in range(4):
        for _ in range(5):
            assert attempt(person.email, ip=address(number)).status_code == 401
    assert attempt(person.email, ip=address(9), password=PASSWORD).status_code == 429


def test_thirty_failures_per_address(attempt, people):
    for _ in range(30):
        assert attempt(nobody(), ip=address(1)).status_code == 401
    person = people.add()
    assert attempt(person.email, ip=address(1), password=PASSWORD).status_code == 429
    assert attempt(person.email, ip=address(2), password=PASSWORD).status_code == 200


def test_unknown_accounts_are_limited_like_known_ones(attempt):
    email = nobody()
    assert [attempt(email, ip=address(1)).status_code for _ in range(6)] == [401] * 5 + [429]


def test_success_gives_the_attempt_back(attempt, people, su):
    person = people.add()
    for _ in range(8):
        assert attempt(person.email, ip=address(1), password=PASSWORD).status_code == 200
    assert set(counts(su)) == {0}
    assert attempt(person.email, ip=address(1)).status_code == 401
    assert sorted(counts(su)) == [1, 1, 1]


def test_the_table_holds_no_address_or_email(attempt, su):
    email = nobody()
    attempt(email, ip=address(1))
    stored = b"".join(
        bytes(row[0]) for row in su.execute("SELECT key_hash FROM identity.rate_limits")
    )
    assert len(stored) == 3 * 32
    assert email.encode() not in stored


@pytest.mark.parametrize("headers", [{}, {"X-BFF-Key": "guessed"}])
def test_without_the_key_a_claimed_address_is_ignored(attempt, su, headers):
    email = nobody()
    statuses = [
        attempt(email, headers={**headers, "X-Client-IP": address(n)}).status_code
        for n in range(21)
    ]
    assert statuses == [401] * 20 + [429]  # only the per-account limit applies
    assert len(counts(su)) == 1


def test_parallel_guesses_cannot_pass_the_limit(app, people, monkeypatch):
    person = people.add()
    identity = app.state.services.identity
    checked = []
    real_check = service.verify_password
    monkeypatch.setattr(
        service, "verify_password", lambda p, h: checked.append(1) or real_check(p, h)
    )

    def guess(number: int) -> int:
        try:
            identity.sign_in(
                email=person.email,
                password=f"wrong password {number}",
                role=Role.CUSTOMER,
                otp=None,
                caller=Caller(app=BffApp.WEB, client_ip=address(1)),
            )
        except AppError as error:
            return error.status_code
        return 200

    with ThreadPoolExecutor(max_workers=20) as pool:
        statuses = sorted(pool.map(guess, range(20)))

    assert statuses == [401] * 5 + [429] * 15
    assert len(checked) == 5


def test_a_new_window_starts_again(attempt, su):
    email = nobody()
    assert [attempt(email, ip=address(1)).status_code for _ in range(6)][-1] == 429
    su.execute(
        "UPDATE identity.rate_limits SET window_start = window_start - interval '15 minutes'"
    )
    assert attempt(email, ip=address(1)).status_code == 401


def test_signed_in_requests_are_limited_per_account(client, people, app, su):
    person, other = people.add(), people.add()
    token = token_for(client, person.email, "CUSTOMER")
    other_token = token_for(client, other.email, "CUSTOMER")
    assert client.get("/api/v1/session", headers=bearer(token)).status_code == 200
    su.execute("UPDATE identity.rate_limits SET count = 300 WHERE count = 1")

    assert client.get("/api/v1/session", headers=bearer(token)).status_code == 429
    assert client.get("/api/v1/session", headers=bearer(other_token)).status_code == 200
    limiter = app.state.services.limiter
    assert limiter.key_hash(LOGIN_ACCOUNT, person.email)  # sign-in keys are separate


# --- B4: the keyless caller, driven over a real peer address and the real counter ---

KEYLESS_PEER = "198.51.100.4"
SHARED_IP = "203.0.113.50"


def _keyless(app, peer: str) -> TestClient:
    """A client that sends no BFF key, with a real TCP peer the gateway would forward."""
    return TestClient(app, client=(peer, 12345))


def _fill_to_max(app, su, limit, subject: str) -> None:
    """Leave `limit`'s counter for `subject` sitting at exactly its maximum, so the next
    real request is one over. Uses the app's own limiter to write the row in the frozen
    window, then raises its count with the superuser connection."""
    limiter = app.state.services.limiter
    limiter.count([(limit, subject)])  # creates the row at the correct (frozen) window
    su.execute(
        "UPDATE identity.rate_limits SET count = %s WHERE key_hash = %s",
        (limit.maximum, limiter.key_hash(limit, subject)),
    )


def test_a_keyless_peer_is_limited_per_ip(app, su, people):
    """The G9 regression: login and the public list used to skip the per-IP limit entirely
    for a caller with no BFF key. They now count against the peer the gateway forwarded, at
    the loosened keyless number, and a forged X-Client-IP does not change the bucket."""
    peer = _keyless(app, KEYLESS_PEER)

    # Login: fill login.ip.keyless for this peer, then one more keyless attempt is 429.
    _fill_to_max(app, su, LOGIN_IP_KEYLESS, KEYLESS_PEER)
    blocked = log_in(peer, nobody(), "CUSTOMER", password=WRONG)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
    # The claimed address is ignored without a key: the bucket still follows the peer.
    forged = log_in(peer, nobody(), "CUSTOMER", password=WRONG, headers={"X-Client-IP": "9.9.9.9"})
    assert forged.status_code == 429
    # A different peer has its own empty bucket, so it reaches the password check (401).
    other_peer = _keyless(app, "198.51.100.5")
    assert log_in(other_peer, nobody(), "CUSTOMER", password=WRONG).status_code == 401

    # The public list: same story, at 600/min.
    _fill_to_max(app, su, PUBLIC_IP_KEYLESS, KEYLESS_PEER)
    assert peer.get("/public/salons").status_code == 429


def test_the_keyless_and_web_buckets_for_one_ip_are_separate(app, su, client, settings, people):
    """Ruling B: keyless (300) and web/vouched (30) login.ip limits must not share a counter
    row. On one shared CGNAT address, filling the keyless bucket must not lock out a trusted
    web user judged against the much tighter number."""
    person = people.add()
    _fill_to_max(app, su, LOGIN_IP_KEYLESS, SHARED_IP)

    # The keyless caller on this IP is now blocked...
    keyless = _keyless(app, SHARED_IP)
    assert log_in(keyless, nobody(), "CUSTOMER", password=WRONG).status_code == 429

    # ...but a trusted web caller forwarding the *same* client address signs in fine: it is
    # judged against login.ip (30) in a different counter row, well under the full keyless one.
    web = log_in(
        client, person.email, "CUSTOMER", headers=caller_headers(settings, ip=SHARED_IP)
    )
    assert web.status_code == 200, web.text

    # Prove it really is a separate row keyed on the distinct name, not luck.
    limiter = app.state.services.limiter
    assert limiter.key_hash(LOGIN_IP, SHARED_IP) != limiter.key_hash(LOGIN_IP_KEYLESS, SHARED_IP)
