"""Evidence endpoints: append raw evidence, list it, read the verification gate.

Roles:
- POST /api/evidence: admin, analyst (append-only; never rewritable)
- GET  /api/evidence: any company member (read-only)
- GET  /api/verification-gate/{case_id}: any company member (advisory gate)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_company_context, get_current_user
from app.db.models import EvidenceItem, Profile
from app.db.session import get_db
from app.services.evidence import (
    EVIDENCE_CATEGORIES,
    create_evidence,
    list_evidence,
    serialize_evidence,
)
from app.services.verification_gate import gate_for_case

router = APIRouter(prefix="/api", tags=["evidence"])


class EvidenceCreate(BaseModel):
    finding_key: str = Field(min_length=1, max_length=512)
    claim: str = Field(min_length=1, max_length=4000)
    category: str = Field(pattern="^(supporting|contradicting|missing_evidence)$")
    case_id: str | None = None
    source_records: list[dict] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=4000)


class EvidenceItemOut(BaseModel):
    id: str
    company_id: str
    case_id: str | None
    finding_key: str
    claim: str
    category: str
    source_records: list[dict]
    note: str | None
    created_by: str
    created_at: str | None


def _to_out(rec: EvidenceItem) -> EvidenceItemOut:
    s = serialize_evidence(rec)
    return EvidenceItemOut(
        id=s["id"], company_id=s["company_id"], case_id=s["case_id"],
        finding_key=s["finding_key"], claim=s["claim"], category=s["category"],
        source_records=s["source_records"], note=s["note"],
        created_by=s["created_by"], created_at=s["created_at"],
    )


@router.post("/evidence", status_code=201)
async def append_evidence(
    body: EvidenceCreate,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = get_company_context(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Evidence append requires role: admin or analyst")

    case_id = None
    if body.case_id:
        try:
            case_id = uuid.UUID(body.case_id)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
        from app.db.models import Case
        case = db.get(Case, case_id)
        if case is None or str(case.company_id) != str(ctx.company.id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case not found")

    if body.category not in EVIDENCE_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Unknown category: {body.category}")

    try:
        rec = create_evidence(
            db,
            company_id=ctx.company.id,
            case_id=case_id,
            finding_key=body.finding_key,
            claim=body.claim,
            category=body.category,
            source_records=body.source_records,
            note=body.note,
            created_by=current_user.id,
        )
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    db.commit()
    db.refresh(rec)
    return _to_out(rec)


@router.get("/evidence")
async def list_evidence_endpoint(
    company_id: str = Query(...),
    case_id: str | None = Query(None),
    finding_key: str | None = Query(None),
    limit: int = Query(100, ge=1, le=200),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = get_company_context(company_id, current_user, db)
    cid = None
    if case_id:
        try:
            cid = uuid.UUID(case_id)
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
    rows = list_evidence(db, company_id=ctx.company.id, case_id=cid,
                         finding_key=finding_key, limit=limit)
    return [_to_out(r) for r in rows]


@router.get("/verification-gate/{case_id_path}")
async def verification_gate(
    case_id_path: str,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = get_company_context(company_id, current_user, db)
    try:
        cid = uuid.UUID(case_id_path)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
    # Isolation: the case must belong to this company
    from app.db.models import Case
    case = db.get(Case, cid)
    if case is None or str(case.company_id) != str(ctx.company.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case not found")
    return gate_for_case(db, ctx.company.id, cid)
