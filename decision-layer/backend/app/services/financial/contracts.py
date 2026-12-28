"""Contract comparison engine — contractual terms vs actual performance.

Compares negotiated contractual prices against delivery prices and invoice
amounts. All comparisons are per currency and per contract; currencies are
never combined.
"""

from __future__ import annotations

from decimal import Decimal

from app.services.financial.money import add, pct_change
from app.services.financial.records import (
    Contract,
    Delivery,
    FinancialDataset,
    Invoice,
)

TWO = Decimal("0.01")


class ContractComparisonError(ValueError):
    """Raised on malformed contract comparison input."""


def price_variance(contract: Contract, delivery: Delivery) -> dict:
    """One delivery vs its contract: expected vs actual price variance."""
    if contract.currency != delivery.currency:
        raise ContractComparisonError(
            f"Delivery {delivery.id!r} currency {delivery.currency!r} does not match contract "
            f"{contract.id!r} currency {contract.currency!r}"
        )
    if contract.customer != delivery.customer:
        raise ContractComparisonError(
            f"Delivery {delivery.id!r} customer {delivery.customer!r} does not match contract "
            f"{contract.id!r} customer {contract.customer!r}"
        )
    expected = (delivery.qty * contract.unit_price).quantize(TWO)
    actual = delivery.amount().quantize(TWO)
    variance = actual - expected
    return {
        "delivery_id": delivery.id,
        "contract_id": contract.id,
        "customer": delivery.customer,
        "currency": delivery.currency,
        "qty": delivery.qty,
        "expected_price": contract.unit_price,
        "actual_price": delivery.unit_price,
        "expected_value": expected,
        "actual_value": actual,
        "variance": variance,
        "pct_change": pct_change(actual, expected),
    }


def expected_delivery_value(contract: Contract, deliveries: list[Delivery]) -> Decimal:
    """Total value a contract's deliveries should produce at the contractual price."""
    total = Decimal("0.00")
    for d in deliveries:
        if d.customer == contract.customer and d.currency == contract.currency:
            total = add(total, d.qty * contract.unit_price)
    return total.quantize(TWO)


def invoiced_value(contract: Contract, invoices: list[Invoice]) -> Decimal:
    """Total value invoiced to this contract's customer in the contract's currency."""
    total = Decimal("0.00")
    for inv in invoices:
        if inv.customer == contract.customer and inv.currency == contract.currency:
            total = add(total, inv.amount)
    return total.quantize(TWO)


def compare_dataset(dataset: FinancialDataset) -> dict:
    """Contract-by-contract comparison for every contract in the dataset."""
    results = []
    for contract in dataset.contracts:
        expected = expected_delivery_value(contract, dataset.deliveries)
        invoiced = invoiced_value(contract, dataset.invoices)
        per_delivery = [price_variance(contract, d) for d in dataset.deliveries
                        if d.customer == contract.customer and d.currency == contract.currency]
        actual_delivered_value = sum((d["actual_value"] for d in per_delivery), Decimal("0.00"))
        results.append({
            "contract_id": contract.id,
            "customer": contract.customer,
            "currency": contract.currency,
            "contract_unit_price": contract.unit_price,
            "expected_delivery_value": expected,
            "invoiced_value": invoiced,
            "actual_delivered_value": actual_delivered_value.quantize(TWO),
            "delivery_count": len(per_delivery),
            "invoice_count": sum(
                1 for i in dataset.invoices
                if i.customer == contract.customer and i.currency == contract.currency
            ),
            "invoice_vs_contract_variance": (invoiced - expected).quantize(TWO),
            "delivered_value_vs_contract_variance": (actual_delivered_value - expected).quantize(TWO),
            "per_delivery": per_delivery,
        })
    totals: dict[str, dict] = {}
    for r in results:
        cur = totals.setdefault(r["currency"], {
            "currency": r["currency"],
            "expected_delivery_value": Decimal("0.00"),
            "invoiced_value": Decimal("0.00"),
            "actual_delivered_value": Decimal("0.00"),
            "contract_count": 0,
            "delivery_count": 0,
            "invoice_count": 0,
        })
        cur["expected_delivery_value"] = add(cur["expected_delivery_value"], r["expected_delivery_value"])
        cur["invoiced_value"] = add(cur["invoiced_value"], r["invoiced_value"])
        cur["actual_delivered_value"] = add(cur["actual_delivered_value"], r["actual_delivered_value"])
        cur["contract_count"] += 1
        cur["delivery_count"] += r["delivery_count"]
        cur["invoice_count"] += r["invoice_count"]
    for cur in totals.values():
        cur["expected_delivery_value"] = cur["expected_delivery_value"].quantize(TWO)
        cur["invoiced_value"] = cur["invoiced_value"].quantize(TWO)
        cur["actual_delivered_value"] = cur["actual_delivered_value"].quantize(TWO)
    return {
        "contracts": results,
        "totals": totals,
    }
