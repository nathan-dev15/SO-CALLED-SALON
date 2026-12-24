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

# Per-IP limits come in two sizes, selected by whether a trusted BFF key matched
# (MOBILE_SESSION_REVIEW.md section 2.2, decision B4). A key-bearing caller (the web)
# keeps the tight number and has its address vouched for; a keyless caller -- a phone, or
# an attacker, straight off the internet -- shares carrier NAT, so its per-IP bucket is a
# coarse abuse limit, loosened to match. The per-account and per-email limits below are the
# precise backstop and are deliberately unchanged. `login.account_ip` (5) is keyed on the
# account *and* the address, so NAT cannot make it fire for an innocent user; it is not
# loosened. Each keyless limit has its OWN name, so its counter row is never shared with the
# tight twin: the counter key is HMAC(name + subject) and the maximum is not part of it, so a
# shared name on one CGNAT address would let keyless traffic (judged at 300) fill the row and
# 429 a trusted web user (judged at 30). Distinct names keep the two populations apart
# (B4_IMPLEMENTATION_REVIEW.md ruling B).
LOGIN_IP_KEYLESS = Limit("login.ip.keyless", 300, _QUARTER_HOUR)

# Closing an account asks for the password again, so a stolen session cannot guess it.
# Counted before the check and given back on success, as at sign-in.
ACCOUNT_CLOSURE = Limit("account.closure", 5, _QUARTER_HOUR)

# The report aggregates every appointment on the platform; a few runs a minute are plenty.
ADMIN_REPORTS = Limit("admin.reports", 6, 60)

# Every signed-in request, per account.
ACCOUNT_READS = Limit("account.read", 300, 60)
ACCOUNT_WRITES = Limit("account.write", 60, 60)

# Booking (design 9), per account. Counted in addition to ACCOUNT_READS/ACCOUNT_WRITES above --
# each is tighter than the generic default, so it is the one that actually binds. Confirm,
# release and cancel share one bucket: design 9 lists them as a single row with one number,
# not three independent 20-per-minute allowances.
BOOKING_AVAILABILITY = Limit("booking.availability", 60, 60)
BOOKING_HOLD = Limit("booking.hold", 10, 60)
BOOKING_MUTATE = Limit("booking.mutate", 20, 60)

# Per client IP. Counted against the vouched address for a BFF caller and against the peer
# for a keyless one; see the two-size note above.
PUBLIC_IP = Limit("public.ip", 120, 60)
PUBLIC_IP_KEYLESS = Limit("public.ip.keyless", 600, 60)

_HOUR = 60 * 60

# One-time links (design 9). Every call counts, whatever its outcome.
FORGOT_IP = Limit("forgot.ip", 10, _HOUR)
FORGOT_IP_KEYLESS = Limit("forgot.ip.keyless", 60, _HOUR)
FORGOT_EMAIL = Limit("forgot.email", 3, _HOUR)
RESET_IP = Limit("reset.ip", 10, _HOUR)
RESET_IP_KEYLESS = Limit("reset.ip.keyless", 60, _HOUR)
ACCEPT_IP = Limit("accept.ip", 10, _HOUR)
ACCEPT_IP_KEYLESS = Limit("accept.ip.keyless", 60, _HOUR)
INVITATIONS = Limit("invitation.tenant", 20, _HOUR)

# Customer registration, verification and resend (design 9).
REGISTRATION_IP = Limit("registration.ip", 5, _HOUR)
REGISTRATION_IP_KEYLESS = Limit("registration.ip.keyless", 60, _HOUR)
REGISTRATION_EMAIL = Limit("registration.email", 3, _HOUR)
REGISTRATION_ALL = Limit("registration.all", 100, _HOUR)
RESEND_EMAIL = Limit("resend.email", 3, _HOUR)
RESEND_IP = Limit("resend.ip", 10, _HOUR)
# Rahul's 2.2 table loosens every keyless per-IP limit but omits resend; resend sits in the
# same keyless group (G10) and shares verify's number, so it is loosened to match. Flagged
# to Arjun as an omission in the doc, not a silent choice.
RESEND_IP_KEYLESS = Limit("resend.ip.keyless", 60, _HOUR)
VERIFY_IP = Limit("verify.ip", 10, _HOUR)
VERIFY_IP_KEYLESS = Limit("verify.ip.keyless", 60, _HOUR)

# Failed authentication, per keyless IP (MOBILE_SESSION_REVIEW.md G11, 2.5 item 5). A guessed
# token still costs a hash and a database round-trip; today each failure is counted against
# nothing. Only keyless callers are metered here -- the web and admin BFFs are trusted.
AUTH_FAILED_IP = Limit("auth.failed_ip", 60, _QUARTER_HOUR)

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
