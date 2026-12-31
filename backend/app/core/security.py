"""Password hashing (Argon2id) and opaque token helpers."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128
BRANCH_PASSWORD_MIN_LENGTH = 8  # set by the owner for a branch login (Product Owner)
TOKEN_BYTES = 32  # 256 bits

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(TOKEN_BYTES))


def hash_password(password: str, *, min_length: int = PASSWORD_MIN_LENGTH) -> str:
    if not min_length <= len(password) <= PASSWORD_MAX_LENGTH:
        raise ValueError(f"Password must be {min_length} to {PASSWORD_MAX_LENGTH} characters")
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Check a password. Pass `None` for an unknown account: it costs the same time.

    A corrupt stored hash raises, because that is a server fault, not a wrong password.
    """
    if len(password) > PASSWORD_MAX_LENGTH:
        return False
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, UnicodeEncodeError):
        return False
    return password_hash is not None


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def new_token() -> str:
    """A 256-bit base64url token. Only `hash_token` of it may be stored."""
    return secrets.token_urlsafe(TOKEN_BYTES)


TEMPORARY_PASSWORD_LENGTH = 16
# Without 0, O, 1, l and I, which are read wrongly when a password is passed on by hand.
_TEMPORARY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"


def temporary_password() -> str:
    return "".join(secrets.choice(_TEMPORARY_ALPHABET) for _ in range(TEMPORARY_PASSWORD_LENGTH))


def hash_email_code(code_id: object, code: str) -> bytes:
    """For `email_codes.code_hash`. Six digits are guessable from a hash, so the guard is the
    short life and the few tries, not the hash. The row id keeps equal codes apart.
    """
    return hashlib.sha256(f"{code_id}:{code}".encode()).digest()


def hash_token(token: str) -> bytes:
    """SHA-256 for `token_hash bytea`. Enough for random tokens, never for passwords."""
    return hashlib.sha256(token.encode()).digest()
