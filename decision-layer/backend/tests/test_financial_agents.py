"""Phase 4 — financial agent wiring tests.

Agents 2.3 (Financial Intelligence) and 2.4 (Revenue Assurance) execute
through the real registry, the same path the orchestrator uses, so a test
failure here means the wiring — not just the engine — is broken.
"""

import json
import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.db.session import _SessionFactory
from app.services.orchestrator import Orchestrator
from app.services.orchestrator.contracts import GatewayContext
from app.services.orchestrator.registry import (
    AgentExecutionError,
    AgentRegistry,
)


def sample_dataset():
    # Same shape as the engine fixture — hand-calculable (see test_financial_engines).
    return {
        "invoices": [
            {"id": "inv-1", "customer": "ACME", "amount": "1000.00", "currency": "USD",
             "issue_date": "2026-11-01", "due_date": "2026-11-15", "paid_amount": "400.00"},
            {"id": "inv-2", "customer": "ACME", "amount": "500.00", "currency": "USD",
             "issue_date": "2026-11-20", "due_date": "2026-12-05", "paid_amount": "500.00"},
            {"id": "inv-3", "customer": "ACME", "amount": "2000.00", "currency": "USD",
             "issue_date": "2026-10-01", "due_date": "2026-10-15", "discount_amount": "100.00",
             "discount_approved": False},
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
    }


class NoGateway:
    """The financial agents never call the gateway — a call here is a bug."""

    def call(self, tool, args):
        raise RuntimeError("financial agents must not call the tool gateway")


def make_ctx():
    return GatewayContext(
        gateway=NoGateway(),
        company_id="company-test",
        task_id="task-test",
        agent_type="",
        case_id=None,
        user_id=None,
    )


# ---------------------------------------------------------------------------
# Registry wiring
# ---------------------------------------------------------------------------

def test_registry_lists_phase_4_agents():
    specs = {s.id: s for s in AgentRegistry().list()}
    assert "financial-intelligence" in specs
    assert "revenue-assurance" in specs
    fin = specs["financial-intelligence"]
    assert fin.kind == "financial-analyst"
    assert "reconciliation" in fin.capabilities
    assert fin.allowed_tools == []  # engines are in-process services, not gateway tools
    rev = specs["revenue-assurance"]
    assert rev.kind == "revenue-assurance"
    assert "detection" in rev.capabilities
    assert rev.allowed_tools == []


# ---------------------------------------------------------------------------
# Financial Intelligence executor
# ---------------------------------------------------------------------------

def test_financial_intelligence_full_analysis():
    registry = AgentRegistry()
    executor = registry.executor("financial-intelligence")
    result = executor({"dataset": sample_dataset(), "as_of": "2026-12-25"}, make_ctx())

    # JSON-serializable output (orchestrator persists via json.dumps)
    json.dumps(result)

    assert result["agent"] == "financial-intelligence"
    assert result["as_of"] == "2026-12-25"
    assert result["as_of_source"] == "input"

    # Financial summary (hand-verified in test_financial_engines)
    summary = result["financial_summary"]["USD"]
    assert summary["invoiced"] == "3500.00"
    assert summary["paid"] == "900.00"
    assert summary["outstanding"] == "2600.00"

    # Receivables ageing has both outstanding total and paid bucket
    ageing = result["receivables_ageing"]["USD"]
    assert ageing["31_60"] == "600.00"
    assert ageing["61_90"] == "2000.00"
    assert ageing["paid"] == "500.00"

    # Customer balances mention every customer in the dataset
    balances = {(b["customer"], b["currency"]): b for b in result["customer_balances"]}
    assert ("ACME", "USD") in balances
    assert balances[("ACME", "USD")]["outstanding"] == "2600.00"

    # Contract comparison present per contract
    assert len(result["contract_comparison"]["contracts"]) == 1
    ctr = result["contract_comparison"]["contracts"][0]
    assert ctr["contract_id"] == "ctr-1"
    assert ctr["expected_delivery_value"] == "1500.00"
    assert ctr["invoice_vs_contract_variance"] == "2000.00"

    # Variance explanations reference the contract
    assert len(result["variance_explanations"]) == 1
    assert result["variance_explanations"][0]["contract_id"] == "ctr-1"

    # JSON-safe output: source references list every record id
    assert sorted(result["source_references"]["invoice_ids"]) == ["inv-1", "inv-2", "inv-3"]
    assert sorted(result["source_references"]["delivery_ids"]) == ["del-1", "del-2"]
    assert sorted(result["source_references"]["contract_ids"]) == ["ctr-1"]

    # Revenue trend is month-sorted
    periods = result["revenue_trend"]["USD"]["periods"]
    assert [p["label"] for p in periods] == sorted(p["label"] for p in periods)


def test_financial_intelligence_defaults_as_of_to_today():
    registry = AgentRegistry()
    result = registry.executor("financial-intelligence")({"dataset": sample_dataset()}, make_ctx())
    assert result["as_of_source"] == "today"
    assert result["as_of"] == date.today().isoformat()


def test_financial_intelligence_missing_dataset_fails():
    registry = AgentRegistry()
    with pytest.raises(AgentExecutionError):
        registry.executor("financial-intelligence")({}, make_ctx())


def test_financial_intelligence_malformed_dataset_fails():
    registry = AgentRegistry()
    with pytest.raises(AgentExecutionError):
        registry.executor("financial-intelligence")(
            {"dataset": {"invoices": [{"id": "", "customer": "X", "amount": "100.00",
                                      "currency": "USD", "issue_date": "2026-01-01",
                                      "due_date": "2026-01-15"}]}}, make_ctx()
        )


def test_financial_intelligence_is_deterministic():
    registry = AgentRegistry()
    ctx = make_ctx()
    r1 = registry.executor("financial-intelligence")({"dataset": sample_dataset(), "as_of": "2026-12-25"}, ctx)
    r2 = registry.executor("financial-intelligence")({"dataset": sample_dataset(), "as_of": "2026-12-25"}, ctx)
    assert r1 == r2


# ---------------------------------------------------------------------------
# Revenue Assurance executor
# ---------------------------------------------------------------------------

def test_revenue_assurance_all_four_rules_and_guardrails():
    registry = AgentRegistry()
    result = registry.executor("revenue-assurance")(
        {"dataset": sample_dataset(), "as_of": "2026-12-25"}, make_ctx()
    )
    json.dumps(result)

    assert result["agent"] == "revenue-assurance"
    assert result["rule_count"] == 4
    rules = {f["rule"] for f in result["findings"]}
    assert rules == {
        "delivered-vs-invoiced",
        "contractual-vs-actual-price",
        "unauthorised-discount",
        "overdue-invoice",
    }

    # Total exposure across all findings (sum of detections, not deduplicated)
    usd_findings = [f for f in result["findings"] if f["currency"] == "USD"]
    assert len(usd_findings) == 6
    total = sum(Decimal(str(f["amount"])) for f in usd_findings)
    assert str(total) == "4700.00"

    # Guardrails: no auto-confirmed loss, all findings linked to records
    assert result["guardrails"]["detected_is_not_confirmed_loss"] is True
    assert result["guardrails"]["default_classification"] == "suspected_exposure"
    assert result["guardrails"]["all_findings_linked_to_records"] is True

    for f in result["findings"]:
        assert f["classification"] == "suspected_exposure"
        assert f["investigation_status"] == "open"
        assert len(f["source_records"]) >= 1
        assert f["calculation_reference"].startswith("assurance.py::")

    # Source references list every distinct record id referenced by findings
    assert set(result["source_references"]["record_ids"]) >= {
        "inv-1", "inv-3", "del-1", "del-2", "ctr-1"
    }


def test_revenue_assurance_missing_dataset_fails():
    registry = AgentRegistry()
    with pytest.raises(AgentExecutionError):
        registry.executor("revenue-assurance")({}, make_ctx())


def test_revenue_assurance_malformed_dataset_fails():
    registry = AgentRegistry()
    with pytest.raises(AgentExecutionError):
        registry.executor("revenue-assurance")({"dataset": {"payments": [{"id": ""}]}}, make_ctx())


def test_revenue_assurance_is_deterministic():
    registry = AgentRegistry()
    ctx = make_ctx()
    r1 = registry.executor("revenue-assurance")({"dataset": sample_dataset(), "as_of": "2026-12-25"}, ctx)
    r2 = registry.executor("revenue-assurance")({"dataset": sample_dataset(), "as_of": "2026-12-25"}, ctx)
    assert r1 == r2


# ---------------------------------------------------------------------------
# Through the task lifecycle (orchestrator)
# ---------------------------------------------------------------------------

def test_agents_run_through_orchestrator():
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.conftest import new_user, user_headers

    # Use the full API path like other orchestrator tests do.
    with TestClient(app) as client:
        u = new_user("financial-agent-test@example.com")
        headers = user_headers(u["id"], u["email"])
        resp = client.post("/api/companies", json={"name": "Financial Agent Co"}, headers=headers)
        assert resp.status_code == 201, resp.text
        company = resp.json()

        resp = client.post(
            f"/api/orchestrator/tasks?company_id={company['id']}",
            json={"tasks": [
                {"agent_type": "financial-intelligence",
                 "name": "Analyze books",
                 "input": {"dataset": sample_dataset(), "as_of": "2026-12-25"}},
                {"agent_type": "revenue-assurance",
                 "name": "Find exposure",
                 "input": {"dataset": sample_dataset(), "as_of": "2026-12-25"}},
            ]},
            headers=headers,
        )
        assert resp.status_code == 201, resp.text
        tasks = resp.json()["tasks"]
        assert len(tasks) == 2
        assert all(t["status"] == "pending" for t in tasks)

        task_ids = [t["id"] for t in tasks]
        reg = AgentRegistry()
        orch = Orchestrator(registry=reg)
        with _SessionFactory() as db:
            from app.db.models import AgentTask
            tasks_row = [db.get(AgentTask, uuid.UUID(tid)) for tid in task_ids]
            report = orch.execute([t.id for t in tasks_row])
        assert report["succeeded"] == 2, report

        with _SessionFactory() as db:
            from app.db.models import AgentTask
            for tid in task_ids:
                task = db.get(AgentTask, uuid.UUID(tid))
                assert task.status == "succeeded"
                output = json.loads(task.output_json)
                assert output["agent"] in ("financial-intelligence", "revenue-assurance")
