"""FastAPI middleware: correlation IDs, safe structured request logs, and security headers."""

import logging
import re
import time
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from marketpilot.core.logging import reset_correlation_id, set_correlation_id

logger = logging.getLogger("marketpilot.api.request")
_CORR_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
CORRELATION_HEADER = "X-Correlation-Id"


class CorrelationAndSecurityMiddleware(BaseHTTPMiddleware):
    """Attach correlation IDs, emit safe JSON request logs, and apply security headers."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get(CORRELATION_HEADER, "").strip()
        correlation_id = incoming if _CORR_ID_RE.fullmatch(incoming) else f"req_{uuid4().hex}"
        token = set_correlation_id(correlation_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            logger.info(
                "HTTP request handled",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "duration_ms": duration_ms,
                },
            )
            reset_correlation_id(token)

        response.headers[CORRELATION_HEADER] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response
