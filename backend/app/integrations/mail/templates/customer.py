"""Emails to customers: their account and their bookings."""

from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.integrations.mail.sender import OutgoingEmail
from app.integrations.mail.templates.layout import duration, link_notice, notice, one_line

EMAIL_VERIFICATION_PATH = "/verify-email"

INDIA = ZoneInfo("Asia/Kolkata")  # every salon books in India time (app/booking/slots.py)
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

def email_verification(*, to: str, name: str, url: str, valid_for: timedelta) -> OutgoingEmail:
    return link_notice(
        to=to,
        subject="Verify your email",
        heading="Verify your email",
        why="You received this because this address was used to register.",
        name=name,
        intro="Welcome to SO-CALLED PRO. Please verify your email to activate your account.",
        action="Verify your email",
        url=url,
        closing=(
            f"The link works once and expires in {duration(valid_for)}. "
            "If you did not create this account, ignore this email."
        ),
    )


def account_exists(*, to: str, name: str) -> OutgoingEmail:
    return notice(
        to=to,
        subject="Someone tried to register with your email",
        heading="You already have an account",
        why="You received this because this address was used to register.",
        name=name,
        body=(
            "Someone just tried to create a SO-CALLED PRO account with this email "
            "address. You already have one, so nothing was changed."
        ),
        closing=(
            "If it was you, sign in, or choose \"Forgot password\" if you cannot remember it. "
            "If it was not you, you can ignore this email."
        ),
    )


def booking_confirmed(
    *, to: str, name: str, salon_name: str | None, snapshot: dict[str, Any]
) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "the salon"
    starts_at = _when(snapshot.get("starts_at", ""))
    services = snapshot.get("services", [])
    total = snapshot.get("total", "")
    service_list = ", ".join(services) if services else "your service"
    return notice(
        to=to,
        subject=f"Your booking at {salon} is confirmed",
        heading="Booking confirmed",
        why="You received this because you booked through SO-CALLED PRO.",
        name=name,
        body=f"Your appointment at {salon} is confirmed.",
        details=[("Service", service_list), ("When", starts_at), ("Total", str(total))],
        closing="If you need to cancel or reschedule, please contact the salon.",
    )


def booking_rescheduled(
    *, to: str, name: str, salon_name: str | None, snapshot: dict[str, Any]
) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "the salon"
    starts_at = _when(snapshot.get("starts_at", ""))
    previous = _when(snapshot.get("previous_starts_at", ""))
    services = snapshot.get("services", [])
    total = snapshot.get("total", "")
    service_list = ", ".join(services) if services else "your service"
    details = [("Service", service_list), ("New time", starts_at)]
    if previous:
        details.append(("Previous time", previous))
    details.append(("Total", str(total)))
    return notice(
        to=to,
        subject=f"Your booking at {salon} has been rescheduled",
        heading="Booking rescheduled",
        why="You received this because you booked through SO-CALLED PRO.",
        name=name,
        body=f"Your appointment at {salon} has been rescheduled.",
        details=details,
        closing="If you need to cancel or reschedule again, please contact the salon.",
    )


def booking_cancelled(
    *, to: str, name: str, salon_name: str | None, snapshot: dict[str, Any]
) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "the salon"
    starts_at = _when(snapshot.get("starts_at", ""))
    services = snapshot.get("services", [])
    service_list = ", ".join(services) if services else "your service"
    return notice(
        to=to,
        subject=f"Your booking at {salon} has been cancelled",
        heading="Booking cancelled",
        why="You received this because you booked through SO-CALLED PRO.",
        name=name,
        body=f"Your appointment at {salon} has been cancelled.",
        details=[("Service", service_list), ("Was scheduled for", starts_at)],
        closing="We hope to see you again soon.",
    )


def _when(value: object) -> str:
    """A snapshot time (ISO 8601, kept in UTC) as the customer reads it: India time, zone named.

    A value that cannot be read is shown as it is: the mail stays true, only plainer.
    """
    text = str(value)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return one_line(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    local = moment.astimezone(INDIA)
    meridiem = "AM" if local.hour < 12 else "PM"
    return (
        f"{_DAYS[local.weekday()]} {local.day} {_MONTHS[local.month - 1]} {local.year}, "
        f"{local.hour % 12 or 12}:{local.minute:02d} {meridiem} IST"
    )
