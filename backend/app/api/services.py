"""Builds the application's services and hands them to routes."""

import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Request
from sqlalchemy.engine import make_url

from app.core.caller import Caller, identify
from app.core.config import Settings
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.core.secretbox import SecretBox
from app.db import tokens as token_storage
from app.db.session import Database, admin_database, api_database
from app.modules.customer.service import CustomerService
from app.modules.home.service import HomeConfig
from app.modules.identity.email_codes import EmailCodes
from app.modules.identity.invitations import InvitationAcceptance, Invitations
from app.modules.identity.memberships import DatabaseMemberships, MembershipDirectory
from app.modules.identity.password_change import PasswordChange
from app.modules.identity.password_reset import PasswordReset
from app.modules.identity.service import AdminAccess, IdentityService
from app.modules.salons.public import PublicListing
from app.modules.staff.service import StylistService
from app.modules.tenants.service import Onboarding
from app.modules.uploads.service import UploadService
from app.modules.uploads.storage import Storage

CONNECT_TIMEOUT_SECONDS = "5"
MIN_HMAC_KEY_LENGTH = 32


@dataclass(frozen=True)
class Services:
    """A part is None when its settings are absent (development and tests only)."""

    settings: Settings
    api: Database | None = None
    admin: Database | None = None
    limiter: RateLimiter | None = None
    identity: IdentityService | None = None
    listing: PublicListing | None = None
    password_reset: PasswordReset | None = None
    acceptance: InvitationAcceptance | None = None
    password_change: PasswordChange | None = None
    stylists: StylistService | None = None
    onboarding: Onboarding | None = None
    email_codes: EmailCodes | None = None
    customer: CustomerService | None = None
    uploads: UploadService | None = None
    home: HomeConfig | None = None

    def dispose(self) -> None:
        for database in (self.api, self.admin):
            if database:
                database.dispose()


def _with_timeout(url: str) -> str:
    parsed = make_url(url)
    if "connect_timeout" not in parsed.query:
        parsed = parsed.update_query_dict({"connect_timeout": CONNECT_TIMEOUT_SECONDS})
    return parsed.render_as_string(hide_password=False)


def _hmac_key(settings: Settings) -> bytes:
    key = settings.rate_limit_hmac_key
    if key is None:
        if settings.is_production:
            raise ValueError("RATE_LIMIT_HMAC_KEY is required")
        return secrets.token_bytes(32)  # development: counters last as long as the process
    if len(key) < MIN_HMAC_KEY_LENGTH:
        raise ValueError(f"RATE_LIMIT_HMAC_KEY needs {MIN_HMAC_KEY_LENGTH} characters or more")
    return key.encode()


def build_services(
    settings: Settings,
    memberships: MembershipDirectory | None = None,
    clock: Callable[[], float] = time.time,
) -> Services:
    """Connects to nothing yet. A malformed key stops the start."""
    box = SecretBox(settings.mfa_encryption_key) if settings.mfa_encryption_key else None
    if settings.database_url is None:
        return Services(settings)

    api = api_database(_with_timeout(settings.database_url))
    admin = (
        admin_database(_with_timeout(settings.admin_database_url))
        if settings.admin_database_url
        else None
    )
    limiter = RateLimiter(api, _hmac_key(settings))
    admin_access = None
    if admin and box:
        admin_access = AdminAccess(
            database=admin,
            secrets=box,
            idle_seconds=settings.admin_idle_seconds,
            require_admin_key=settings.is_production or settings.bff_key_admin is not None,
        )
    directory = memberships or DatabaseMemberships()
    identity = IdentityService(api, limiter, directory, admin_access, clock)
    invitations = Invitations(token_storage)
    storage = Storage.from_settings(settings)
    uploads = UploadService(api, storage, admin) if storage else None
    email_codes = EmailCodes(admin, invitations, limiter)
    return Services(
        settings,
        api=api,
        admin=admin,
        limiter=limiter,
        identity=identity,
        listing=PublicListing(api, limiter, clock, uploads),
        password_reset=PasswordReset(api, limiter, token_storage),
        acceptance=InvitationAcceptance(api, limiter, token_storage),
        password_change=PasswordChange(api, limiter),
        stylists=StylistService(invitations, limiter),
        onboarding=Onboarding(invitations, limiter, email_codes, settings.web_base_url),
        email_codes=email_codes if admin else None,
        customer=CustomerService(api, limiter, clock),
        uploads=uploads,
        home=HomeConfig(api, uploads),
    )


def get_services(request: Request) -> Services | None:
    return getattr(request.app.state, "services", None)


def get_identity(request: Request) -> IdentityService:
    services = get_services(request)
    if services is None or services.identity is None:
        raise AppError(503)
    return services.identity


def get_customer(request: Request) -> CustomerService:
    services = get_services(request)
    if services is None or services.customer is None:
        raise AppError(503)
    return services.customer


def get_listing(request: Request) -> PublicListing:
    services = get_services(request)
    if services is None or services.listing is None:
        raise AppError(503)
    return services.listing


def get_limiter(request: Request) -> RateLimiter:
    services = get_services(request)
    if services is None or services.limiter is None:
        raise AppError(503)
    return services.limiter


def get_uploads(request: Request) -> UploadService:
    services = get_services(request)
    if services is None or services.uploads is None:
        raise AppError(503)
    return services.uploads


def get_home_config(request: Request) -> HomeConfig:
    services = get_services(request)
    if services is None or services.home is None:
        raise AppError(503)
    return services.home


def get_caller(request: Request) -> Caller:
    settings: Settings = request.app.state.settings
    return identify(
        supplied_key=request.headers.get("x-bff-key"),
        supplied_ip=request.headers.get("x-client-ip"),
        peer_ip=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
        web_key=settings.bff_key_web,
        admin_key=settings.bff_key_admin,
    )
