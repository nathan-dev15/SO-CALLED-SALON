"""Encryption of TOTP secrets at rest: AES-256-GCM with a key from the environment.

The account id is bound to the ciphertext, so a secret copied to another account fails to
decrypt. Stored form: 12-byte nonce followed by ciphertext and tag.
"""

import base64
import binascii
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_NONCE_BYTES = 12
_KEY_BYTES = 32


class SecretBox:
    def __init__(self, key: str) -> None:
        """`key` is 32 random bytes, base64url encoded."""
        try:
            raw = base64.urlsafe_b64decode(key + "=" * (-len(key) % 4))
        except (binascii.Error, ValueError):
            raw = b""
        if len(raw) != _KEY_BYTES:
            raise ValueError("MFA_ENCRYPTION_KEY must be 32 bytes, base64url encoded")
        self._cipher = AESGCM(raw)

    def encrypt(self, value: str, *, owner: str) -> bytes:
        nonce = secrets.token_bytes(_NONCE_BYTES)
        return nonce + self._cipher.encrypt(nonce, value.encode(), owner.encode())

    def decrypt(self, data: bytes, *, owner: str) -> str:
        """Raises `cryptography.exceptions.InvalidTag` for a wrong key, owner or data."""
        nonce, ciphertext = data[:_NONCE_BYTES], data[_NONCE_BYTES:]
        return self._cipher.decrypt(nonce, ciphertext, owner.encode()).decode()
