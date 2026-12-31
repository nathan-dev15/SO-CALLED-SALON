"""Access rules. Every route declares exactly one (design section 5, default deny).

    @router.get("/salon")
    def salon(principal: Principal = Depends(
        allow(Role.TENANT_ADMIN, permission="tenant_admin.salon.read")
    )): ...

Routes open to everyone declare `Depends(public)`.
"""

from fastapi import Depends, FastAPI, Request
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts

from app.api.services import get_caller, get_identity, get_services
from app.core.errors import AppError
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.core.rate_limit import ACCOUNT_READS, ACCOUNT_WRITES
from app.modules.identity.principal import Principal

_MAX_TOKEN_LENGTH = 512


def bearer_token(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not 0 < len(token) <= _MAX_TOKEN_LENGTH:
        return None
    return token


def reads_only[F](endpoint: F) -> F:
    """For a POST that changes nothing: it counts against the account's read limit."""
    endpoint.reads_only = True
    return endpoint


def current_principal(request: Request) -> Principal:
    """The session lookup. Fails closed: no token or no services means 401."""
    token = bearer_token(request)
    services = get_services(request)
    if token is None or services is None:
        raise AppError(401, headers={"WWW-Authenticate": "Bearer"})
    principal = get_identity(request).authenticate(token, get_caller(request))
    reading = request.method in ("GET", "HEAD") or getattr(
        request.scope.get("endpoint"), "reads_only", False
    )
    limit = ACCOUNT_READS if reading else ACCOUNT_WRITES
    services.limiter.count([(limit, str(principal.user_id))])
    return principal


class AccessRule:
    """Marker that `assert_access_declared` looks for."""


class _Public(AccessRule):
    def __call__(self) -> None:
        return None


class _Allow(AccessRule):
    def __init__(self, roles: tuple[Role, ...], permission: str | None, temporary: bool) -> None:
        if not roles:
            raise ValueError("A rule needs at least one role")
        if permission and any(permission not in ROLE_PERMISSIONS[role] for role in roles):
            raise ValueError(f"Not every listed role is granted {permission!r}")
        self.roles = frozenset(roles)
        self.temporary = temporary  # open to an owner who still has a temporary password

    def __call__(
        self, request: Request, principal: Principal = Depends(current_principal)
    ) -> Principal:
        request.state.user_id = principal.user_id
        request.state.tenant_id = principal.tenant_id
        unverified_admin = principal.role is Role.SUPER_ADMIN and not principal.mfa_verified
        if principal.role not in self.roles or unverified_admin:
            raise AppError(403)
        if principal.must_change_password and not self.temporary:
            raise AppError(
                403, code="password_change_required", message="Set a new password to continue."
            )
        return principal


public = _Public()


def allow(
    *roles: Role, permission: str | None = None, temporary: bool = False
) -> AccessRule:
    return _Allow(roles, permission, temporary)


def _rules_in(dependant: Dependant) -> set[AccessRule]:
    found: set[AccessRule] = set()
    for dependency in dependant.dependencies:
        if isinstance(dependency.call, AccessRule):
            found.add(dependency.call)
        found |= _rules_in(dependency)
    return found


def access_rules(app: FastAPI) -> list[tuple[str, str, set[AccessRule]]]:
    """(method, path, declared rules) for every route except the API docs pages.

    Anything that is not a plain HTTP API route (mount, WebSocket) has no rules.
    """
    docs = {app.openapi_url, app.docs_url, app.redoc_url, app.swagger_ui_oauth2_redirect_url}
    result: list[tuple[str, str, set[AccessRule]]] = []
    for context in iter_route_contexts(app.routes):
        path = context.path or ""
        if isinstance(context.original_route, APIRoute):
            rules = _rules_in(context.dependant)
            result += [(method, path, rules) for method in sorted(context.methods)]
        elif path not in docs:
            result.append(("*", path, set()))
    return result


def assert_access_declared(app: FastAPI) -> None:
    wrong = [f"{method} {path}" for method, path, rules in access_rules(app) if len(rules) != 1]
    if wrong:
        raise RuntimeError(f"Routes without exactly one access rule: {', '.join(wrong)}")
