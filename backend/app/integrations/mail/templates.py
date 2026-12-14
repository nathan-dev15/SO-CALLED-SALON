"""The invitation and password reset messages, and the links they carry.

The token is in the URL fragment, which browsers do not send to a server.
"""

from datetime import timedelta
from html import escape

from app.integrations.mail.sender import OutgoingEmail

INVITATION_PATH = "/invitation/accept"
PASSWORD_RESET_PATH = "/password/reset"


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


def _one_line(value: str) -> str:
    """Names are typed by users: no line breaks or control characters reach a header."""
    return "".join(char for char in " ".join(value.split()) if char.isprintable())


def _duration(value: timedelta) -> str:
    minutes = int(value.total_seconds() // 60)
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" if hours == 1 else f"{hours} hours"
    return f"{minutes} minutes"
