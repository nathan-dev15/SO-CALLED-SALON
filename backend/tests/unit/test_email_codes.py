"""The email-code routes: who may call them and what they pass on. Behaviour is in tests/db."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.access import current_principal
from app.api.scope import caller_database
from app.core.permissions import Role
from app.modules.tenants.router import get_email_codes
from tests.unit.fakes import actor

SEND = "/api/v1/admin/tenants/email-code"
VERIFY = f"{SEND}/{uuid4()}/verify"
OWNER = {"owner_email": "Asha@Example.com", "owner_name": "Asha"}


class Codes:
    def __init__(self):
        self.calls = []
        self.id = uuid4()

    def request(self, admin_id, *, email, name):
        self.calls.append((email, name))
        return self.id

    def verify(self, admin_id, code_id, code):
        self.calls.append((code_id, code))


@pytest.fixture
def codes(app):
    fake = Codes()
    app.dependency_overrides[get_email_codes] = lambda: fake
    return fake


def _signed_in(app, role):
    who = actor(role)
    app.dependency_overrides[current_principal] = lambda: who.principal
    app.dependency_overrides[caller_database] = lambda: who.db
    return TestClient(app)


def test_a_code_is_asked_for_and_checked(app, codes):
    client = _signed_in(app, Role.SUPER_ADMIN)
    sent = client.post(SEND, json={"values": OWNER})
    assert (sent.status_code, sent.json()) == (201, {"id": str(codes.id)})
    assert codes.calls == [("asha@example.com", "Asha")]
    assert client.post(VERIFY, json={"values": {"code": "012345"}}).status_code == 204
    assert codes.calls[1][1] == "012345"


@pytest.mark.parametrize("code", ["12345", "1234567", "12345a", ""])
def test_a_code_is_six_digits(app, codes, code):
    client = _signed_in(app, Role.SUPER_ADMIN)
    assert client.post(VERIFY, json={"values": {"code": code}}).status_code == 422
    assert codes.calls == []


@pytest.mark.parametrize(
    ("path", "body"), [(SEND, {"values": OWNER}), (VERIFY, {"values": {"code": "012345"}})]
)
def test_only_a_super_admin(app, client, codes, path, body):
    assert client.post(path, json=body).status_code == 401
    assert _signed_in(app, Role.TENANT_ADMIN).post(path, json=body).status_code == 403
    assert codes.calls == []
