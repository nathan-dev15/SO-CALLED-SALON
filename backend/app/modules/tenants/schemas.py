from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from app.core.schemas import Email, Input, Name, Text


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


class TenantChanges(Input):
    name: Name = None
    city: Text = None
    area: Text = None
    status: Literal["approved", "pending"] = None
    owner_email: Email = None  # until the owner accepts


class Created(BaseModel):
    id: str
