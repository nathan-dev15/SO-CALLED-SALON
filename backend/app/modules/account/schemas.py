"""Body of an account deletion: `{"confirm": true, "password": "..."}`, nothing else.

The password is asked again because closing an account cannot be undone and a session token
alone (for instance a stolen one) must not be enough.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.security import PASSWORD_MAX_LENGTH


class ConfirmDeletion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH, repr=False)
