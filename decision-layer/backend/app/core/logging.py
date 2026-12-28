"""Structured JSON logging.

Stdlib only (no new dependency). Every log line is a single JSON object with
a UTC timestamp, level and optional request id. Callers never pass secrets.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

_REDACTED = "[REDACTED]"

_SENSITIVE_KEYS = {
    "password", "pass", "secret", "token", "authorization",
    "api_key", "apikey", "cookie", "database_url",
}


def _redact(value):
    if isinstance(value, dict):
        return {k: (_REDACTED if k.lower() in _SENSITIVE_KEYS else _redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "company_id", "event"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        exc = record.exc_info
        if exc and exc[1] is not None:
            payload["error"] = f"{type(exc[1]).__name__}: {exc[1]}"
        elif getattr(record, "error", None) is not None:
            payload["error"] = str(record.error)
        extra_payload = getattr(record, "extra_payload", None)
        if extra_payload is not None:
            extra = _redact(extra_payload)
            if isinstance(extra, dict):
                payload.update(extra)
        return json.dumps(_redact(payload))


def setup_logging(level: str = "INFO") -> None:
    """Configure root logging to JSON to stdout (idempotent)."""
    root = logging.getLogger()
    if getattr(root, "_json_configured", False):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.setLevel(level.upper())
    root.handlers = [handler]
    root._json_configured = True


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
