"""Emails to salon owners."""

from app.integrations.mail.sender import OutgoingEmail
from app.integrations.mail.templates.layout import notice, one_line


def owner_email_code(*, to: str, name: str, code: str) -> OutgoingEmail:
    return notice(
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


def salon_approved(*, to: str, name: str, salon_name: str | None) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "your salon"
    return notice(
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


def salon_rejected(*, to: str, name: str, salon_name: str | None) -> OutgoingEmail:
    salon = one_line(salon_name or "") or "your salon"
    return notice(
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
