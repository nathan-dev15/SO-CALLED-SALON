"""Body of an account deletion: an explicit `{"confirm": true}`, nothing else."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class ConfirmDeletion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: Literal[True]
