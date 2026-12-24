"""Centralized FastAPI exception handlers returning secret-free error envelopes."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from marketpilot.core.errors import MarketPilotError
from marketpilot.core.logging import get_correlation_id

logger = logging.getLogger("marketpilot.api.errors")


def _envelope(
    *,
    code: str,
    message: str,
    details: dict[str, object] | None = None,
) -> dict[str, object]:
    return {
        "error": {
            "code": code,
            "message": message,
            "correlation_id": get_correlation_id(),
            "details": details or {},
        }
    }


def register_error_handlers(app: FastAPI) -> None:
    """Register safe JSON envelope handlers for domain, validation, HTTP, and 500 errors."""

    @app.exception_handler(MarketPilotError)
    async def handle_marketpilot_error(_request: Request, exc: MarketPilotError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.to_envelope(correlation_id=get_correlation_id()),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Exclude raw input values so passwords/tokens in malformed payloads never echo back.
        safe_errors = [
            {
                "loc": list(err.get("loc", ())),
                "type": err.get("type", "validation_error"),
                "msg": err.get("msg", "Invalid input."),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_envelope(
                code="VALIDATION_FAILED",
                message="Request validation failed.",
                details={"errors": safe_errors},
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        _request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        code_map = {
            401: "UNAUTHENTICATED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            429: "RATE_LIMITED",
        }
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(
                code=code_map.get(exc.status_code, "HTTP_ERROR"),
                message=str(exc.detail) if exc.detail else "Request failed.",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled API exception", extra={"error_type": type(exc).__name__})
        return JSONResponse(
            status_code=500,
            content=_envelope(
                code="INTERNAL_ERROR",
                message="An unexpected internal error occurred.",
            ),
        )
