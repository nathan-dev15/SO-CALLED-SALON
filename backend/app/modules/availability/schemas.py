"""Weekly hours are a weekday name with local `HH:MM` times; storage is weekday and minutes."""

from datetime import date as Date
from typing import Annotated, Literal, get_args

from pydantic import StringConstraints

from app.core.schemas import Input, Name

Weekday = Literal[
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
]
WEEKDAYS = get_args(Weekday)  # Monday first, as ISO weekday 1
Time = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


class NewHours(Input):
    day: Weekday
    start: Time
    end: Time


class HoursChanges(Input):
    day: Weekday = None
    start: Time = None
    end: Time = None


class NewHoliday(Input):
    name: Name
    date: Date


class HolidayChanges(Input):
    name: Name = None
    date: Date = None


def minutes(time: str) -> int:
    hour, minute = time.split(":")
    return int(hour) * 60 + int(minute)


def clock(value: int) -> str:
    return f"{value // 60:02d}:{value % 60:02d}"
