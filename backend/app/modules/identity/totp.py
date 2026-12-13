"""Time-based one-time codes (RFC 6238): six digits, 30 seconds, one step of drift."""

import hmac
import re

import pyotp

STEP_SECONDS = 30
DRIFT_STEPS = 1
ISSUER = "SO-CALLED SALON"
_CODE = re.compile(r"[0-9]{6}")


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, account: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account, issuer_name=ISSUER)


def matching_step(secret: str, code: str | None, now: float) -> int | None:
    """The time step the code belongs to, or None. The caller must refuse a used step."""
    if not code or not _CODE.fullmatch(code):
        return None
    totp = pyotp.TOTP(secret)
    current = int(now // STEP_SECONDS)
    for step in range(current - DRIFT_STEPS, current + DRIFT_STEPS + 1):
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), code):
            return step
    return None
