from typing import Annotated
from uuid import UUID

from pydantic import Field

from app.core.schemas import Input, Name, Phone, Text
from app.modules.tenant_categories.schemas import ImageId
from app.modules.tenants.schemas import PostalCode

Chairs = Annotated[int, Field(strict=True, ge=0, le=200)]  # 0: not stated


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
    phone: Phone = None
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
