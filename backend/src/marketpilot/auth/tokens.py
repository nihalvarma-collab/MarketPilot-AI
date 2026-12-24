"""Short-lived JWT access tokens and opaque SHA-256-hashed refresh tokens."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from pydantic import BaseModel, ConfigDict

from marketpilot.core.config import Settings
from marketpilot.core.errors import AuthenticationError

ACCESS_TOKEN_TYPE = "access"
_REFRESH_TOKEN_BYTES = 48  # 384 bits of cryptographic entropy


class AccessTokenClaims(BaseModel):
    """Validated claims extracted from an access JWT (identity only, no RBAC)."""

    model_config = ConfigDict(frozen=True)

    user_id: UUID
    token_id: UUID
    issued_at: datetime
    expires_at: datetime
    issuer: str
    audience: str


def create_access_token(
    *,
    user_id: UUID,
    settings: Settings,
    now: datetime | None = None,
) -> tuple[str, int]:
    """Create a signed HS256 access JWT containing identity claims only.

    Authorization attributes (``organization_id``, ``workspace_id``, ``role``)
    are intentionally excluded so permissions are always resolved from DB state.
    """
    secret = settings.require_jwt_secret()
    issued = now if now is not None else datetime.now(tz=UTC)
    expires_in = settings.access_token_expire_minutes * 60
    expires = issued + timedelta(seconds=expires_in)

    payload = {
        "sub": str(user_id),
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
        "jti": str(uuid4()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "typ": ACCESS_TOKEN_TYPE,
    }
    token = jwt.encode(payload, secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(
    token: str,
    *,
    settings: Settings,
    leeway_seconds: int = 0,
) -> AccessTokenClaims:
    """Strictly verify signature, algorithm, issuer, audience, expiry, and typ."""
    if not isinstance(token, str) or not token.strip():
        raise AuthenticationError(
            "Access token is missing or invalid.",
            code="INVALID_ACCESS_TOKEN",
        )
    secret = settings.require_jwt_secret()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            leeway=leeway_seconds,
            options={
                "require": ["sub", "iat", "exp", "jti", "iss", "aud", "typ"],
                "verify_signature": True,
                "verify_exp": True,
                "verify_iat": True,
                "verify_iss": True,
                "verify_aud": True,
            },
        )
    except ExpiredSignatureError as exc:
        raise AuthenticationError(
            "Access token has expired.",
            code="ACCESS_TOKEN_EXPIRED",
        ) from exc
    except InvalidTokenError as exc:
        raise AuthenticationError(
            "Invalid access token.",
            code="INVALID_ACCESS_TOKEN",
        ) from exc

    if payload.get("typ") != ACCESS_TOKEN_TYPE:
        raise AuthenticationError(
            "Invalid token type.",
            code="INVALID_ACCESS_TOKEN",
        )

    try:
        user_id = UUID(str(payload["sub"]))
        token_id = UUID(str(payload["jti"]))
        issued_at = datetime.fromtimestamp(float(payload["iat"]), tz=UTC)
        expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=UTC)
    except (ValueError, TypeError, OverflowError) as exc:
        raise AuthenticationError(
            "Access token claims are malformed.",
            code="INVALID_ACCESS_TOKEN",
        ) from exc

    return AccessTokenClaims(
        user_id=user_id,
        token_id=token_id,
        issued_at=issued_at,
        expires_at=expires_at,
        issuer=str(payload["iss"]),
        audience=str(payload["aud"]),
    )


def hash_refresh_token(raw_token: str) -> str:
    """Return lowercase 64-character SHA-256 hex digest of an opaque refresh token."""
    if not isinstance(raw_token, str) or not raw_token.strip():
        raise AuthenticationError(
            "Refresh token is missing or invalid.",
            code="INVALID_REFRESH_TOKEN",
        )
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_refresh_token() -> tuple[str, str]:
    """Generate ``(raw_cookie_token, sha256_db_hash)`` for a rotating refresh cookie."""
    raw_token = secrets.token_urlsafe(_REFRESH_TOKEN_BYTES)
    return raw_token, hash_refresh_token(raw_token)
