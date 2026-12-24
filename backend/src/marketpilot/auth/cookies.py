"""HttpOnly refresh cookie helpers and strict Origin/Referer CSRF validation."""

from urllib.parse import urlsplit

from fastapi import Response

from marketpilot.core.config import Settings
from marketpilot.core.errors import AuthorizationError

REFRESH_COOKIE_NAME = "mp_refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def set_refresh_cookie(
    response: Response,
    *,
    raw_token: str,
    settings: Settings,
) -> None:
    """Attach the rotating opaque refresh token strictly as an HttpOnly cookie."""
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.refresh_token_expire_days * 86400,
        path=REFRESH_COOKIE_PATH,
        domain=settings.cookie_domain,
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.cookie_samesite,
    )


def clear_refresh_cookie(response: Response, *, settings: Settings) -> None:
    """Expire and remove the refresh token cookie using identical scope attributes."""
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        domain=settings.cookie_domain,
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.cookie_samesite,
    )


def _extract_origin(header_value: str) -> str | None:
    cleaned = header_value.strip()
    if not cleaned or cleaned.lower() == "null":
        return None
    try:
        parsed = urlsplit(cleaned)
    except ValueError:
        return None
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def validate_csrf_origin(
    *,
    origin: str | None,
    referer: str | None,
    allowed_origins: tuple[str, ...],
) -> None:
    """Fail-closed CSRF origin verification for cookie-authenticated endpoints."""
    normalized_allowlist = {
        extracted
        for item in allowed_origins
        if (extracted := _extract_origin(item)) is not None
    }
    if not normalized_allowlist:
        raise AuthorizationError(
            "Cross-site request protection allowlist is empty.",
            code="CSRF_ORIGIN_REJECTED",
        )

    candidate: str | None = None
    if origin is not None:
        candidate = _extract_origin(origin)
        if candidate is None:
            raise AuthorizationError(
                "Invalid Origin header for cookie-authenticated request.",
                code="CSRF_ORIGIN_REJECTED",
            )
    elif referer is not None:
        candidate = _extract_origin(referer)
        if candidate is None:
            raise AuthorizationError(
                "Invalid Referer header for cookie-authenticated request.",
                code="CSRF_ORIGIN_REJECTED",
            )
    else:
        raise AuthorizationError(
            "Origin or Referer header is required for cookie-authenticated requests.",
            code="CSRF_ORIGIN_MISSING",
        )

    if candidate not in normalized_allowlist:
        raise AuthorizationError(
            "Cross-site request origin is not permitted.",
            code="CSRF_ORIGIN_REJECTED",
        )
