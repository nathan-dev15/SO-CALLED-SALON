"""Routes for the signed-in Super Admin's own account."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.access import allow, bearer_token
from app.api.services import get_caller, get_identity, get_limiter
from app.core.caller import Caller
from app.core.permissions import Role
from app.core.rate_limit import RateLimiter
from app.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, hash_token
from app.modules.identity import admin_account
from app.modules.identity.principal import Principal
from app.modules.identity.service import IdentityService

router = APIRouter(prefix="/api/v1/admin/account")
_me = allow(Role.SUPER_ADMIN)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Account(BaseModel):
    email: str
    name: str
    phone: str
    picture_upload_id: str | None


class Profile(_Body):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")
    phone: str = Field(default="", max_length=20, pattern=r"^[0-9+ ()-]*$")


class Picture(_Body):
    upload_id: UUID | None


class PasswordChange(_Body):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    otp: str = Field(min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


@router.get("")
def account(
    principal: Principal = Depends(_me),
    identity: IdentityService = Depends(get_identity),
    caller: Caller = Depends(get_caller),
) -> Account:
    return Account(**admin_account.read(identity.admin(caller), principal.user_id))


@router.patch("", status_code=204, response_class=Response)
def save_profile(
    body: Profile,
    principal: Principal = Depends(_me),
    identity: IdentityService = Depends(get_identity),
    caller: Caller = Depends(get_caller),
) -> None:
    admin_account.save_profile(
        identity.admin(caller),
        principal.user_id,
        name=body.name.strip(),
        phone=body.phone.strip(),
        caller=caller,
    )


@router.put("/picture", status_code=204, response_class=Response)
def set_picture(
    body: Picture,
    principal: Principal = Depends(_me),
    identity: IdentityService = Depends(get_identity),
    caller: Caller = Depends(get_caller),
) -> None:
    admin_account.set_picture(
        identity.admin(caller), principal.user_id, body.upload_id, caller=caller
    )


@router.post("/password", status_code=204, response_class=Response)
def change_password(
    body: PasswordChange,
    request: Request,
    principal: Principal = Depends(_me),
    identity: IdentityService = Depends(get_identity),
    limiter: RateLimiter = Depends(get_limiter),
    caller: Caller = Depends(get_caller),
) -> None:
    admin_account.change_password(
        identity.admin(caller),
        limiter,
        identity.now(),
        principal.user_id,
        current_password=body.current_password,
        new_password=body.new_password,
        otp=body.otp,
        keep_token_hash=hash_token(bearer_token(request) or ""),
        caller=caller,
    )
