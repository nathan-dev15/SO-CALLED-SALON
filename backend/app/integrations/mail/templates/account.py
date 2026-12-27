"""Emails anyone with an account can get."""

from datetime import timedelta

from app.integrations.mail.sender import OutgoingEmail
from app.integrations.mail.templates.layout import duration, link_notice

PASSWORD_RESET_PATH = "/password/reset"

def password_reset(*, to: str, name: str, url: str, valid_for: timedelta) -> OutgoingEmail:
    return link_notice(
        to=to,
        subject="Reset your password",
        heading="Reset your password",
        why="You received this because someone asked to reset the password for this address.",
        name=name,
        intro="We received a request to reset your SO-CALLED PRO password.",
        action="Choose a new password",
        url=url,
        closing=(
            f"The link works once and expires in {duration(valid_for)}. "
            "If you did not ask for this, ignore this email: your password is unchanged."
        ),
    )
