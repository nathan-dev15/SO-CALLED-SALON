"""Request and response shapes of the Super Admin management routes."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.schemas import Input


class StatusChange(Input):
    status: Literal["active", "suspended", "rejected"]


class StatusChanged(BaseModel):
    status: str


class SettingsChanges(Input):
    booking_hold_minutes: Annotated[int, Field(ge=1, le=60)] | None = None
    max_sessions: Annotated[int, Field(ge=1, le=20)] | None = None


class SettingsUpdate(BaseModel):
    """`PATCH {id, values}` where the one settings row is called `platform`, not a UUID."""

    model_config = ConfigDict(extra="forbid")

    id: Literal["platform"]
    values: SettingsChanges
