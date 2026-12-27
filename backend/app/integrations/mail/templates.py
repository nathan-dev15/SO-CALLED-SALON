"""The invitation, password reset and booking notification messages.

Link-email tokens are in the URL fragment, which browsers do not send to a server.
"""

from datetime import UTC, datetime, timedelta
from html import escape
from typing import Any
from zoneinfo import ZoneInfo

from app.integrations.mail.sender import OutgoingEmail

INVITATION_PATH = "/invitation/accept"
PASSWORD_RESET_PATH = "/password/reset"
EMAIL_VERIFICATION_PATH = "/verify-email"

INDIA = ZoneInfo("Asia/Kolkata")  # every salon books in India time (app/booking/slots.py)
_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def link(web_base_url: str, path: str, token: str) -> str:
    return f"{web_base_url.rstrip('/')}{path}#token={token}"


def invitation(
    *, to: str, name: str, salon_name: str | None, url: str, valid_for: timedelta
) -> OutgoingEmail:
    salon = _one_line(salon_name or "") or "a salon"
    return _message(
        to=to,
        subject=f"Your invitation to {salon}",
        name=name,
        intro=f"You have been invited to join {salon} on SO-CALLED SALON.",
        action="Set your password and accept the invitation",
        url=url,
        closing=(
            f"The link works once and expires in {_duration(valid_for)}. "
            "If you did not expect this invitation, ignore this email."
        ),
    )


def password_reset(*, to: str, name: str, url: str, valid_for: timedelta) -> OutgoingEmail:
    return _message(
        to=to,
        subject="Reset your password",
        name=name,
        intro="We received a request to reset your SO-CALLED SALON password.",
        action="Choose a new password",
        url=url,
        closing=(
            f"The link works once and expires in {_duration(valid_for)}. "
            "If you did not ask for this, ignore this email: your password is unchanged."
        ),
    )


def email_verification(*, to: str, name: str, url: str, valid_for: timedelta) -> OutgoingEmail:
    return _message(
        to=to,
        subject="Verify your email",
        name=name,
        intro="Welcome to SO-CALLED SALON. Please verify your email to activate your account.",
        action="Verify your email",
        url=url,
        closing=(
            f"The link works once and expires in {_duration(valid_for)}. "
            "If you did not create this account, ignore this email."
        ),
    )


def salon_rejected(*, to: str, name: str, salon_name: str | None) -> OutgoingEmail:
    salon = _one_line(salon_name or "") or "your salon"
    return _notice(
        to=to,
        subject=f"Your registration of {salon} was not approved",
        name=name,
        body=(
            f"Thank you for registering {salon} on SO-CALLED SALON. After review, we are "
            "not able to approve it at this time, so it will not appear in the marketplace."
        ),
        closing=(
            "If you think this is a mistake, or you would like to register again with "
            "different details, please contact the SO-CALLED SALON team."
        ),
    )


def salon_approved(*, to: str, name: str, salon_name: str | None) -> OutgoingEmail:
    salon = _one_line(salon_name or "") or "your salon"
    return _notice(
        to=to,
        subject=f"{salon} is approved on SO-CALLED SALON",
        name=name,
        body=(
            f"Good news: {salon} has been approved. It can now appear in the marketplace "
            "and take bookings once you have added your services, stylists and hours."
        ),
        closing=(
            "Sign in to the salon owner portal with the email address you registered with "
            "to finish setting up. If you did not register this salon, please contact the "
            "SO-CALLED SALON team."
        ),
    )


def account_exists(*, to: str, name: str) -> OutgoingEmail:
    return _notice(
        to=to,
        subject="Someone tried to register with your email",
        name=name,
        body=(
            "Someone just tried to create a SO-CALLED SALON account with this email "
            "address. You already have one, so nothing was changed."
        ),
        closing=(
            "If it was you, sign in, or choose \"Forgot password\" if you cannot remember it. "
            "If it was not you, you can ignore this email."
        ),
    )


def owner_email_code(*, to: str, name: str, code: str) -> OutgoingEmail:
    return _notice(
        to=to,
        subject="Your SO-CALLED SALON verification code",
        name=name,
        body=(
            f"Your code is {code}. Give it to the SO-CALLED SALON team member who is "
            "setting up your business, to confirm that this email address is yours."
        ),
        closing=(
            "The code lasts 10 minutes. If you did not expect it, ignore this email and "
            "do not share the code."
        ),
    )


def _notice(*, to: str, subject: str, name: str, body: str, closing: str) -> OutgoingEmail:
    """A message with no link and no token, so nothing in it can be used by someone else."""
    name = _one_line(name)
    greeting = f"Hello {name}," if name else "Hello,"
    text = f"{greeting}\n\n{body}\n\n{closing}\n"
    html = (
        "<!doctype html>\n<html>\n<body>\n"
        f"<p>{escape(greeting)}</p>\n"
        f"{_paragraphs(body)}"
        f"<p>{escape(closing)}</p>\n"
        "</body>\n</html>\n"
    )
    return OutgoingEmail(to=to, subject=subject, text=text, html=html)


def _message(
    *, to: str, subject: str, name: str, intro: str, action: str, url: str, closing: str
) -> OutgoingEmail:
    name = _one_line(name)
    greeting = f"Hello {name}," if name else "Hello,"
    text = f"{greeting}\n\n{intro}\n\n{action}:\n{url}\n\n{closing}\n"
    html = (
        "<!doctype html>\n<html>\n<body>\n"
        f"<p>{escape(greeting)}</p>\n"
        f"<p>{escape(intro)}</p>\n"
        f'<p><a href="{escape(url)}">{escape(action)}</a></p>\n'
        f"<p>{escape(closing)}</p>\n"
        "</body>\n</html>\n"
    )
    return OutgoingEmail(to=to, subject=subject, text=text, html=html)


def booking_confirmed(
    *, to: str, name: str, salon_name: str | None, snapshot: dict[str, Any]
) -> OutgoingEmail:
    salon = _one_line(salon_name or "") or "the salon"
    starts_at = _when(snapshot.get("starts_at", ""))
    services = snapshot.get("services", [])
    total = snapshot.get("total", "")
    service_list = ", ".join(services) if services else "your service"
    return _notice(
        to=to,
        subject=f"Your booking at {salon} is confirmed",
        name=name,
        body=(
            f"Your appointment at {salon} is confirmed.\n\n"
            f"Service: {service_list}\n"
            f"When: {starts_at}\n"
            f"Total: {total}"
        ),
        closing="If you need to cancel or reschedule, please contact the salon.",
    )


def booking_rescheduled(
    *, to: str, name: str, salon_name: str | None, snapshot: dict[str, Any]
) -> OutgoingEmail:
    salon = _one_line(salon_name or "") or "the salon"
    starts_at = _when(snapshot.get("starts_at", ""))
    previous = _when(snapshot.get("previous_starts_at", ""))
    services = snapshot.get("services", [])
    total = snapshot.get("total", "")
    service_list = ", ".join(services) if services else "your service"
    previous_line = f"\nPrevious time: {previous}" if previous else ""
    return _notice(
        to=to,
        subject=f"Your booking at {salon} has been rescheduled",
        name=name,
        body=(
            f"Your appointment at {salon} has been rescheduled.\n\n"
            f"Service: {service_list}\n"
            f"New time: {starts_at}{previous_line}\n"
            f"Total: {total}"
        ),
        closing="If you need to cancel or reschedule again, please contact the salon.",
    )


def booking_cancelled(
    *, to: str, name: str, salon_name: str | None, snapshot: dict[str, Any]
) -> OutgoingEmail:
    salon = _one_line(salon_name or "") or "the salon"
    starts_at = _when(snapshot.get("starts_at", ""))
    services = snapshot.get("services", [])
    service_list = ", ".join(services) if services else "your service"
    return _notice(
        to=to,
        subject=f"Your booking at {salon} has been cancelled",
        name=name,
        body=(
            f"Your appointment at {salon} has been cancelled.\n\n"
            f"Service: {service_list}\n"
            f"Was scheduled for: {starts_at}"
        ),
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
        return _one_line(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    local = moment.astimezone(INDIA)
    meridiem = "AM" if local.hour < 12 else "PM"
    return (
        f"{_DAYS[local.weekday()]} {local.day} {_MONTHS[local.month - 1]} {local.year}, "
        f"{local.hour % 12 or 12}:{local.minute:02d} {meridiem} IST"
    )


def _paragraphs(text: str) -> str:
    """HTML for a body: blank lines start a paragraph, single line breaks stay line breaks."""
    return "".join(
        "<p>" + "<br>\n".join(escape(line) for line in block.split("\n")) + "</p>\n"
        for block in text.split("\n\n")
    )


def _one_line(value: str) -> str:
    """Names are typed by users: no line breaks or control characters reach a header."""
    return "".join(char for char in " ".join(value.split()) if char.isprintable())


def _duration(value: timedelta) -> str:
    minutes = int(value.total_seconds() // 60)
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minutes"
