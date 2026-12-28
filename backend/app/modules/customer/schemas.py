"""Request and response bodies for customer endpoints (API_CONTRACT.md, design 7.2 and 8)."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _reject_nul(value: str) -> str:
    """Refuse a NUL (U+0000): valid in a JSON string and accepted by Pydantic, but a
    PostgreSQL text column cannot store one, so it would otherwise surface as a 500.
    """
    if "\x00" in value:
        raise ValueError("must not contain a NUL character")
    return value


def _normalise_email(value: str) -> str:
    value = value.strip().lower()
    if not value or "@" not in value:
        raise ValueError("not a valid email address")
    return _reject_nul(value)


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=254)
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(default="", max_length=30)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)

    @field_validator("name", "phone", mode="before")
    @classmethod
    def _trim(cls, value: str) -> str:
        return _reject_nul(value.strip()) if isinstance(value, str) else value


class Accepted(BaseModel):
    accepted: bool = True


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=1, max_length=512)


class ResendVerificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)


class Profile(BaseModel):
    """The contract's `Profile` shape (API_CONTRACT.md): `phone` is `""`, never null."""

    name: str = Field(min_length=1, max_length=120)
    email: str
    phone: str = Field(default="", max_length=30)


class ProfileUpdateRequest(BaseModel):
    """Same shape the frontend reads back (`Profile`). `email` is compared, never written.

    D-018 rule 10: customers cannot change their email in release 1. The caller sends the
    contract's full `Profile`, so a differing `email` means an attempted change, not an
    unrelated field the client forgot to carry over.
    """

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=1, max_length=254)
    phone: str = Field(default="", max_length=30)

    @field_validator("email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _normalise_email(value)

    @field_validator("name", "phone", mode="before")
    @classmethod
    def _trim(cls, value: str) -> str:
        return _reject_nul(value.strip()) if isinstance(value, str) else value
