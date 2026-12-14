from typing import Literal

from pydantic import BaseModel

from app.core.schemas import Email, Input, Name, Text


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


class Created(BaseModel):
    id: str
