"""Password hashing with Argon2 via pwdlib."""

from pwdlib import PasswordHash

_password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return _password_hasher.verify(password, hashed_password)


def verify_and_update(password: str, hashed_password: str) -> tuple[bool, str | None]:
    """Verify a password and return a rehash when the parameters have changed.

    Returns ``(verified, updated_hash)``. ``updated_hash`` is ``None`` when the
    stored hash still matches the current parameters, and a new hash string
    when it should be written back.

    The password must be supplied because Argon2 cannot check a hash without
    the plaintext. Call this during login and persist the second value if it
    is not ``None``; that upgrades old hashes gradually instead of forcing a
    mass reset.
    """
    return _password_hasher.verify_and_update(password, hashed_password)
