"""`/api/v1/auth/login`, `/api/v1/auth/logout` and `/api/v1/session` (design 7.1)."""

from fastapi import APIRouter, Depends, Request, Response

from app.api.access import allow, bearer_token, public
from app.api.services import get_caller, get_identity
from app.core.caller import Caller
from app.core.permissions import ROLE_PERMISSIONS, Role
from app.modules.identity.principal import Principal
from app.modules.identity.schemas import LoginRequest, SessionInfo, Token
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


@router.get("/session", response_model_exclude_none=True)
def session(principal: Principal = Depends(allow(*Role))) -> SessionInfo:
    return SessionInfo(
        role=principal.role,
        permissions=sorted(ROLE_PERMISSIONS[principal.role]),
        display_name=principal.display_name or None,
        mfa_verified=principal.mfa_verified if principal.role is Role.SUPER_ADMIN else None,
    )
