"""Shared connector primitives."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

MAX_BYTES_DEFAULT = 10 * 1024 * 1024
MAX_BYTES_LIMIT = 50 * 1024 * 1024
MAX_TIMEOUT_DEFAULT = 10
MAX_TIMEOUT_LIMIT = 60
MAX_ROWS = 5_000


class ConnectorError(ValueError):
    """Raised when a connector config is invalid — never a crash."""


@dataclass
class ConnectorResult:
    """Normalized output of a connector fetch."""

    header: list[str]
    rows: list[list[str]]
    file_format: str
    size_bytes: int
    sha256: str
    source_kind: str
    meta: dict = field(default_factory=dict)

    def canonical(self) -> str:
        """Deterministic serialization of the parsed dataset."""
        parts = [",".join(self.header)]
        parts.extend(",".join(("" if cell is None else str(cell)) for cell in row) for row in self.rows)
        return "\n".join(parts)

    def hash_of_rows(self) -> str:
        return hashlib.sha256(self.canonical().encode("utf-8")).hexdigest()


def require_fields(config: dict, keys: list[str]) -> None:
    missing = [k for k in keys if k not in config or config.get(k) is None or config.get(k) == ""]
    if missing:
        raise ConnectorError(f"Missing required config: {', '.join(missing)}")


def validate_identifier(name: str, what: str = "identifier") -> str:
    """Identifier used in SQL — alphanumeric + underscore only."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ConnectorError(f"Invalid {what}: {name!r} — must match [A-Za-z_][A-Za-z0-9_]*")
    return name


def validate_url(url: str, allow_http: bool = False) -> str:
    """Validate an external URL — scheme allowlist + no embedded credentials."""
    if not isinstance(url, str) or not url.strip():
        raise ConnectorError("url is required")
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("https", *({"http"} if allow_http else set())):
        raise ConnectorError("url must use https (or http when explicitly enabled)")
    if not parts.hostname:
        raise ConnectorError("url must include a host")
    if parts.username or parts.password:
        raise ConnectorError("url must not embed credentials — use env references instead")
    if parts.fragment:
        raise ConnectorError("url must not contain a fragment")
    return url


def clamp_int(value: int, name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError) as exc:
        raise ConnectorError(f"{name} must be an integer") from exc
    if not (minimum <= v <= maximum):
        raise ConnectorError(f"{name} must be between {minimum} and {maximum}")
    return v
