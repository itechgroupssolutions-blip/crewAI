"""Typed financial records with strict parsing and validation.

Every record is validated on parse: amounts via parse_money, dates via ISO
format, currency via ISO-3. Invalid records raise FinancialRecordError —
never a silent fabricated value.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal

from app.services.financial.money import MoneyError, parse_money, validate_currency

_DATE_LEN = 10  # ISO YYYY-MM-DD


class FinancialRecordError(ValueError):
    """Raised on a malformed financial record — never a crash."""


def parse_date(value, field: str = "date") -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, str):
        text = value.strip()
        if len(text) in (10, 16, 19):
            try:
                return datetime.strptime(text[:10], "%Y-%m-%d").date()
            except ValueError as exc:
                raise FinancialRecordError(f"{field} is not an ISO date: {value!r}") from exc
    raise FinancialRecordError(f"{field} must be an ISO date string: {value!r}")


def parse_int(value, field: str, minimum=None, maximum=None) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError) as exc:
        raise FinancialRecordError(f"{field} must be an integer: {value!r}") from exc
    if minimum is not None and v < minimum:
        raise FinancialRecordError(f"{field} must be >= {minimum}")
    if maximum is not None and v > maximum:
        raise FinancialRecordError(f"{field} must be <= {maximum}")
    return v


@dataclass(frozen=True)
class Invoice:
    """A single invoice record."""

    id: str
    customer: str
    amount: object  # Decimal
    currency: str
    issue_date: date
    due_date: date
    paid_amount: object | None = None  # Decimal
    discount_amount: object = None  # Decimal
    discount_approved: bool = False

    @classmethod
    def from_dict(cls, d: dict) -> Invoice:
        if not isinstance(d, dict):
            raise FinancialRecordError("Invoice must be a mapping")
        try:
            invoice_id = str(d.get("id") or "").strip()
            if not invoice_id:
                raise FinancialRecordError("Invoice: id is required")
            customer = str(d.get("customer") or "").strip()
            if not customer:
                raise FinancialRecordError("Invoice: customer is required")
            amount = parse_money(d.get("amount"), "amount") if d.get("amount") is not None else None
            if amount is None:
                raise FinancialRecordError("Invoice: amount is required")
            if amount < 0:
                raise FinancialRecordError("Invoice: amount must be >= 0")
            currency = validate_currency(d.get("currency"))
            issue_date = parse_date(d.get("issue_date"), "issue_date")
            due_date = parse_date(d.get("due_date"), "due_date")
            if due_date < issue_date:
                raise FinancialRecordError("Invoice: due_date must be >= issue_date")
            paid = (
                parse_money(d.get("paid_amount"), "paid_amount")
                if d.get("paid_amount") is not None else None
            )
            discount = (
                parse_money(d.get("discount_amount"), "discount_amount")
                if d.get("discount_amount") is not None else None
            )
            approved = bool(d.get("discount_approved", False))
        except MoneyError as exc:
            raise FinancialRecordError(str(exc)) from exc
        if paid is not None and paid < 0:
            raise FinancialRecordError("Invoice: paid_amount must be >= 0")
        if discount is not None and discount < 0:
            raise FinancialRecordError("Invoice: discount_amount must be >= 0")
        return cls(
            id=invoice_id[:128],
            customer=customer[:200],
            amount=amount,
            currency=currency,
            issue_date=issue_date,
            due_date=due_date,
            paid_amount=paid,
            discount_amount=discount,
            discount_approved=approved,
        )


@dataclass(frozen=True)
class Payment:
    """A single payment against an invoice."""

    id: str
    invoice_id: str
    amount: object  # Decimal
    currency: str
    paid_date: date

    @classmethod
    def from_dict(cls, d: dict) -> Payment:
        if not isinstance(d, dict):
            raise FinancialRecordError("Payment must be a mapping")
        try:
            payment_id = str(d.get("id") or "").strip()
            if not payment_id:
                raise FinancialRecordError("Payment: id is required")
            invoice_id = str(d.get("invoice_id") or "").strip()
            if not invoice_id:
                raise FinancialRecordError("Payment: invoice_id is required")
            amount = parse_money(d.get("amount"), "amount") if d.get("amount") is not None else None
            if amount is None:
                raise FinancialRecordError("Payment: amount is required")
            currency = validate_currency(d.get("currency"))
            paid_date = parse_date(d.get("paid_date"), "paid_date")
        except MoneyError as exc:
            raise FinancialRecordError(str(exc)) from exc
        if amount < 0:
            raise FinancialRecordError("Payment: amount must be >= 0")
        return cls(
            id=payment_id[:128], invoice_id=invoice_id[:128],
            amount=amount, currency=currency, paid_date=paid_date,
        )


@dataclass(frozen=True)
class Delivery:
    """A single delivery/work-performed record."""

    id: str
    customer: str
    qty: object  # Decimal
    unit_price: object  # Decimal
    currency: str
    delivered_date: date

    @classmethod
    def from_dict(cls, d: dict) -> Delivery:
        if not isinstance(d, dict):
            raise FinancialRecordError("Delivery must be a mapping")
        try:
            delivery_id = str(d.get("id") or "").strip()
            if not delivery_id:
                raise FinancialRecordError("Delivery: id is required")
            customer = str(d.get("customer") or "").strip()
            if not customer:
                raise FinancialRecordError("Delivery: customer is required")
            qty = parse_money(d.get("qty"), "qty") if d.get("qty") is not None else None
            unit_price = parse_money(d.get("unit_price"), "unit_price") if d.get("unit_price") is not None else None
            currency = validate_currency(d.get("currency"))
            delivered_date = parse_date(d.get("delivered_date"), "delivered_date")
        except MoneyError as exc:
            raise FinancialRecordError(str(exc)) from exc
        if qty is None or qty < 0:
            raise FinancialRecordError("Delivery: qty must be >= 0")
        if unit_price is None or unit_price < 0:
            raise FinancialRecordError("Delivery: unit_price must be >= 0")
        return cls(
            id=delivery_id[:128], customer=customer[:200], qty=qty,
            unit_price=unit_price, currency=currency, delivered_date=delivered_date,
        )

    def amount(self):
        return (self.qty * self.unit_price).quantize(Decimal("0.01"), ROUND_HALF_EVEN)


@dataclass(frozen=True)
class Contract:
    """A single contract line with negotiated terms."""

    id: str
    customer: str
    unit_price: object  # Decimal
    currency: str

    @classmethod
    def from_dict(cls, d: dict) -> Contract:
        if not isinstance(d, dict):
            raise FinancialRecordError("Contract must be a mapping")
        try:
            contract_id = str(d.get("id") or "").strip()
            if not contract_id:
                raise FinancialRecordError("Contract: id is required")
            customer = str(d.get("customer") or "").strip()
            if not customer:
                raise FinancialRecordError("Contract: customer is required")
            unit_price = parse_money(d.get("unit_price"), "unit_price") if d.get("unit_price") is not None else None
            currency = validate_currency(d.get("currency"))
        except MoneyError as exc:
            raise FinancialRecordError(str(exc)) from exc
        if unit_price is None or unit_price < 0:
            raise FinancialRecordError("Contract: unit_price must be >= 0")
        return cls(id=contract_id[:128], customer=customer[:200], unit_price=unit_price, currency=currency)


@dataclass
class FinancialDataset:
    invoices: list[Invoice] = field(default_factory=list)
    payments: list[Payment] = field(default_factory=list)
    deliveries: list[Delivery] = field(default_factory=list)
    contracts: list[Contract] = field(default_factory=list)

    @classmethod
    def from_dict(cls, payload: dict) -> FinancialDataset:
        if not isinstance(payload, dict):
            raise FinancialRecordError("Dataset must be a mapping")
        ds = cls()
        parsed: dict = {}
        for key, parser in (("invoices", Invoice.from_dict), ("payments", Payment.from_dict),
                            ("deliveries", Delivery.from_dict), ("contracts", Contract.from_dict)):
            records = payload.get(key) or []
            if not isinstance(records, list):
                raise FinancialRecordError(f"{key} must be a list")
            parsed[key] = [parser(item) for item in records]
        ds.invoices = parsed["invoices"]
        ds.payments = parsed["payments"]
        ds.deliveries = parsed["deliveries"]
        ds.contracts = parsed["contracts"]
        return ds

    def currencies(self) -> list[str]:
        cur = {r.currency for r in (*self.invoices, *self.payments, *self.deliveries, *self.contracts)}
        return sorted(cur)
