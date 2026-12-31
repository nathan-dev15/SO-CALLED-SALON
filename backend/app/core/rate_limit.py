"""Fixed-window counters in PostgreSQL (design 9, DATABASE_DESIGN.md 2.1).

Each count is its own short transaction, so a request that later fails still counts. Keys are
HMACs: the table holds no email address or IP. A window boundary can let up to twice a limit
through.
"""

import hashlib
import hmac
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import text

from app.core.errors import AppError
from app.db.roles import DbRole
from app.db.session import Database


@dataclass(frozen=True)
class Limit:
    name: str
    maximum: int
    seconds: int


_QUARTER_HOUR = 15 * 60

# Sign-in: attempts are counted before the password check and given back on success.
LOGIN_ACCOUNT_AND_IP = Limit("login.account_ip", 5, _QUARTER_HOUR)
LOGIN_IP = Limit("login.ip", 30, _QUARTER_HOUR)
LOGIN_ACCOUNT = Limit("login.account", 20, _QUARTER_HOUR)
ADMIN_LOGIN_ACCOUNT = Limit("admin_login.account", 5, _QUARTER_HOUR)

# Closing an account asks for the password again, so a stolen session cannot guess it.
# Counted before the check and given back on success, as at sign-in.
ACCOUNT_CLOSURE = Limit("account.closure", 5, _QUARTER_HOUR)

# The report aggregates every appointment on the platform; a few runs a minute are plenty.
ADMIN_REPORTS = Limit("admin.reports", 6, 60)
# A stolen session must not be able to guess the current password.
ADMIN_PASSWORD_CHANGE = Limit("admin.password", 5, _QUARTER_HOUR)
PASSWORD_CHANGE = Limit("password.change", 5, _QUARTER_HOUR)

# Every signed-in request, per account.
ACCOUNT_READS = Limit("account.read", 300, 60)
ACCOUNT_WRITES = Limit("account.write", 60, 60)

# Booking (design 9), per account. Counted in addition to ACCOUNT_READS/ACCOUNT_WRITES above --
# each is tighter than the generic default, so it is the one that actually binds. Confirm,
# release and cancel share one bucket: design 9 lists them as a single row with one number,
# not three independent 20-per-minute allowances.
BOOKING_AVAILABILITY = Limit("booking.availability", 60, 60)
BOOKING_DATES = Limit("booking.available_dates", 60, 60)
BOOKING_HOLD = Limit("booking.hold", 10, 60)
BOOKING_MUTATE = Limit("booking.mutate", 20, 60)

# Per client IP, so skipped when the caller passed no trusted address.
PUBLIC_IP = Limit("public.ip", 120, 60)
# One salon, read by the web server for every logo and banner a page shows.
PUBLIC_SALON_IP = Limit("public.salon.ip", 600, 60)

_HOUR = 60 * 60

# One-time links (design 9). Every call counts, whatever its outcome.
FORGOT_IP = Limit("forgot.ip", 10, _HOUR)
FORGOT_EMAIL = Limit("forgot.email", 3, _HOUR)
RESET_IP = Limit("reset.ip", 10, _HOUR)
ACCEPT_IP = Limit("accept.ip", 10, _HOUR)
INVITATIONS = Limit("invitation.tenant", 20, _HOUR)
EMAIL_CODE_SEND = Limit("email_code.send", 3, _HOUR)

# Customer registration, verification and resend (design 9).
REGISTRATION_IP = Limit("registration.ip", 5, _HOUR)
REGISTRATION_EMAIL = Limit("registration.email", 3, _HOUR)
REGISTRATION_ALL = Limit("registration.all", 100, _HOUR)
RESEND_EMAIL = Limit("resend.email", 3, _HOUR)
RESEND_IP = Limit("resend.ip", 10, _HOUR)
VERIFY_IP = Limit("verify.ip", 10, _HOUR)

# Subject for a limit that is not per-account or per-IP, such as `REGISTRATION_ALL`.
GLOBAL_KEY = "*"


@dataclass(frozen=True)
class Counted:
    key_hash: bytes
    window_start: datetime


_COUNT = text(
    """
    INSERT INTO identity.rate_limits AS r (key_hash, window_start, count, expires_at)
    SELECT :key, w.start, 1, w.start + make_interval(secs => CAST(:seconds AS double precision))
    FROM (SELECT to_timestamp(
              floor(extract(epoch FROM clock_timestamp()) / CAST(:seconds AS integer))
              * CAST(:seconds AS integer)) AS start) AS w
    ON CONFLICT (key_hash, window_start) DO UPDATE SET count = r.count + 1
    RETURNING count, window_start,
        ceil(extract(epoch FROM expires_at - clock_timestamp())) AS retry_after
    """
)
_GIVE_BACK = text(
    "UPDATE identity.rate_limits SET count = count - 1"
    " WHERE key_hash = :key AND window_start = :window AND count > 0"
)


class RateLimiter:
    def __init__(self, database: Database, secret: bytes) -> None:
        self._database = database
        self._secret = secret

    def key_hash(self, limit: Limit, subject: str) -> bytes:
        message = f"{limit.name}\0{subject}".encode("utf-8", "surrogatepass")
        return hmac.new(self._secret, message, hashlib.sha256).digest()

    def count(self, checks: Sequence[tuple[Limit, str]]) -> list[Counted]:
        """Count one attempt against each limit in order, or raise 429 at the first one full.

        Later limits are not counted after a refusal, so put the narrowest first: one address
        then cannot use up an account's wider limit.
        """
        counted = []
        for limit, subject in checks:
            key = self.key_hash(limit, subject)
            with self._database.transaction(DbRole.RATELIMIT) as session:
                row = session.execute(_COUNT, {"key": key, "seconds": limit.seconds}).one()
            if row.count > limit.maximum:
                raise AppError(429, headers={"Retry-After": str(max(1, int(row.retry_after)))})
            counted.append(Counted(key, row.window_start))
        return counted

    def give_back(self, counted: Sequence[Counted]) -> None:
        for item in counted:
            with self._database.transaction(DbRole.RATELIMIT) as session:
                session.execute(_GIVE_BACK, {"key": item.key_hash, "window": item.window_start})
