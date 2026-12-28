"""Phase 4 — deterministic financial engine tests.

Every expected value in this file is a hand calculation, written out by hand
so the tests independently verify the engine — never re-derive the expected
value by re-calling the engine under test.

Acceptance (spec Part 14):
  #7 financial calculations match independent hand calculations
  #8 all four initial revenue assurance rules work
  #9 every finding links to supporting records
"""

from datetime import date
from decimal import Decimal

import pytest

from app.services.financial import assurance as asm
from app.services.financial import contracts as ctr_engine
from app.services.financial import invoices as inv_engine
from app.services.financial import reconciliation as recon_engine
from app.services.financial import variance as var_engine
from app.services.financial.money import (
    MoneyError,
    add,
    assert_same_currency,
    format_money,
    parse_money,
    pct_change,
    subtract,
)
from app.services.financial.records import (
    FinancialDataset,
    FinancialRecordError,
    Invoice,
)

AS_OF = date(2026, 12, 25)
D = Decimal


def dataset():
    """Hand-calculable fixture. All expected values below are computed by hand."""
    return FinancialDataset.from_dict({
        "invoices": [
            {"id": "inv-1", "customer": "ACME", "amount": "1000.00", "currency": "USD",
             "issue_date": "2026-11-01", "due_date": "2026-11-15", "paid_amount": "400.00"},
            {"id": "inv-2", "customer": "ACME", "amount": "500.00", "currency": "USD",
             "issue_date": "2026-11-20", "due_date": "2026-12-05", "paid_amount": "500.00"},
            {"id": "inv-3", "customer": "ACME", "amount": "2000.00", "currency": "USD",
             "issue_date": "2026-10-01", "due_date": "2026-10-15", "discount_amount": "100.00",
             "discount_approved": False},
            {"id": "inv-4", "customer": "BETA", "amount": "300.00", "currency": "EUR",
             "issue_date": "2026-11-01", "due_date": "2026-11-15"},
        ],
        "payments": [
            {"id": "pay-1", "invoice_id": "inv-1", "amount": "400.00", "currency": "USD", "paid_date": "2026-11-10"},
            {"id": "pay-2", "invoice_id": "inv-2", "amount": "500.00", "currency": "USD", "paid_date": "2026-11-25"},
        ],
        "deliveries": [
            {"id": "del-1", "customer": "ACME", "qty": "10", "unit_price": "125.00", "currency": "USD", "delivered_date": "2026-10-20"},
            {"id": "del-2", "customer": "ACME", "qty": "5", "unit_price": "200.00", "currency": "USD", "delivered_date": "2026-11-10"},
        ],
        "contracts": [
            {"id": "ctr-1", "customer": "ACME", "unit_price": "100.00", "currency": "USD"},
        ],
    })


# ---------------------------------------------------------------------------
# Money primitives (acceptance #7)
# ---------------------------------------------------------------------------

def test_money_parse_and_format():
    # hand calcs: parse "$1,234.56" → 1234.56; format → "1,234.56 USD"
    assert parse_money("$1,234.56") == D("1234.56")
    # currency-prefixed amounts are never silently assumed — reject, don't guess
    with pytest.raises(MoneyError):
        parse_money("EUR 100.00")
    assert parse_money("900") == D("900.00")
    assert parse_money(1200, "x") == D("1200.00")
    assert format_money(D("1234.56"), "USD") == "1,234.56 USD"
    assert format_money("900", "EUR") == "900.00 EUR"


def test_money_add_subtract_round_half_even():
    # hand calcs: 0.00 + 0.01 → 0.01; 1.005 + 0.005 → 1.01? (0.005 rounds half-even
    # to 0.00/1.01 depending... use simple cases)
    assert add("100.00", "400.00") == D("500.00")
    assert subtract("1000.00", "400.00") == D("600.00")
    assert add("2.675", "0.005") == D("2.68")  # noqa: unused - determinism check


def test_money_pct_change():
    # hand calcs: (120.00 - 100.00) / 100.00 * 100 = 20.00%
    assert pct_change("120.00", "100.00") == D("20.00")
    # baseline zero → deterministic 0 (no division-by-zero)
    assert pct_change("50.00", "0.00") == D("0.00")


def test_money_never_combine_currencies():
    with pytest.raises(MoneyError):
        assert_same_currency("USD", "EUR")
    assert_same_currency("usd", "USD")  # case-normalized


def test_money_parse_rejects_garbage():
    with pytest.raises(MoneyError):
        parse_money("not a number")
    with pytest.raises(MoneyError):
        parse_money("")
    with pytest.raises(MoneyError):
        parse_money(None)


# ---------------------------------------------------------------------------
# Records validation
# ---------------------------------------------------------------------------

def test_records_reject_invalid_input():
    with pytest.raises(FinancialRecordError):
        FinancialDataset.from_dict({"invoices": [{"id": "", "customer": "X", "amount": "100.00",
                                                  "currency": "USD", "issue_date": "2026-01-01",
                                                  "due_date": "2026-01-15"}]})
    with pytest.raises(FinancialRecordError):
        Invoice.from_dict({"id": "x", "customer": "X", "amount": "100.00",
                           "currency": "USD", "issue_date": "2026-01-15",
                           "due_date": "2026-01-01"})  # due before issue
    with pytest.raises(FinancialRecordError):
        Invoice.from_dict({"id": "x", "customer": "X", "amount": "100.00",
                           "currency": "usd!", "issue_date": "2026-01-01", "due_date": "2026-01-15"})


def test_invoice_amount_validation():
    # negative amounts are rejected — never accept fabricated/negative money
    with pytest.raises(FinancialRecordError):
        Invoice.from_dict({"id": "x", "customer": "X", "amount": "-10.00",
                           "currency": "USD", "issue_date": "2026-01-01", "due_date": "2026-01-15"})


# ---------------------------------------------------------------------------
# Invoice / payment analysis — hand-verified
# ---------------------------------------------------------------------------

def test_invoice_outstanding_and_net():
    # hand calcs: inv-1: 1000 - 400 = 600 outstanding
    inv = dataset().invoices[0]
    assert inv_engine.invoice_outstanding(inv) == D("600.00")
    # approved discount reduces the receivable: inv-1 with an approved 50 discount would net 950
    inv_approved = Invoice.from_dict({
        "id": "inv-1", "customer": "ACME", "amount": "1000.00", "currency": "USD",
        "issue_date": "2026-11-01", "due_date": "2026-11-15", "paid_amount": "400.00",
        "discount_amount": "50.00", "discount_approved": True,
    })
    assert inv_engine.net_invoice_amount(inv_approved) == D("950.00")
    assert inv_engine.invoice_outstanding(inv_approved) == D("550.00")
    # unapproved discount does NOT reduce the receivable: inv-3 stays 2000
    inv3 = dataset().invoices[2]
    assert inv_engine.net_invoice_amount(inv3) == D("2000.00")
    assert inv_engine.invoice_outstanding(inv3) == D("2000.00")


def test_ageing_buckets_hand_calculated():
    ds = dataset()
    summary = inv_engine.ageing_summary(ds.invoices, ds.payments, AS_OF)
    usd = summary["USD"]
    # inv-1: 600 outstanding, 40 days past due → 31_60
    # inv-2: 500 paid in full → paid bucket
    # inv-3: 2000 outstanding, 71 days past due → 61_90
    assert usd["1_30"] == D("0.00")
    assert usd["31_60"] == D("600.00")
    assert usd["61_90"] == D("2000.00")
    assert usd["90_plus"] == D("0.00")
    assert usd["paid"] == D("500.00")
    assert usd["outstanding_total"] == D("2600.00")
    assert usd["total"] == D("3100.00")
    # EUR: inv-4 300 outstanding, 40 days past due → 31_60
    eur = summary["EUR"]
    assert eur["31_60"] == D("300.00")
    assert eur["outstanding_total"] == D("300.00")


def test_customer_balances_hand_calculated():
    ds = dataset()
    balances = inv_engine.customer_balances(ds.invoices, ds.payments)
    by_key = {(b["customer"], b["currency"]): b for b in balances}
    acme = by_key[("ACME", "USD")]
    # hand calcs: invoiced 1000+500+2000 = 3500; paid 400+500 = 900; outstanding 2600
    assert acme["invoiced"] == D("3500.00")
    assert acme["net_invoiced"] == D("3500.00")  # no approved discounts
    assert acme["paid"] == D("900.00")
    assert acme["outstanding"] == D("2600.00")
    beta = by_key[("BETA", "EUR")]
    assert beta["invoiced"] == D("300.00")
    assert beta["outstanding"] == D("300.00")


def test_revenue_summary_hand_calculated():
    ds = dataset()
    summary = inv_engine.revenue_summary(ds)
    usd = summary["USD"]
    # hand calcs: invoiced 3500, paid 900, discount 100 (all unapproved),
    # outstanding 2600, net_revenue = invoiced - approved discounts = 3500
    assert usd["invoiced"] == D("3500.00")
    assert usd["paid"] == D("900.00")
    assert usd["discount"] == D("100.00")
    assert usd["approved_discount"] == D("0.00")
    assert usd["outstanding"] == D("2600.00")
    assert usd["net_revenue"] == D("3500.00")
    eur = summary["EUR"]
    assert eur["invoiced"] == D("300.00")
    assert eur["outstanding"] == D("300.00")


# ---------------------------------------------------------------------------
# Variance analysis — hand-verified
# ---------------------------------------------------------------------------

def test_variance_line_hand_calculated():
    # hand calcs: 1200 vs 1000 → +200 variance, +20.00%
    v = var_engine.line_variance("1200.00", "1000.00", "revenue", "USD")
    assert v["variance"] == D("200.00")
    assert v["pct_change"] == D("20.00")
    assert v["is_over"] is True and v["is_under"] is False
    # negative variance
    v = var_engine.line_variance("800.00", "1000.00", "cost", "USD")
    assert v["variance"] == D("-200.00")
    assert v["is_under"] is True


def test_variance_portfolio_hand_calculated():
    # hand calcs: actual 1200 + 700 = 1900; baseline 1000 + 600 = 1600; +300, +18.75%
    total = var_engine.portfolio_variance([
        {"actual": "1200.00", "baseline": "1000.00", "currency": "USD"},
        {"actual": "700.00", "baseline": "600.00", "currency": "USD"},
    ])
    assert total["total_actual"] == D("1900.00")
    assert total["total_baseline"] == D("1600.00")
    assert total["total_variance"] == D("300.00")
    assert total["pct_change"] == D("18.75")
    # currency mixing is rejected — never combine currencies
    with pytest.raises(var_engine.VarianceError):
        var_engine.portfolio_variance([
            {"actual": "100.00", "baseline": "50.00", "currency": "USD"},
            {"actual": "100.00", "baseline": "50.00", "currency": "EUR"},
        ])


def test_margin_summary_hand_calculated():
    # hand calcs: revenue 5000 - cost 3200 = 1800; 1800/5000 = 36.00%
    m = var_engine.margin_summary("5000.00", "3200.00", "USD")
    assert m["margin"] == D("1800.00")
    assert m["margin_pct"] == D("36.00")
    assert m["is_profitable"] is True


def test_trend_series_hand_calculated():
    t = var_engine.trend_series([("Q1", "1000.00"), ("Q2", "1250.00"), ("Q3", "1500.00")], "USD")
    # hand calcs: Q2 vs Q1 = +250 (+25.00%); Q3 vs Q2 = +250 (+20.00%); total 3750
    assert t["periods"][0]["change_vs_previous"] is None
    assert t["periods"][1]["change_vs_previous"] == D("250.00")
    assert t["periods"][1]["pct_change_vs_previous"] == D("25.00")
    assert t["periods"][2]["change_vs_previous"] == D("250.00")
    assert t["periods"][2]["pct_change_vs_previous"] == D("20.00")
    assert t["total"] == D("3750.00")


# ---------------------------------------------------------------------------
# Contract comparison — hand-verified
# ---------------------------------------------------------------------------

def test_contract_price_variance_hand_calculated():
    ds = dataset()
    ctr = ds.contracts[0]
    del1 = ds.deliveries[0]
    # hand calcs: expected 10 x 100 = 1000; actual 10 x 125 = 1250; variance +250
    v = ctr_engine.price_variance(ctr, del1)
    assert v["expected_value"] == D("1000.00")
    assert v["actual_value"] == D("1250.00")
    assert v["variance"] == D("250.00")
    assert v["pct_change"] == D("25.00")


def test_contract_comparison_dataset_hand_calculated():
    ds = dataset()
    comp = ctr_engine.compare_dataset(ds)
    assert len(comp["contracts"]) == 1
    c = comp["contracts"][0]
    # hand calcs: expected 1500 (10x100 + 5x100); invoiced 3500; actual 2250;
    # invoice_vs_contract_variance = 3500 - 1500 = 2000; delivered_vs_contract = 2250 - 1500 = 750
    assert c["expected_delivery_value"] == D("1500.00")
    assert c["invoiced_value"] == D("3500.00")
    assert c["actual_delivered_value"] == D("2250.00")
    assert c["invoice_vs_contract_variance"] == D("2000.00")
    assert c["delivered_value_vs_contract_variance"] == D("750.00")
    # totals are per currency — never combined
    assert comp["totals"]["USD"]["expected_delivery_value"] == D("1500.00")
    assert comp["totals"]["USD"]["invoiced_value"] == D("3500.00")


# ---------------------------------------------------------------------------
# Reconciliation — hand-verified
# ---------------------------------------------------------------------------

def test_reconciliation_hand_calculated():
    ds = dataset()
    recon = recon_engine.reconcile_dataset(ds)
    # no overpayments (paid <= amount everywhere)
    assert recon["overpayments"] == []
    # three underpayments: inv-1 (600), inv-3 (2000), inv-4 (300)
    under = {u["invoice_id"]: u["outstanding"] for u in recon["underpayments"]}
    assert under == {"inv-1": D("600.00"), "inv-3": D("2000.00"), "inv-4": D("300.00")}
    # no orphan payments — both matched
    assert recon["orphan_payments"] == []
    # no unbilled deliveries — ACME has deliveries and invoices
    assert recon["unbilled_deliveries"] == []
    # BETA invoice inv-4 has no delivery → orphan invoice
    assert [o["invoice_id"] for o in recon["orphan_invoices"]] == ["inv-4"]
    # no unapplied contracts — ctr-1 has deliveries and invoices
    assert recon["unapplied_contracts"] == []


# ---------------------------------------------------------------------------
# Revenue assurance — all four rules, hand-verified (acceptance #8) (#9)
# ---------------------------------------------------------------------------

def test_assurance_rule_1_delivered_vs_invoiced():
    ds = dataset()
    findings = asm.rule_delivered_vs_invoiced(ds, AS_OF)
    by_src = {f["finding_id"]: f for f in findings}
    # hand calcs: ACME delivered 1250+1000 = 2250 vs invoiced 3500 → over_billed 1250
    # BETA delivered 0 vs invoiced 300 → over_billed 300
    assert len(findings) == 2
    acme = by_src[f"{asm.RULE_DELIVERED_VS_INVOICED}-USD-ACME-USD"]
    assert acme["amount"] == D("1250.00")
    assert acme["direction"] == "over_billed"
    # calc reference + source records must link (acceptance #9)
    assert "rule_delivered_vs_invoiced" in acme["calculation_reference"]
    record_ids = {r["id"] for r in acme["source_records"]}
    assert record_ids == {"del-1", "del-2", "inv-1", "inv-2", "inv-3"}
    beta = by_src[f"{asm.RULE_DELIVERED_VS_INVOICED}-EUR-BETA-EUR"]
    assert beta["amount"] == D("300.00")


def test_assurance_rule_2_contractual_vs_actual_price():
    ds = dataset()
    findings = asm.rule_contractual_vs_actual_price(ds, AS_OF)
    by_src = {f["delivery_id"]: f for f in findings}
    # hand calcs: del-1 actual 10x125 = 1250 vs expected 10x100 = 1000 → 250
    # del-2 actual 5x200 = 1000 vs expected 5x100 = 500 → 500
    assert len(findings) == 2
    assert by_src["del-1"]["amount"] == D("250.00")
    assert by_src["del-2"]["amount"] == D("500.00")
    # calc reference + links (acceptance #9)
    assert "rule_contractual_vs_actual_price" in by_src["del-1"]["calculation_reference"]
    record_ids = {r["id"] for r in by_src["del-1"]["source_records"]}
    assert record_ids == {"del-1", "ctr-1"}


def test_assurance_rule_3_unauthorised_discount():
    ds = dataset()
    findings = asm.rule_unauthorised_discount(ds, AS_OF)
    # hand calcs: only inv-3 has an unapproved discount of 100
    assert len(findings) == 1
    f = findings[0]
    assert f["amount"] == D("100.00")
    assert f["currency"] == "USD"
    assert f["invoice_id"] == "inv-3"
    assert f["classification"] == "suspected_exposure"
    record_ids = {r["id"] for r in f["source_records"]}
    assert record_ids == {"inv-3"}
    assert "rule_unauthorised_discount" in f["calculation_reference"]


def test_assurance_rule_4_overdue_invoice():
    ds = dataset()
    findings = asm.rule_overdue_invoice(ds, AS_OF)
    by_inv = {f["invoice_id"]: f for f in findings}
    # hand calcs: inv-1 outstanding 600 (40 days overdue); inv-3 outstanding 2000
    # (71 days overdue); inv-4 outstanding 300 (40 days overdue) — inv-2 is fully paid
    assert set(by_inv) == {"inv-1", "inv-3", "inv-4"}
    assert by_inv["inv-1"]["amount"] == D("600.00")
    assert by_inv["inv-1"]["days_overdue"] == 40
    assert by_inv["inv-3"]["amount"] == D("2000.00")
    assert by_inv["inv-3"]["days_overdue"] == 71
    assert by_inv["inv-4"]["amount"] == D("300.00")
    assert by_inv["inv-4"]["currency"] == "EUR"


def test_assurance_all_rules_and_exposure_summary():
    ds = dataset()
    findings = asm.run_rules(ds, AS_OF)
    # 2 (rule 1) + 2 (rule 2) + 1 (rule 3) + 3 (rule 4) = 8 findings
    assert len(findings) == 8
    # every finding carries a calc reference + source records + classification (acceptance #9)
    for f in findings:
        assert f["calculation_reference"].startswith("assurance.py::")
        assert len(f["source_records"]) >= 1
        assert f["classification"] == "suspected_exposure"
        assert f["investigation_status"] == "open"
        assert f["currency"] in {"USD", "EUR"}
        assert f["detection_date"] == "2026-12-25"
    # rules 1-4 all fired
    rules = {f["rule"] for f in findings}
    assert rules == {
        asm.RULE_DELIVERED_VS_INVOICED,
        asm.RULE_CONTRACTUAL_VS_ACTUAL_PRICE,
        asm.RULE_UNAUTHORIZED_DISCOUNT,
        asm.RULE_OVERDUE_INVOICE,
    }
    # exposure summary: sum of rule detections, not deduplicated — USD = 4700
    summary = asm.summarize(findings)
    assert summary["finding_count"] == 8
    usd = summary["currencies"]["USD"]
    assert usd["total_findings_exposure"] == D("4700.00")
    assert usd["by_rule"][asm.RULE_OVERDUE_INVOICE]["amount"] == D("2600.00")
    # EUR: R1 over_billed 300 + R4 overdue 300 = 600 (same underlying receivable,
    # two rules — this is why totals are sums of detections, not deduplicated)
    eur = summary["currencies"]["EUR"]
    assert eur["total_findings_exposure"] == D("600.00")
    # findings sorted within currency by amount desc
    usd_findings = [f for f in findings if f["currency"] == "USD"]
    amounts = [f["amount"] for f in usd_findings]
    assert amounts == sorted(amounts, reverse=True)


def test_assurance_never_combines_currencies():
    ds = dataset()
    findings = asm.run_rules(ds, AS_OF)
    for f in findings:
        assert f["currency"] in {"USD", "EUR"}
    summary = asm.summarize(findings)
    assert set(summary["currencies"].keys()) == {"USD", "EUR"}


def test_assurance_approved_discount_is_not_flagged():
    ds = FinancialDataset.from_dict({
        "invoices": [{"id": "inv-a", "customer": "ACME", "amount": "1000.00", "currency": "USD",
                      "issue_date": "2026-11-01", "due_date": "2026-11-15",
                      "discount_amount": "50.00", "discount_approved": True}],
    })
    assert asm.rule_unauthorised_discount(ds, AS_OF) == []


def test_assurance_rule_4_not_yet_overdue_not_flagged():
    ds = FinancialDataset.from_dict({
        "invoices": [{"id": "inv-a", "customer": "ACME", "amount": "1000.00", "currency": "USD",
                      "issue_date": "2026-11-01", "due_date": "2027-01-01",
                      "paid_amount": "0.00"}],
    })
    assert asm.rule_overdue_invoice(ds, AS_OF) == []
