"""Request and response bodies, in the frontend's shapes (API_CONTRACT.md, Authentication)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.permissions import Role
from app.core.schemas import Email
from app.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)  # never trimmed
    otp: str | None = Field(default=None, max_length=12)
    role: Role

    @field_validator("email")
    @classmethod
    def normalise(cls, value: str) -> str:
        value = value.strip().lower()
        if not value or not value.isprintable():
            raise ValueError("not an email address")
        return value


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: Email


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=512)
    password: str = Field(  # never trimmed
        min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )


class AcceptInvitationRequest(ResetPasswordRequest):
    pass


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=256)  # never trimmed
    new_password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)


class Accepted(BaseModel):
    accepted: bool = True


class Token(BaseModel):
    access_token: str
    expires_in: int


class SessionInfo(BaseModel):
    """Optional fields are left out, never `null`."""

    role: Role
    permissions: list[str]
    display_name: str | None = None
    mfa_verified: bool | None = None
    # A stylist's own salon: "suspended" is the cue for the portal's warning banner. Left out for
    # every other role, and when it cannot be read.
    salon_status: Literal["active", "suspended"] | None = None
    # Only ever true: the portal sends such an account to set a new password.
    must_change_password: bool | None = None
