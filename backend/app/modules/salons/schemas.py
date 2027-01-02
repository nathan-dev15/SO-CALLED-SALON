import re
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, Field

from app.core.schemas import Input, Name, Phone, Text
from app.modules.tenant_categories.schemas import ImageId
from app.modules.tenants.schemas import PostalCode

Chairs = Annotated[int, Field(strict=True, ge=0, le=200)]  # 0: not stated


def _phone(value: str) -> str:
    """Ten digits, with an optional +91 or 0. Spaces and hyphens are ignored but kept."""
    if not re.fullmatch(r"(\+91|0)?[1-9][0-9]{9}", re.sub(r"[ -]", "", value)):
        raise ValueError("not a phone number")
    return value


SalonPhone = Annotated[Phone, AfterValidator(_phone)]


class BranchChanges(Input):
    name: Name = None
    address: Text = None
    phone: Phone = None
    city: Text = None
    area: Text = None
    description: Text = None


class SalonChanges(Input):
    """The business, plus the location of its primary branch.

    Not a parent or child of `BranchChanges`: a branch must not take the shop's own fields.
    """

    name: Name = None
    address: Text = None
    phone: SalonPhone = None
    city: Text = None
    area: Text = None
    state: Text = None
    postal_code: PostalCode = None
    description: Text = None
    chairs: Chairs = None
    category_id: UUID = None
    logo_upload_id: ImageId = None  # empty text removes the image
    banner_upload_id: ImageId = None


class NewBranch(BranchChanges):
    name: Name
