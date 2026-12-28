"""External database (Postgres-compatible) data source adapter.

Read-only, single bounded query (SELECT) against a user-named table with
a row cap. The DSN is never stored in the database or the config — the config
names an environment variable whose value the adapter reads at fetch time.

Safety properties:
  - credentials only from an env reference; never logged
  - table/column names validated as identifiers (no arbitrary SQL)
  - row cap enforced; the query is read-only (SELECT)
  - empty-result is a valid outcome, not an error
"""

from __future__ import annotations

import hashlib
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.services.connectors.base import (
    ConnectorError,
    ConnectorResult,
    clamp_int,
    require_fields,
    validate_identifier,
)

_MAX_ROWS_LIMIT = 1_000


class PostgresConnector:
    kind = "postgres"
    capabilities = "read-only"

    def validate(self, config: dict) -> dict:
        if not isinstance(config, dict):
            raise ConnectorError("config must be an object")
        require_fields(config, ["dsn_ref", "table"])
        dsn_ref = config.get("dsn_ref")
        if not isinstance(dsn_ref, str) or not all(
            c.isalnum() or c in "_" for c in dsn_ref
        ) or not dsn_ref[0].isalpha():
            raise ConnectorError("dsn_ref must be a valid environment variable name")
        table = validate_identifier(config.get("table"), "table")
        columns = config.get("columns") or None
        if columns is not None:
            if not isinstance(columns, list) or not columns:
                raise ConnectorError("columns must be a non-empty list when provided")
            columns = [validate_identifier(str(c), "column") for c in columns]
        limit = clamp_int(config.get("limit", 100), "limit", 100, 1, _MAX_ROWS_LIMIT)
        return {
            "dsn_ref": dsn_ref,
            "table": table,
            "columns": columns,
            "limit": limit,
        }

    def _resolve_dsn(self, dsn_ref: str) -> str:
        dsn = os.environ.get(dsn_ref)
        if not dsn:
            raise ConnectorError(f"Environment variable {dsn_ref!r} is not set")
        if "://" not in dsn:
            raise ConnectorError("Resolved DSN does not look like a connection string")
        return dsn

    def fetch(self, config: dict) -> ConnectorResult:
        cfg = self.validate(config)
        dsn = self._resolve_dsn(cfg["dsn_ref"])
        table, columns, limit = cfg["table"], cfg["columns"], cfg["limit"]

        col_list = ", ".join(columns) if columns else "*"
        # Table and column names are validated identifiers; limit is clamped to a
        # positive int; both are SQL-injection-safe. DSN never logged.
        query = f'SELECT {col_list} FROM "{table}" LIMIT {limit}'  # noqa: S608

        engine: Engine | None = None
        try:
            engine = create_engine(dsn, pool_pre_ping=True)
            with engine.connect() as conn:
                result = conn.execute(text(query))
                header = [str(k) for k in result.keys()]
                rows = [["" if v is None else str(v) for v in row] for row in result.all()]
        except SQLAlchemyError as exc:
            raise ConnectorError(f"Connector query failed: {exc}") from exc
        finally:
            if engine is not None:
                engine.dispose()

        size = sum(len(",".join(str(v) for v in row)) for row in rows)
        sha256 = hashlib.sha256("\n".join(",".join(row) for row in rows).encode("utf-8")).hexdigest()

        return ConnectorResult(
            header=header,
            rows=rows,
            file_format="postgres",
            size_bytes=size,
            sha256=sha256,
            source_kind=self.kind,
            meta={"table": table, "rows": len(rows), "limit": limit},
        )
