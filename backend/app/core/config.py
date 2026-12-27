"""Settings read from environment variables. Errors name variables, never values."""

import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


REQUIRED_IN_PRODUCTION = (
    "DATABASE_URL",
    "ADMIN_DATABASE_URL",
    "BFF_KEY_WEB",
    "BFF_KEY_ADMIN",
    "MFA_ENCRYPTION_KEY",
    "RATE_LIMIT_HMAC_KEY",
)


DEFAULT_ADMIN_IDLE_SECONDS = 15 * 60


class ConfigurationError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    # repr=False keeps secrets out of logs and tracebacks.
    environment: Environment = Environment.PRODUCTION
    log_level: str = "INFO"
    database_url: str | None = field(default=None, repr=False)
    admin_database_url: str | None = field(default=None, repr=False)
    bff_key_web: str | None = field(default=None, repr=False)
    bff_key_admin: str | None = field(default=None, repr=False)
    mfa_encryption_key: str | None = field(default=None, repr=False)
    rate_limit_hmac_key: str | None = field(default=None, repr=False)
    admin_idle_seconds: int = DEFAULT_ADMIN_IDLE_SECONDS
    # Uploads: the private S3 bucket. Credentials are never settings — boto3 reads
    # them from the environment or the instance role. Absent bucket => uploads off.
    uploads_bucket: str | None = None
    uploads_region: str | None = None
    uploads_endpoint_url: str | None = None  # non-empty only for a local S3 stand-in
    # Where the public site is, for the sign-in address handed to a new owner.
    web_base_url: str | None = None

    @property
    def is_production(self) -> bool:
        return self.environment is Environment.PRODUCTION

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        source = os.environ if env is None else env

        def read(name: str) -> str | None:
            return source.get(name, "").strip() or None

        # An unset APP_ENV means production, so a forgotten variable stays strict.
        raw_environment = (read("APP_ENV") or Environment.PRODUCTION).lower()
        if raw_environment not in set(Environment):
            raise ConfigurationError(f"APP_ENV must be one of: {', '.join(Environment)}")
        environment = Environment(raw_environment)

        log_level = (read("LOG_LEVEL") or "INFO").upper()
        if log_level not in logging.getLevelNamesMapping():
            raise ConfigurationError("LOG_LEVEL is not a known logging level")

        if environment is Environment.PRODUCTION:
            missing = [name for name in REQUIRED_IN_PRODUCTION if read(name) is None]
            if missing:
                raise ConfigurationError(f"Missing required settings: {', '.join(missing)}")

        idle = read("ADMIN_IDLE_SECONDS") or str(DEFAULT_ADMIN_IDLE_SECONDS)
        if not (idle.isascii() and idle.isdigit() and 0 < int(idle) <= 3600):
            raise ConfigurationError("ADMIN_IDLE_SECONDS must be a number from 1 to 3600")

        return cls(
            environment=environment,
            log_level=log_level,
            admin_idle_seconds=int(idle),
            uploads_bucket=read("UPLOADS_S3_BUCKET"),
            uploads_region=read("UPLOADS_S3_REGION"),
            uploads_endpoint_url=read("UPLOADS_S3_ENDPOINT_URL"),
            web_base_url=read("WEB_BASE_URL"),
            **{name.lower(): read(name) for name in REQUIRED_IN_PRODUCTION},
        )
