"""Authentication primitives: Argon2id passwords, JWT access, refresh cookies, CSRF."""

from marketpilot.auth.cookies import (
    REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_PATH,
    clear_refresh_cookie,
    set_refresh_cookie,
    validate_csrf_origin,
)
from marketpilot.auth.passwords import (
    DEMO_NON_LOGIN_PASSWORD_HASH,
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    password_needs_rehash,
    validate_password_policy,
    verify_dummy_password,
    verify_password,
)
from marketpilot.auth.rate_limit import SlidingWindowRateLimiter
from marketpilot.auth.tokens import (
    ACCESS_TOKEN_TYPE,
    AccessTokenClaims,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_refresh_token,
)

__all__ = [
    "ACCESS_TOKEN_TYPE",
    "DEMO_NON_LOGIN_PASSWORD_HASH",
    "MAX_PASSWORD_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "REFRESH_COOKIE_NAME",
    "REFRESH_COOKIE_PATH",
    "AccessTokenClaims",
    "SlidingWindowRateLimiter",
    "clear_refresh_cookie",
    "create_access_token",
    "decode_access_token",
    "generate_refresh_token",
    "hash_password",
    "hash_refresh_token",
    "password_needs_rehash",
    "set_refresh_cookie",
    "validate_csrf_origin",
    "validate_password_policy",
    "verify_dummy_password",
    "verify_password",
]
