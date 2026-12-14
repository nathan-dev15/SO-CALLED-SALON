from typing import Literal

from app.core.schemas import Email, Input, Name, Phone, Text


class NewStylist(Input):
    name: Name
    email: Email
    branch: Name = None  # a branch name; the primary branch when left out
    specialty: Text = None
    bio: Text = None


class StylistChanges(Input):
    """`email` is accepted only unchanged: the frontend always sends it.

    `status` only deactivates; inviting the person again is `POST /partner/stylists`.
    """

    name: Name = None
    email: Email = None
    branch: Name = None
    specialty: Text = None
    bio: Text = None
    status: Literal["disabled"] = None


class ProfileChanges(Input):
    name: Name = None
    phone: Phone = None
