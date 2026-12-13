"""Request and response bodies, in the frontend's shapes (API_CONTRACT.md, Authentication)."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.permissions import Role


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


class Token(BaseModel):
    access_token: str
    expires_in: int


class SessionInfo(BaseModel):
    """Optional fields are left out, never `null`."""

    role: Role
    permissions: list[str]
    display_name: str | None = None
    mfa_verified: bool | None = None
