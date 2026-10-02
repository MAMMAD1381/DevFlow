"""Unit tests for password hashing and the gradual-rehash contract."""

import pytest
from pwdlib.exceptions import UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.security.password import (
    hash_password,
    verify_and_update,
    verify_password,
)


def test_hash_is_salted_so_equal_passwords_differ() -> None:
    """Identical passwords must not produce identical hashes."""
    first = hash_password("correct horse battery")
    second = hash_password("correct horse battery")

    assert first != second
    assert verify_password("correct horse battery", first)
    assert verify_password("correct horse battery", second)


def test_plaintext_is_never_stored() -> None:
    hashed = hash_password("correct horse battery")

    assert "correct horse battery" not in hashed
    assert hashed.startswith("$argon2id$")


def test_wrong_password_fails() -> None:
    hashed = hash_password("correct horse battery")

    assert not verify_password("wrong-password", hashed)
    assert not verify_password("", hashed)


def test_verify_and_update_reports_success_without_a_rehash() -> None:
    """A fresh hash already uses current parameters, so no rewrite is needed."""
    hashed = hash_password("correct horse battery")

    verified, updated = verify_and_update("correct horse battery", hashed)

    assert verified is True
    assert updated is None


def test_verify_and_update_rejects_a_wrong_password() -> None:
    hashed = hash_password("correct horse battery")

    verified, updated = verify_and_update("wrong-password", hashed)

    assert verified is False
    assert updated is None


def test_verify_and_update_upgrades_a_hash_from_older_parameters() -> None:
    """The whole point: an old hash yields a new one at login time.

    This is the case the old ``needs_rehash`` got wrong -- it passed an empty
    password, so it could never detect an outdated hash at all.
    """
    # Deliberately weak Argon2 parameters, as if stored before a cost increase.
    weak = Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1)
    old_hash = weak.hash("correct horse battery")

    verified, updated = verify_and_update("correct horse battery", old_hash)

    assert verified is True
    assert updated is not None, "an outdated hash should be upgraded"
    # The upgrade is still a valid hash of the same password, at current cost.
    assert verify_password("correct horse battery", updated)


def test_verify_and_update_rejects_an_unidentifiable_hash() -> None:
    """A corrupt stored hash fails loudly rather than silently passing."""
    with pytest.raises(UnknownHashError):
        verify_and_update("correct horse battery", "not-a-hash")
