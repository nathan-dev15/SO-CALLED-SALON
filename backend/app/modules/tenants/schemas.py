from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.core.schemas import Email, Input, ModuleData, Name, Phone, Text

# An Indian PIN code, or empty when it is not known yet.
PostalCode = Annotated[str, StringConstraints(pattern=r"^([1-9][0-9]{5})?$")]


class TenantStatus(StrEnum):
    """The five states `tenants.service._state` derives, each a value for the `status` filter."""

    PENDING = "pending"
    APPROVED = "approved"
    SUSPENDED = "suspended"
    REJECTED = "rejected"
    CLOSED = "closed"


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


class Created(BaseModel):
    id: str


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


class Choice(BaseModel):
    """One choice of a list filter, and how many salons it would show."""

    value: str
    count: int


class TenantList(ModuleData):
    all_total: int = 0
    """How many salons exist, with nothing searched or filtered."""
    options: dict[str, list[Choice]] = Field(default_factory=dict)
