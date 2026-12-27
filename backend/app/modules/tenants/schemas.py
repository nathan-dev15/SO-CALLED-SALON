from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.core.schemas import Email, Input, Name, Phone, Text

# An Indian PIN code, or empty when it is not known yet.
PostalCode = Annotated[str, StringConstraints(pattern=r"^([1-9][0-9]{5})?$")]


class TenantStatus(StrEnum):
    """The five states `tenants.service._state` derives, each a value for the `status` filter."""

    PENDING = "pending"
    APPROVED = "approved"
    SUSPENDED = "suspended"
    REJECTED = "rejected"
    CLOSED = "closed"


class EmailCodeRequest(Input):
    owner_email: Email
    owner_name: Name


class EmailCodeCheck(Input):
    code: str = Field(pattern=r"^[0-9]{6}$")


class NewTenant(Input):
    name: Name
    owner_name: Name
    owner_email: Email
    city: Name
    area: Text = ""
    address: Text = ""  # street and building; this and `phone` belong to the business
    phone: Phone = ""  # shown on the salon's public page
    state: Text = ""
    postal_code: PostalCode = ""
    plan_id: UUID = None
    category_id: UUID
    email_code_id: UUID  # the owner's address, verified by this administrator
    status: Literal["approved", "pending"] = "pending"


class TenantChanges(Input):
    name: Name = None
    city: Text = None
    area: Text = None
    address: Text = None
    phone: Phone = None
    state: Text = None
    postal_code: PostalCode = None
    status: Literal["approved", "pending"] = None
    owner_email: Email = None  # until the owner accepts
    category_id: UUID = None


class Created(BaseModel):
    id: str


class TenantAccess(BaseModel):
    """How the owner gets in. The password is shown this once and stored only as a hash."""

    id: str
    login_url: str
    temporary_password: str | None  # None: the owner already has a password


class TenantSort(StrEnum):
    RECENT = "recent"
    NAME = "name"
    EMAIL = "email"
    PLAN = "plan"
    STATUS = "status"
    ID = "id"


class OwnerInvite(StrEnum):
    ACCEPTED = "accepted"
    PENDING = "pending"


class PinCode(StrEnum):
    ADDED = "added"
    PENDING = "pending"
