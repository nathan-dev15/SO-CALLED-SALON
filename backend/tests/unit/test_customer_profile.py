"""Unit tests for a customer's own profile (T2, D-018 rule 10, API_CONTRACT.md `Profile`).

Tests cover:
- Schema validation (ProfileUpdateRequest)
- HTTP endpoint: success, 401 (no session), 403 (wrong role)
- Service logic: email-change refusal (422), phone optional, own row only
"""

import uuid
from dataclasses import dataclass, field
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.access import current_principal
from app.api.services import get_customer
from app.core.config import Environment, Settings
from app.core.errors import AppError
from app.core.permissions import Role
from app.main import create_app
from app.modules.customer.repository import ProfileRow
from app.modules.customer.schemas import Profile, ProfileUpdateRequest
from app.modules.customer.service import CustomerService
from app.modules.identity.principal import Principal

# ---------------------------------------------------------------------------
# Schema: ProfileUpdateRequest
# ---------------------------------------------------------------------------


def test_profile_update_normalises_email_name_and_phone():
    req = ProfileUpdateRequest(email="  Alice@Example.COM  ", name="  Alice  ", phone="  99  ")
    assert (req.email, req.name, req.phone) == ("alice@example.com", "Alice", "99")


def test_profile_update_phone_may_be_empty():
    """D-018 rule 9: phone is optional."""
    req = ProfileUpdateRequest(email="a@b.com", name="Alice", phone="")
    assert req.phone == ""


def test_profile_update_phone_defaults_to_empty():
    req = ProfileUpdateRequest(email="a@b.com", name="Alice")
    assert req.phone == ""


@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"name": ""},
        {"phone": "x" * 31},
        {"id": str(uuid.uuid4())},  # no id field exists; injecting one is rejected
        {"user_id": str(uuid.uuid4())},
    ],
)
def test_profile_update_rejects_invalid_or_injected_fields(overrides):
    defaults = {"email": "a@b.com", "name": "Alice", "phone": ""}
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(**{**defaults, **overrides})


# ---------------------------------------------------------------------------
# HTTP endpoint: fake service, real access control
# ---------------------------------------------------------------------------


def _principal(role: Role = Role.CUSTOMER, user_id: uuid.UUID | None = None) -> Principal:
    return Principal(user_id=user_id or uuid.uuid4(), role=role)


@dataclass
class FakeCustomerService:
    profiles: dict[uuid.UUID, Profile] = field(default_factory=dict)
    raise_on_update: Exception | None = None

    def get_profile(self, principal: Principal) -> Profile:
        return self.profiles[principal.user_id]

    def update_profile(self, principal: Principal, *, name, email, phone) -> Profile:
        if self.raise_on_update:
            raise self.raise_on_update
        current = self.profiles[principal.user_id]
        if email != current.email:
            raise AppError(422, message="The email address cannot be changed")
        updated = Profile(name=name, email=current.email, phone=phone)
        self.profiles[principal.user_id] = updated
        return updated


def _app(fake: FakeCustomerService, principal: Principal | None) -> FastAPI:
    app = create_app(Settings(environment=Environment.TEST))
    app.dependency_overrides[get_customer] = lambda: fake
    if principal is not None:
        app.dependency_overrides[current_principal] = lambda: principal
    return app


def test_profile_get_returns_401_without_a_session():
    fake = FakeCustomerService()
    response = TestClient(_app(fake, None)).get("/api/v1/customer/profile")
    assert response.status_code == 401


def test_profile_get_returns_403_for_a_non_customer_role():
    fake = FakeCustomerService()
    who = _principal(role=Role.STYLIST)
    response = TestClient(_app(fake, who)).get("/api/v1/customer/profile")
    assert response.status_code == 403


def test_profile_get_returns_own_profile():
    who = _principal()
    profile = Profile(name="Alice", email="a@b.com", phone="")
    fake = FakeCustomerService(profiles={who.user_id: profile})
    response = TestClient(_app(fake, who)).get("/api/v1/customer/profile")
    assert response.status_code == 200
    assert response.json() == {"name": "Alice", "email": "a@b.com", "phone": ""}


def test_profile_patch_updates_name_and_phone():
    who = _principal()
    profile = Profile(name="Alice", email="a@b.com", phone="")
    fake = FakeCustomerService(profiles={who.user_id: profile})
    response = TestClient(_app(fake, who)).patch(
        "/api/v1/customer/profile",
        json={"name": "Alicia", "email": "a@b.com", "phone": "99"},
    )
    assert response.status_code == 200
    assert response.json() == {"name": "Alicia", "email": "a@b.com", "phone": "99"}


def test_profile_patch_returns_422_when_email_differs():
    """D-018 rule 10: customers cannot change their email in release 1."""
    who = _principal()
    profile = Profile(name="Alice", email="a@b.com", phone="")
    fake = FakeCustomerService(profiles={who.user_id: profile})
    response = TestClient(_app(fake, who)).patch(
        "/api/v1/customer/profile",
        json={"name": "Alice", "email": "someone-else@b.com", "phone": ""},
    )
    assert response.status_code == 422


def test_profile_patch_returns_401_without_a_session():
    fake = FakeCustomerService()
    response = TestClient(_app(fake, None)).patch(
        "/api/v1/customer/profile", json={"name": "Alice", "email": "a@b.com", "phone": ""}
    )
    assert response.status_code == 401


def test_profile_patch_returns_403_for_a_non_customer_role():
    fake = FakeCustomerService()
    who = _principal(role=Role.TENANT_ADMIN)
    response = TestClient(_app(fake, who)).patch(
        "/api/v1/customer/profile", json={"name": "Alice", "email": "a@b.com", "phone": ""}
    )
    assert response.status_code == 403


# ---------------------------------------------------------------------------
# Service logic: business rules, independent of HTTP (pure, stubbed repository)
# ---------------------------------------------------------------------------


class _FakeDatabase:
    """Runs the work callable immediately, ignoring role and scope."""

    def run(self, work, role=None, scope=None):
        return work(MagicMock())


def _service() -> CustomerService:
    return CustomerService(database=_FakeDatabase(), limiter=MagicMock(), clock=lambda: 0.0)


def test_get_profile_returns_the_callers_own_row():
    who = _principal()
    row = ProfileRow(name="Alice", email="a@b.com", phone="")
    with patch("app.modules.customer.repository.find_profile", return_value=row) as mock_find:
        result = _service().get_profile(who)
    mock_find.assert_called_once_with(mock_find.call_args.args[0], user_id=who.user_id)
    assert result == Profile(name="Alice", email="a@b.com", phone="")


def test_update_profile_writes_name_and_phone_when_email_is_unchanged():
    who = _principal()
    current = ProfileRow(name="Alice", email="a@b.com", phone="")
    updated = ProfileRow(name="Alicia", email="a@b.com", phone="99")
    with (
        patch("app.modules.customer.repository.find_profile", return_value=current),
        patch(
            "app.modules.customer.repository.update_profile", return_value=updated
        ) as mock_update,
    ):
        result = _service().update_profile(who, name="Alicia", email="a@b.com", phone="99")
    mock_update.assert_called_once()
    assert mock_update.call_args.kwargs == {"user_id": who.user_id, "name": "Alicia", "phone": "99"}
    assert result == Profile(name="Alicia", email="a@b.com", phone="99")


def test_update_profile_refuses_a_different_email_without_writing():
    who = _principal()
    current = ProfileRow(name="Alice", email="a@b.com", phone="")
    with (
        patch("app.modules.customer.repository.find_profile", return_value=current),
        patch("app.modules.customer.repository.update_profile") as mock_update,
    ):
        with pytest.raises(AppError) as exc_info:
            _service().update_profile(who, name="Alice", email="different@b.com", phone="")
    assert exc_info.value.status_code == 422
    mock_update.assert_not_called()


def test_update_profile_never_writes_the_email_column():
    """Defence in depth: even if called, `update_profile` repository takes no email kwarg."""
    import inspect

    from app.modules.customer import repository

    assert "email" not in inspect.signature(repository.update_profile).parameters
