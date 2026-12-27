"""Every email the system sends, one module for each kind of reader.

`layout` draws them all. Super Admins are sent no email.
"""

from app.integrations.mail.templates.account import PASSWORD_RESET_PATH, password_reset
from app.integrations.mail.templates.customer import (
    EMAIL_VERIFICATION_PATH,
    INDIA,
    account_exists,
    booking_cancelled,
    booking_confirmed,
    booking_rescheduled,
    email_verification,
)
from app.integrations.mail.templates.layout import link
from app.integrations.mail.templates.salon_owner import (
    owner_email_code,
    salon_approved,
    salon_rejected,
)
from app.integrations.mail.templates.staff import INVITATION_PATH, invitation

__all__ = [
    "EMAIL_VERIFICATION_PATH",
    "INDIA",
    "INVITATION_PATH",
    "PASSWORD_RESET_PATH",
    "account_exists",
    "booking_cancelled",
    "booking_confirmed",
    "booking_rescheduled",
    "email_verification",
    "invitation",
    "link",
    "owner_email_code",
    "password_reset",
    "salon_approved",
    "salon_rejected",
]
