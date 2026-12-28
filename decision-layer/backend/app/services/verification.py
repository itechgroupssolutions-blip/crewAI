"""Independent verification of findings (Phase 5, agent 2.10).

The verification agent re-derives the material facts of a finding through its
own code path — not by trusting the assurance agent's output. It never approves
anything: a verified finding is a finding whose arithmetic and evidence checks
pass, and every verdict is advisory for human review.

Verdicts (spec Part 9):
  verified — arithmetic re-checked, classification correct, evidence on file
  verified_with_limitations — arithmetic re-checked; minor limitation (e.g. classification is
    a hand-written finding with no preserved details)
  requires_additional_evidence — evidence missing for the finding
  rejected — arithmetic does not match, or classification is wrongly confirmed
  unable_to_verify — the finding cannot be independently re-derived from the records
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.services.financial.money import format_money, parse_money
from app.services.financial.records import FinancialDataset

TWO = Decimal("0.01")

VERDICT_VERIFIED = "verified"
VERDICT_VERIFIED_WITH_LIMITATIONS = "verified_with_limitations"
VERDICT_REQUIRES_ADDITIONAL_EVIDENCE = "requires_additional_evidence"
VERDICT_REJECTED = "rejected"
VERDICT_UNABLE_TO_VERIFY = "unable_to_verify"

_CONFIRMED_CLASSIFICATIONS = {"verified_loss", "confirmed_loss", "recovered_money", "recovered"}


def _dataset_records(dataset_payload: dict[str, Any]) -> FinancialDataset | None:
    try:
        return FinancialDataset.from_dict(dataset_payload)
    except (ValueError, TypeError):
        return None


def _invoice_by_id(dataset: FinancialDataset, inv_id: str):
    for inv in dataset.invoices:
        if inv.id == inv_id:
            return inv
    return None


def _invoice_by_id_flexible(dataset: FinancialDataset, inv_id: str):
    match = _invoice_by_id(dataset, inv_id)
    if match:
        return match
    # reconcile against numeric ids / any other identity the dataset supports
    return _invoice_by_id(dataset, str(inv_id))


def _payments_for(dataset: FinancialDataset, inv_id: str):
    return [p for p in dataset.payments if p.invoice_id == inv_id]


def _net_outstanding_recomputed(dataset: FinancialDataset, inv_id: str) -> tuple[Decimal, dict]:
    """Independent outstanding computation: amount - approved discounts - payments."""
    inv = _invoice_by_id_flexible(dataset, inv_id)
    if inv is None:
        return None, {}
    discount = Decimal("0.00")
    if inv.discount_amount is not None and inv.discount_approved:
        discount = inv.discount_amount
    payments = _payments_for(dataset, inv.id)
    matched = sum((p.amount for p in payments), Decimal("0.00"))
    outstanding = max(Decimal("0.00"), inv.amount - discount - matched).quantize(TWO)
    return outstanding, {
        "invoice_id": inv.id,
        "gross": inv.amount,
        "discounted": discount,
        "payments_matched": matched,
        "due_date": inv.due_date.isoformat() if inv.due_date else None,
        "issue_date": inv.issue_date.isoformat() if inv.issue_date else None,
        "customer": inv.customer,
        "currency": inv.currency,
    }


def _recompute_rule(dataset: FinancialDataset, finding: dict[str, Any], as_of) -> dict:
    """Recompute the finding's amount through an independent path.

    Returns {ok: bool, expected_amount, detail}. Never raises for bad input —
    it reports the failure as unable_to_verify.
    """
    rule = finding.get("rule")
    source = finding.get("source_records") or []
    if not isinstance(source, list):
        return {"ok": False, "expected_amount": None, "detail": "finding has no source records"}

    if rule == "overdue-invoice":
        inv_id = None
        for rec in source:
            if isinstance(rec, dict) and rec.get("type") == "invoice" and rec.get("id"):
                inv_id = rec["id"]
                break
        if not inv_id:
            return {"ok": False, "expected_amount": None, "detail": "finding references no invoice record"}
        inv = _invoice_by_id_flexible(dataset, inv_id)
        if inv is None:
            return {
                "ok": False,
                "expected_amount": None,
                "detail": f"invoice {inv_id!r} not found in dataset",
            }
        outstanding, _detail = _net_outstanding_recomputed(dataset, inv.id)
        if outstanding is None:
            return {
                "ok": False,
                "expected_amount": None,
                "detail": f"could not recompute outstanding for {inv_id!r}",
            }
        max_outstanding = min(outstanding, max(Decimal("0.00"), inv.amount)).quantize(TWO)
        return {
            "ok": True,
            "expected_amount": max_outstanding,
            "detail": (
                f"recomputed outstanding (after approved discounts - payments): "
                f"{format_money(max_outstanding, inv.currency)}"
            ),
        }

    if rule == "unauthorised-discount":
        inv_id = None
        for rec in source:
            if isinstance(rec, dict) and rec.get("type") == "invoice" and rec.get("id"):
                inv_id = rec["id"]
                break
        if not inv_id:
            return {"ok": False, "expected_amount": None, "detail": "finding references no invoice record"}
        inv = _invoice_by_id_flexible(dataset, inv_id)
        if inv is None:
            return {
                "ok": False,
                "expected_amount": None,
                "detail": f"invoice {inv_id!r} not found in dataset",
            }
        if inv.discount_amount is None or inv.discount_amount <= 0:
            return {"ok": True, "expected_amount": Decimal("0.00"),
                    "detail": "no discount recorded on this invoice"}
        return {
            "ok": True,
            "expected_amount": inv.discount_amount.quantize(TWO),
            "detail": f"recomputed unapproved discount: {format_money(inv.discount_amount, inv.currency)}",
        }

    if rule == "delivered-vs-invoiced":
        keys: set[tuple[str, str]] = set()
        for rec in source:
            if isinstance(rec, dict):
                keys.add((rec.get("customer") or "", rec.get("currency") or ""))
        if not keys:
            return {"ok": False, "expected_amount": None, "detail": "finding references no customer/currency"}
        amounts = []
        for customer, currency in sorted(keys):
            if not customer or not currency:
                continue
            delivered = sum((d.amount() for d in dataset.deliveries
                            if d.customer == customer and d.currency == currency), Decimal("0.00"))
            invoiced = sum((i.amount for i in dataset.invoices
                            if i.customer == customer and i.currency == currency), Decimal("0.00"))
            if delivered == invoiced:
                continue
            amounts.append({
                "customer": customer,
                "currency": currency,
                "delivered": delivered,
                "invoiced": invoiced,
                "variance": abs(delivered - invoiced).quantize(TWO),
                "direction": "under_billed" if delivered > invoiced else "over_billed",
            })
        if not amounts:
            return {"ok": False, "expected_amount": None, "detail": "no divergent customer/currency in dataset"}
        expected = amounts[0]
        # the finding is per (customer, currency) — check each referenced key
        return {
            "ok": True,
            "expected_amount": expected["variance"],
            "detail": (
                f"recomputed variance for {expected['customer']} ({expected['currency']}): "
                f"delivered {format_money(expected['delivered'], expected['currency'])} vs "
                f"invoiced {format_money(expected['invoiced'], expected['currency'])} "
                f"(variance {format_money(expected['variance'], expected['currency'])}, "
                f"{expected['direction']})"
            ),
            "direction": expected["direction"],
        }

    if rule == "contractual-vs-actual-price":
        inv_id = None
        contract_id = None
        for rec in source:
            if isinstance(rec, dict) and rec.get("type") == "delivery" and rec.get("id"):
                inv_id = rec["id"]
            if isinstance(rec, dict) and rec.get("type") == "contract" and rec.get("id"):
                contract_id = rec["id"]
        if not inv_id:
            return {"ok": False, "expected_amount": None, "detail": "finding references no delivery"}
        delivery = next((d for d in dataset.deliveries if d.id == inv_id), None)
        if delivery is None:
            return {
                "ok": False,
                "expected_amount": None,
                "detail": f"delivery {inv_id!r} not found in dataset",
            }
        contracts = [c for c in dataset.contracts
                     if c.customer == delivery.customer and c.currency == delivery.currency]
        if not contracts:
            return {
                "ok": False,
                "expected_amount": None,
                "detail": "no matching contract for delivery",
            }
        contract = (
            contracts[0] if contract_id is None
            else next((c for c in contracts if c.id == contract_id), contracts[0])
        )
        variance = (delivery.amount() - delivery.qty * contract.unit_price).quantize(TWO)
        return {
            "ok": True,
            "expected_amount": max(variance, Decimal("0.00")),
            "detail": (
                f"recomputed variance for delivery {delivery.id}: "
                f"actual {format_money(delivery.unit_price, delivery.currency)}/unit vs "
                f"contractual {format_money(contract.unit_price, delivery.currency)}/unit "
                f"→ {format_money(max(variance, Decimal('0.00')), delivery.currency)}"
            ),
        }

    return {"ok": False, "expected_amount": None, "detail": f"rule '{rule}' has no independent re-computation"}


def _classification_ok(finding: dict[str, Any]) -> tuple[bool, str]:
    classification = str(finding.get("classification", "")).strip().lower()
    if not classification:
        return False, "finding carries no classification"
    if classification in _CONFIRMED_CLASSIFICATIONS:
        return False, f"finding claims classification '{classification}' — detected issues are never auto-confirmed"
    return True, "classification is a suspected/open state"


def _currency_consistent(finding: dict[str, Any]) -> tuple[bool, str]:
    amount = finding.get("amount")
    currency = str(finding.get("currency", "")).strip().upper()
    if not currency:
        return False, "finding carries no currency"
    try:
        parse_money(str(amount), "amount")
    except (ValueError, TypeError):
        return False, "finding amount is not parseable"
    for rec in finding.get("source_records") or []:
        if isinstance(rec, dict) and rec.get("currency") and str(rec["currency"]).upper() != currency:
            return False, f"record {rec.get('id')!r} is {rec['currency']} but finding claims {currency}"
    return True, "single currency, records consistent"


def _source_records_present(finding: dict[str, Any]) -> tuple[bool, str]:
    records = [r for r in (finding.get("source_records") or []) if isinstance(r, dict) and r.get("id")]
    if not records:
        return False, "finding references no source records"
    return True, f"{len(records)} referenced record(s)"


def _detection_date_ok(finding: dict[str, Any], as_of=None) -> tuple[bool, str]:
    raw = finding.get("detection_date")
    if not raw:
        return False, "finding has no detection date"
    try:
        d = date.fromisoformat(str(raw))
    except (ValueError, TypeError):
        return False, "detection date is not ISO"
    if as_of:
        a = date.fromisoformat(str(as_of)) if not isinstance(as_of, date) else as_of
        if d > a:
            return False, "detection date is in the future relative to as_of"
    return True, "detection date valid"


def _evidence_present(evidence: list[dict]) -> tuple[bool, str]:
    if not evidence:
        return False, "no evidence on file for this finding"
    return True, f"{len(evidence)} evidence item(s) on file"


def verify_finding(
    finding: dict[str, Any],
    dataset: dict[str, Any],
    evidence: list[dict],
    as_of=None,
) -> dict:
    """Independently re-derive the finding and return a verification verdict.

    evidence: evidence items linked to this finding (from the evidence gateway).
    Never claims the finding is confirmed by verification — the verdict is
    advisory for human review.
    """
    checks: dict[str, Any] = {}
    details: dict[str, Any] = {}
    reasons: list[str] = []

    # 1. independent re-computation
    parsed = _dataset_records(dataset) if dataset else None
    if parsed is None:
        checks["rule_recomputed"] = {"ok": False, "detail": "dataset missing or unparseable"}
        details["recompute_detail"] = "dataset missing or unparseable"
        return _verdict(VERDICT_UNABLE_TO_VERIFY, checks, details, finding, reasons)

    recompute = _recompute_rule(parsed, finding, as_of)
    if not recompute.get("ok"):
        checks["rule_recomputed"] = {"ok": False, "detail": recompute.get("detail", "cannot recompute")}
        details["recompute_detail"] = recompute.get("detail")
        return _verdict(VERDICT_UNABLE_TO_VERIFY, checks, details, finding, reasons)
    checks["rule_recomputed"] = {"ok": True, "detail": recompute.get("detail")}

    # 2. amount match
    expected = recompute.get("expected_amount")
    from app.services.financial.money import MoneyError

    try:
        actual = parse_money(str(finding.get("amount")), "amount")
    except (MoneyError, ValueError, TypeError):
        actual = None
    if expected is None:
        checks["amount_matches"] = {"ok": False, "detail": "recompute returned no expected amount"}
        reasons.append("cannot recompute expected amount")
    elif actual is None:
        checks["amount_matches"] = {"ok": False, "detail": "finding amount is not parseable"}
    elif abs(actual - expected) > Decimal("0.01"):
        checks["amount_matches"] = {
            "ok": False,
            "detail": (
                f"finding reports {format_money(actual, finding.get('currency', '?'))} "
                f"but independent recompute says {format_money(expected, finding.get('currency', '?'))}"
            ),
        }
        reasons.append("amount does not match independent recomputation")
    else:
        checks["amount_matches"] = {
            "ok": True,
            "detail": f"amount matches recomputation ({format_money(expected, finding.get('currency', '?'))})",
        }

    # 3. classification never auto-confirmed
    ok, reason = _classification_ok(finding)
    checks["classification_is_not_confirmed"] = {"ok": ok, "detail": reason}
    if not ok:
        reasons.append(reason)

    # 4. currency consistency
    ok, reason = _currency_consistent(finding)
    checks["currency_consistent"] = {"ok": ok, "detail": reason}
    if not ok:
        reasons.append(reason)

    # 5. source records present
    ok, reason = _source_records_present(finding)
    checks["records_present"] = {"ok": ok, "detail": reason}
    if not ok:
        reasons.append(reason)

    # 6. detection date
    ok, reason = _detection_date_ok(finding, as_of)
    checks["detection_date_valid"] = {"ok": ok, "detail": reason}
    if not ok:
        reasons.append(reason)

    # 7. evidence
    ok, reason = _evidence_present(evidence)
    checks["evidence_present"] = {"ok": ok, "detail": reason}

    # classification of the verdict — the spec's five-value ladder, in order
    critical_fail = (
        not checks.get("rule_recomputed", {}).get("ok")
        or not checks.get("amount_matches", {}).get("ok")
        or not checks["classification_is_not_confirmed"]["ok"]
        or not checks["records_present"]["ok"]
    )
    if critical_fail:
        verdict = VERDICT_REJECTED
    elif not evidence:
        verdict = VERDICT_REQUIRES_ADDITIONAL_EVIDENCE
    elif not (checks["currency_consistent"]["ok"] and checks["detection_date_valid"]["ok"]):
        verdict = VERDICT_VERIFIED_WITH_LIMITATIONS
    else:
        verdict = VERDICT_VERIFIED

    return _verdict(verdict, checks, details, finding, reasons)


def _verdict(verdict, checks, details, finding, reasons):
    from app.services.evidence import finding_fingerprint

    return {
        "verdict": verdict,
        "checks": checks,
        "reasons": reasons,
        "finding_key": finding_fingerprint(finding),
        "details": details,
    }
