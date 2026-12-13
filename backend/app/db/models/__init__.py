"""Importing this package registers every table on `Base.metadata`."""

from app.db.models.audit import AuditEvent
from app.db.models.catalogue import Category, Plan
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
from app.db.models.salon import (
    Branch,
    Closure,
    Membership,
    MembershipRole,
    MembershipStatus,
    Service,
    Stylist,
    StylistBranch,
    StylistHours,
    SubscriptionStatus,
    Tenant,
    WorkingHours,
)

__all__ = [
    "AuditEvent",
    "Branch",
    "Category",
    "Closure",
    "Credential",
    "EmailKind",
    "EmailOutbox",
    "EmailStatus",
    "Membership",
    "MembershipRole",
    "MembershipStatus",
    "MfaFactor",
    "OneTimeToken",
    "Plan",
    "PlatformAdmin",
    "RateLimit",
    "Service",
    "Session",
    "Stylist",
    "StylistBranch",
    "StylistHours",
    "SubscriptionStatus",
    "Tenant",
    "TokenKind",
    "User",
    "UserStatus",
    "WorkingHours",
]
