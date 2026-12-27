"""Sign-in, sign-out, session (design 7.1), password reset and invitations (design 8)."""

from fastapi import APIRouter, Depends, Request, Response

from app.api.access import allow, bearer_token, public
from app.api.services import get_caller, get_identity, get_services
from app.core.caller import Caller
from app.core.errors import AppError
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.db.roles import DbRole
from app.db.session import Scope
from app.modules.identity import repository
from app.modules.identity.invitations import InvitationAcceptance
from app.modules.identity.password_change import PasswordChange
from app.modules.identity.password_reset import PasswordReset
from app.modules.identity.principal import Principal
from app.modules.identity.schemas import (
    Accepted,
    AcceptInvitationRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    ResetPasswordRequest,
    SessionInfo,
    Token,
)
from app.modules.identity.service import SESSION_SECONDS, IdentityService

router = APIRouter(prefix="/api/v1")


@router.post("/auth/login", dependencies=[Depends(public)])
def login(
    body: LoginRequest,
    caller: Caller = Depends(get_caller),
    identity: IdentityService = Depends(get_identity),
) -> Token:
    token = identity.sign_in(
        email=body.email,
        password=body.password,
        role=body.role,
        otp=body.otp,
        caller=caller,
    )
    return Token(access_token=token, expires_in=SESSION_SECONDS)


# Public on purpose: the answer is 204 for a token that is already invalid too.
@router.post("/auth/logout", status_code=204, dependencies=[Depends(public)])
def logout(request: Request, caller: Caller = Depends(get_caller)) -> Response:
    if token := bearer_token(request):
        get_identity(request).sign_out(token, caller)
    return Response(status_code=204)


def get_password_reset(request: Request) -> PasswordReset:
    services = get_services(request)
    if services is None or services.password_reset is None:
        raise AppError(503)
    return services.password_reset


@router.post("/auth/password/forgot", status_code=202, dependencies=[Depends(public)])
def forgot_password(
    body: ForgotPasswordRequest,
    caller: Caller = Depends(get_caller),
    resets: PasswordReset = Depends(get_password_reset),
) -> Accepted:
    resets.request(body.email, caller)
    return Accepted()


@router.post("/auth/password/reset", status_code=204, dependencies=[Depends(public)])
def reset_password(
    body: ResetPasswordRequest,
    caller: Caller = Depends(get_caller),
    resets: PasswordReset = Depends(get_password_reset),
) -> Response:
    resets.reset(body.token, body.password, caller)
    return Response(status_code=204)


def get_acceptance(request: Request) -> InvitationAcceptance:
    services = get_services(request)
    if services is None or services.acceptance is None:
        raise AppError(503)
    return services.acceptance


@router.post("/auth/invitations/accept", status_code=204, dependencies=[Depends(public)])
def accept_invitation(
    body: AcceptInvitationRequest,
    caller: Caller = Depends(get_caller),
    acceptance: InvitationAcceptance = Depends(get_acceptance),
) -> Response:
    acceptance.accept(body.token, body.password, caller)
    return Response(status_code=204)


def get_password_change(request: Request) -> PasswordChange:
    services = get_services(request)
    if services is None or services.password_change is None:
        raise AppError(503)
    return services.password_change


# Super Admins change theirs on the account screen, which also asks for a code.
_owners_and_others = allow(*(r for r in Role if r is not Role.SUPER_ADMIN), temporary=True)


@router.post("/auth/password/change", status_code=204)
def change_password(
    body: ChangePasswordRequest,
    principal: Principal = Depends(_owners_and_others),
    caller: Caller = Depends(get_caller),
    changes: PasswordChange = Depends(get_password_change),
) -> Response:
    changes.change(principal.user_id, body.current_password, body.new_password, caller)
    return Response(status_code=204)


_any_role = allow(*Role, temporary=True)


def _salon_status(request: Request, principal: Principal) -> str | None:
    """What a stylist's portal needs to warn about a suspended salon; nobody else gets it."""
    services = get_services(request)
    if principal.role is not Role.STYLIST or principal.tenant_id is None or services is None:
        return None
    scope = Scope(
        user_id=principal.user_id, tenant_id=principal.tenant_id, stylist_id=principal.stylist_id
    )
    with services.api.transaction(DbRole.STYLIST, scope) as db:
        stored = repository.salon_subscription_status(db, principal.tenant_id)
    return None if stored is None else "suspended" if stored == "suspended" else "active"


@router.get("/session", response_model_exclude_none=True)
def session(request: Request, principal: Principal = Depends(_any_role)) -> SessionInfo:
    return SessionInfo(
        role=principal.role,
        permissions=sorted(ROLE_PERMISSIONS[principal.role]),
        display_name=principal.display_name or None,
        mfa_verified=principal.mfa_verified if principal.role is Role.SUPER_ADMIN else None,
        salon_status=_salon_status(request, principal),
        must_change_password=principal.must_change_password or None,
    )
