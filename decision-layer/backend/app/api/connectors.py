"""External data-source connectors.

List available adapters and dry-run a fetch against one (bounded, read-only,
company-scoped). This layer is intentionally separate from the file-upload
flow: files remain the primary source; connectors are for external systems.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.api.deps import CompanyContext, get_company_context, get_current_user
from app.core.rate_limit import check_limit
from app.db.models import Profile
from app.db.session import get_db
from app.services.connectors.base import ConnectorError
from app.services.connectors.registry import default_registry

router = APIRouter(prefix="/connectors", tags=["connectors"])

_MAX_CONFIG_BYTES = 4096


class ConnectorTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    config: dict[str, Any] = Field(..., description="Adapter config (JSON object)")


def _ctx(company_id: str, current_user: Profile, db: Session) -> CompanyContext:
    return get_company_context(company_id, current_user, db)


@router.get("")
async def list_connectors(
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ctx(company_id, current_user, db)
    registry = default_registry()
    return [
        {
            "kind": adapter.kind,
            "capabilities": getattr(adapter, "capabilities", ""),
        }
        for adapter in registry.list()
    ]


@router.post("/{kind}/test")
async def test_connector(
    kind: str,
    payload: ConnectorTestRequest,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Dry-run: validate + fetch a connector. Nothing is persisted."""
    ctx = _ctx(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Requires role: admin or analyst")

    # 5 fetches per company per minute — bounded and cheap on the DB.
    check_limit("connector_test", f"company:{ctx.company.id}", 5, 60)

    registry = default_registry()
    try:
        adapter = registry.get(kind)
    except KeyError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail=f"Unknown connector kind: {kind}") from exc

    import json

    try:
        size = len(json.dumps(payload.config).encode("utf-8"))
    except Exception as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Config is not serializable") from exc
    if size > _MAX_CONFIG_BYTES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Config is too large")

    try:
        result = adapter.fetch(payload.config)
    except ConnectorError as exc:
        return {"ok": False, "kind": kind, "rows": 0, "detail": str(exc), "ts": datetime.now().isoformat()}
    except Exception:  # noqa: BLE001 - intentional catch-all so fetches can't 500
        return {
            "ok": False, "kind": kind, "rows": 0,
            "detail": "Connector fetch failed", "ts": datetime.now().isoformat(),
        }

    return {
        "ok": True,
        "kind": kind,
        "format": result.file_format,
        "rows": len(result.rows),
        "columns": len(result.header),
        "size_bytes": result.size_bytes,
        "sha256": result.sha256,
        "meta": result.meta,
        "ts": datetime.now().isoformat(),
    }
