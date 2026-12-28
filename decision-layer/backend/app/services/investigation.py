"""Deterministic root-cause investigation (Phase 5, agent 2.5).

The investigation agent takes one or more findings (as produced by the
revenue assurance rules) plus the evidence list (evidence.list gateway
tool) and produces a deterministic report:

- confirmed facts: only what the finding itself states (amount, rule, currency,
  records) — nothing invented
- supported interpretations: deterministic statements derived from the data
- unverified hypotheses: plausible causes explicitly labelled unverified —
  never presented as facts, never quantitatively asserted
- missing information: what the finding cannot support without additional
  evidence (missing evidence, missing records)
- root causes: deterministic, rule-specific causes with their evidence

Every conclusion references its supporting records. Nothing here rewrites or
fabricates source data.
"""

from __future__ import annotations

from typing import Any

from app.services.financial.money import format_money

STATUS_INSUFFICIENT_EVIDENCE = "insufficient_evidence"
STATUS_READY_FOR_REVIEW = "ready_for_review"

_RULE_ROOT_CAUSES = {
    "overdue-invoice": [
        ("receivable past due without matching payment",
         "The invoice is past its due date and carries an outstanding balance with no payment matched."),
    ],
    "unauthorised-discount": [
        ("unapproved discount granted",
         "The invoice carries a discount with no recorded approval."),
    ],
    "delivered-vs-invoiced": [
        ("delivered work and invoicing diverge",
         "Delivered and invoiced values do not reconcile — the direction of divergence is stated in the finding."),
    ],
    "contractual-vs-actual-price": [
        ("actual price above contractual terms",
         "The delivered actual unit price exceeds the contractual unit price."),
    ],
}

_RULE_INTERPRETATIONS = {
    "overdue-invoice": (
        "Outstanding balance is past due; receivable risk is overdue rather than current."
    ),
    "unauthorised-discount": (
        "A discount reached the customer without recorded approval - revenue was given away."
    ),
    "delivered-vs-invoiced": (
        "Delivered value and invoiced value diverge for this customer - see the direction in the finding."
    ),
    "contractual-vs-actual-price": (
        "The invoiced price exceeds the contracted price for this delivery."
    ),
}

_RULE_HYPOTHESES = {
    "overdue-invoice": [
        "Delay may be linked to payment-terms configuration rather than customer dispute - "
        "unverified, requires additional evidence.",
    ],
    "unauthorised-discount": [
        "The discount may be a deliberate margin-protection decision - unverified, requires "
        "approval records.",
    ],
    "delivered-vs-invoiced": [
        "The divergence may trace to an unbilled approval rather than a genuine revenue gap - "
        "unverified, requires delivery/invoice records.",
    ],
    "contractual-vs-actual-price": [
        "The price increase may be contractually permitted - unverified, requires the contract terms.",
    ],
}


def _records_of(finding: dict[str, Any]) -> list[dict]:
    return [r for r in (finding.get("source_records") or []) if isinstance(r, dict)]


def _record_ids(finding: dict[str, Any]) -> list[str]:
    out = [f"{rec.get('type', 'record')}:{rec['id']}" for rec in _records_of(finding) if rec.get("id")]
    return sorted(set(out))


def _amount_of(finding: dict[str, Any]):
    from app.services.financial.money import MoneyError, parse_money

    try:
        return parse_money(str(finding.get("amount")), "amount")
    except (MoneyError, ValueError, TypeError):
        return None


def confirmed_facts(finding: dict[str, Any]) -> list[dict]:
    """Only the facts the finding itself states — never invented."""
    facts = []
    rule = finding.get("rule")
    amount = _amount_of(finding)
    currency = str(finding.get("currency", "unknown"))
    if amount is not None:
        facts.append({
            "fact": f"Amount {format_money(amount, currency)}",
            "source": _record_ids(finding),
            "rule_output": True,
        })
    if rule:
        facts.append({"fact": f"Detected by rule '{rule}'", "source": [f"rule:{rule}"], "rule_output": True})
    if finding.get("detection_date"):
        facts.append({"fact": f"Detected on {finding['detection_date']}",
                      "source": [f"detection_date:{finding['detection_date']}"], "rule_output": True})
    if finding.get("classification"):
        facts.append({
            "fact": f"Classification as reported: {finding['classification']} (never auto-confirmed by this agent)",
            "source": ["classification"],
            "rule_output": True,
        })
    return facts


def supported_interpretations(finding: dict[str, Any]) -> list[dict]:
    """Deterministic statements derived from the finding itself."""
    rule = finding.get("rule")
    interp = _RULE_INTERPRETATIONS.get(rule, "The finding should be reviewed by a human before action.")
    return [
        {
            "statement": interp,
            "basis": "rule output",
            "supporting_records": _record_ids(finding),
        }
    ]


def unverified_hypotheses(finding: dict[str, Any]) -> list[str]:
    """Plausible causes that are NOT proven by the data. Explicitly labelled unverified."""
    rule = finding.get("rule")
    return list(_RULE_HYPOTHESES.get(rule, [
        "Further root cause requires human review with additional records — unverified.",
    ]))


def missing_information(finding: dict[str, Any], evidence_count: int, evidence_claims: list[str]) -> list[dict]:
    """What is missing for a traceable investigation."""
    missing: list[dict] = []
    if evidence_count == 0:
        missing.append({
            "item": "no evidence on file for this finding",
            "severity": "high",
            "detail": "The investigation trace requires evidence items linked to this finding. "
                      "Append evidence (supporting/contradicting) via the API before human review.",
        })
    if not _record_ids(finding):
        missing.append({
            "item": "finding references no source records",
            "severity": "high",
            "detail": "A finding must reference its source records (acceptance #9).",
        })
    if not finding.get("detection_date"):
        missing.append({
            "item": "finding lacks a detection date",
            "severity": "medium",
            "detail": "Detection date is required for traceability.",
        })
    return missing


def root_causes(finding: dict[str, Any]) -> list[dict]:
    """Deterministic causes — stated plainly with their evidence, never invented."""
    rule = finding.get("rule")
    causes = []
    fallback = [("undetermined root cause",
                 "The finding's rule does not provide a deterministic root-cause trace.")]
    for cause, detail in _RULE_ROOT_CAUSES.get(rule, fallback):
        causes.append({
            "cause": cause,
            "detail": detail,
            "supporting_records": _record_ids(finding),
        })
    return causes


def investigation_status(finding: dict[str, Any], evidence_count: int, missing: list[dict]) -> str:
    """insufficient_evidence when the finding lacks traceability, else ready_for_review."""
    if any(m["severity"] == "high" for m in missing):
        return STATUS_INSUFFICIENT_EVIDENCE
    if evidence_count == 0:
        return STATUS_INSUFFICIENT_EVIDENCE
    return STATUS_READY_FOR_REVIEW


def investigate_finding(finding: dict[str, Any], evidence: list[dict], as_of=None) -> dict:
    """Build the full deterministic report for one finding.

    ``evidence`` is the list of evidence items linked to this finding
    (via evidence_for_finding) — their presence is what the report measures.
    """
    evidence_count = len(evidence)
    evidence_claims = [e.get("claim", "") for e in evidence]
    facts = confirmed_facts(finding)
    interpretations = supported_interpretations(finding)
    hypotheses = unverified_hypotheses(finding)
    missing = missing_information(finding, evidence_count, evidence_claims)
    causes = root_causes(finding)
    status = investigation_status(finding, evidence_count, missing)
    return {
        "finding_key": _finding_key(finding),
        "summary": (
            f"{finding.get('rule', 'unknown')}: {finding.get('description') or 'no description'}"
        ),
        "status": status,
        "confirmed_facts": facts,
        "supported_interpretations": interpretations,
        "unverified_hypotheses": hypotheses,
        "missing_information": missing,
        "root_causes": causes,
        "evidence_count": evidence_count,
        "as_of": str(as_of) if as_of else None,
    }


def _finding_key(finding: dict[str, Any]) -> str:
    from app.services.evidence import finding_fingerprint
    return finding_fingerprint(finding)
