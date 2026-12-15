"""SMTP with the standard library. The server certificate is always verified."""

import smtplib
import ssl
from collections.abc import Callable
from enum import StrEnum

from app.integrations.mail.sender import OutgoingEmail, SendError, to_mime

TIMEOUT_SECONDS = 10.0  # for each network operation


class SmtpSecurity(StrEnum):
    STARTTLS = "starttls"
    TLS = "tls"  # TLS from the first byte, usually port 465
    NONE = "none"  # a local mail catcher only


class SmtpEmailSender:
    def __init__(
        self,
        *,
        sender: str,
        host: str,
        port: int,
        security: SmtpSecurity = SmtpSecurity.STARTTLS,
        username: str | None = None,
        password: str | None = None,
        timeout: float = TIMEOUT_SECONDS,
        plain_client: Callable[..., smtplib.SMTP] = smtplib.SMTP,
        tls_client: Callable[..., smtplib.SMTP] = smtplib.SMTP_SSL,
    ) -> None:
        self._sender = sender
        self._host = host
        self._port = port
        self._security = security
        self._username = username
        self._password = password
        self._timeout = timeout
        self._plain_client = plain_client
        self._tls_client = tls_client

    def send(self, message: OutgoingEmail) -> None:
        mime = to_mime(message, self._sender)
        try:
            client = self._connect()
            try:
                if self._security is SmtpSecurity.STARTTLS:
                    client.starttls(context=ssl.create_default_context())
                if self._username is not None:
                    client.login(self._username, self._password or "")
                client.send_message(mime)
            finally:
                _close(client)
        # `from None`: server replies can repeat the address.
        except smtplib.SMTPRecipientsRefused as error:
            permanent = all(code >= 500 for code, _ in error.recipients.values())
            raise SendError("recipient_refused", permanent=permanent) from None
        except smtplib.SMTPDataError as error:
            raise SendError("message_refused", permanent=error.smtp_code >= 500) from None
        # Everything else, a refused sender or password included, can be put right by an
        # operator, so it is retried. SMTPException and TLS errors are kinds of OSError.
        except OSError as error:
            raise SendError(type(error).__name__) from None

    def _connect(self) -> smtplib.SMTP:
        if self._security is SmtpSecurity.TLS:
            return self._tls_client(
                self._host,
                self._port,
                timeout=self._timeout,
                context=ssl.create_default_context(),
            )
        return self._plain_client(self._host, self._port, timeout=self._timeout)


def _close(client: smtplib.SMTP) -> None:
    """A failed goodbye must not turn an accepted message into a retry."""
    try:
        client.quit()
    except OSError:
        client.close()
