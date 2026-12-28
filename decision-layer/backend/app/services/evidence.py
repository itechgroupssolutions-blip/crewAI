"""Evidence management (Phase 5).

A finding carries the evidence supporting it. Evidence records are append-only,
company-scoped, and carry the finding fingerprint they support so investigations,
risk assessments and verifications can be traced back to the exact records.

The fingerprint is the canonical link between a finding (as produced by the
revenue assurance rules) and everything that follows it: investigation reports,
risk assessments, verification results and evidence items.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EvidenceItem
from app.services.financial.money import parse_money

EVIDENCE_CATEGORIES = ("supporting", "contradicting", "missing_evidence")


def finding_fingerprint(finding: dict[str, Any]) -> str:
    """Canonical key for a finding. Deterministic: rule + currency + sorted record ids."""
    rule = str(finding.get("rule") or "unknown")
    currency = str(finding.get("currency") or "unknown")
    record_ids: list[str] = []
    for rec in finding.get("source_records") or []:
        if isinstance(rec, dict):
            rid = rec.get("id")
            if rid:
                record_ids.append(f"{rec.get('type', 'record')}:{rid}")
    record_ids = sorted(set(record_ids))
    canonical = f"{rule}|{currency}|{','.join(record_ids)}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]


def summary_of_finding(finding: dict[str, Any]) -> str:
    """Human-readable stable label for a finding (never per-run random)."""
    rule = finding.get("rule", "unknown")
    return f"{rule}:{finding_fingerprint(finding)}"


def create_evidence(
    db: Session,
    *,
    company_id: uuid.UUID,
    case_id: uuid.UUID | None,
    finding_key: str,
    claim: str,
    category: str,
    source_records: list[dict] | None = None,
    note: str | None = None,
    created_by: uuid.UUID,
) -> EvidenceItem:
    if category not in EVIDENCE_CATEGORIES:
        raise ValueError(f"Unknown evidence category: {category!r}")
    if not claim or not claim.strip():
        raise ValueError("claim is required")
    rec = EvidenceItem(
        id=uuid.uuid4(),
        company_id=company_id,
        case_id=case_id,
        finding_key=finding_key.strip()[:512],
        claim=claim.strip(),
        category=category,
        source_records_json=json.dumps(source_records or []),
        note=(note.strip() if note else None),
        created_by=created_by,
        created_at=datetime.now(),
    )
    db.add(rec)
    db.flush()
    return rec


def list_evidence(
    db: Session,
    *,
    company_id: uuid.UUID,
    case_id: uuid.UUID | None = None,
    finding_key: str | None = None,
    limit: int = 100,
) -> list[EvidenceItem]:
    stmt = select(EvidenceItem).where(EvidenceItem.company_id == company_id)
    if case_id is not None:
        stmt = stmt.where(EvidenceItem.case_id == case_id)
    if finding_key:
        stmt = stmt.where(EvidenceItem.finding_key == finding_key)
    stmt = stmt.order_by(EvidenceItem.created_at.desc()).limit(limit)
    return list(db.execute(stmt).scalars().all())


def evidence_for_finding(db: Session, company_id: uuid.UUID, finding: dict[str, Any],
                         case_id: uuid.UUID | None = None) -> list[EvidenceItem]:
    """Evidence items linked to this specific finding (by fingerprint)."""
    return list_evidence(
        db, company_id=company_id, case_id=case_id, finding_key=finding_fingerprint(finding)
    )


def serialize_evidence(rec: EvidenceItem) -> dict[str, Any]:
    return {
        "id": str(rec.id),
        "company_id": str(rec.company_id),
        "case_id": str(rec.case_id) if rec.case_id else None,
        "finding_key": rec.finding_key,
        "claim": rec.claim,
        "category": rec.category,
        "source_records": json.loads(rec.source_records_json or "[]"),
        "note": rec.note,
        "created_by": str(rec.created_by),
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
    }


def safe_float_of(amount) -> float:
    """Helper for risk scoring — display only, never for arithmetic."""
    from app.services.financial.money import MoneyError

    try:
        return float(parse_money(str(amount)))
    except (MoneyError, ValueError, TypeError):
        return 0.0
