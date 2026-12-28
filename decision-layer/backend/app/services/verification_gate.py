"""The verification gate (Phase 5).

A gate is a human-facing readiness signal for a case: how many findings carry
verified, with-limitations, additional-evidence, rejected and unable-to-verify
verdicts. It NEVER approves anything - a passing gate is a signal for a human
to review, not a decision.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import EvidenceItem, VerificationResult

GATE_PASS = "passed"  # noqa: S105 - gate labels, not passwords
GATE_FAILED = "failed"
GATE_INSUFFICIENT = "insufficient_evidence"

VERDICT_VERIFIED = "verified"
VERDICT_VERIFIED_WITH_LIMITATIONS = "verified_with_limitations"
VERDICT_REQUIRES_ADDITIONAL_EVIDENCE = "requires_additional_evidence"
VERDICT_REJECTED = "rejected"
VERDICT_UNABLE_TO_VERIFY = "unable_to_verify"


def gate_for_case(db: Session, company_id: uuid.UUID, case_id: uuid.UUID) -> dict:
    rows = db.execute(
        select(VerificationResult)
        .where(VerificationResult.company_id == company_id,
               VerificationResult.case_id == case_id)
        .order_by(VerificationResult.created_at.asc())
    ).scalars().all()

    by_verdict: dict[str, int] = {}
    for r in rows:
        by_verdict[r.verdict] = by_verdict.get(r.verdict, 0) + 1

    evidence_count = db.execute(
        select(EvidenceItem).where(
            EvidenceItem.company_id == company_id, EvidenceItem.case_id == case_id
        )
    ).scalars().all()

    total = len(rows)
    verified = by_verdict.get(VERDICT_VERIFIED, 0)
    limitations = by_verdict.get(VERDICT_VERIFIED_WITH_LIMITATIONS, 0)
    additional = by_verdict.get(VERDICT_REQUIRES_ADDITIONAL_EVIDENCE, 0)
    rejected = by_verdict.get(VERDICT_REJECTED, 0)
    unverifiable = by_verdict.get(VERDICT_UNABLE_TO_VERIFY, 0)

    if total == 0:
        gate = GATE_INSUFFICIENT
        summary = "No findings have been verified yet — nothing is ready for review."
    elif rejected > 0 or unverifiable > 0:
        gate = GATE_FAILED
        summary = f"{rejected} rejected, {unverifiable} unable to verify — do NOT treat as ready."
    elif additional > 0:
        gate = GATE_INSUFFICIENT
        summary = f"{additional} finding(s) require additional evidence — not ready for review."
    elif verified + limitations == total and verified + limitations > 0:
        gate = GATE_PASS
        summary = f"{verified} verified, {limitations} with limitations — findings are ready for human review."
    else:
        gate = GATE_INSUFFICIENT
        summary = "Gate not ready."

    return {
        "gate": gate,
        "total_findings": total,
        "verified": verified,
        "verified_with_limitations": limitations,
        "requires_additional_evidence": additional,
        "rejected": rejected,
        "unable_to_verify": unverifiable,
        "evidence_items": len(evidence_count),
        "summary": summary,
        "note": "The gate is advisory for human review — it never approves anything.",
    }


def gate_for_company(db: Session, company_id: uuid.UUID) -> dict:
    rows = db.execute(
        select(VerificationResult).where(VerificationResult.company_id == company_id)
    ).scalars().all()
    case_ids_seen: dict[str, int] = {}
    for r in rows:
        case_ids_seen[str(r.case_id)] = case_ids_seen.get(str(r.case_id), 0) + 1
    return {
        "company_id": str(company_id),
        "total_results": len(rows),
        "cases_with_results": len(case_ids_seen),
        "cases": [{"case_id": cid, "results": n} for cid, n in sorted(case_ids_seen.items())],
    }
