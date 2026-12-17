import email
import logging
import smtplib
import ssl
from email.policy import default

import pytest

from app.integrations.mail.file_sender import MAIL_DIR, FileEmailSender
from app.integrations.mail.sender import OutgoingEmail, SendError, to_mime
from app.integrations.mail.smtp_sender import SmtpEmailSender, SmtpSecurity

SENDER = "SO-CALLED SALON <no-reply@salon.example>"
ADDRESS = "asha@example.com"
LINK = "https://salon.example/password/reset#token=" + "a" * 43
MESSAGE = OutgoingEmail(
    to=ADDRESS,
    subject="Reset your password",
    text=f"Hello,\n\n{LINK}\n",
    html=f'<p><a href="{LINK}">Reset</a></p>\n',
)


def test_a_message_has_text_and_html_and_one_recipient():
    mime = to_mime(MESSAGE, SENDER)
    assert mime["To"] == ADDRESS
    assert mime["From"] == SENDER
    assert mime["Message-ID"].endswith("@salon.example>")
    assert [part.get_content_type() for part in mime.iter_parts()] == ["text/plain", "text/html"]


@pytest.mark.parametrize(
    "address",
    [
        "a@example.com, b@example.com",
        "a@example.com\r\nBcc: b@example.com",
        "Name <a@example.com>",
        "no-at-sign",
        "",
    ],
)
def test_an_unsafe_recipient_is_refused_for_good(address):
    with pytest.raises(SendError) as caught:
        to_mime(OutgoingEmail(to=address, subject="s", text="t", html="h"), SENDER)
    assert caught.value.permanent
    assert str(caught.value) == "invalid_recipient"


def test_the_default_folder_is_backend_dot_mail():
    assert MAIL_DIR.name == ".mail"
    assert (MAIL_DIR.parent / "requirements.txt").is_file()


@pytest.mark.parametrize("salon", ["Glow", "Glöw सैलून " * 8])
def test_the_file_sender_keeps_the_link_readable_and_logs_only_the_file_name(
    tmp_path, caplog, salon
):
    message = OutgoingEmail(
        to=ADDRESS, subject=salon, text=f"{salon}\n\n{LINK}\n", html=MESSAGE.html
    )
    caplog.set_level(logging.DEBUG)
    FileEmailSender(SENDER, tmp_path / "mail").send(message)

    [written] = (tmp_path / "mail").iterdir()
    stored = email.message_from_bytes(written.read_bytes(), policy=default)
    assert stored["To"] == ADDRESS
    assert LINK in stored.get_body(("plain",)).get_content()
    if salon.isascii():
        assert LINK.encode() in written.read_bytes()  # readable in a text editor
    assert written.name in caplog.text
    assert ADDRESS not in caplog.text and "token" not in caplog.text


def test_an_unwritable_folder_is_retried_and_names_nothing(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    with pytest.raises(SendError) as caught:
        FileEmailSender(SENDER, blocker / "mail").send(MESSAGE)
    assert not caught.value.permanent
    assert caught.value.__suppress_context__


class FakeSmtp:
    def __init__(self, fail: dict[str, Exception] | None = None):
        self.fail = fail or {}
        self.calls: list[str] = []
        self.created: tuple = ()
        self.context: ssl.SSLContext | None = None

    def __call__(self, host, port, **options):
        self.created = (host, port, options)
        self._step("connect")
        return self

    def _step(self, name):
        self.calls.append(name)
        if name in self.fail:
            raise self.fail[name]

    def starttls(self, context):
        self.context = context
        self._step("starttls")

    def login(self, username, password):
        self._step("login")

    def send_message(self, mime):
        self.sent = mime
        self._step("send")

    def quit(self):
        self._step("quit")

    def close(self):
        self._step("close")


def smtp_sender(client, security=SmtpSecurity.STARTTLS, **options):
    return SmtpEmailSender(
        sender=SENDER,
        host="smtp.example",
        port=587,
        security=security,
        plain_client=client,
        tls_client=client,
        **options,
    )


def verifies_certificates(context: ssl.SSLContext) -> bool:
    return context.verify_mode is ssl.CERT_REQUIRED and context.check_hostname


def test_starttls_comes_before_the_password_and_the_message():
    client = FakeSmtp()
    smtp_sender(client, username="u", password="p").send(MESSAGE)
    assert client.calls == ["connect", "starttls", "login", "send", "quit"]
    assert client.created == ("smtp.example", 587, {"timeout": 10.0})
    assert verifies_certificates(client.context)
    assert client.sent["To"] == ADDRESS


def test_implicit_tls_verifies_certificates():
    client = FakeSmtp()
    smtp_sender(client, SmtpSecurity.TLS).send(MESSAGE)
    assert client.calls == ["connect", "send", "quit"]
    assert verifies_certificates(client.created[2]["context"])


def test_a_local_catcher_needs_no_tls_or_password():
    client = FakeSmtp()
    smtp_sender(client, SmtpSecurity.NONE).send(MESSAGE)
    assert client.calls == ["connect", "send", "quit"]


def test_a_failed_quit_after_acceptance_is_not_an_error():
    client = FakeSmtp({"quit": smtplib.SMTPServerDisconnected("gone")})
    smtp_sender(client).send(MESSAGE)
    assert client.calls[-2:] == ["quit", "close"]


def refused(code):
    return smtplib.SMTPRecipientsRefused({ADDRESS: (code, ADDRESS.encode())})


@pytest.mark.parametrize(
    ("step", "failure", "reason", "permanent"),
    [
        ("connect", TimeoutError(), "TimeoutError", False),
        ("connect", ConnectionRefusedError(), "ConnectionRefusedError", False),
        ("starttls", smtplib.SMTPNotSupportedError(), "SMTPNotSupportedError", False),
        ("starttls", ssl.SSLCertVerificationError(), "SSLCertVerificationError", False),
        (
            "login",
            smtplib.SMTPAuthenticationError(535, b"bad"),
            "SMTPAuthenticationError",
            False,
        ),
        (
            "send",
            smtplib.SMTPSenderRefused(550, b"no", SENDER),
            "SMTPSenderRefused",
            False,
        ),
        ("send", refused(450), "recipient_refused", False),
        ("send", refused(550), "recipient_refused", True),
        ("send", smtplib.SMTPDataError(451, ADDRESS.encode()), "message_refused", False),
        ("send", smtplib.SMTPDataError(554, ADDRESS.encode()), "message_refused", True),
        ("send", smtplib.SMTPServerDisconnected(), "SMTPServerDisconnected", False),
    ],
)
def test_failures_are_classified_without_server_text(step, failure, reason, permanent):
    client = FakeSmtp({step: failure})
    with pytest.raises(SendError) as caught:
        smtp_sender(client, username="u", password="p").send(MESSAGE)
    assert (caught.value.reason, caught.value.permanent) == (reason, permanent)
    assert ADDRESS not in str(caught.value)
    assert caught.value.__suppress_context__
    if step != "connect":
        assert client.calls[-1] == "quit"
