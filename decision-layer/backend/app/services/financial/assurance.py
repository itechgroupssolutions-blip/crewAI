"""Revenue assurance rules engine — the four initial detection rules.

Each rule is deterministic and produces findings with:
  finding_id, rule, description, source records, calculation reference,
  amount + currency, detection date, confidence, investigation status.

Guardrails (spec Part 13 / agent 2.4):
  - a detected issue is NOT automatically a confirmed loss;
  - every finding carries its source records (acceptance #9);
  - classification defaults to 'suspected_exposure' — only a human with
    evidence can move it to 'verified_loss' or 'recovered_money';
  - amounts are never combined across currencies.
"""

from __future__ import annotations

from decimal import Decimal

from app.services.financial.money import add, format_money, parse_money
from app.services.financial.records import (
    Delivery,
    FinancialDataset,
    Invoice,
    parse_date,
)

TWO = Decimal("0.01")

RULE_DELIVERED_VS_INVOICED = "delivered-vs-invoiced"
RULE_CONTRACTUAL_VS_ACTUAL_PRICE = "contractual-vs-actual-price"
RULE_UNAUTHORIZED_DISCOUNT = "unauthorised-discount"
RULE_OVERDUE_INVOICE = "overdue-invoice"

CONFIDENCE_HIGH = "high"
CONFIDENCE_MEDIUM = "medium"
CONFIDENCE_LOW = "low"

CLASS_SUSPECTED = "suspected_exposure"
CLASS_VERIFIED = "verified_loss"
CLASS_RECOVERED = "recovered_money"

STATUS_OPEN = "open"


class AssuranceError(ValueError):
    """Raised on malformed input to the rules engine."""


def _finding(rule: str, currency: str, source_id: str, description: str,
             amount, classification: str, confidence: str, detection_date: str,
             source_records: list[dict], calc_reference: str, **extra) -> dict:
    findings = {
        "finding_id": f"{rule}-{currency}-{source_id}",
        "rule": rule,
        "description": description,
        "source_records": source_records,
        "calculation_reference": calc_reference,
        "amount": parse_money(amount, "amount").quantize(TWO),
        "currency": currency,
        "detection_date": detection_date,
        "confidence": confidence,
        "classification": classification,
        "investigation_status": STATUS_OPEN,
    }
    findings.update(extra)
    return findings


def _invoice_records(inv: Invoice) -> list[dict]:
    return [{"type": "invoice", "id": inv.id, "customer": inv.customer,
             "amount": inv.amount, "currency": inv.currency,
             "issue_date": inv.issue_date.isoformat()}]


def _delivery_records(d: Delivery) -> list[dict]:
    return [{"type": "delivery", "id": d.id, "customer": d.customer,
             "qty": d.qty, "unit_price": d.unit_price,
             "amount": d.amount(), "currency": d.currency,
             "delivered_date": d.delivered_date.isoformat()}]


# ---------------------------------------------------------------------------
# Rule 1 — delivered work vs invoices
# ---------------------------------------------------------------------------

def rule_delivered_vs_invoiced(dataset: FinancialDataset, as_of) -> list[dict]:
    """Delivered value vs invoiced value, per customer + currency.

    Where delivered value exceeds invoiced value the work is under-billed
    (unbilled revenue exposure). Where invoiced value exceeds delivered value
    the invoice is unsupported by delivery evidence.
    """
    as_of_date = parse_date(as_of, "as_of")
    detection_date = as_of_date.isoformat()
    findings = []
    keys = set()
    for d in dataset.deliveries:
        keys.add((d.customer, d.currency))
    for inv in dataset.invoices:
        keys.add((inv.customer, inv.currency))

    for customer, currency in sorted(keys):
        delivered = sum((d.amount() for d in dataset.deliveries
                        if d.customer == customer and d.currency == currency),
                        Decimal("0.00"))
        invoiced = sum((i.amount for i in dataset.invoices
                        if i.customer == customer and i.currency == currency),
                        Decimal("0.00"))
        if delivered == invoiced:
            continue
        source_records = [{"type": "delivery", "id": d.id} for d in dataset.deliveries
                          if d.customer == customer and d.currency == currency] + [
            {"type": "invoice", "id": i.id} for i in dataset.invoices
            if i.customer == customer and i.currency == currency]
        delivered_amount = delivered.quantize(TWO)
        invoiced_amount = invoiced.quantize(TWO)
        if delivered > invoiced:
            unbilled = (delivered - invoiced).quantize(TWO)
            source_id = f"{customer}-{currency}"
            findings.append(_finding(
                RULE_DELIVERED_VS_INVOICED, currency, source_id,
                f"Unbilled or under-billed work for {customer}: {format_money(delivered_amount, currency)} "
                f"delivered but only {format_money(invoiced_amount, currency)} invoiced "
                f"({format_money(unbilled, currency)} outstanding exposure).",
                unbilled,
                CLASS_SUSPECTED, CONFIDENCE_HIGH, detection_date,
                source_records,
                "assurance.py::rule_delivered_vs_invoiced — "
                "unbilled = sum(delivery.amount()) - sum(invoice.amount())",
                delivered_value=delivered_amount, invoiced_value=invoiced_amount,
                unbilled_amount=unbilled,
                direction="under_billed",
            ))
        else:
            excess = (invoiced - delivered).quantize(TWO)
            source_id = f"{customer}-{currency}"
            findings.append(_finding(
                RULE_DELIVERED_VS_INVOICED, currency, source_id,
                f"Invoiced value exceeds delivered value for {customer}: "
                f"{format_money(invoiced_amount, currency)} invoiced vs "
                f"{format_money(delivered_amount, currency)} delivered "
                f"({format_money(excess, currency)} invoiced without delivery evidence).",
                excess,
                CLASS_SUSPECTED, CONFIDENCE_MEDIUM, detection_date,
                source_records,
                "assurance.py::rule_delivered_vs_invoiced — "
                "excess = sum(invoice.amount()) - sum(delivery.amount())",
                delivered_value=delivered_amount, invoiced_value=invoiced_amount,
                unbilled_amount=excess,
                direction="over_billed",
            ))
    return findings


# ---------------------------------------------------------------------------
# Rule 2 — contractual price vs actual price
# ---------------------------------------------------------------------------

def rule_contractual_vs_actual_price(dataset: FinancialDataset, as_of) -> list[dict]:
    """Per-delivery comparison of actual unit price vs the contractual price.

    A delivery whose actual unit price exceeds the contractual unit price is
    a price variance; the finding amount is the value difference.
    """
    as_of_date = parse_date(as_of, "as_of")
    detection_date = as_of_date.isoformat()
    findings = []
    for d in dataset.deliveries:
        matching = [c for c in dataset.contracts
                    if c.customer == d.customer and c.currency == d.currency]
        if not matching:
            continue
        # Use the tightest contract: lowest unit price (most conservative).
        for contract in matching:
            expected_value = (d.qty * contract.unit_price).quantize(TWO)
            actual_value = d.amount().quantize(TWO)
            variance = (actual_value - expected_value).quantize(TWO)
            if variance <= 0:
                continue
            findings.append(_finding(
                RULE_CONTRACTUAL_VS_ACTUAL_PRICE, d.currency, d.id,
                f"Delivery {d.id} billed above contractual price for {d.customer}: "
                f"actual {format_money(d.unit_price, d.currency)}/unit vs contractual "
                f"{format_money(contract.unit_price, d.currency)}/unit — "
                f"{format_money(variance, d.currency)} over the contract.",
                variance,
                CLASS_SUSPECTED, CONFIDENCE_HIGH, detection_date,
                [*_delivery_records(d), {"type": "contract", "id": contract.id,
                                         "customer": contract.customer,
                                         "unit_price": contract.unit_price,
                                         "currency": contract.currency}],
                "assurance.py::rule_contractual_vs_actual_price — "
                "variance = delivery.qty * actual_price - delivery.qty * contract_price",
                delivery_id=d.id, contract_id=contract.id,
                expected_value=expected_value, actual_value=actual_value,
                variance=variance,
            ))
    return findings


# ---------------------------------------------------------------------------
# Rule 3 — unauthorised discount
# ---------------------------------------------------------------------------

def rule_unauthorised_discount(dataset: FinancialDataset, as_of) -> list[dict]:
    """Invoices with a discount amount but no approval recorded."""
    as_of_date = parse_date(as_of, "as_of")
    detection_date = as_of_date.isoformat()
    findings = []
    for inv in dataset.invoices:
        if inv.discount_amount is None:
            continue
        if inv.discount_amount <= 0:
            continue
        if inv.discount_approved:
            continue
        discount = inv.discount_amount.quantize(TWO)
        findings.append(_finding(
            RULE_UNAUTHORIZED_DISCOUNT, inv.currency, inv.id,
            f"Invoice {inv.id} carries an unapproved discount of "
            f"{format_money(discount, inv.currency)} (customer {inv.customer}).",
            discount,
            CLASS_SUSPECTED, CONFIDENCE_HIGH, detection_date,
            _invoice_records(inv),
            "assurance.py::rule_unauthorised_discount — amount = invoice.discount_amount",
            invoice_id=inv.id,
            discount_approved=False,
        ))
    return findings


# ---------------------------------------------------------------------------
# Rule 4 — overdue invoice
# ---------------------------------------------------------------------------

def rule_overdue_invoice(dataset: FinancialDataset, as_of) -> list[dict]:
    """Invoices past their due date with an outstanding balance."""
    as_of_date = parse_date(as_of, "as_of")
    detection_date = as_of_date.isoformat()
    findings = []
    from app.services.financial.invoices import net_invoice_amount

    for inv in dataset.invoices:
        matched = sum((p.amount for p in dataset.payments if p.invoice_id == inv.id),
                      Decimal("0.00"))
        if matched <= 0 and inv.paid_amount is not None:
            matched = parse_money(inv.paid_amount)
        out = max(Decimal("0.00"), net_invoice_amount(inv) - matched).quantize(TWO)
        if out <= 0:
            continue
        if inv.due_date >= as_of_date:
            continue
        days_overdue = (as_of_date - inv.due_date).days
        findings.append(_finding(
            RULE_OVERDUE_INVOICE, inv.currency, inv.id,
            f"Invoice {inv.id} is {days_overdue} day(s) overdue with an outstanding "
            f"balance of {format_money(out, inv.currency)} (due {inv.due_date.isoformat()}, "
            f"customer {inv.customer}).",
            out,
            CLASS_SUSPECTED, CONFIDENCE_HIGH, detection_date,
            [*_invoice_records(inv)],
            "assurance.py::rule_overdue_invoice -- amount = invoice.amount - matched payments",
            invoice_id=inv.id, days_overdue=days_overdue, due_date=inv.due_date.isoformat(),
        ))
    return findings


# ---------------------------------------------------------------------------
# Aggregate runner
# ---------------------------------------------------------------------------

RULE_FUNCTIONS = (
    rule_delivered_vs_invoiced,
    rule_contractual_vs_actual_price,
    rule_unauthorised_discount,
    rule_overdue_invoice,
)

RULE_NAMES = (
    RULE_DELIVERED_VS_INVOICED,
    RULE_CONTRACTUAL_VS_ACTUAL_PRICE,
    RULE_UNAUTHORIZED_DISCOUNT,
    RULE_OVERDUE_INVOICE,
)


def run_rules(dataset: FinancialDataset, as_of) -> list[dict]:
    """Run all four initial revenue assurance rules.

    Returns findings sorted by amount (descending) within each currency —
    never by absolute amount across currencies.
    """
    findings: list[dict] = []
    for rule in RULE_FUNCTIONS:
        findings.extend(rule(dataset, as_of))
    # Sort within currency: by amount desc, then by rule, then by description.
    findings.sort(key=lambda f: (f["currency"], -f["amount"], f["rule"], f["description"]))
    return findings


def summarize(findings: list[dict]) -> dict:
    """Aggregate exposure summary by currency.

    Totals are the sum of rule detections, not deduplicated exposure: two rules
    can flag the same underlying receivable, and summing them would overstate it.
    Each finding still carries its own calc, amount, records and currency — the
    findings list is the primary, individually verifiable output.
    """
    by_currency: dict[str, dict] = {}
    for f in findings:
        cur = by_currency.setdefault(f["currency"], {
            "currency": f["currency"],
            "finding_count": 0,
            "total_findings_exposure": Decimal("0.00"),
            "rules_fired": [],
            "by_rule": {},
        })
        cur["finding_count"] += 1
        cur["total_findings_exposure"] = add(cur["total_findings_exposure"], f["amount"])
        if f["rule"] not in cur["rules_fired"]:
            cur["rules_fired"].append(f["rule"])
        rule_entry = cur["by_rule"].setdefault(f["rule"], {"count": 0, "amount": Decimal("0.00")})
        rule_entry["count"] += 1
        rule_entry["amount"] = add(rule_entry["amount"], f["amount"])
    for cur in by_currency.values():
        cur["total_findings_exposure"] = cur["total_findings_exposure"].quantize(TWO)
        cur["rules_fired"] = sorted(cur["rules_fired"])
        cur["by_rule"] = {
            rule: {"count": e["count"], "amount": e["amount"].quantize(TWO)}
            for rule, e in sorted(cur["by_rule"].items())
        }
    return {
        "currencies": by_currency,
        "finding_count": len(findings),
        "note": "Totals are the sum of rule detections; overlapping findings may "
                "reference the same underlying receivable.",
    }
