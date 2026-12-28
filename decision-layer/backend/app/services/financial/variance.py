"""Variance analysis — actual vs baseline.

Deterministic, decimal-safe. A baseline is only meaningful against an actual
in the same currency, so every comparison asserts currency equality.
"""

from __future__ import annotations

from decimal import Decimal

from app.services.financial.money import (
    format_money,
    parse_money,
    pct_change,
    validate_currency,
)

TWO = Decimal("0.01")


class VarianceError(ValueError):
    """Raised on malformed variance input or currency mismatch."""


def line_variance(actual, baseline, label: str, currency: str) -> dict:
    """Actual vs baseline for one line: variance and percent change."""
    actual_d = parse_money(actual, "actual")
    baseline_d = parse_money(baseline, "baseline")
    cur = assert_currency(currency)
    variance = (actual_d - baseline_d).quantize(TWO)
    return {
        "label": str(label).strip()[:200] or "line",
        "actual": actual_d.quantize(TWO),
        "baseline": baseline_d.quantize(TWO),
        "variance": variance,
        "pct_change": pct_change(actual_d, baseline_d),
        "currency": cur,
        "is_over": variance > 0,
        "is_under": variance < 0,
    }


def assert_currency(value) -> str:
    if not isinstance(value, str):
        raise VarianceError("currency must be a 3-letter ISO code")
    try:
        return validate_currency(value)
    except Exception as exc:
        raise VarianceError(str(exc)) from exc


def portfolio_variance(items: list[dict]) -> dict:
    """Total variance across line items. Currencies must match across lines —
    mixing currencies in one portfolio is never allowed."""
    if not items:
        return {"total_actual": Decimal("0.00"), "total_baseline": Decimal("0.00"),
                "total_variance": Decimal("0.00"), "pct_change": Decimal("0.00"), "currency": None}
    currency = items[0].get("currency")
    for item in items:
        if item.get("currency") != currency:
            raise VarianceError("line items must share a single currency")
    total_actual = sum((parse_money(i.get("actual"), "actual") for i in items), Decimal("0.00"))
    total_baseline = sum((parse_money(i.get("baseline"), "baseline") for i in items), Decimal("0.00"))
    return {
        "total_actual": total_actual.quantize(TWO),
        "total_baseline": total_baseline.quantize(TWO),
        "total_variance": (total_actual - total_baseline).quantize(TWO),
        "pct_change": pct_change(total_actual, total_baseline),
        "currency": currency,
        "line_count": len(items),
    }


def margin_summary(revenue, cost, currency: str) -> dict:
    """Revenue margin: absolute margin, percent margin, cost-to-revenue ratio."""
    rev = parse_money(revenue, "revenue")
    cost_d = parse_money(cost, "cost")
    cur = assert_currency(currency)
    margin = (rev - cost_d).quantize(TWO)
    margin_pct = Decimal("0.00")
    if rev > 0:
        margin_pct = (margin / rev * Decimal(100)).quantize(TWO)
    return {
        "revenue": rev.quantize(TWO),
        "cost": cost_d.quantize(TWO),
        "margin": margin,
        "margin_pct": margin_pct,
        "is_profitable": margin > 0,
        "currency": cur,
    }


def trend_series(values: list[tuple[str, object]], currency: str) -> dict:
    """Period-over-period trend. Values are [(label, amount), ...].

    Each period's change is expressed vs the previous period. Never combines
    currencies.
    """
    if not values:
        return {"currency": assert_currency(currency), "periods": [], "total": Decimal("0.00")}
    cur = assert_currency(currency)
    periods = []
    total = Decimal("0.00")
    for i, (label, value) in enumerate(values):
        amount = parse_money(value, "period total")
        total = total + amount
        if i == 0:
            change = None
            pct = None
        else:
            prev = parse_money(values[i - 1][1], "previous period")
            change = (amount - prev).quantize(TWO)
            pct = pct_change(amount, prev) if prev > 0 else None
        periods.append({
            "label": str(label).strip()[:200] or f"period {i + 1}",
            "amount": amount.quantize(TWO),
            "change_vs_previous": change,
            "pct_change_vs_previous": pct,
        })
    return {"currency": cur, "periods": periods, "total": total.quantize(TWO)}


def variance_explanation(line: dict, currency: str) -> str:
    """Human-readable explanation of a single variance line."""
    cur = assert_currency(currency)
    direction = "over baseline" if line.get("is_over") else "under baseline"
    amount = line.get("variance")
    pct = line.get("pct_change")
    label = line.get("label", "Line")
    return (
        f"{label}: {format_money(amount, cur)} {direction} "
        f"({format_money(line.get('baseline', 0), cur)} baseline, "
        f"{pct}% change)."
    )
