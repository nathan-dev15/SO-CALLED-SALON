"""Emails to the people who work at a salon: owners and stylists."""

from datetime import timedelta

from app.integrations.mail.sender import OutgoingEmail
from app.integrations.mail.templates.layout import duration, link_notice, one_line

INVITATION_PATH = "/invitation/accept"

def invitation(
    *, to: str, name: str, salon_name: str | None, url: str, valid_for: timedelta
) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "a salon"
    return link_notice(
        to=to,
        subject=f"Your invitation to {salon}",
        heading="You are invited",
        why="You received this because this address was invited to join a salon.",
        name=name,
        intro=f"You have been invited to join {salon} on SO-CALLED PRO.",
        action="Set your password and accept the invitation",
        url=url,
        closing=(
            f"The link works once and expires in {duration(valid_for)}. "
            "If you did not expect this invitation, ignore this email."
        ),
    )
