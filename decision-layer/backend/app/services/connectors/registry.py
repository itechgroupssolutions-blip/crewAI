"""Registry of available external data-source adapters."""

from __future__ import annotations

import threading


class ConnectorRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, object] = {}
        self._lock = threading.Lock()

    def register(self, adapter) -> None:
        with self._lock:
            self._adapters[adapter.kind] = adapter

    def get(self, kind: str):
        with self._lock:
            adapter = self._adapters.get(kind)
        if adapter is None:
            raise KeyError(kind)
        return adapter

    def list(self):
        with self._lock:
            return list(self._adapters.values())

    def kinds(self) -> list[str]:
        with self._lock:
            return list(self._adapters.keys())


def default_registry() -> ConnectorRegistry:
    from app.services.connectors.http_adapter import HttpConnector
    from app.services.connectors.postgres_adapter import PostgresConnector

    registry = ConnectorRegistry()
    registry.register(HttpConnector())
    registry.register(PostgresConnector())
    return registry
