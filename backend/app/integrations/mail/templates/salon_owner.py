"""Emails to salon owners."""

from datetime import timedelta

from app.integrations.mail.sender import OutgoingEmail
from app.integrations.mail.templates.layout import code_notice, duration, notice, one_line


def owner_email_code(*, to: str, name: str, code: str, valid_for: timedelta) -> OutgoingEmail:
    return code_notice(
        to=to,
        subject="Your SO-CALLED PRO verification code",
        name=name,
        heading="Your verification code",
        why="You received this because this address was entered for a new salon account.",
        intro=(
            "Welcome. This code confirms that the email address is yours, so we can set up "
            "your salon."
        ),
        code=code,
        validity=f"Valid for {duration(valid_for)}, for this sign-up only.",
        steps=(
            "Read the code to our team member.",
            "They create your salon account and give you a temporary password.",
            "Sign in and choose your own password.",
        ),
        closing=(
            "Share it only with that person. If you did not expect this email, ignore it: "
            "nothing is created without the code."
        ),
    )


def salon_approved(*, to: str, name: str, salon_name: str | None) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "your salon"
    return notice(
        to=to,
        subject=f"{salon} is approved on SO-CALLED PRO",
        heading="Your salon is approved",
        why="You received this because you own a salon registered with this address.",
        name=name,
        body=(
            f"Good news: {salon} has been approved. It can now appear in the marketplace "
            "and take bookings once you have added your services, stylists and hours."
        ),
        closing=(
            "Sign in to the salon owner portal with the email address you registered with "
            "to finish setting up. If you did not register this salon, please contact the "
            "SO-CALLED PRO team."
        ),
    )


def salon_rejected(*, to: str, name: str, salon_name: str | None) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "your salon"
    return notice(
        to=to,
        subject=f"Your registration of {salon} was not approved",
        heading="Registration not approved",
        why="You received this because you own a salon registered with this address.",
        name=name,
        body=(
            f"Thank you for registering {salon} on SO-CALLED PRO. After review, we are "
            "not able to approve it at this time, so it will not appear in the marketplace."
        ),
        closing=(
            "If you think this is a mistake, or you would like to register again with "
            "different details, please contact the SO-CALLED PRO team."
        ),
    )
