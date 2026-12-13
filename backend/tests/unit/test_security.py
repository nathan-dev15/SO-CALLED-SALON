import base64
import hashlib

import pytest
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError

from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    password_needs_rehash,
    verify_password,
)

PASSWORD = "correct horse battery"


@pytest.fixture(scope="module")
def stored():
    return hash_password(PASSWORD)


def test_password_is_hashed_with_argon2id_and_salted(stored):
    assert stored.startswith("$argon2id$")
    assert PASSWORD not in stored
    assert hash_password(PASSWORD) != stored


def test_only_the_right_password_verifies(stored):
    assert verify_password(PASSWORD, stored)
    assert not verify_password(PASSWORD + "!", stored)


def test_an_unknown_account_never_verifies():
    assert not verify_password(PASSWORD, None)


@pytest.mark.parametrize("password", ["x" * 129, "broken\ud800surrogate"])
def test_unusable_input_is_refused_without_an_error(stored, password):
    assert not verify_password(password, stored)


def test_a_corrupt_stored_hash_is_an_error():
    with pytest.raises(InvalidHashError):
        verify_password(PASSWORD, "not-a-hash")


@pytest.mark.parametrize("length", [12, 128])
def test_password_length_limits_are_accepted(length):
    assert verify_password("x" * length, hash_password("x" * length))


@pytest.mark.parametrize("length", [0, 11, 129])
def test_password_outside_the_limits_is_not_hashed(length):
    with pytest.raises(ValueError):
        hash_password("x" * length)


def test_a_weaker_hash_is_marked_for_rehash(stored):
    weak = PasswordHasher(time_cost=1, memory_cost=8192).hash(PASSWORD)
    assert password_needs_rehash(weak)
    assert not password_needs_rehash(stored)


def test_tokens_are_256_random_bits_in_base64url():
    tokens = {new_token() for _ in range(100)}
    assert len(tokens) == 100
    for token in tokens:
        assert len(base64.urlsafe_b64decode(token + "=")) == 32


def test_token_hash_is_sha256():
    token = new_token()
    assert hash_token(token) == hashlib.sha256(token.encode()).digest()
    assert len(hash_token(token)) == 32
