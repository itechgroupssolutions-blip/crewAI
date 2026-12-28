"""Consistent error envelope for the API.

Every failure returns {"detail": ...}. HTTPException subclasses pass through
unchanged. Any other exception is logged with the request id and returned as a
plain 500 — tracebacks never reach the client.
"""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.logging import get_logger

_logger = get_logger("decision_layer")


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    rid = getattr(request.state, "request_id", None)
    log = get_logger("decision_layer.errors")
    log.error(
        "unhandled exception",
        extra={"request_id": rid, "event": "unhandled_exception", "error": str(exc)},
    )
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})
