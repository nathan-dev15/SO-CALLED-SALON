"""Access and input rules of the Super Admin account routes (the work itself is in tests/db)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.services import get_identity, get_limiter
from app.core.config import Environment, Settings
from app.core.permissions import Role
from app.main import create_app
from app.modules.identity.principal import Principal

PASSWORD = {
    "current_password": "old password here",
    "new_password": "a brand new passphrase",
    "otp": "123456",
}
CALLS = [
    ("get", "/api/v1/admin/account", None),
    ("patch", "/api/v1/admin/account", {"name": "Ada", "phone": ""}),
    ("put", "/api/v1/admin/account/picture", {"upload_id": None}),
    ("post", "/api/v1/admin/account/password", PASSWORD),
]


def _client(role: Role | None) -> TestClient:
    app = create_app(Settings(environment=Environment.TEST))
    app.dependency_overrides[get_identity] = lambda: None
    app.dependency_overrides[get_limiter] = lambda: None
    if role:
        who = Principal(user_id=uuid.uuid4(), role=role, mfa_verified=True)
        app.dependency_overrides[current_principal] = lambda: who
    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(("method", "path", "body"), CALLS)
@pytest.mark.parametrize(
    ("role", "status"),
    [(None, 401), (Role.CUSTOMER, 403), (Role.TENANT_ADMIN, 403), (Role.STYLIST, 403)],
)
def test_only_a_super_admin_reaches_the_account(method, path, body, role, status):
    response = _client(role).request(method, path, json=body)
    assert response.status_code == status


@pytest.mark.parametrize(
    "change",
    [
        {"new_password": "short"},
        {"otp": "12345"},
        {"otp": "abcdef"},
        {"user_id": str(uuid.uuid4())},
    ],
)
def test_a_password_change_refuses_bad_input(change):
    response = _client(Role.SUPER_ADMIN).post(
        "/api/v1/admin/account/password", json=PASSWORD | change
    )
    assert response.status_code == 422


@pytest.mark.parametrize("body", [{"name": "  ", "phone": ""}, {"name": "Ada", "phone": "<b>"}])
def test_a_profile_refuses_bad_input(body):
    assert _client(Role.SUPER_ADMIN).patch("/api/v1/admin/account", json=body).status_code == 422
