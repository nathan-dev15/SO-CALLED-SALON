from typing import Annotated, Literal

from pydantic import StringConstraints

from app.core.schemas import Input, Name, Phone, Text
from app.core.security import BRANCH_PASSWORD_MIN_LENGTH, PASSWORD_MAX_LENGTH
from app.modules.tenant_categories.schemas import ImageId
from app.modules.tenants.schemas import PostalCode

# Never holds "@", so a sign-in value is plainly an email address or a User ID.
LoginId = Annotated[
    str, StringConstraints(to_lower=True, pattern=r"^[A-Za-z0-9._-]{4,40}$")
]
# A password is never trimmed.
BranchPassword = Annotated[
    str,
    StringConstraints(
        strip_whitespace=False,
        min_length=BRANCH_PASSWORD_MIN_LENGTH,
        max_length=PASSWORD_MAX_LENGTH,
    ),
]


class BranchChanges(Input):
    name: Name = None
    address: Text = None
    phone: Phone = None
    city: Text = None
    area: Text = None
    state: Text = None
    postal_code: PostalCode = None
    description: Text = None
    status: Literal["active", "inactive"] = None
    logo_upload_id: ImageId = None  # empty text removes the logo
    login_id: LoginId = None
    password: BranchPassword = None  # sets or resets; never returned


class NewBranch(BranchChanges):
    name: Name
