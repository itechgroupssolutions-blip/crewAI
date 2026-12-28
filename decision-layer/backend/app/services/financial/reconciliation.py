"""Reconciliation engine — cross-check invoice, payment and delivery records.

Deterministic. Every result is a list of differences with the supporting
record IDs — a difference without its records is not a finding.
"""

from __future__ import annotations

from decimal import Decimal

from app.services.financial.invoices import outstanding, payment_total_for_invoice
from app.services.financial.records import FinancialDataset

TWO = Decimal("0.01")


class ReconciliationError(ValueError):
    """Raised on malformed reconciliation input."""


def reconcile_dataset(dataset: FinancialDataset) -> dict:
    """Cross-check invoices vs payments vs deliveries vs contracts.

    Returns deterministic, record-referenced differences:
      - overpayments (paid > amount) per invoice
      - underpayments (outstanding > 0) per invoice
      - orphan payments (payments matching no invoice)
      - unbilled deliveries (deliveries with no invoice for the customer)
      - invoices with no supporting delivery (possible invoicing without work)
      - contracts with no deliveries or invoices (possible unapplied terms)
    """
    invoice_by_id = {inv.id: inv for inv in dataset.invoices}
    matched_payment_ids = set()

    overpayments = []
    underpayments = []
    for inv in dataset.invoices:
        matched_total = payment_total_for_invoice(dataset.payments, inv.id)
        if matched_total > 0:
            matched_payment_ids.update(p.id for p in dataset.payments if p.invoice_id == inv.id)
        out = outstanding(inv, dataset.payments)
        if matched_total > inv.amount:
            overpayments.append({
                "invoice_id": inv.id,
                "customer": inv.customer,
                "currency": inv.currency,
                "amount": inv.amount,
                "paid": matched_total,
                "overpaid_by": (matched_total - inv.amount).quantize(TWO),
            })
        elif out > 0:
            underpayments.append({
                "invoice_id": inv.id,
                "customer": inv.customer,
                "currency": inv.currency,
                "amount": inv.amount,
                "outstanding": out,
                "paid": matched_total,
            })

    orphan_payments = [
        {
            "payment_id": p.id,
            "invoice_id": p.invoice_id,
            "amount": p.amount,
            "currency": p.currency,
            "paid_date": p.paid_date.isoformat(),
        }
        for p in dataset.payments
        if p.invoice_id not in invoice_by_id
    ]

    invoice_customer_currency = {(inv.customer, inv.currency) for inv in dataset.invoices}
    unbilled_deliveries = [
        {
            "delivery_id": d.id,
            "customer": d.customer,
            "currency": d.currency,
            "qty": d.qty,
            "unit_price": d.unit_price,
            "amount": d.amount(),
            "delivered_date": d.delivered_date.isoformat(),
        }
        for d in dataset.deliveries
        if (d.customer, d.currency) not in invoice_customer_currency
    ]

    delivery_customers = {(d.customer, d.currency) for d in dataset.deliveries}
    orphan_invoices = [
        {
            "invoice_id": inv.id,
            "customer": inv.customer,
            "currency": inv.currency,
            "amount": inv.amount,
            "issue_date": inv.issue_date.isoformat(),
        }
        for inv in dataset.invoices
        if (inv.customer, inv.currency) not in delivery_customers
    ]

    invoice_by_customer = {(inv.customer, inv.currency) for inv in dataset.invoices}
    delivery_customer = {(d.customer, d.currency) for d in dataset.deliveries}
    unapplied_contracts = [
        {
            "contract_id": c.id,
            "customer": c.customer,
            "currency": c.currency,
            "unit_price": c.unit_price,
        }
        for c in dataset.contracts
        if (c.customer, c.currency) not in invoice_by_customer
        and (c.customer, c.currency) not in delivery_customer
    ]

    return {
        "overpayments": overpayments,
        "underpayments": underpayments,
        "orphan_payments": orphan_payments,
        "unbilled_deliveries": unbilled_deliveries,
        "orphan_invoices": orphan_invoices,
        "unapplied_contracts": unapplied_contracts,
        "summary": {
            "invoice_count": len(dataset.invoices),
            "payment_count": len(dataset.payments),
            "delivery_count": len(dataset.deliveries),
            "contract_count": len(dataset.contracts),
            "overpayment_count": len(overpayments),
            "underpayment_count": len(underpayments),
            "orphan_payment_count": len(orphan_payments),
            "unbilled_delivery_count": len(unbilled_deliveries),
            "orphan_invoice_count": len(orphan_invoices),
            "unapplied_contract_count": len(unapplied_contracts),
        },
    }
