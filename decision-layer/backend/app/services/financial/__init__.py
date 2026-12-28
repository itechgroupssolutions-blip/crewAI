"""Phase 4 — financial intelligence engines.

Deterministic, decimal-safe financial calculations. No LLM anywhere in this
package: every number is produced by plain code from parsed records, and
the spec requires independent hand calculations to match (acceptance #7).

Financial intelligence never combines currencies without a documented rate
(acceptance: the money module raises on cross-currency arithmetic).
"""

from app.services.financial.money import (
    MoneyError,
    add,
    format_money,
    parse_money,
    pct_change,
    subtract,
)
from app.services.financial.records import (
    Contract,
    Delivery,
    FinancialDataset,
    FinancialRecordError,
    Invoice,
    Payment,
)

__all__ = [
    "Contract",
    "Delivery",
    "FinancialDataset",
    "FinancialRecordError",
    "Invoice",
    "MoneyError",
    "Payment",
    "add",
    "format_money",
    "parse_money",
    "pct_change",
    "subtract",
]
