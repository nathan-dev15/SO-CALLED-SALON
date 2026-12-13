"""Importing this package registers every table on `Base.metadata`."""

from app.db.models.audit import AuditEvent
from app.db.models.identity import (
    Credential,
    MfaFactor,
    OneTimeToken,
    PlatformAdmin,
    RateLimit,
    Session,
    TokenKind,
    User,
    UserStatus,
)
from app.db.models.messaging import EmailKind, EmailOutbox, EmailStatus

__all__ = [
    "AuditEvent",
    "Credential",
    "EmailKind",
    "EmailOutbox",
    "EmailStatus",
    "MfaFactor",
    "OneTimeToken",
    "PlatformAdmin",
    "RateLimit",
    "Session",
    "TokenKind",
    "User",
    "UserStatus",
]
