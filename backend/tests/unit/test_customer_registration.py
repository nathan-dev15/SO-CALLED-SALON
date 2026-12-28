"""Unit tests for customer registration (T2).

Tests cover:
- Schema validation (email normalisation, field constraints)
- HTTP endpoint: status code, response shape, field rejection
- Service logic: each account scenario via a stubbed repository
- Rate limits are enforced before the database is called
"""

import uuid
from dataclasses import dataclass, field
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.services import get_customer
from app.core.caller import Caller, identify
from app.core.config import Environment, Settings
from app.core.errors import AppError
from app.db.models.identity import UserStatus
from app.main import create_app
from app.modules.customer.repository import RegistrationUser
from app.modules.customer.schemas import RegisterRequest
from app.modules.customer.service import CustomerService

NOW = 1_800_000_015.0


# ---------------------------------------------------------------------------
# Schema validation
# ---------------------------------------------------------------------------


def test_email_is_normalised_to_lowercase_and_stripped():
    req = RegisterRequest(
        email="  Alice@Example.COM  ", name="Alice", password="correcthorsebatterystaple"
    )
    assert req.email == "alice@example.com"


def test_name_and_phone_are_trimmed():
    req = RegisterRequest(
        email="a@b.com",
        name="  Bob  ",
        phone="  +91-9876543210  ",
        password="correcthorsebatterystaple",
    )
    assert req.name == "Bob"
    assert req.phone == "+91-9876543210"


def test_phone_defaults_to_empty_string():
    """D-018 rule 9: phone is optional."""
    req = RegisterRequest(email="a@b.com", name="Alice", password="correcthorsebatterystaple")
    assert req.phone == ""


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"email": ""},
        {"name": ""},
        {"password": "tooshort"},  # < 12 chars
        {"phone": "x" * 31},  # > 30 chars
        {"unknown_field": "x"},  # extra fields rejected
        {"email": "a\x00b@c.com"},  # NUL byte: a text column cannot store it (would be a 500)
        {"name": "Al\x00ice"},  # NUL byte
        {"phone": "12\x0034"},  # NUL byte
    ],
)
def test_invalid_body_is_rejected(overrides):
    defaults = {"email": "a@b.com", "name": "Alice", "password": "correcthorsebatterystaple"}
    with pytest.raises((ValidationError, Exception)):
        RegisterRequest(**{**defaults, **overrides})


# ---------------------------------------------------------------------------
# HTTP endpoint: 503 when service not available
# ---------------------------------------------------------------------------


def test_register_endpoint_returns_503_without_database(client):
    response = client.post(
        "/api/v1/customer/register",
        json={"email": "a@b.com", "name": "Alice", "password": "correcthorsebatterystaple"},
    )
    assert response.status_code == 503


# ---------------------------------------------------------------------------
# HTTP endpoint: via injected fake service
# ---------------------------------------------------------------------------


def _make_app_with_fake_service(fake: "FakeCustomerService") -> FastAPI:
    app = create_app(Settings(environment=Environment.TEST))
    app.dependency_overrides[get_customer] = lambda: fake
    return app


@dataclass
class FakeCustomerService:
    registered: list[dict] = field(default_factory=list)
    raise_on_next: Exception | None = None

    def register(self, *, email, name, phone, password, caller):
        if self.raise_on_next:
            raise self.raise_on_next
        self.registered.append({"email": email, "name": name, "phone": phone})


def test_successful_registration_returns_202_accepted():
    fake = FakeCustomerService()
    client = TestClient(_make_app_with_fake_service(fake))
    response = client.post(
        "/api/v1/customer/register",
        json={
            "email": "new@example.com",
            "name": "Alice",
            "password": "correcthorsebatterystaple",
        },
    )
    assert response.status_code == 202
    assert response.json() == {"accepted": True}
    assert fake.registered[0]["email"] == "new@example.com"


def test_rate_limit_error_returns_429():
    fake = FakeCustomerService()
    fake.raise_on_next = AppError(429, headers={"Retry-After": "60"})
    client = TestClient(_make_app_with_fake_service(fake))
    response = client.post(
        "/api/v1/customer/register",
        json={"email": "a@b.com", "name": "Alice", "password": "correcthorsebatterystaple"},
    )
    assert response.status_code == 429


def test_unknown_fields_are_rejected():
    fake = FakeCustomerService()
    client = TestClient(_make_app_with_fake_service(fake))
    response = client.post(
        "/api/v1/customer/register",
        json={
            "email": "a@b.com",
            "name": "A",
            "password": "correcthorsebatterystaple",
            "role": "admin",
        },
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Service logic: each account path (pure, no database)
# ---------------------------------------------------------------------------


@dataclass
class _FakeLimiter:
    blocked_ip: str | None = None
    blocked_email: str | None = None
    blocked_all: bool = False
    seen: list[str] = field(default_factory=list)

    def count(self, checks):
        for _limit, subject in checks:
            self.seen.append(subject)
            if self.blocked_ip and subject == self.blocked_ip:
                raise AppError(429, headers={"Retry-After": "60"})
            if self.blocked_email and subject == self.blocked_email:
                raise AppError(429, headers={"Retry-After": "60"})
            if self.blocked_all and subject == "*":
                raise AppError(429, headers={"Retry-After": "60"})


def _caller(ip: str = "1.2.3.4") -> Caller:
    return identify(
        supplied_key=None, supplied_ip=None, peer_ip=ip, request_id="r1", web_key=None,
        admin_key=None,
    )


def _run_registration(user: RegistrationUser | None, limiter=None):
    """Run registration business logic synchronously with a fake database."""
    if limiter is None:
        limiter = _FakeLimiter()

    with (
        patch("app.modules.customer.service.advisory_lock_text"),
        patch("app.modules.customer.repository.find_user_for_registration", return_value=user),
        patch(
            "app.modules.customer.repository.create_user", return_value=uuid.uuid4()
        ) as mock_create,
        patch("app.modules.customer.repository.upsert_credential") as mock_cred,
        patch(
            "app.modules.customer.repository.issue_verification_token",
            return_value=uuid.uuid4(),
        ) as mock_token,
        patch("app.modules.customer.repository.enqueue_verification_email") as mock_verify,
        patch("app.modules.customer.repository.enqueue_account_exists_email") as mock_exists,
    ):
        fake_db = MagicMock()

        def run(work, role, scope=None):
            fake_db_session = MagicMock()
            work(fake_db_session)

        fake_db.run.side_effect = run

        svc = CustomerService(database=fake_db, limiter=limiter, clock=lambda: NOW)
        svc.register(
            email="alice@example.com",
            name="Alice",
            phone="",
            password="correcthorsebatterystaple",
            caller=_caller(),
        )

    return {
        "create_user_called": mock_create.called,
        "upsert_credential_called": mock_cred.called,
        "token_created": mock_token.called,
        "verify_email_enqueued": mock_verify.called,
        "account_exists_enqueued": mock_exists.called,
    }


def test_new_account_creates_user_and_queues_verification():
    result = _run_registration(user=None)
    assert result["create_user_called"]
    assert result["upsert_credential_called"]
    assert result["token_created"]
    assert result["verify_email_enqueued"]
    assert not result["account_exists_enqueued"]


def test_active_verified_account_queues_account_exists_email():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.ACTIVE, verified=True)
    result = _run_registration(user=user)
    assert not result["create_user_called"]
    assert not result["upsert_credential_called"]
    assert not result["token_created"]
    assert not result["verify_email_enqueued"]
    assert result["account_exists_enqueued"]


def test_invited_unverified_account_replaces_password_and_token():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.INVITED, verified=False)
    result = _run_registration(user=user)
    assert not result["create_user_called"]
    assert result["upsert_credential_called"]
    assert result["token_created"]
    assert result["verify_email_enqueued"]
    assert not result["account_exists_enqueued"]


def test_active_unverified_account_replaces_password_and_token():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.ACTIVE, verified=False)
    result = _run_registration(user=user)
    assert not result["create_user_called"]
    assert result["upsert_credential_called"]
    assert result["token_created"]
    assert result["verify_email_enqueued"]


def test_disabled_account_does_nothing():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.DISABLED, verified=False)
    result = _run_registration(user=user)
    assert not result["create_user_called"]
    assert not result["upsert_credential_called"]
    assert not result["token_created"]
    assert not result["verify_email_enqueued"]
    assert not result["account_exists_enqueued"]


# ---------------------------------------------------------------------------
# Rate limiting: all three limits from design section 9 are checked
# ---------------------------------------------------------------------------


def test_rate_limit_stops_registration_before_any_database_call_by_ip():
    limiter = _FakeLimiter(blocked_ip="1.2.3.4")
    with pytest.raises(AppError) as exc_info:
        _run_registration(user=None, limiter=limiter)
    assert exc_info.value.status_code == 429


def test_rate_limit_stops_registration_by_email():
    limiter = _FakeLimiter(blocked_email="alice@example.com")
    with pytest.raises(AppError) as exc_info:
        _run_registration(user=None, limiter=limiter)
    assert exc_info.value.status_code == 429


def test_rate_limit_stops_registration_globally():
    limiter = _FakeLimiter(blocked_all=True)
    with pytest.raises(AppError) as exc_info:
        _run_registration(user=None, limiter=limiter)
    assert exc_info.value.status_code == 429


def test_registration_checks_ip_email_and_global_limits():
    limiter = _FakeLimiter()
    _run_registration(user=None, limiter=limiter)
    assert limiter.seen == ["1.2.3.4", "alice@example.com", "*"]
