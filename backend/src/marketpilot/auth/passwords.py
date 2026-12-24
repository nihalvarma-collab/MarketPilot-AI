"""Argon2id password hashing and constant-time verification utilities."""

import secrets

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from marketpilot.core.errors import ValidationFailureError

DEMO_NON_LOGIN_PASSWORD_HASH = "!DEMO_ACCOUNT_NO_PASSWORD_LOGIN!"
MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

# OWASP-recommended Argon2id parameters (64 MiB memory, 3 iterations, 4 lanes).
_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

# Ephemeral dummy hash used when an email is not found to reduce timing leaks.
_DUMMY_HASH = _HASHER.hash(secrets.token_urlsafe(24))


def validate_password_policy(password: str) -> str:
    """Validate plaintext password bounds before Argon2id hashing."""
    if not isinstance(password, str):
        raise ValidationFailureError(
            "Password must be a string.",
            code="INVALID_PASSWORD",
            retryable=False,
        )
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationFailureError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long.",
            code="PASSWORD_TOO_SHORT",
            retryable=False,
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValidationFailureError(
            f"Password must not exceed {MAX_PASSWORD_LENGTH} characters.",
            code="PASSWORD_TOO_LONG",
            retryable=False,
        )
    return password


def hash_password(password: str) -> str:
    """Hash a validated plaintext password using Argon2id."""
    validated = validate_password_policy(password)
    return _HASHER.hash(validated)


def verify_dummy_password(password: str = "") -> None:
    """Perform a dummy Argon2id verification to equalize login failure timing."""
    candidate = (
        password if isinstance(password, str) and len(password) <= MAX_PASSWORD_LENGTH else ""
    )
    try:
        _HASHER.verify(_DUMMY_HASH, candidate)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash, rejecting Demo placeholders."""
    if (
        not isinstance(password, str)
        or not password
        or len(password) > MAX_PASSWORD_LENGTH
        or not isinstance(password_hash, str)
        or not password_hash
        or password_hash == DEMO_NON_LOGIN_PASSWORD_HASH
        or not password_hash.startswith("$argon2id$")
    ):
        verify_dummy_password(password if isinstance(password, str) else "")
        return False
    try:
        return bool(_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True when a valid Argon2id hash should be upgraded on login."""
    if not password_hash.startswith("$argon2id$"):
        return False
    return bool(_HASHER.check_needs_rehash(password_hash))
