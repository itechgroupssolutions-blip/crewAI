"""Phase 5 tests: evidence, investigation, risk assessment, verification, gate.

Acceptance #14 — the investigation agent identifies missing evidence.
Acceptance #15 — the verification agent catches deliberately incorrect findings.
Also: evidence is appended (never rewritten), gates are advisory.
"""

from __future__ import annotations

import json
import uuid

from conftest import create_case, create_company, new_user, user_headers


def _setup():
    admin = new_user()
    return admin, user_headers(admin["id"], admin["email"])


def _run_agent(client, headers, company_id, agent_type, name, task_input, case_id=None):
    from app.services.orchestrator.orchestrator import Orchestrator

    resp = client.post(
        f"/api/orchestrator/tasks?company_id={company_id}",
        json={"tasks": [{"agent_type": agent_type, "name": name, "input": task_input,
                         "case_id": case_id}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    task = resp.json()["tasks"][0]

    # run inline via the Orchestrator — same path the /run endpoint uses
    orch = Orchestrator()
    report = orch.execute([uuid.UUID(task["id"])])
    return task, report


def _finding_overdue(**overrides):
    f = {
        "finding_id": "overdue-invoice-USD-inv-1",
        "rule": "overdue-invoice",
        "description": "Invoice inv-1 is 14 day(s) overdue with an outstanding balance of 100.00 USD",
        "source_records": [{"type": "invoice", "id": "inv-1", "customer": "ACME",
                             "amount": "300.00", "currency": "USD", "issue_date": "2026-11-01"}],
        "calculation_reference": "assurance.py::rule_overdue_invoice",
        "amount": "100.00",
        "currency": "USD",
        "detection_date": "2026-12-25",
        "confidence": "high",
        "classification": "suspected_exposure",
        "investigation_status": "open",
        "days_overdue": 14,
        "invoice_id": "inv-1",
        "due_date": "2026-12-11",
    }
    f.update(overrides)
    return f


def _overdue_dataset(**overrides):
    return {
        "invoices": [{"id": "inv-1", "customer": "ACME", "amount": "300.00", "currency": "USD",
                       "issue_date": "2026-11-01", "due_date": "2026-12-11"}],
        "deliveries": [],
        "contracts": [],
        "payments": [{"id": "pay-1", "invoice_id": "inv-1", "amount": "200.00",
                       "currency": "USD", "paid_date": "2026-11-20"}],
    }


def test_evidence_append_and_list(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Evidence Co")
    case = create_case(client, headers, company["id"], name="Case 1")

    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"case_id": case["id"], "finding_key": "fp-1", "claim": "Payment received late",
              "category": "supporting", "source_records": [{"type": "payment", "id": "pay-1"}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["claim"] == "Payment received late"

    resp = client.get(f"/api/evidence?company_id={company['id']}&case_id={case['id']}", headers=headers)
    assert resp.status_code == 200
    items = resp.json()
    assert any(i["claim"] == "Payment received late" for i in items)


def test_evidence_isolation_across_companies(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Isolated Co")
    other = new_user()
    other_headers = user_headers(other["id"], other["email"])

    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"finding_key": "fp-1", "claim": "secret evidence", "category": "supporting",
              "source_records": []},
        headers=headers,
    )
    assert resp.status_code == 201

    resp = client.get(f"/api/evidence?company_id={company['id']}", headers=other_headers)
    assert resp.status_code == 404, resp.text
    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"finding_key": "fp-1", "claim": "inject", "category": "supporting", "source_records": []},
        headers=other_headers,
    )
    assert resp.status_code == 404, resp.text


def test_evidence_member_cannot_append(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Role Co")
    member = new_user("member@example.com")
    member_headers = user_headers(member["id"], member["email"])
    # invite the member
    invite = client.post(
        f"/api/companies/{company['id']}/invitations?company_id={company['id']}",
        json={"email": member["email"], "role": "department_user"},
        headers=headers,
    )
    assert invite.status_code == 201, invite.text
    token = invite.json()["token"]
    client.post("/api/invitations/accept", json={"token": token}, headers=member_headers)

    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"finding_key": "fp-1", "claim": "no", "category": "supporting", "source_records": []},
        headers=member_headers,
    )
    assert resp.status_code == 403, resp.text


def test_investigation_identifies_missing_evidence(client):
    """Acceptance #14 — the investigation agent reports missing evidence."""
    _admin, headers = _setup()
    company = create_company(client, headers, name="Investigate Co")

    finding = _finding_overdue()
    _task, report = _run_agent(client, headers, company["id"], "investigation",
                           "Investigate overdue", {"findings": [finding]})
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import InvestigationReport
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(InvestigationReport).where(
            InvestigationReport.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert len(rows) == 1
        row = rows[0]
        assert row.status == "insufficient_evidence"
        missing = json.loads(row.missing_information_json)
        assert any("evidence" in m["item"] for m in missing)
        # facts: the finding's own stated amount — never invented
        facts = json.loads(row.confirmed_facts_json)
        assert any("100.00" in f["fact"] for f in facts)
        # hypotheses are explicitly labelled unverified
        hypotheses = json.loads(row.unverified_hypotheses_json)
        assert hypotheses and all("unverified" in h.lower() or "unverified" in h for h in hypotheses)
        # root causes reference supporting records
        causes = json.loads(row.root_causes_json)
        assert causes and any(r.get("supporting_records") for r in causes)


def test_investigation_with_evidence_ready_for_review(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Investigate Co 2")
    case = create_case(client, headers, company["id"], name="Case 2")

    from app.services.evidence import finding_fingerprint
    finding = _finding_overdue()
    fp = finding_fingerprint(finding)

    # append evidence first (analyst) — evidence must come first
    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"case_id": case["id"], "finding_key": fp, "claim": "Payment received late",
              "category": "supporting", "source_records": [{"type": "invoice", "id": "inv-1"}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    _task, report = _run_agent(client, headers, company["id"], "investigation",
                           "Investigate with evidence",
                           {"findings": [finding], "case_id": case["id"]},
                           case_id=case["id"])
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import InvestigationReport
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(InvestigationReport).where(
            InvestigationReport.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "ready_for_review"


def test_verification_catches_incorrect_finding(client):
    """Acceptance #15 — the verification agent catches deliberately incorrect findings."""
    _admin, headers = _setup()
    company = create_company(client, headers, name="Verify Co")

    # WRONG finding: claims 900.00 where the dataset says 100.00 outstanding
    wrong = _finding_overdue(amount="900.00")
    _task, report = _run_agent(client, headers, company["id"], "verification",
                           "Verify wrong finding",
                           {"finding": wrong, "dataset": _overdue_dataset()})
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import VerificationResult
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(VerificationResult).where(
            VerificationResult.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert len(rows) == 1
        assert rows[0].verdict == "rejected", f"expected rejected, got {rows[0].verdict}"
        checks = json.loads(rows[0].checks_json)
        assert not checks["amount_matches"]["ok"]


def test_verification_accepts_correct_finding_with_evidence(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Verify Co 2")
    case = create_case(client, headers, company["id"], name="Verify case")

    correct = _finding_overdue()
    from app.services.evidence import finding_fingerprint
    fp = finding_fingerprint(correct)

    # append supporting evidence (analyst first — verification is advisory)
    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"case_id": case["id"], "finding_key": fp, "claim": "Payment received late",
              "category": "supporting", "source_records": [{"type": "invoice", "id": "inv-1"}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    _task, report = _run_agent(client, headers, company["id"], "verification",
                           "Verify correct finding",
                           {"finding": correct, "dataset": _overdue_dataset(), "case_id": case["id"]},
                           case_id=case["id"])
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import VerificationResult
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(VerificationResult).where(
            VerificationResult.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert rows[0].verdict == "verified", f"expected verified, got {rows[0].verdict}"


def test_verification_requires_additional_evidence(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Verify Co 3")
    correct = _finding_overdue()

    _task, report = _run_agent(client, headers, company["id"], "verification",
                           "Verify without evidence",
                           {"finding": correct, "dataset": _overdue_dataset()})
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import VerificationResult
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(VerificationResult).where(
            VerificationResult.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert rows[0].verdict == "requires_additional_evidence"


def test_verification_rejects_auto_confirmed_finding(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Verify Co 4")

    # a finding that never was detected — it claims to be verified_loss
    false = _finding_overdue(classification="verified_loss")
    _task, report = _run_agent(client, headers, company["id"], "verification",
                           "Verify false-confirmed finding",
                           {"finding": false, "dataset": _overdue_dataset()})
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import VerificationResult
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(VerificationResult).where(
            VerificationResult.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert rows[0].verdict == "rejected"


def test_risk_assessment_deterministic_factors(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Risk Co")
    case = create_case(client, headers, company["id"], name="Risk case")

    finding = _finding_overdue()
    from app.services.evidence import finding_fingerprint
    fp = finding_fingerprint(finding)
    resp = client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"case_id": case["id"], "finding_key": fp, "claim": "Payment received late",
              "category": "supporting", "source_records": [{"type": "invoice", "id": "inv-1"}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    _task, report = _run_agent(client, headers, company["id"], "risk-assessment",
                           "Assess risk",
                           {"findings": [finding], "case_id": case["id"]},
                           case_id=case["id"])
    assert report["succeeded"] == 1, report

    from sqlalchemy import select

    from app.db.models import RiskAssessment
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        rows = db.execute(select(RiskAssessment).where(
            RiskAssessment.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert len(rows) == 1
        factors = json.loads(rows[0].factors_json)
        assert factors["materiality"]["currency"] == "USD"
        assert factors["materiality"]["amount"] == "100.00"
        assert factors["operational_urgency"]["level"] in ("low", "medium", "high")
        assert "likelihood" in factors and "score" in factors["likelihood"]
        assert rows[0].overall in ("low", "medium", "high")


def test_verification_gate_advisory_after_verification(client):
    _admin, headers = _setup()
    company = create_company(client, headers, name="Gate Co")
    case = create_case(client, headers, company["id"], name="Gate case")

    correct = _finding_overdue()
    from app.services.evidence import finding_fingerprint
    fp = finding_fingerprint(correct)
    client.post(
        f"/api/evidence?company_id={company['id']}",
        json={"case_id": case["id"], "finding_key": fp, "claim": "Payment received late",
              "category": "supporting", "source_records": [{"type": "invoice", "id": "inv-1"}]},
        headers=headers,
    )
    _, report = _run_agent(client, headers, company["id"], "verification",
                           "Verify for gate",
                           {"finding": correct, "dataset": _overdue_dataset(), "case_id": case["id"]},
                           case_id=case["id"])
    assert report["succeeded"] == 1, report

    resp = client.get(f"/api/verification-gate/{case['id']}?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    gate = resp.json()
    assert gate["total_findings"] == 1
    assert gate["verified"] == 1
    assert gate["gate"] == "passed"
    assert "never approves" in gate["note"]


def test_phase5_end_to_end_pipeline(client):
    """Milestone acceptance: revenue-assurance → investigation → verification.

    A genuine discrepancy in test data flows through all three agents; the
    investigation identifies the missing evidence; the verification agent
    confirms the finding, and the gate reads the persisted verdicts.
    """
    _admin, headers = _setup()
    company = create_company(client, headers, name="Pipeline Co")
    case = create_case(client, headers, company["id"], name="Pipeline case")

    # 1. revenue assurance (Phase 4 engine, reused)
    resp = client.post(
        f"/api/orchestrator/tasks?company_id={company['id']}",
        json={"tasks": [{"agent_type": "revenue-assurance", "name": "Detect",
                         "input": {"dataset": _overdue_dataset(), "as_of": "2026-12-28"}}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    task = resp.json()["tasks"][0]
    from app.services.orchestrator.orchestrator import Orchestrator
    orch = Orchestrator()
    ra = orch.execute([uuid.UUID(task["id"])])
    assert ra["succeeded"] == 1, ra

    # pull the real finding from the task output
    from sqlalchemy import select

    from app.db.models import AgentTask
    from app.db.session import _SessionFactory
    with _SessionFactory() as db:
        stored = db.execute(select(AgentTask).where(AgentTask.id == uuid.UUID(task["id"]))).scalars().one()
        output = json.loads(stored.output_json)
    findings = output["findings"]
    overdue = [f for f in findings if f["rule"] == "overdue-invoice"]
    assert len(overdue) == 1, f"expected exactly one overdue finding, got {findings}"
    finding = overdue[0]
    assert finding["classification"] == "suspected_exposure"

    # 2. investigation identifies missing evidence (acceptance #14)
    resp = client.post(
        f"/api/orchestrator/tasks?company_id={company['id']}",
        json={"tasks": [{"agent_type": "investigation", "name": "Investigate",
                         "case_id": case["id"], "input": {"findings": [finding]}}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    task = resp.json()["tasks"][0]
    orch.execute([uuid.UUID(task["id"])])

    with _SessionFactory() as db:
        from app.db.models import InvestigationReport
        report_rows = db.execute(select(InvestigationReport).where(
            InvestigationReport.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert len(report_rows) == 1
        assert report_rows[0].status == "insufficient_evidence"
        missing = json.loads(report_rows[0].missing_information_json)
        assert any("evidence" in m["item"] for m in missing)

    # 3. append evidence (analyst) — specificity first, then verify
    from app.services.evidence import finding_fingerprint
    fp = finding_fingerprint(finding)
    client.post(f"/api/evidence?company_id={company['id']}",
                json={"case_id": case["id"], "finding_key": fp,
                      "claim": "Payment received late", "category": "supporting",
                      "source_records": [{"type": "invoice", "id": "inv-1"}]},
                headers=headers)

    # 4. verification (independent) confirms
    resp = client.post(
        f"/api/orchestrator/tasks?company_id={company['id']}",
        json={"tasks": [{"agent_type": "verification", "name": "Verify",
                         "case_id": case["id"],
                         "input": {"finding": finding, "dataset": _overdue_dataset()}}]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    task = resp.json()["tasks"][0]
    orch.execute([uuid.UUID(task["id"])])

    with _SessionFactory() as db:
        from app.db.models import VerificationResult
        verdict_rows = db.execute(select(VerificationResult).where(
            VerificationResult.company_id == uuid.UUID(company["id"])
        )).scalars().all()
        assert len(verdict_rows) == 1
        assert verdict_rows[0].verdict == "verified", verdict_rows[0].verdict

    # 5. the gate reflects the persisted verdicts (advisory)
    resp = client.get(f"/api/verification-gate/{case['id']}?company_id={company['id']}",
                      headers=headers)
    assert resp.status_code == 200, resp.text
    gate = resp.json()
    assert gate["total_findings"] == 1
    assert gate["verified"] == 1
    assert gate["gate"] == "passed"
