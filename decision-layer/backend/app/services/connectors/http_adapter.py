"""External HTTP/REST data source adapter.

Fetches a remote (or allowlisted local) resource and returns raw bytes parsed
as CSV/XLSX. Safety properties:
  - https URLs only by default (http only with explicit opt-in config)
  - redirects are NOT followed (no blind follow to arbitrary hosts)
  - timeouts and a hard size cap (streaming read)
  - no credentials embedded in the URL; bearer token read from an env ref
  - at most one request per fetch — never retry-storming
  - Content-type sanity-checked; never logs response bodies
"""

from __future__ import annotations

import hashlib
import os

from app.services.connectors.base import (
    MAX_BYTES_DEFAULT,
    MAX_BYTES_LIMIT,
    MAX_TIMEOUT_DEFAULT,
    MAX_TIMEOUT_LIMIT,
    ConnectorError,
    ConnectorResult,
    clamp_int,
    require_fields,
    validate_url,
)
from app.services.data_intelligence.ingest import IngestedData, parse_upload

_DEFAULT_TIMEOUT = MAX_TIMEOUT_DEFAULT
_MAX_BYTES_INT = 1024


class HttpConnector:
    kind = "http_rest"
    capabilities = "csv|xlsx"

    def validate(self, config: dict) -> dict:
        if not isinstance(config, dict):
            raise ConnectorError("config must be an object")
        require_fields(config, ["url"])
        allow_http = bool(config.get("allow_insecure_http", False))
        url = validate_url(config.get("url"), allow_http=allow_http)
        timeout = clamp_int(
            config.get("timeout_seconds", _DEFAULT_TIMEOUT), "timeout_seconds", _DEFAULT_TIMEOUT, 1, MAX_TIMEOUT_LIMIT
        )
        max_bytes = clamp_int(
            config.get("max_bytes", MAX_BYTES_DEFAULT), "max_bytes", MAX_BYTES_DEFAULT, _MAX_BYTES_INT, MAX_BYTES_LIMIT
        )

        auth_ref = config.get("bearer_token_env") or None
        headers = config.get("headers") or {}
        if not isinstance(headers, dict):
            raise ConnectorError("headers must be an object")
        # Only allow safe request headers through — never Authorization or Host.
        blocked = {"authorization", "host", "cookie", "proxy-authorization"}
        safe_headers = {str(k).lower(): str(v) for k, v in headers.items() if str(k).lower() not in blocked}

        return {
            "url": url,
            "timeout_seconds": timeout,
            "max_bytes": max_bytes,
            "allow_http": allow_http,
            "headers": safe_headers,
            "bearer_token_env": auth_ref,
        }

    def fetch(self, config: dict) -> ConnectorResult:
        import httpx

        cfg = self.validate(config)

        headers = dict(cfg["headers"])
        if cfg.get("bearer_token_env"):
            token = os.environ.get(cfg["bearer_token_env"])
            if not token:
                raise ConnectorError("Configured bearer_token_env not set in the environment")
            headers["Authorization"] = f"Bearer {token}"

        try:
            with httpx.stream(
                "GET",
                cfg["url"],
                headers=headers,
                timeout=cfg["timeout_seconds"],
                follow_redirects=False,
            ) as resp:
                if resp.status_code >= 400:
                    raise ConnectorError(f"Connector returned HTTP {resp.status_code}")
                chunks: list[bytes] = []
                total = 0
                for chunk in resp.iter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > cfg["max_bytes"]:
                        raise ConnectorError("Response exceeded the max_bytes cap")
                    chunks.append(chunk)
                content_type = resp.headers.get("content-type", "")
        except httpx.HTTPError as exc:
            raise ConnectorError(f"Connector request failed: {exc}") from exc

        raw = b"".join(chunks)
        sha256 = hashlib.sha256(raw).hexdigest()

        # Reuse the existing strict parsers: explicit hint, then content-type, else CSV.
        hint = config.get("file_type")
        if isinstance(hint, str) and hint.lower() in ("csv", "xlsx"):
            filename = f"source.{hint.lower()}"
        else:
            detected = mod_type(content_type)
            filename = f"source.{detected}" if detected else "source.csv"

        try:
            parsed: IngestedData = parse_upload(filename, raw)
        except Exception as exc:
            raise ConnectorError(f"Response could not be parsed: {exc}") from exc

        return ConnectorResult(
            header=parsed.header,
            rows=parsed.rows,
            file_format=parsed.file_format,
            size_bytes=len(raw),
            sha256=sha256,
            source_kind=self.kind,
            meta={"url": cfg["url"], "rows": parsed.rows_total, "ragged_rows": parsed.ragged_rows},
        )


def mod_type(content_type: str) -> str | None:
    ct = content_type.lower().split(";", 1)[0].strip()
    if ct in ("text/csv", "application/vnd.ms-excel", "text/csv;charset=utf-8"):
        return "csv"
    if "spreadsheetml" in ct or "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in ct:
        return "xlsx"
    return None
