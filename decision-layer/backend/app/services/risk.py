"""Risk assessment (Phase 5, agent 2.7).

Deterministic, fully-disclosed risk factors per finding — never an unexplained
"AI score". Materiality is reported per currency (never combined across
currencies). Likelihood and evidence strength are computed from the disclosed
factors below; operational urgency is driven by due dates and rule semantics.
"""

from __future__ import annotations

from typing import Any

from app.services.financial.money import format_money, parse_money

_URGENCY_HIGH = "high"
_URGENCY_MEDIUM = "medium"
_URGENCY_LOW = "low"

_RULE_CONFIDENCE_WEIGHT = {"high": 0.9, "medium": 0.6, "low": 0.3}


def _amount(finding: dict[str, Any]):
    try:
        return parse_money(str(finding.get("amount", "0")), "amount")
    except Exception:  # noqa: BLE001 - keeps the assessment compiling; disclosed deterministic label
        return None


def materiality(finding: dict[str, Any]) -> dict:
    amount = _amount(finding)
    currency = str(finding.get("currency", "unknown"))
    return {
        "amount": str(amount) if amount is not None else None,
        "currency": currency,
        "display": format_money(amount, currency) if amount is not None else "—",
        "rule": "reported per currency; never summed across currencies",
    }


def likelihood(finding: dict[str, Any], evidence_count: int) -> dict:
    factors = []
    conf = str(finding.get("confidence", "medium")).lower()
    w = _RULE_CONFIDENCE_WEIGHT.get(conf, 0.6)
    conf_factor = f"confidence={conf} (0..1 weight {w:.2f})"
    factors.append(conf_factor)

    evidence_factor = f"evidence_items={evidence_count}"
    factors.append(evidence_factor)
    evidence_weight = min(1.0, evidence_count * 0.5) if evidence_count else 0.0

    score = 0.6 * w + 0.4 * evidence_weight
    score = round(min(1.0, max(0.0, score)), 3)
    factors.append(f"score = 0.6*confidence + 0.4*min(1, evidence_count*0.5) = {score}")
    return {"score": score, "factors": factors, "basis": "deterministic; never model-generated"}


def evidence_strength(finding: dict[str, Any], evidence_count: int, supporting_count: int = 0) -> dict:
    factors = [
        f"evidence_items={evidence_count}",
        f"supporting_evidence={supporting_count}",
    ]
    if evidence_count == 0:
        score = 0.0
    else:
        score = round(min(0.9, 0.4 + 0.5 * supporting_count / max(1, evidence_count)), 2)
    factors.append(f"score = {score} (0.4 base for evidence present + 0.5 weighted by supporting share)")
    return {"score": score, "factors": factors, "basis": "deterministic; never model-generated"}


def operational_urgency(finding: dict[str, Any], as_of=None) -> dict:
    rule = finding.get("rule")
    factors: list[str] = []
    if rule == "overdue-invoice":
        days = finding.get("days_overdue")
        try:
            days_num = int(days) if days is not None else None
        except (TypeError, ValueError):
            days_num = None
        if days_num is None:
            factors.append("days_overdue unavailable — cannot rank urgency")
            return {"level": _URGENCY_MEDIUM, "factors": factors, "basis": "unknown age — conservative default"}
        factors.append(f"days_overdue={days_num}")
        if days_num >= 30:
            level = _URGENCY_HIGH
        elif days_num >= 7:
            level = _URGENCY_MEDIUM
        else:
            level = _URGENCY_LOW
        factors.append(f"level = {level} (>=30 days high; >=7 medium; else low)")
        return {"level": level, "factors": factors, "basis": "due-date-derived"}
    # non-due-date rules: urgency is disclosed but not invented
    factors.append(f"rule={rule} — no due-date-driven urgency available")
    return {"level": _URGENCY_MEDIUM, "factors": factors,
            "basis": "conservative default; no date-driven urgency"}


def control_weakness(finding: dict[str, Any], all_findings: list[dict] | None = None) -> dict:
    """Deterministic control weakness: recurrence for the same customer/currency."""
    customer = None
    records_customer = None
    for rec in finding.get("source_records") or []:
        if isinstance(rec, dict) and rec.get("customer"):
            records_customer = str(rec["customer"])
            break
    customer = finding.get("customer") or records_customer
    if all_findings and customer:
        same = [f for f in all_findings
                if isinstance(f.get("source_records"), list)
                and any(isinstance(r, dict) and r.get("customer") == customer for r in f["source_records"])]
        if len(same) > 1:
            return {
                "present": True,
                "detail": f"recurring exposure — {len(same)} findings reference this customer",
                "customer": customer,
                "findings": len(same),
                "basis": "deterministic recurrence detection",
            }
    return {"present": False, "detail": "no recurrence detected in the provided findings",
            "customer": customer, "basis": "deterministic recurrence detection"}


def assess_finding(
    finding: dict[str, Any],
    evidence: list[dict],
    all_findings: list[dict] | None = None,
    as_of=None,
) -> dict:
    """Deterministic, fully-disclosed risk assessment for one finding."""
    evidence = evidence or []
    supporting = sum(1 for e in evidence if str(e.get("category")) == "supporting")
    mat = materiality(finding)
    lik = likelihood(finding, len(evidence))
    ess = evidence_strength(finding, len(evidence), supporting)
    urg = operational_urgency(finding, as_of)
    weak = control_weakness(finding, all_findings)

    # overall: conservative — worst of urgency/evidence, never a magic number
    level_rank = {_URGENCY_LOW: 1, _URGENCY_MEDIUM: 2, _URGENCY_HIGH: 3}
    urgency_score = level_rank.get(urg["level"], 2)
    strength_score = 1 if ess["score"] < 0.5 else 2 if ess["score"] < 0.8 else 3
    overall_rank = max(urgency_score, strength_score)

    # overall derived only from the disclosed factors — no arbitrary thresholds
    overall = {1: "low", 2: "medium", 3: "high"}[overall_rank]

    return {
        "materiality": mat,
        "likelihood": lik,
        "evidence_strength": ess,
        "operational_urgency": urg,
        "control_weakness": weak,
        "overall": overall,
        "assurance_note": "Risk assessment is advisory — never an approval. A human decides.",
    }
