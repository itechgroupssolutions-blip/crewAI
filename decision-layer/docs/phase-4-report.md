# Decision Layer — Phase 4 Report

**Phase:** 4 — Financial intelligence
**Date:** 2026-12-25
**Branch:** `arena/bd41426a-crewai`
**Status:** BUILT AND VERIFIED — backend only (no new frontend surface; Financial Analysis nav item keeps its phase badge), **140/140 tests**, ruff clean. Live verification pending browser sign-in (SSO-gated).

---

## What was built

### Deterministic financial engines — `backend/app/services/financial/`

No LLM anywhere in this package. Every number comes from plain, reproducible code over the records actually supplied to it.

| Module | Responsibility |
|---|---|
| `money.py` | Decimal-safe arithmetic: `parse_money` (strips `$€£¥` + commas, never guesses locale), `validate_currency` (`^[A-Z]{3}$`), `add`/`subtract` (ROUND_HALF_EVEN), `pct_change`, `assert_same_currency` (never combine currencies without a documented rate + date), `format_money`. |
| `records.py` | Strict record parsing/validation: `Invoice` (amount >= 0, issue <= due, recorded paid/discount ages), `Payment` (amount >= 0), `Delivery` (qty >= 0, unit_price >= 0), `Contract` (unit_price >= 0), `FinancialDataset` (parses a caller-supplied payload; `FinancialRecordError` on anything malformed — never a silent default). |
| `invoices.py` | Invoice/payment analysis: `net_invoice_amount` (only an **approved** discount reduces the receivable), `outstanding`, `ageing_summary` (current / 1_30 / 31_60 / 61_90 / 90_plus / paid, per currency), `customer_balances` (per customer per currency), `revenue_summary` (invoiced / paid / discount / outstanding / approved discount / net revenue per currency). |
| `variance.py` | **Actual vs baseline**: `line_variance` (variance + pct change + over/under flag), `portfolio_variance` (currency-consistent totals), `margin_summary` (margin amount + percent), `trend_series` (period-over-period change), `variance_explanation` (human-readable, currency-explicit). |
| `contracts.py` | Contract comparison: `price_variance` (expected vs actual per delivery), `expected_delivery_value`, `invoiced_value`, `compare_dataset` (per-contract + per-currency totals — **totals are per currency, never combined**). |
| `reconciliation.py` | Cross-record reconciliation: overpayments, underpayments, orphan payments, unbilled deliveries, invoices without delivery evidence, unapplied contracts — each item carries its own record IDs. |
| `assurance.py` | Revenue assurance rules engine — **the four initial rules**, each producing findings with ID + rule + description + source records + calc reference + amount + currency + detection date + confidence + investigation status: **R1** delivered work vs invoices (under-billed / over-billed), **R2** contractual vs actual price (per delivery), **R3** unauthorised discount (discount_amount > 0 with no approval recorded), **R4** overdue invoice (outstanding > 0 past due date). |
| `serialization.py` | `json_safe` — Decimal/date/datetime → JSON-safe primitives. The orchestrator persists outputs via plain `json.dumps`; every engine result crosses this boundary. |

### Agents — wired into the agent registry (`backend/app/services/orchestrator/registry.py`)

| Agent | Kind | Engines wired |
|---|---|---|
| **Financial Intelligence** (`financial-intelligence`) — agent 2.3 | `financial-analyst` | reconciliation, invoice/payment analysis, ageing, customer balances, contract comparison, trend series, variance explanations |
| **Revenue Assurance** (`revenue-assurance`) — agent 2.4 | `revenue-assurance` | the four revenue assurance rules + exposure summary |

Both accept a caller-supplied financial dataset in `inputs.dataset` (string-typed amounts, ISO dates — validated by `records.py`) plus optional `as_of` (defaults to the run date; callers that want reproducible results pin it). Both return JSON-serializable output. Neither calls the gateway — engines are in-process services, not tools. Both fail closed (`AgentExecutionError`) on a missing/malformed dataset. Their outputs are the deterministic data only — **no LLM, no approval, no advice to approve or pay**.

Outputs (agent 2.3): financial summary, receivables ageing, customer balances, revenue trend, contract comparison, variance explanations, reconciliation summary, unresolved differences (each with its record IDs), calculation references, source references.
Outputs (agent 2.4): findings (ID, rule, description, source records, calc reference, amount + currency, detection date, confidence, classification, investigation status), exposure summary by currency (per-rule breakdown — sums of detections, explicitly **not** deduplicated), rules fired, source references, guardrails.

### Guardrails honoured

- **All calculations deterministic + decimal-safe** — `Decimal`, `ROUND_HALF_EVEN`, quantized to 2dp; never float arithmetic.
- **No cross-currency arithmetic** — every total is emitted per currency; `assert_same_currency` is used where two values must combine; portfolio totals are per currency.
- **No fabricated data** — the dataset is caller-supplied; missing/malformed data fails the task, never falls back to invented numbers.
- **Detected ≠ confirmed loss** — every finding defaults to `suspected_exposure`, `investigation_status: open`, deterministic confidence; only a human with evidence can move it to `verified_loss` / `recovered_money`.
- **Every finding links to supporting records** (spec acceptance #9) — `source_records` present on every finding; the exposure summary is a clearly labeled sum of detections, never a fake "deduplicated" total.

### Tests (`backend/tests/test_financial_engines.py` — 26 tests, `backend/tests/test_financial_agents.py` — 11 tests)

- **Hand-verification** (acceptance #7): every expected value in the suite is a by-hand calculation — e.g. USD ageing fixtures (600.00 in `31_60`, 2000.00 in `61_90`), contract variance (expected 10×100 = 1000 vs actual 10×125 = 1250 → 250.00), margin (5000 − 3200 = 1800 → 36.00%), trend (Q2 vs Q1 +250 → +25.00%), portfolio (1900 vs 1600 → +18.75%), exposure (USD 4700.00 across 6 detections).
- **All four rules fire** (acceptance #8): R1 (2 findings: ACME over-billed 1250.00, BETA 300.00), R2 (2 findings: del-1 250.00, del-2 500.00), R3 (1 finding: 100.00), R4 (3 findings: 600.00/2000.00/300.00).
- **Every finding links to records** (acceptance #9).
- **Agents**: registered, JSON-safe, deterministic (same inputs → identical output), missing/malformed datasets fail closed, exposure guardrails, end-to-end execution through the real orchestrator (submit → execute → succeeded + persisted output).

Full backend suite: **140 passed** (103 baseline + 37 new). Ruff clean (`app/`, `tests/`).

---

## Not built / deferred

- **Frontend financial surfaces** — unchanged; Financial Analysis nav remains a phase badge. A live financial dashboard is Phase 7 territory.
- **Database persistence for financial datasets** — the dataset stays caller-supplied (no new tables). A case-level financial upload/persistence layer is a later phase.
- **Cross-currency consolidation** — intentionally not built; would require an explicit documented FX rate + date. Any "total revenue across currencies" is deliberately unavailable.
- **Reconciliation of multi-entity or split-invoice states** — heuristic, not a full ledger; items flagged with record IDs for human review.
- **`verified_loss` / `recovered_money` states** — built into the findings model but never set by the agent; they require human evidence.

## Known limitations

- Receivables ageing bucket assignment for "paid" invoices counts fully-collected invoice amounts; partially-paid invoices still land in an overdue bucket (their recorded payments reduce their outstanding).
- Contract comparison matches deliveries to contracts by customer + currency, not by explicit contract-delivery linkage — a dataset without that linkage gets a conservative per-customer comparison.
- Exposure summary totals are sums of rule detections and may double-count the same underlying receivable (e.g. an unpaid and over-billed invoice may be flagged by two rules). The findings list is the primary output; a deduplicated "net exposure" is intentionally not invented without a defined concept of it.

## Defects

None outstanding. One correctness gap was found and fixed during construction: customer balances and revenue summary initially used the gross invoiced amount for the receivable; they now net out only approved discounts (unapproved discounts are flagged by R3, not silently absorbed into a balance).

## Next steps

1. Phase 5 — investigation and verification: independent verification agent + verification gates.
2. Wire the Financial Intelligence / Revenue Assurance agents into a case-level workflow (a dataset upload path feeding the engines).
3. When a real case-to-financial dataset binding exists, persist datasets (new schema) — a deliberately separate, reviewed decision.
