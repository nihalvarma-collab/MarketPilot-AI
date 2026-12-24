"""Unit tests for Argon2id passwords, JWT tokens, refresh tokens, cookies, CSRF, rate limit."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi import Response

from marketpilot.auth import (
    DEMO_NON_LOGIN_PASSWORD_HASH,
    REFRESH_COOKIE_NAME,
    REFRESH_COOKIE_PATH,
    SlidingWindowRateLimiter,
    clear_refresh_cookie,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    set_refresh_cookie,
    validate_csrf_origin,
    verify_dummy_password,
    verify_password,
)
from marketpilot.core.config import Settings
from marketpilot.core.errors import (
    AuthenticationError,
    AuthorizationError,
    RateLimitError,
    ValidationFailureError,
)

STRONG_SECRET = "s7Q!kM9xR2vN4bP8zW6cT1yH5jF3dG0aE"


def _auth_settings(**overrides: object) -> Settings:
    secret = overrides.pop("secret_key", STRONG_SECRET)
    return Settings(_env_file=None, secret_key=secret, **overrides)  # type: ignore[arg-type]


def test_argon2id_password_hashing_and_demo_rejection() -> None:
    pw = "CorrectHorseBattery99!"
    hashed = hash_password(pw)
    assert hashed.startswith("$argon2id$")
    assert pw not in hashed
    assert verify_password(pw, hashed) is True
    assert verify_password("WrongPassword99!", hashed) is False
    # Demo placeholder hash can never authenticate
    assert verify_password(DEMO_NON_LOGIN_PASSWORD_HASH, DEMO_NON_LOGIN_PASSWORD_HASH) is False
    assert verify_password(pw, DEMO_NON_LOGIN_PASSWORD_HASH) is False
    assert verify_password(pw, "$2b$12$notargon2") is False
    # Dummy check never raises
    verify_dummy_password("unknown-user-password")

    with pytest.raises(ValidationFailureError) as short_exc:
        hash_password("short")
    assert short_exc.value.code == "PASSWORD_TOO_SHORT"

    with pytest.raises(ValidationFailureError) as long_exc:
        hash_password("x" * 129)
    assert long_exc.value.code == "PASSWORD_TOO_LONG"


def test_jwt_access_token_claims_and_strict_validation() -> None:
    settings = _auth_settings(access_token_expire_minutes=15)
    user_id = uuid4()
    now = datetime.now(tz=UTC)

    token, expires_in = create_access_token(user_id=user_id, settings=settings, now=now)
    assert expires_in == 900

    # Ensure RBAC / tenant claims are NEVER embedded inside JWT payload
    raw_claims = jwt.decode(token, options={"verify_signature": False})
    for forbidden in ("role", "organization_id", "workspace_id", "permissions"):
        assert forbidden not in raw_claims

    claims = decode_access_token(token, settings=settings)
    assert claims.user_id == user_id
    assert claims.issuer == settings.jwt_issuer
    assert claims.audience == settings.jwt_audience

    # Wrong secret rejected
    with pytest.raises(AuthenticationError) as bad_sig:
        decode_access_token(
            token,
            settings=_auth_settings(secret_key="z8M!qP1xW5vL3nB7cK9rT2yH4jF6dG0aQ"),
        )
    assert bad_sig.value.code == "INVALID_ACCESS_TOKEN"

    # Expired token rejected
    past = datetime.now(tz=UTC) - timedelta(hours=2)
    expired_token, _ = create_access_token(user_id=user_id, settings=settings, now=past)
    with pytest.raises(AuthenticationError) as exp_exc:
        decode_access_token(expired_token, settings=settings)
    assert exp_exc.value.code == "ACCESS_TOKEN_EXPIRED"

    # Wrong audience / wrong issuer / wrong typ rejected
    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings=_auth_settings(jwt_audience="other-app"))
    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings=_auth_settings(jwt_issuer="other-issuer"))

    wrong_typ = jwt.encode(
        {
            **raw_claims,
            "typ": "refresh",
            "exp": int((datetime.now(tz=UTC) + timedelta(minutes=15)).timestamp()),
        },
        STRONG_SECRET,
        algorithm="HS256",
    )
    with pytest.raises(AuthenticationError):
        decode_access_token(wrong_typ, settings=settings)

    # alg=none token rejected
    alg_none = jwt.encode(raw_claims, "", algorithm="none")
    with pytest.raises(AuthenticationError):
        decode_access_token(alg_none, settings=settings)


def test_opaque_refresh_token_cookie_and_csrf_origin_checks() -> None:
    raw, digest = generate_refresh_token()
    assert len(raw) >= 48
    assert len(digest) == 64
    assert digest == hash_refresh_token(raw)
    assert raw != digest

    settings = _auth_settings(cookie_secure=True, cookie_samesite="lax")
    resp = Response()
    set_refresh_cookie(resp, raw_token=raw, settings=settings)
    set_cookie = resp.headers["set-cookie"]
    assert f"{REFRESH_COOKIE_NAME}={raw}" in set_cookie
    assert f"Path={REFRESH_COOKIE_PATH}" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=lax" in set_cookie

    clear_resp = Response()
    clear_refresh_cookie(clear_resp, settings=settings)
    assert f"{REFRESH_COOKIE_NAME}=" in clear_resp.headers["set-cookie"]

    allowed = ("http://localhost:3000", "https://app.marketpilot.example")
    validate_csrf_origin(origin="http://localhost:3000", referer=None, allowed_origins=allowed)
    validate_csrf_origin(
        origin=None,
        referer="https://app.marketpilot.example/dashboard",
        allowed_origins=allowed,
    )

    for bad_origin, bad_referer, expected_code in (
        (None, None, "CSRF_ORIGIN_MISSING"),
        ("null", None, "CSRF_ORIGIN_REJECTED"),
        ("https://evil.example", None, "CSRF_ORIGIN_REJECTED"),
        (None, "https://evil.example/page", "CSRF_ORIGIN_REJECTED"),
    ):
        with pytest.raises(AuthorizationError) as exc:
            validate_csrf_origin(
                origin=bad_origin,
                referer=bad_referer,
                allowed_origins=allowed,
            )
        assert exc.value.code == expected_code


def test_sliding_window_rate_limiter_enforces_limit_and_bound() -> None:
    limiter = SlidingWindowRateLimiter(max_attempts=2, window_seconds=60.0, max_keys=2)
    limiter.check_and_record("ip:a", now=100.0)
    limiter.check_and_record("ip:a", now=110.0)
    with pytest.raises(RateLimitError) as exc:
        limiter.check_and_record("ip:a", now=120.0)
    assert exc.value.http_status == 429
    # Window expiry frees slot
    limiter.check_and_record("ip:a", now=171.0)
    # Bounded key eviction keeps dict size <= max_keys
    limiter.check_and_record("ip:b", now=172.0)
    limiter.check_and_record("ip:c", now=173.0)
    assert len(limiter._buckets) == 2
