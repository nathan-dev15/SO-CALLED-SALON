"""Every route declares its access rule (design section 5, default deny)."""

from uuid import uuid4

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.access import (
    Principal,
    access_rules,
    allow,
    assert_access_declared,
    current_principal,
    public,
)
from app.core.errors import register_error_handlers
from app.core.permissions import Role

# Adding a public route means adding it here, in review.
PUBLIC_ROUTES = {
    ("GET", "/public/tenant-categories"),
    ("GET", "/health/live"),
    ("GET", "/health/ready"),
    ("GET", "/public/salons"),
    ("GET", "/public/salons/{salon_id}"),  # 404 for unknown and unlisted alike
    ("GET", "/public/home-config"),  # Super-Admin home-page config; no session needed
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),  # 204 even for a token that is already invalid
    ("POST", "/api/v1/auth/password/forgot"),
    ("POST", "/api/v1/auth/password/reset"),  # the one-time token is the proof
    ("POST", "/api/v1/auth/invitations/accept"),  # likewise
    ("POST", "/api/v1/customer/register"),  # always 202; never reveals account existence
    ("POST", "/api/v1/auth/email/verify"),  # 204 on success, 422 on bad/expired token
    ("POST", "/api/v1/auth/email/resend"),  # always 202; never reveals account existence
    # Finished uploads are anonymously readable in S3 by a Product Owner decision of
    # 2026-12-25 (docs/uploads/PUBLIC_FILES.md), so this route gives away nothing the
    # URL does not. It resolves one ready file by id and never lists.
    ("GET", "/api/v1/public/uploads/{upload_id}"),
}


def test_every_application_route_declares_one_rule(app):
    rules = access_rules(app)
    assert rules, "no routes were inspected"
    for method, path, declared in rules:
        assert len(declared) == 1, f"{method} {path} declares {len(declared)} rules"


def test_public_routes_are_exactly_the_listed_ones(app):
    actual = {(method, path) for method, path, declared in access_rules(app) if public in declared}
    assert actual == PUBLIC_ROUTES


def _undeclared_direct(app):
    @app.get("/open")
    def handler():
        return {}


def _undeclared_in_router(app):
    router = APIRouter(prefix="/api/v1/partner")

    @router.get("/salon")
    def handler():
        return {}

    app.include_router(router)


def _undeclared_behind_two_routers(app):
    outer = APIRouter(prefix="/api/v1")
    inner = APIRouter(prefix="/admin")

    @inner.get("/users")
    def handler():
        return {}

    outer.include_router(inner)
    app.include_router(outer)


def _websocket(app):
    @app.websocket("/live")
    async def handler(socket):
        await socket.close()


def _mounted(app):
    app.mount("/files", FastAPI())


def _two_rules(app):
    @app.get("/twice", dependencies=[Depends(public), Depends(allow(Role.CUSTOMER))])
    def handler():
        return {}


@pytest.mark.parametrize(
    "add_route",
    [
        _undeclared_direct,
        _undeclared_in_router,
        _undeclared_behind_two_routers,
        _websocket,
        _mounted,
        _two_rules,
    ],
)
def test_check_fails_for_a_route_without_exactly_one_rule(app, add_route):
    add_route(app)
    with pytest.raises(RuntimeError):
        assert_access_declared(app)


def test_check_accepts_a_rule_declared_on_a_router(app):
    router = APIRouter(prefix="/api/v1/partner", dependencies=[Depends(allow(Role.TENANT_ADMIN))])

    @router.get("/salon")
    def handler():
        return {}

    app.include_router(router)
    assert_access_declared(app)


@pytest.mark.parametrize(
    ("roles", "permission"),
    [
        ((), None),
        ((Role.TENANT_ADMIN,), "tenant_admin.staff.read"),
        ((Role.STYLIST,), "tenant_admin.salon.read"),
        ((Role.CUSTOMER,), "customer.profile.read"),
    ],
)
def test_a_rule_that_nobody_could_pass_is_refused(roles, permission):
    with pytest.raises(ValueError):
        allow(*roles, permission=permission)


@pytest.fixture
def guarded():
    app = FastAPI()
    register_error_handlers(app)
    owner_rule = allow(Role.TENANT_ADMIN, permission="tenant_admin.salon.write")

    @app.post("/salon")
    def salon(principal: Principal = Depends(owner_rule)):
        return {"user": str(principal.user_id)}

    @app.get("/admin", dependencies=[Depends(allow(Role.SUPER_ADMIN))])
    def admin():
        return {}

    return app


def _as(app, principal):
    app.dependency_overrides[current_principal] = lambda: principal
    return TestClient(app)


def test_without_a_session_the_answer_is_401(guarded):
    response = TestClient(guarded).post("/salon", headers={"Authorization": "Bearer anything"})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_the_declared_role_with_the_permission_passes(guarded):
    principal = Principal(user_id=uuid4(), role=Role.TENANT_ADMIN, tenant_id=uuid4())
    response = _as(guarded, principal).post("/salon")
    assert response.status_code == 200
    assert response.json() == {"user": str(principal.user_id)}


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.STYLIST, Role.SUPER_ADMIN])
def test_other_roles_get_403(guarded, role):
    principal = Principal(user_id=uuid4(), role=role, mfa_verified=True)
    assert _as(guarded, principal).post("/salon").status_code == 403


@pytest.mark.parametrize(("mfa_verified", "status"), [(False, 403), (True, 200)])
def test_super_admin_needs_a_verified_second_factor(guarded, mfa_verified, status):
    principal = Principal(user_id=uuid4(), role=Role.SUPER_ADMIN, mfa_verified=mfa_verified)
    assert _as(guarded, principal).get("/admin").status_code == status
