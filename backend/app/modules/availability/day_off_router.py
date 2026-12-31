"""`/api/v1/stylist/day-off` (docs/sprints/sprint-04/DAY_OFF_API.md)."""

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, field_validator

from app.api.access import allow
from app.api.actor import get_actor
from app.core.permissions import Role
from app.modules.availability import day_off_service as service
from app.modules.availability.owner_schemas import Day, Reason
from app.modules.identity.actor import Actor

router = APIRouter(prefix="/api/v1/stylist/day-off")


class NewDayOff(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: Day
    note: Reason = ""

    @field_validator("note")
    @classmethod
    def no_nul(cls, value: str) -> str:
        if "\x00" in value:  # PostgreSQL text refuses it
            raise ValueError("a character is not allowed")
        return value


class DayOff(BaseModel):
    id: UUID
    date: Day
    note: str


class DaysOff(BaseModel):
    rows: list[DayOff]


def _stylist(what: str):
    return [Depends(allow(Role.STYLIST, permission=f"stylist.day-off.{what}"))]


@router.get("", dependencies=_stylist("read"))
def days_off(actor: Actor = Depends(get_actor)) -> DaysOff:
    return DaysOff(rows=service.upcoming(actor))


@router.post("", status_code=201, dependencies=_stylist("write"))
def add_day_off(body: NewDayOff, actor: Actor = Depends(get_actor)) -> DayOff:
    return DayOff(**service.add(actor, body.date, body.note))


@router.delete("/{id}", status_code=204, dependencies=_stylist("write"))
def remove_day_off(id: UUID, actor: Actor = Depends(get_actor)) -> None:
    service.remove(actor, id)
