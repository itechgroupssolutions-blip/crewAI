"""Decimal-safe arithmetic shared by every financial engine.

All money values are Decimal quantized to 2 places (ROUND_HALF_EVEN) once
they leave this module. Never use binary float arithmetic here — the spec
requires decimal-safe arithmetic end to end.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_EVEN, Decimal

TWO = Decimal("0.01")
ZERO = Decimal("0.00")

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


class MoneyError(ValueError):
    """Raised on unparseable money input — never a crash."""


def parse_money(value, field: str = "amount") -> Decimal:
    """Parse a money value: Decimal, int, numeric string, or $1,234.56."""
    if isinstance(value, Decimal):
        v = value
    elif isinstance(value, bool):
        raise MoneyError(f"{field} must be a number")
    elif isinstance(value, (int, float)):
        v = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise MoneyError(f"{field} is required")
        # Strip currency symbol + thousands separators — never guess at the locale.
        text = re.sub(r"[$€£¥]", "", text).replace(",", "")
        try:
            v = Decimal(text)
        except Exception as exc:
            raise MoneyError(f"{field} is not a valid money amount: {value!r}") from exc
    else:
        raise MoneyError(f"{field} must be a number")
    if not v.is_finite():
        raise MoneyError(f"{field} must be finite")
    return v.quantize(TWO, rounding=ROUND_HALF_EVEN)


def validate_currency(value) -> str:
    if not isinstance(value, str) or not _CURRENCY_RE.fullmatch(value.strip().upper()):
        raise MoneyError(f"Currency must be a 3-letter ISO code: {value!r}")
    return value.strip().upper()


def add(a, b) -> Decimal:
    result = parse_money(a) + parse_money(b)
    return result.quantize(TWO, rounding=ROUND_HALF_EVEN)


def subtract(a, b) -> Decimal:
    result = parse_money(a) - parse_money(b)
    return result.quantize(TWO, rounding=ROUND_HALF_EVEN)


def assert_same_currency(a: str, b: str) -> None:
    """Never combine currencies without a documented rate and date."""
    if validate_currency(a) != validate_currency(b):
        raise MoneyError(f"Cannot combine currencies: {a!r} vs {b!r}")


def pct_change(actual, baseline) -> Decimal:
    """Percent change of actual vs baseline. Returns Decimal (percent)."""
    a = parse_money(actual, "actual")
    b = parse_money(baseline, "baseline")
    if b == ZERO:
        return Decimal("0.00")
    result = (a - b) / b * Decimal(100)
    return result.quantize(TWO, rounding=ROUND_HALF_EVEN)


def format_money(amount, currency: str) -> str:
    """Deterministic display format: '1,234.56 USD'."""
    cur = validate_currency(currency)
    return f"{parse_money(amount):,.2f} {cur}"
