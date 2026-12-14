"""The sender interface. Addresses and bodies never appear in a representation or an error."""

import re
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.policy import default as default_policy
from email.utils import formatdate, make_msgid, parseaddr
from typing import Protocol

# One plain address. A comma or angle bracket would add or replace recipients.
_ADDRESS = re.compile(r'[^@\s,;:<>()\[\]\\"]+@[^@\s,;:<>()\[\]\\"]+')
# The longest line SMTP allows, so that a link is not split in the message source.
_POLICY = default_policy.clone(max_line_length=998)


@dataclass(frozen=True)
class OutgoingEmail:
    to: str = field(repr=False)
    subject: str = field(repr=False)
    text: str = field(repr=False)
    html: str = field(repr=False)


class SendError(Exception):
    """A message was not accepted.

    `reason` is a fixed code for logs, never text from a server. `permanent` means that
    sending the same message again cannot succeed.
    """

    def __init__(self, reason: str, *, permanent: bool = False) -> None:
        super().__init__(reason)
        self.reason = reason
        self.permanent = permanent


class EmailSender(Protocol):
    def send(self, message: OutgoingEmail) -> None:
        """Return when the message is accepted, otherwise raise `SendError`."""


def is_address(value: str) -> bool:
    return value.isprintable() and _ADDRESS.fullmatch(value) is not None


def to_mime(message: OutgoingEmail, sender: str) -> EmailMessage:
    """Build a text and HTML message. `sender` is the `From` value, with or without a name."""
    if not is_address(message.to):
        raise SendError("invalid_recipient", permanent=True)
    mime = EmailMessage(policy=_POLICY)
    mime["From"] = sender
    mime["To"] = message.to
    mime["Subject"] = message.subject
    mime["Date"] = formatdate()
    # An explicit domain keeps the machine's host name out of the message.
    mime["Message-ID"] = make_msgid(domain=parseaddr(sender)[1].rpartition("@")[2])
    mime.set_content(message.text)
    mime.add_alternative(message.html, subtype="html")
    return mime
