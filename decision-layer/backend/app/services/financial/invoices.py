"""Invoice and payment analysis — revenue, receivables ageing, customer balances.

All arithmetic is Decimal via app.services.financial.money. Currencies are
never combined: every total is produced per currency, never across currencies.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.services.financial.money import add, parse_money
from app.services.financial.records import FinancialDataset, Invoice, Payment, parse_date

TWO = Decimal("0.01")


class InvoiceAnalysisError(ValueError):
    """Raised on unreconciled or malformed input to an analysis function."""


def net_invoice_amount(invoice: Invoice) -> Decimal:
    """What the invoice should net to.

    Only an APPROVED discount reduces the receivable — an unapproved
    discount is a control failure flagged by rule R3, not a payment shortfall.
    """
    discount = Decimal("0.00")
    if invoice.discount_amount is not None and invoice.discount_approved:
        discount = parse_money(invoice.discount_amount)
    return max(Decimal("0.00"), invoice.amount - discount).quantize(TWO)


def invoice_outstanding(invoice: Invoice) -> Decimal:
    """Outstanding balance on a single invoice record (>= 0)."""
    if invoice.paid_amount is None:
        return net_invoice_amount(invoice)
    return max(Decimal("0.00"), net_invoice_amount(invoice) - parse_money(invoice.paid_amount)).quantize(TWO)


def payment_total_for_invoice(payments: list[Payment], invoice_id: str) -> Decimal:
    total = Decimal("0.00")
    for p in payments:
        if p.invoice_id == invoice_id:
            total = add(total, p.amount)
    return total.quantize(TWO)


def paid_via_payments(invoice: Invoice, payments: list[Payment]) -> Decimal:
    """Actual paid amount for a single invoice.

    Matched payment records win; when none exist, fall back to the recorded
    paid_amount on the invoice record itself.
    """
    matched = payment_total_for_invoice(payments, invoice.id)
    if matched > 0:
        return matched
    if invoice.paid_amount is not None:
        return parse_money(invoice.paid_amount)
    return Decimal("0.00")


def outstanding(invoice: Invoice, payments: list[Payment]) -> Decimal:
    paid = paid_via_payments(invoice, payments)
    return max(Decimal("0.00"), net_invoice_amount(invoice) - paid).quantize(TWO)


def aging_bucket(invoice: Invoice, payments: list[Payment], as_of: date) -> str:
    """Receivable ageing bucket for a single invoice.

    Buckets: 'paid', 'current' (not yet due), '1_30', '31_60', '61_90', '90_plus'.
    """
    out = outstanding(invoice, payments)
    if out <= 0:
        return "paid"
    if as_of <= invoice.due_date:
        return "current"
    days_past = (as_of - invoice.due_date).days
    if days_past <= 30:
        return "1_30"
    if days_past <= 60:
        return "31_60"
    if days_past <= 90:
        return "61_90"
    return "90_plus"


def ageing_summary(invoices: list[Invoice], payments: list[Payment], as_of) -> dict:
    """Receivables ageing by currency. Never combines currencies."""
    as_of_date = parse_date(as_of, "as_of_date")
    buckets: dict[str, dict] = {}
    for inv in invoices:
        cur = buckets.setdefault(inv.currency, {
            "current": Decimal("0.00"),
            "1_30": Decimal("0.00"),
            "31_60": Decimal("0.00"),
            "61_90": Decimal("0.00"),
            "90_plus": Decimal("0.00"),
            "paid": Decimal("0.00"),
            "invoice_count": 0,
        })
        cur["invoice_count"] += 1
        out = outstanding(inv, payments)
        if out <= 0:
            collected = paid_via_payments(inv, payments)
            if collected <= 0:
                collected = net_invoice_amount(inv)
            cur["paid"] = add(cur["paid"], collected)
            continue
        bucket = aging_bucket(inv, payments, as_of_date)
        cur[bucket] = add(cur[bucket], out)

    result: dict = {}
    for currency, cur in sorted(buckets.items()):
        out_total = sum(
            (cur[k] for k in ("current", "1_30", "31_60", "61_90", "90_plus")),
            Decimal("0.00"),
        )
        result[currency] = {
            "currency": currency,
            "invoice_count": cur["invoice_count"],
            "current": cur["current"].quantize(TWO),
            "1_30": cur["1_30"].quantize(TWO),
            "31_60": cur["31_60"].quantize(TWO),
            "61_90": cur["61_90"].quantize(TWO),
            "90_plus": cur["90_plus"].quantize(TWO),
            "paid": cur["paid"].quantize(TWO),
            "outstanding_total": out_total.quantize(TWO),
            "total": add(out_total, cur["paid"]).quantize(TWO),
        }
    return result


def customer_balances(invoices: list[Invoice], payments: list[Payment]) -> list[dict]:
    """Per-customer balances, grouped by currency — never cross-currency."""
    customers: dict[str, dict[str, dict]] = {}
    for inv in invoices:
        entry = customers.setdefault(inv.customer, {})
        cur = entry.setdefault(inv.currency, {
            "customer": inv.customer,
            "currency": inv.currency,
            "invoiced": Decimal("0.00"),
            "net_invoiced": Decimal("0.00"),
            "paid": Decimal("0.00"),
            "outstanding": Decimal("0.00"),
            "invoice_ids": [],
        })
        cur["invoiced"] = add(cur["invoiced"], inv.amount)
        cur["net_invoiced"] = add(cur["net_invoiced"], net_invoice_amount(inv))
        cur["paid"] = add(cur["paid"], paid_via_payments(inv, payments))
        cur["invoice_ids"].append(inv.id)
        cur["outstanding"] = max(
            Decimal("0.00"),
            cur["net_invoiced"] - cur["paid"],
        ).quantize(TWO)
    out: list[dict] = []
    for cust in sorted(customers):
        for currency in sorted(customers[cust]):
            cur = customers[cust][currency]
            out.append({
                "customer": cust,
                "currency": currency,
                "invoiced": cur["invoiced"].quantize(TWO),
                "net_invoiced": cur["net_invoiced"].quantize(TWO),
                "paid": cur["paid"].quantize(TWO),
                "outstanding": cur["outstanding"].quantize(TWO),
                "invoice_ids": list(cur["invoice_ids"]),
            })
    return out


def revenue_summary(dataset: FinancialDataset) -> dict:
    """Per-currency revenue summary: invoiced, paid, discount, outstanding."""
    per_currency: dict[str, dict] = {}
    for inv in dataset.invoices:
        cur = per_currency.setdefault(inv.currency, {
            "currency": inv.currency,
            "invoiced": Decimal("0.00"),
            "paid": Decimal("0.00"),
            "discount": Decimal("0.00"),
            "approved_discount": Decimal("0.00"),
            "invoice_count": 0,
            "outstanding": Decimal("0.00"),
        })
        cur["invoiced"] = add(cur["invoiced"], inv.amount)
        cur["invoice_count"] += 1
        if inv.discount_amount is not None:
            cur["discount"] = add(cur["discount"], inv.discount_amount)
        if inv.discount_amount is not None and inv.discount_approved:
            cur["approved_discount"] = add(
                cur["approved_discount"],
                parse_money(inv.discount_amount),
            )
        cur["paid"] = add(cur["paid"], paid_via_payments(inv, dataset.payments))
        cur["outstanding"] = add(cur["outstanding"], outstanding(inv, dataset.payments))
    result: dict = {}
    for currency, cur in sorted(per_currency.items()):
        result[currency] = {
            "currency": currency,
            "invoiced": cur["invoiced"].quantize(TWO),
            "paid": cur["paid"].quantize(TWO),
            "discount": cur["discount"].quantize(TWO),
            "invoice_count": cur["invoice_count"],
            "outstanding": cur["outstanding"].quantize(TWO),
            "approved_discount": cur["approved_discount"].quantize(TWO),
            "net_revenue": add(cur["invoiced"], -cur["approved_discount"]).quantize(TWO),
        }
    return result
