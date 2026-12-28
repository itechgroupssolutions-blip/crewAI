"""HTTP security middleware: request id + security headers.

Request id: propagated from the caller if it looks like a UUID or a short,
URL-safe token; otherwise generated. It is logged and returned to the caller.
Security headers: a conservative stance for a JSON API — frame-ancestors deny,
nosniff, referrer policy, restrictive permissions policy, HSTS (prod HTTPS).
"""

from __future__ import annotations

import re
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def _sanitize_request_id(value: str | None) -> str:
    if value and _ID_RE.match(value):
        return value
    return str(uuid.uuid4())


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        rid = _sanitize_request_id(request.headers.get("x-request-id"))
        request.state.request_id = rid
        started = time.time()
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Response-Time"] = f"{(time.time() - started) * 1000:.1f}ms"
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        if request.url.scheme == "https":
            response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
        if not response.headers.get("Content-Security-Policy"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            )
        return response
