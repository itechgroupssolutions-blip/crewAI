"""Pluggable external data-source connectors.

Architecture: each connector is a small, self-contained adapter that:
  1. validates its config (never trusts arbitrary caller input),
  2. fetches data in one bounded call (scheme allowlist, timeouts, size caps,
     no blind redirects, credentials only from environment references),
  3. returns a normalized ConnectorResult (header, rows, sha256, meta).

Credentials are NEVER stored in the database or the config — the adapter
reads the DSN/token from an environment variable named by the config.
"""

from app.services.connectors.registry import default_registry

__all__ = ["default_registry"]
