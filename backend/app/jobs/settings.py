"""The email worker's settings. Errors name variables, never values.

Separate from `app.core.config`: the worker needs none of the API's secrets.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.utils import parseaddr
from enum import StrEnum
from urllib.parse import urlsplit

from app.core.config import ConfigurationError, Environment
from app.integrations.mail.file_sender import FileEmailSender
from app.integrations.mail.sender import EmailSender, is_address
from app.integrations.mail.smtp_config import DevelopmentSmtp
from app.integrations.mail.smtp_sender import SmtpEmailSender, SmtpSecurity

LOCAL_ENVIRONMENTS = (Environment.DEVELOPMENT, Environment.TEST)
DEFAULT_SMTP_PORTS = {SmtpSecurity.STARTTLS: 587, SmtpSecurity.TLS: 465, SmtpSecurity.NONE: 25}


class SenderKind(StrEnum):
    FILE = "file"
    SMTP = "smtp"


@dataclass(frozen=True)
class WorkerSettings:
    environment: Environment
    log_level: str
    sender: SenderKind
    email_from: str
    web_base_url: str
    worker_database_url: str = field(repr=False)
    smtp_host: str | None = None
    smtp_port: int | None = None
    smtp_security: SmtpSecurity = SmtpSecurity.STARTTLS
    smtp_username: str | None = field(default=None, repr=False)
    smtp_password: str | None = field(default=None, repr=False)

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "WorkerSettings":
        def read(name: str) -> str | None:
            return env.get(name, "").strip() or None

        def require(name: str) -> str:
            if (value := read(name)) is None:
                raise ConfigurationError(f"Missing required settings: {name}")
            return value

        def choice[E: StrEnum](name: str, choices: type[E], value: str) -> E:
            if value.lower() not in set(choices):
                raise ConfigurationError(f"{name} must be one of: {', '.join(choices)}")
            return choices(value.lower())

        # As in the API, an unset APP_ENV means production.
        environment = choice("APP_ENV", Environment, read("APP_ENV") or "production")
        local = environment in LOCAL_ENVIRONMENTS

        log_level = (read("LOG_LEVEL") or "INFO").upper()
        if log_level not in logging.getLevelNamesMapping():
            raise ConfigurationError("LOG_LEVEL is not a known logging level")

        sender = choice("EMAIL_SENDER", SenderKind, require("EMAIL_SENDER"))
        if sender is SenderKind.FILE and not local:
            raise ConfigurationError("EMAIL_SENDER=file is for development and test only")

        email_from = require("EMAIL_FROM")
        if not (email_from.isprintable() and is_address(parseaddr(email_from)[1])):
            raise ConfigurationError("EMAIL_FROM must be one email address")

        web_base_url = require("WEB_BASE_URL").rstrip("/")
        _check_web_base_url(web_base_url, environment)
        worker_database_url = require("WORKER_DATABASE_URL")

        smtp: dict[str, object] = {}
        if sender is SenderKind.SMTP:
            # A developer who names no server gets the built-in one, as a whole.
            if environment is Environment.DEVELOPMENT and read("SMTP_HOST") is None:
                env = {
                    **env,
                    "SMTP_HOST": DevelopmentSmtp.HOST,
                    "SMTP_PORT": str(DevelopmentSmtp.PORT),
                    "SMTP_SECURITY": DevelopmentSmtp.SECURITY.value,
                    "SMTP_USERNAME": DevelopmentSmtp.USERNAME,
                }
                if not env.get("SMTP_PASSWORD"):
                    raise ConfigurationError("Missing required settings: SMTP_PASSWORD")
            security = choice("SMTP_SECURITY", SmtpSecurity, read("SMTP_SECURITY") or "starttls")
            if security is SmtpSecurity.NONE and not local:
                raise ConfigurationError("SMTP_SECURITY=none is for development and test only")
            port = read("SMTP_PORT") or str(DEFAULT_SMTP_PORTS[security])
            if not (port.isascii() and port.isdigit() and 0 < int(port) <= 65535):
                raise ConfigurationError("SMTP_PORT must be a number from 1 to 65535")
            username = read("SMTP_USERNAME")
            password = env.get("SMTP_PASSWORD") or None  # not stripped
            if (username is None) != (password is None):
                raise ConfigurationError("Set both SMTP_USERNAME and SMTP_PASSWORD, or neither")
            if username is not None and security is SmtpSecurity.NONE:
                raise ConfigurationError("SMTP_PASSWORD is never sent without TLS")
            smtp = {
                "smtp_host": require("SMTP_HOST"),
                "smtp_port": int(port),
                "smtp_security": security,
                "smtp_username": username,
                "smtp_password": password,
            }

        return cls(
            environment=environment,
            log_level=log_level,
            sender=sender,
            email_from=email_from,
            web_base_url=web_base_url,
            worker_database_url=worker_database_url,
            **smtp,
        )


def _check_web_base_url(url: str, environment: Environment) -> None:
    schemes = ("http", "https") if environment is Environment.DEVELOPMENT else ("https",)
    try:
        parts = urlsplit(url)
        valid = (
            parts.scheme in schemes
            and bool(parts.hostname)
            and parts.username is None
            and not any(char in url for char in "?#")
            and not any(char.isspace() for char in url)
            and url.isprintable()
        )
        _ = parts.port  # reading it raises for a port that is not a number
    except ValueError:
        valid = False
    if not valid:
        raise ConfigurationError(
            "WEB_BASE_URL must be an https address (http in development) without a query"
        )


def build_sender(settings: WorkerSettings) -> EmailSender:
    if settings.sender is SenderKind.FILE:
        return FileEmailSender(settings.email_from)
    assert settings.smtp_host is not None and settings.smtp_port is not None
    return SmtpEmailSender(
        sender=settings.email_from,
        host=settings.smtp_host,
        port=settings.smtp_port,
        security=settings.smtp_security,
        username=settings.smtp_username,
        password=settings.smtp_password,
    )
