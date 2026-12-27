"""Where mail is sent through.

Development has a built-in server so that only the key has to be set. Production and test
have none: every SMTP setting comes from the environment. No password or key is ever
written here.
"""

from app.integrations.mail.smtp_sender import SmtpSecurity


class DevelopmentSmtp:
    """Brevo's relay. `SMTP_PASSWORD` is the account's SMTP key, set in `backend/.env`."""

    HOST = "smtp-relay.brevo.com"
    PORT = 587
    SECURITY = SmtpSecurity.STARTTLS
    USERNAME = "cb0b60001@smtp-brevo.com"
