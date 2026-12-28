"""Agent registry.

Every agent kind that may run in a case is declared here: its capabilities,
its granted tools and its executor. The registry is the single source of truth
for what the orchestrator is allowed to run — no ad-hoc executor callables may
be registered at runtime.

Phase 2 ships two deterministic agents (no LLM yet). Both read real system
data through the tool gateway; neither fabricates results.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from app.services.orchestrator.contracts import GatewayContext


class AgentSpec(BaseModel):
    id: str
    name: str
    description: str
    version: str
    kind: str
    capabilities: list[str]
    allowed_tools: list[str]
    enabled: bool = True


class AgentExecutionError(Exception):
    """An executor raised — recorded as a failed attempt, not a crash."""


Executor = Callable[[dict[str, Any], "GatewayContext"], dict[str, Any]]


# ---------------------------------------------------------------------------
# Phase 4 — financial intelligence + revenue assurance agents
# ---------------------------------------------------------------------------

def _parse_dataset_input(inputs: dict[str, Any]):
    """Parse the caller-supplied financial dataset.

    The dataset is caller-supplied structured data (string-typed amounts,
    ISO dates). It is never fetched or fabricated by the agent; malformed
    data raises AgentExecutionError so the orchestrator records a failed
    attempt instead of crashing.
    """
    from app.services.financial.records import FinancialDataset, FinancialRecordError

    dataset_payload = inputs.get("dataset")
    if dataset_payload is None:
        raise AgentExecutionError(
            "dataset is required in inputs — the financial engines never fetch data "
            "or fabricate records"
        )
    if not isinstance(dataset_payload, dict):
        raise AgentExecutionError("dataset must be a mapping")
    try:
        return FinancialDataset.from_dict(dataset_payload)
    except FinancialRecordError as exc:
        raise AgentExecutionError(f"invalid financial dataset: {exc}") from exc


def _as_of_input(inputs: dict[str, Any]):
    """as_of date: explicit input wins; otherwise today (the run date)."""
    from datetime import date as _date

    raw = inputs.get("as_of")
    if raw is None:
        return _date.today(), "today"
    return raw, "input"


def _financial_intelligence_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Agent 2.3 — Financial Intelligence.

    Reconciles financial records, analyses revenue/invoices/payments, receivables
    ageing and customer balances, compares contracts vs deliveries vs invoices,
    and returns variance explanations and unresolved differences. All calculations
    run through the deterministic financial services — never an LLM.
    """
    from app.services.financial import contracts as contract_engine
    from app.services.financial import invoices as inv_engine
    from app.services.financial import reconciliation as recon_engine
    from app.services.financial import variance as var_engine
    from app.services.financial.serialization import json_safe

    dataset = _parse_dataset_input(inputs)
    as_of, as_of_source = _as_of_input(inputs)
    try:
        ageing = inv_engine.ageing_summary(dataset.invoices, dataset.payments, as_of)
        revenue = inv_engine.revenue_summary(dataset)
        balances = inv_engine.customer_balances(dataset.invoices, dataset.payments)
        recon = recon_engine.reconcile_dataset(dataset)
        compare = contract_engine.compare_dataset(dataset)
    except Exception as exc:  # malformed dates / arithmetic must not crash the task
        raise AgentExecutionError(str(exc)) from exc

    # Revenue trend per currency (month-by-month invoice totals).
    from app.services.financial.money import parse_money

    month_totals: dict[str, dict[str, Decimal]] = {}
    for inv in dataset.invoices:
        key = inv.issue_date.strftime("%Y-%m")
        by_month = month_totals.setdefault(inv.currency, {})
        by_month[key] = (by_month.get(key, Decimal("0.00")) + parse_money(inv.amount)).quantize(Decimal("0.01"))
    trends = {}
    for currency, by_month in month_totals.items():
        trends[currency] = var_engine.trend_series(
            sorted(by_month.items(), key=lambda kv: kv[0]), currency
        )

    # Variance explanations from the contract comparison (deterministic).
    variance_explanations = []
    for c in compare["contracts"]:
        cur = c["currency"]
        variance_explanations.append({
            "contract_id": c["contract_id"],
            "customer": c["customer"],
            "currency": cur,
            "invoice_vs_contract_variance": c["invoice_vs_contract_variance"],
            "delivered_value_vs_contract_variance": c["delivered_value_vs_contract_variance"],
            "explanation": (
                f"Contract {c['contract_id']}: invoiced "
                f"{_money(c['invoiced_value'], cur)} vs contractual expectation "
                f"{_money(c['expected_delivery_value'], cur)} "
                f"(variance {_money(c['invoice_vs_contract_variance'], cur)}); "
                f"delivered value {_money(c['actual_delivered_value'], cur)} "
                f"(variance {_money(c['delivered_value_vs_contract_variance'], cur)})."
            ),
        })

    # Every unresolved difference carries its source records.
    unresolved = []
    for section in ("orphan_payments", "unbilled_deliveries",
                    "orphan_invoices", "unapplied_contracts"):
        for item in recon[section]:
            record_id = (item.get("payment_id") or item.get("delivery_id")
                         or item.get("invoice_id") or item.get("contract_id"))
            unresolved.append({
                "difference_type": section,
                "record_ids": [record_id],
                "currency": item.get("currency"),
                "amount": item.get("amount"),
                "detail": item,
            })

    source_references = {
        "invoice_ids": sorted(i.id for i in dataset.invoices),
        "payment_ids": sorted(p.id for p in dataset.payments),
        "delivery_ids": sorted(d.id for d in dataset.deliveries),
        "contract_ids": sorted(c.id for c in dataset.contracts),
    }

    return json_safe({
        "agent": "financial-intelligence",
        "as_of": str(as_of) if not isinstance(as_of, str) else as_of,
        "as_of_source": as_of_source,
        "currencies": sorted({r for r in [inv.currency for inv in dataset.invoices]}),
        "financial_summary": revenue,
        "receivables_ageing": ageing,
        "customer_balances": balances,
        "revenue_trend": trends,
        "contract_comparison": compare,
        "variance_explanations": variance_explanations,
        "reconciliation": recon["summary"],
        "unresolved_differences": unresolved,
        "calculations": [
            {"reference": "invoices.py::revenue_summary",
             "description": "per-currency invoiced/paid/discount/outstanding"},
            {"reference": "invoices.py::ageing_summary", "description": "receivables ageing by currency"},
            {"reference": "invoices.py::customer_balances", "description": "per-customer balances"},
            {"reference": "contracts.py::compare_dataset",
             "description": "contract vs delivery vs invoice comparison"},
            {"reference": "reconciliation.py::reconcile_dataset",
             "description": "cross-record difference detection"},
            {"reference": "variance.py::trend_series",
             "description": "month-by-month revenue trend"},
        ],
        "source_references": source_references,
        "guardrail_notes": [
            "All calculations ran through deterministic financial services; no LLM judged any number.",
            "No cross-currency arithmetic was performed; totals are emitted per currency.",
            "Unresolved differences are differences with records — never silently dropped.",
        ],
    })


def _revenue_assurance_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Agent 2.4 — Revenue Assurance.

    Runs the four initial revenue assurance rules over the caller-supplied
    dataset. Every finding links to its source records and carries a
    calculation reference. A detected issue is never a confirmed loss —
    every finding defaults to 'suspected_exposure' awaiting human investigation.
    """
    from app.services.financial import assurance as assurance_engine
    from app.services.financial.serialization import json_safe

    dataset = _parse_dataset_input(inputs)
    as_of, as_of_source = _as_of_input(inputs)
    try:
        findings = assurance_engine.run_rules(dataset, as_of)
        exposure = assurance_engine.summarize(findings)
    except Exception as exc:
        raise AgentExecutionError(str(exc)) from exc

    record_refs: set[str] = set()
    for f in findings:
        for rec in f.get("source_records", []):
            rid = rec.get("id")
            if rid:
                record_refs.add(str(rid))

    return json_safe({
        "agent": "revenue-assurance",
        "as_of": str(as_of) if not isinstance(as_of, str) else as_of,
        "as_of_source": as_of_source,
        "findings": findings,
        "exposure_summary": exposure,
        "rules_fired": sorted({f["rule"] for f in findings}),
        "rule_count": 4,
        "source_references": {"record_ids": sorted(record_refs)},
        "guardrails": {
            "detected_is_not_confirmed_loss": True,
            "default_classification": assurance_engine.CLASS_SUSPECTED,
            "never_combined_currencies": True,
            "all_findings_linked_to_records": all(
                f.get("source_records") for f in findings
            ),
        },
    })


def _money(amount, currency: str) -> str:
    from app.services.financial.money import format_money
    return format_money(amount, currency)





# ---------------------------------------------------------------------------
# Phase 5 — investigation, risk assessment & independent verification
# ---------------------------------------------------------------------------

def _investigation_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Agent 2.5 — Financial Investigation.

    Deterministically traces a finding: confirmed facts, supported
    interpretations, unverified hypotheses (labelled unverified), missing
    information and root causes. Every conclusion references supporting
    records; nothing is invented.
    """
    from app.services.evidence import finding_fingerprint
    from app.services.financial.serialization import json_safe
    from app.services.investigation import investigate_finding

    findings = inputs.get("findings")
    if not isinstance(findings, list) or not findings:
        raise AgentExecutionError("findings is required — a non-empty list of findings")

    evidence = ctx.gateway.call("evidence.list", {"case_id": ctx.case_id or inputs.get("case_id")})
    evidence_by_finding: dict[str, list[dict]] = {}
    for item in evidence:
        evidence_by_finding.setdefault(str(item.get("finding_key")), []).append(item)

    reports = []
    for finding in findings:
        fp = finding_fingerprint(finding)
        matching = evidence_by_finding.get(fp, [])
        report = investigate_finding(finding, matching, as_of=inputs.get("as_of"))
        ctx.gateway.call("investigation.report", {
            "finding_key": fp,
            "status": report["status"],
            "confirmed_facts": report["confirmed_facts"],
            "supported_interpretations": report["supported_interpretations"],
            "unverified_hypotheses": report["unverified_hypotheses"],
            "missing_information": report["missing_information"],
            "root_causes": report["root_causes"],
        })
        reports.append(report)

    return json_safe({
        "agent": "investigation",
        "report_count": len(reports),
        "findings": reports,
        "guardrails": [
            "Confirmed facts are facts the finding itself states; hypotheses are explicitly labelled unverified.",
            "Every conclusion references source records — nothing is fabricated.",
            "Findings with no evidence on file report 'insufficient_evidence', not 'ready_for_review'.",
        ],
    })


def _risk_assessment_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Agent 2.7 — Risk Intelligence.

    Deterministic risk factors for findings — materiality, likelihood, evidence
    strength, operational urgency and control weakness, each disclosed. Never an
    unexplained score; never an approval.
    """
    from app.services.evidence import finding_fingerprint
    from app.services.financial.serialization import json_safe
    from app.services.risk import assess_finding

    findings = inputs.get("findings")
    if not isinstance(findings, list) or not findings:
        raise AgentExecutionError("findings is required — a non-empty list of findings")

    evidence = ctx.gateway.call("evidence.list", {"case_id": ctx.case_id or inputs.get("case_id")})
    evidence_by_finding: dict[str, list[dict]] = {}
    for item in evidence:
        evidence_by_finding.setdefault(str(item.get("finding_key")), []).append(item)

    assessments = []
    for finding in findings:
        fp = finding_fingerprint(finding)
        matching = evidence_by_finding.get(fp, [])
        assessment = assess_finding(finding, matching, findings, inputs.get("as_of"))
        ctx.gateway.call("risk.assessment", {
            "finding_key": fp,
            "overall": assessment["overall"],
            "factors": {
                "materiality": assessment["materiality"],
                "likelihood": assessment["likelihood"],
                "evidence_strength": assessment["evidence_strength"],
                "operational_urgency": assessment["operational_urgency"],
                "control_weakness": assessment["control_weakness"],
            },
        })
        assessments.append(assessment)

    return json_safe({
        "agent": "risk-assessment",
        "assessment_count": len(assessments),
        "findings": assessments,
        "guardrails": [
            "Every factor is disclosed — no unexplained AI-generated score.",
            "Materiality is per currency; amounts are never combined across currencies.",
            "Risk assessment is advisory — never an approval.",
        ],
    })


def _verification_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Agent 2.10 — Independent Verification.

    Re-derives the finding's material facts through an independent code path,
    checks classification and currency consistency, and records the verdict
    (verified / verified_with_limitations / requires_additional_evidence /
    rejected / unable_to_verify). Never approves anything.
    """
    from app.services.evidence import finding_fingerprint
    from app.services.financial.serialization import json_safe
    from app.services.verification import verify_finding

    finding = inputs.get("finding")
    if not isinstance(finding, dict) or not finding:
        raise AgentExecutionError("finding is required — a single finding object")
    dataset = inputs.get("dataset")
    if not isinstance(dataset, dict):
        raise AgentExecutionError("dataset is required — the records the finding derives from")

    fp = finding_fingerprint(finding)
    evidence = ctx.gateway.call("evidence.list", {"finding_key": fp})
    result = verify_finding(finding, dataset, evidence, inputs.get("as_of"))

    ctx.gateway.call("verification.result", {
        "finding_key": fp,
        "verdict": result["verdict"],
        "checks": result["checks"],
        "details": {"reasons": result["reasons"], **result["details"]},
    })

    return json_safe({
        "agent": "verification",
        "verdict": result["verdict"],
        "finding_key": fp,
        "checks": result["checks"],
        "reasons": result["reasons"],
        "guardrails": [
            "Verification re-derives the arithmetic independently — never trusts the assurance agent's output.",
            "A detected issue is never auto-confirmed; a 'verified' verdict is advisory for human review.",
        ],
    })


# ---------------------------------------------------------------------------
# Built-in agents
# ---------------------------------------------------------------------------


def _case_stage_review_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Read-only case review: current stage, forward options, member count.

    Pure observation — no transitions, no approvals. The output is explicitly
    a human-facing proposal, never an approval.
    """
    from app.services.stages import STAGE_FLOW, stage_index

    case_id = inputs.get("case_id", ctx.case_id)
    if not case_id:
        raise AgentExecutionError("case_id is required")

    view = ctx.gateway.call("case.read", {"case_id": case_id})
    stage = view["stage"]
    try:
        idx = stage_index(stage)
    except ValueError as exc:
        raise AgentExecutionError(str(exc)) from exc

    forward = STAGE_FLOW[idx + 1:] if idx < len(STAGE_FLOW) - 1 else []
    return {
        "proposal": "human_review_required",
        "note": (
            f"Case is at '{stage}' (stage {idx + 1}/{len(STAGE_FLOW)}). "
            "Forward stages available: "
            + (", ".join(forward) if forward else "none — terminal stage")
            + ". This agent proposes; a human decides."
        ),
        "recommended_next_stage": forward[0] if forward else None,
        "stage": stage,
        "stage_index": idx,
        "member_count": view.get("member_count", 0),
        "history_count": view.get("history_count", 0),
    }


def _memory_curator_executor(inputs: dict[str, Any], ctx: GatewayContext) -> dict[str, Any]:
    """Record a structured observation into shared company memory."""
    key = inputs.get("key")
    content = inputs.get("content")
    if not isinstance(key, str) or not key.strip():
        raise AgentExecutionError("key is required")
    if not isinstance(content, str) or not content.strip():
        raise AgentExecutionError("content is required")

    memory_id = ctx.gateway.call(
        "memory.write",
        {"key": key.strip(), "content": content.strip(), "case_id": ctx.case_id, "phase": inputs.get("phase")},
    )
    return {"observation_id": memory_id, "key": key.strip(), "recorded": True}


BUILTIN_AGENTS: dict[str, tuple[AgentSpec, Executor]] = {}


def _register_builtins() -> dict[str, tuple[AgentSpec, Executor]]:
    return {
        "case-stage-review": (
            AgentSpec(
                id="case-stage-review",
                name="Case Stage Review",
                description="Reads a case's state and produces a human-facing review proposal.",
                version="1.0.0",
                kind="reviewer",
                capabilities=["review"],
                allowed_tools=["case.read"],
            ),
            _case_stage_review_executor,
        ),
        "memory-curator": (
            AgentSpec(
                id="memory-curator",
                name="Memory Curator",
                description="Records a structured observation into company-scoped shared memory.",
                version="1.0.0",
                kind="curator",
                capabilities=["memory"],
                allowed_tools=["memory.write"],
            ),
            _memory_curator_executor,
        ),
        "financial-intelligence": (
            AgentSpec(
                id="financial-intelligence",
                name="Financial Intelligence Agent",
                description=(
                    "Reconciles financial records, analyses revenue/invoices/payments, "
                    "receivables ageing and customer balances, and compares contracts "
                    "vs deliveries vs invoices. Deterministic financial engines only."
                ),
                version="1.0.0",
                kind="financial-analyst",
                capabilities=["reconciliation", "revenue-analysis", "ageing",
                              "customer-balances", "contract-comparison"],
                allowed_tools=[],
            ),
            _financial_intelligence_executor,
        ),
        "investigation": (
            AgentSpec(
                id="investigation",
                name="Financial Investigation Agent",
                description=(
                    "Traces a finding's confirmed facts, supported interpretations, "
                    "unverified hypotheses, missing information and root causes. "
                    "Deterministic — every conclusion references its source records."
                ),
                version="1.0.0",
                kind="investigation",
                capabilities=["investigation", "root-cause", "missing-evidence"],
                allowed_tools=["evidence.list", "investigation.report"],
            ),
            _investigation_executor,
        ),
        "risk-assessment": (
            AgentSpec(
                id="risk-assessment",
                name="Risk Intelligence Agent",
                description=(
                    "Deterministic risk factors for findings — materiality (per currency), "
                    "likelihood, evidence strength, operational urgency and control weakness. "
                    "Never an unexplained score."
                ),
                version="1.0.0",
                kind="risk",
                capabilities=["risk", "prioritization"],
                allowed_tools=["evidence.list", "risk.assessment"],
            ),
            _risk_assessment_executor,
        ),
        "verification": (
            AgentSpec(
                id="verification",
                name="Independent Verification Agent",
                description=(
                    "Re-derives the material facts of a finding through an independent code path "
                    "and records the verdict. Never approves anything."
                ),
                version="1.0.0",
                kind="verification",
                capabilities=["verification"],
                allowed_tools=["evidence.list", "verification.result"],
            ),
            _verification_executor,
        ),
        "revenue-assurance": (
            AgentSpec(
                id="revenue-assurance",
                name="Revenue Assurance Agent",
                description=(
                    "Runs the four initial revenue assurance rules (delivered-vs-invoiced, "
                    "contractual-vs-actual-price, unauthorised discounts, overdue invoices) "
                    "over caller-supplied financial records. Findings default to suspected "
                    "exposure — never auto-confirmed losses."
                ),
                version="1.0.0",
                kind="revenue-assurance",
                capabilities=["detection", "exposure-prioritization"],
                allowed_tools=[],
            ),
            _revenue_assurance_executor,
        ),
    }


def get_registry() -> AgentRegistry:
    return AgentRegistry()


class AgentRegistry:
    """Registry of built-in agents. Immutable beyond this module."""

    def __init__(self):
        self._specs: dict[str, tuple[AgentSpec, Executor]] = _register_builtins()

    def get(self, agent_type: str) -> tuple[AgentSpec, Executor]:
        try:
            return self._specs[agent_type]
        except KeyError as exc:
            raise KeyError(f"Unknown agent type: {agent_type!r}") from exc

    def get_spec(self, agent_type: str) -> AgentSpec:
        return self.get(agent_type)[0]

    def list(self) -> list[AgentSpec]:
        return [spec for spec, _ in self._specs.values()]

    def knows(self, agent_type: str) -> bool:
        return agent_type in self._specs

    def executor(self, agent_type: str) -> Executor:
        return self.get(agent_type)[1]
