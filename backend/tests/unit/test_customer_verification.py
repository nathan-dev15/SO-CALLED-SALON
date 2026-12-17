"""Unit tests for email verification and resend (S4-02).

Tests cover:
- Schema validation (VerifyEmailRequest, ResendVerificationRequest)
- HTTP endpoints: status codes, response shape, rate-limit and 503 paths
- Service logic: each scenario via stubbed repository
"""

import uuid
from dataclasses import dataclass, field
from unittest.mock import patch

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
from app.modules.customer.repository import RegistrationUser, VerificationTokenRow
from app.modules.customer.schemas import ResendVerificationRequest, VerifyEmailRequest
from app.modules.customer.service import CustomerService


# ---------------------------------------------------------------------------
# Schema: VerifyEmailRequest
# ---------------------------------------------------------------------------


def test_verify_request_accepts_a_token():
    req = VerifyEmailRequest(token="abc123")
    assert req.token == "abc123"


def test_verify_request_rejects_empty_token():
    with pytest.raises(ValidationError):
        VerifyEmailRequest(token="")


def test_verify_request_rejects_oversized_token():
    with pytest.raises(ValidationError):
        VerifyEmailRequest(token="x" * 513)


def test_verify_request_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        VerifyEmailRequest(token="abc", extra="bad")


# ---------------------------------------------------------------------------
# Schema: ResendVerificationRequest
# ---------------------------------------------------------------------------


def test_resend_request_normalises_email():
    req = ResendVerificationRequest(email="  Alice@Example.COM  ")
    assert req.email == "alice@example.com"


def test_resend_request_rejects_non_email():
    with pytest.raises(ValidationError):
        ResendVerificationRequest(email="not-an-email")


def test_resend_request_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        ResendVerificationRequest(email="a@b.com", extra="bad")


# ---------------------------------------------------------------------------
# Shared HTTP test helpers
# ---------------------------------------------------------------------------


@dataclass
class FakeCustomerService:
    verify_calls: list[str] = field(default_factory=list)
    resend_calls: list[str] = field(default_factory=list)
    raise_on_verify: Exception | None = None
    raise_on_resend: Exception | None = None

    def register(self, *, email, name, phone, password, caller):
        pass  # not under test here

    def verify_email(self, *, token, caller):
        if self.raise_on_verify:
            raise self.raise_on_verify
        self.verify_calls.append(token)

    def resend_verification(self, *, email, caller):
        if self.raise_on_resend:
            raise self.raise_on_resend
        self.resend_calls.append(email)


def _make_app_with_fake(fake: FakeCustomerService) -> FastAPI:
    app = create_app(Settings(environment=Environment.TEST))
    app.dependency_overrides[get_customer] = lambda: fake
    return app


# ---------------------------------------------------------------------------
# HTTP: verify endpoint
# ---------------------------------------------------------------------------


def test_verify_endpoint_returns_503_without_database(client):
    response = client.post("/api/v1/auth/email/verify", json={"token": "abc"})
    assert response.status_code == 503


def test_verify_success_returns_204():
    fake = FakeCustomerService()
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/verify", json={"token": "valid-token"}
    )
    assert response.status_code == 204
    assert response.content == b""
    assert "valid-token" in fake.verify_calls


def test_verify_bad_token_returns_422():
    fake = FakeCustomerService(raise_on_verify=AppError(422, message="invalid or expired token"))
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/verify", json={"token": "bad"}
    )
    assert response.status_code == 422


def test_verify_rate_limit_returns_429():
    fake = FakeCustomerService(raise_on_verify=AppError(429, headers={"Retry-After": "3600"}))
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/verify", json={"token": "x"}
    )
    assert response.status_code == 429


def test_verify_rejects_unknown_fields():
    fake = FakeCustomerService()
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/verify", json={"token": "x", "extra": "bad"}
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# HTTP: resend endpoint
# ---------------------------------------------------------------------------


def test_resend_endpoint_returns_503_without_database(client):
    response = client.post("/api/v1/auth/email/resend", json={"email": "a@b.com"})
    assert response.status_code == 503


def test_resend_success_returns_202_accepted():
    fake = FakeCustomerService()
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/resend", json={"email": "user@example.com"}
    )
    assert response.status_code == 202
    assert response.json() == {"accepted": True}
    assert "user@example.com" in fake.resend_calls


def test_resend_rate_limit_returns_429():
    fake = FakeCustomerService(raise_on_resend=AppError(429, headers={"Retry-After": "3600"}))
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/resend", json={"email": "a@b.com"}
    )
    assert response.status_code == 429


def test_resend_rejects_unknown_fields():
    fake = FakeCustomerService()
    response = TestClient(_make_app_with_fake(fake)).post(
        "/api/v1/auth/email/resend", json={"email": "a@b.com", "extra": "bad"}
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Service: verify_email paths
# ---------------------------------------------------------------------------


@dataclass
class _FakeLimiter:
    blocked_ip: str | None = None
    blocked_email: str | None = None

    def count(self, checks):
        for _limit, subject in checks:
            if self.blocked_ip and subject == self.blocked_ip:
                raise AppError(429, headers={"Retry-After": "3600"})
            if self.blocked_email and subject == self.blocked_email:
                raise AppError(429, headers={"Retry-After": "3600"})


def _caller(ip: str = "1.2.3.4") -> Caller:
    return identify(
        supplied_key=None,
        supplied_ip=None,
        peer_ip=ip,
        request_id="r1",
        web_key=None,
        admin_key=None,
    )


class _FakeDatabase:
    """Runs the work callable immediately against a dummy session."""

    def run(self, work, role):
        from unittest.mock import MagicMock
        work(MagicMock())


def _make_service(limiter=None) -> CustomerService:
    return CustomerService(
        database=_FakeDatabase(),  # type: ignore[arg-type]
        limiter=limiter or _FakeLimiter(),
        clock=lambda: 1_800_000_000.0,
    )


def test_verify_valid_token_marks_user_verified():
    token_id = uuid.uuid4()
    user_id = uuid.uuid4()
    token_row = VerificationTokenRow(id=token_id, user_id=user_id, expired=False)

    with (
        patch("app.modules.customer.repository.find_verification_token", return_value=token_row),
        patch("app.modules.customer.repository.consume_token", return_value=True) as mock_consume,
        patch("app.modules.customer.repository.mark_user_verified") as mock_verify,
    ):
        _make_service().verify_email(token="rawtoken", caller=_caller())

    mock_consume.assert_called_once()
    mock_verify.assert_called_once()


def test_verify_unknown_token_raises_422():
    with (
        patch("app.modules.customer.repository.find_verification_token", return_value=None),
    ):
        with pytest.raises(AppError) as exc_info:
            _make_service().verify_email(token="bad", caller=_caller())
    assert exc_info.value.status_code == 422


def test_verify_expired_token_raises_422():
    token_row = VerificationTokenRow(id=uuid.uuid4(), user_id=uuid.uuid4(), expired=True)
    with (
        patch("app.modules.customer.repository.find_verification_token", return_value=token_row),
    ):
        with pytest.raises(AppError) as exc_info:
            _make_service().verify_email(token="old", caller=_caller())
    assert exc_info.value.status_code == 422


def test_verify_race_condition_raises_422():
    """A second concurrent verify call loses the consume_token race and gets 422."""
    token_row = VerificationTokenRow(id=uuid.uuid4(), user_id=uuid.uuid4(), expired=False)
    with (
        patch("app.modules.customer.repository.find_verification_token", return_value=token_row),
        patch("app.modules.customer.repository.consume_token", return_value=False),
    ):
        with pytest.raises(AppError) as exc_info:
            _make_service().verify_email(token="x", caller=_caller())
    assert exc_info.value.status_code == 422


def test_verify_rate_limit_blocks_before_db():
    limiter = _FakeLimiter(blocked_ip="9.9.9.9")
    with pytest.raises(AppError) as exc_info:
        _make_service(limiter=limiter).verify_email(token="x", caller=_caller(ip="9.9.9.9"))
    assert exc_info.value.status_code == 429


# ---------------------------------------------------------------------------
# Service: resend_verification paths
# ---------------------------------------------------------------------------


def _run_resend(user: RegistrationUser | None, limiter=None):
    with (
        patch("app.modules.customer.service.advisory_lock_text"),
        patch("app.modules.customer.repository.find_user_for_registration", return_value=user),
        patch(
            "app.modules.customer.repository.supersede_pending_token", return_value=None
        ) as mock_super,
        patch(
            "app.modules.customer.repository.create_verification_token",
            return_value=uuid.uuid4(),
        ) as mock_token,
        patch("app.modules.customer.repository.enqueue_verification_email") as mock_enqueue,
    ):
        _make_service(limiter=limiter).resend_verification(
            email="user@example.com", caller=_caller()
        )
        return mock_super, mock_token, mock_enqueue


def test_resend_unverified_user_queues_new_token():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.INVITED, verified=False)
    mock_super, mock_token, mock_enqueue = _run_resend(user)
    mock_super.assert_called_once()
    mock_token.assert_called_once()
    mock_enqueue.assert_called_once()


def test_resend_verified_active_user_is_silent():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.ACTIVE, verified=True)
    mock_super, mock_token, mock_enqueue = _run_resend(user)
    mock_token.assert_not_called()
    mock_enqueue.assert_not_called()


def test_resend_disabled_user_is_silent():
    user = RegistrationUser(id=uuid.uuid4(), status=UserStatus.DISABLED, verified=False)
    mock_super, mock_token, mock_enqueue = _run_resend(user)
    mock_token.assert_not_called()
    mock_enqueue.assert_not_called()


def test_resend_unknown_email_is_silent():
    mock_super, mock_token, mock_enqueue = _run_resend(None)
    mock_token.assert_not_called()
    mock_enqueue.assert_not_called()


def test_resend_rate_limit_blocks_on_email():
    limiter = _FakeLimiter(blocked_email="user@example.com")
    with pytest.raises(AppError) as exc_info:
        _run_resend(
            RegistrationUser(id=uuid.uuid4(), status=UserStatus.INVITED, verified=False),
            limiter=limiter,
        )
    assert exc_info.value.status_code == 429
