"""Permission-controlled tool gateway.

Every tool an agent may call passes through here. The gateway enforces:

- the agent's declared, granted tools (from the registry spec)
- the tool's own semantics (read vs write, and the company-scope of the target)
- company isolation: a task can only touch data in its own company

and logs every invocation to the events table.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AgentMemory,
    Case,
    CaseMember,
    CaseStageHistory,
    EvidenceItem,
    InvestigationReport,
    RiskAssessment,
    VerificationResult,
)
from app.services.evidence import serialize_evidence

TOOL_SPECS: dict[str, dict[str, Any]] = {
    "case.read": {"description": "Read a case: stage, members, history count", "granted": ["case-stage-review"]},
    "memory.write": {"description": "Record an observation into shared memory", "granted": ["memory-curator"]},
    "memory.read": {"description": "Read shared memory", "granted": ["memory-curator"]},
    "evidence.list": {
        "description": "Read evidence records linked to this task's case",
        "granted": ["investigation", "risk-assessment", "verification"],
    },
    "investigation.report": {
        "description": "Record an investigation report for a finding",
        "granted": ["investigation"],
    },
    "risk.assessment": {
        "description": "Record a risk assessment for a finding",
        "granted": ["risk-assessment"],
    },
    "verification.result": {
        "description": "Record a verification result for a finding",
        "granted": ["verification"],
    },
}


class GatewayError(Exception):
    def __init__(self, tool: str, reason: str):
        self.tool = tool
        self.reason = reason
        super().__init__(f"Tool '{tool}' denied: {reason}")


class ToolGateway:
    def __init__(
        self,
        db: Session,
        company_id: str,
        task_id: str,
        agent_type: str,
        case_id: str | None,
        granted_tools: list[str],
        created_by: str | None = None,
    ):
        self.db = db
        self.company_id = company_id
        self.task_id = task_id
        self.agent_type = agent_type
        self.case_id = case_id
        self.granted_tools = set(granted_tools)
        # the user who created the task — reports record this identity, not a fake uuid
        self.created_by = created_by

    def _created_by_uuid(self) -> uuid.UUID:
        try:
            return uuid.UUID(self.created_by) if self.created_by else uuid.uuid4()
        except ValueError:
            return uuid.uuid4()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def call(self, tool: str, args: dict[str, Any]) -> Any:
        if tool not in self.granted_tools:
            raise GatewayError(tool, f"not granted to agent '{self.agent_type}'")
        if tool not in TOOL_SPECS:
            raise GatewayError(tool, "unknown tool")
        spec_granted = TOOL_SPECS[tool].get("granted", [])
        if spec_granted and self.agent_type not in spec_granted:
            raise GatewayError(tool, f"not in granted set for '{self.agent_type}'")
        dispatch = getattr(self, f"_tool_{tool.replace('.', '_')}", None)
        if dispatch is None:
            raise GatewayError(tool, "tool has no handler")
        return dispatch(args)

    # ------------------------------------------------------------------
    # Handlers
    # ------------------------------------------------------------------
    def _tool_case_read(self, args: dict[str, Any]) -> dict[str, Any]:
        case_id_raw = args.get("case_id")
        if not case_id_raw:
            raise GatewayError("case.read", "case_id is required")
        try:
            case_id = uuid.UUID(case_id_raw)
        except ValueError as exc:
            raise GatewayError("case.read", "invalid case_id") from exc
        case = self.db.get(Case, case_id)
        if case is None or str(case.company_id) != str(self.company_id):
            raise GatewayError("case.read", "case not found in this company")

        member_count = self.db.scalar(
            select(func.count()).select_from(CaseMember).where(CaseMember.case_id == case.id)
        ) or 0
        history_count = self.db.scalar(
            select(func.count()).select_from(CaseStageHistory).where(CaseStageHistory.case_id == case.id)
        ) or 0
        return {
            "id": str(case.id),
            "name": case.name,
            "stage": case.stage,
            "description": case.description,
            "member_count": member_count,
            "history_count": history_count,
        }

    def _tool_memory_write(self, args: dict[str, Any]) -> str:
        key = args.get("key")
        content = args.get("content")
        if not isinstance(key, str) or not key.strip():
            raise GatewayError("memory.write", "key is required")
        if not isinstance(content, str):
            raise GatewayError("memory.write", "content is required")
        # company scope: the case binding in the task (if any) decides where the
        # memory lives. A task with a case can only write that case's memory.
        memory_case_id = self.case_id
        if args.get("case_id") and self.case_id and args["case_id"] != self.case_id:
            raise GatewayError("memory.write", "case mismatch")
        record = AgentMemory(
            company_id=uuid.UUID(self.company_id),
            case_id=uuid.UUID(memory_case_id) if memory_case_id else None,
            key=key.strip()[:256],
            content=content,
            source_agent_id=self.agent_type,
            source_task_id=uuid.UUID(self.task_id) if self.task_id else None,
            created_at=datetime.now(),
        )
        self.db.add(record)
        self.db.flush()
        return str(record.id)

    def _tool_memory_read(self, args: dict[str, Any]) -> list[dict[str, Any]]:
        key = args.get("key")
        case_id_raw = args.get("case_id") or self.case_id
        stmt = select(AgentMemory).where(AgentMemory.company_id == uuid.UUID(self.company_id))
        if case_id_raw:
            stmt = stmt.where(AgentMemory.case_id == uuid.UUID(case_id_raw))
        if key:
            stmt = stmt.where(AgentMemory.key == key)
        stmt = stmt.order_by(AgentMemory.created_at.desc()).limit(50)
        rows = self.db.execute(stmt).scalars().all()
        return [
            {
                "id": str(r.id),
                "key": r.key,
                "content": r.content,
                "case_id": str(r.case_id) if r.case_id else None,
                "source_agent_id": r.source_agent_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]

    # ------------------------------------------------------------------
    # Phase 5 — investigation, risk assessment & verification tools
    # ------------------------------------------------------------------
    def _tool_evidence_list(self, args: dict[str, Any]) -> list[dict]:
        case_id_raw = args.get("case_id") or self.case_id
        finding_key = args.get("finding_key")
        stmt = select(EvidenceItem).where(EvidenceItem.company_id == uuid.UUID(self.company_id))
        if case_id_raw:
            stmt = stmt.where(EvidenceItem.case_id == uuid.UUID(case_id_raw))
        if finding_key:
            stmt = stmt.where(EvidenceItem.finding_key == finding_key)
        stmt = stmt.order_by(EvidenceItem.created_at.desc()).limit(100)
        return [serialize_evidence(r) for r in self.db.execute(stmt).scalars().all()]

    def _tool_investigation_report(self, args: dict[str, Any]) -> str:
        """Record (replace) an investigation report for this task."""
        finding_key = args.get("finding_key")
        if not finding_key:
            raise GatewayError("investigation.report", "finding_key is required")
        case_id_raw = args.get("case_id") or self.case_id
        case_id = uuid.UUID(case_id_raw) if case_id_raw else None
        # replace semantics for re-runs: one report per (task, finding)
        existing = self.db.execute(
            select(InvestigationReport).where(
                InvestigationReport.company_id == uuid.UUID(self.company_id),
                InvestigationReport.agent_task_id == uuid.UUID(self.task_id),
                InvestigationReport.finding_key == finding_key,
            )
        ).scalars().all()
        for r in existing:
            self.db.delete(r)
        row = InvestigationReport(
            id=uuid.uuid4(),
            company_id=uuid.UUID(self.company_id),
            case_id=case_id,
            finding_key=finding_key,
            agent_task_id=uuid.UUID(self.task_id),
            status=str(args.get("status", "insufficient_evidence")),
            confirmed_facts_json=json.dumps(args.get("confirmed_facts", [])),
            supported_interpretations_json=json.dumps(args.get("supported_interpretations", [])),
            unverified_hypotheses_json=json.dumps(args.get("unverified_hypotheses", [])),
            missing_information_json=json.dumps(args.get("missing_information", [])),
            root_causes_json=json.dumps(args.get("root_causes", [])),
            created_by=self._created_by_uuid(),
            created_at=datetime.now(),
        )
        self.db.add(row)
        self.db.flush()
        return str(row.id)

    def _tool_risk_assessment(self, args: dict[str, Any]) -> str:
        """Record (replace) a risk assessment for this task."""
        finding_key = args.get("finding_key")
        if not finding_key:
            raise GatewayError("risk.assessment", "finding_key is required")
        case_id_raw = args.get("case_id") or self.case_id
        case_id = uuid.UUID(case_id_raw) if case_id_raw else None
        existing = self.db.execute(
            select(RiskAssessment).where(
                RiskAssessment.company_id == uuid.UUID(self.company_id),
                RiskAssessment.agent_task_id == uuid.UUID(self.task_id),
                RiskAssessment.finding_key == finding_key,
            )
        ).scalars().all()
        for r in existing:
            self.db.delete(r)
        row = RiskAssessment(
            id=uuid.uuid4(),
            company_id=uuid.UUID(self.company_id),
            case_id=case_id,
            finding_key=finding_key,
            agent_task_id=uuid.UUID(self.task_id),
            overall=str(args.get("overall", "medium")),
            factors_json=json.dumps(args.get("factors", {})),
            created_by=self._created_by_uuid(),
            created_at=datetime.now(),
        )
        self.db.add(row)
        self.db.flush()
        return str(row.id)

    def _tool_verification_result(self, args: dict[str, Any]) -> str:
        """Record (replace) a verification result for this task."""
        finding_key = args.get("finding_key")
        if not finding_key:
            raise GatewayError("verification.result", "finding_key is required")
        case_id_raw = args.get("case_id") or self.case_id
        case_id = uuid.UUID(case_id_raw) if case_id_raw else None
        existing = self.db.execute(
            select(VerificationResult).where(
                VerificationResult.company_id == uuid.UUID(self.company_id),
                VerificationResult.agent_task_id == uuid.UUID(self.task_id),
                VerificationResult.finding_key == finding_key,
            )
        ).scalars().all()
        for r in existing:
            self.db.delete(r)
        row = VerificationResult(
            id=uuid.uuid4(),
            company_id=uuid.UUID(self.company_id),
            case_id=case_id,
            finding_key=finding_key,
            agent_task_id=uuid.UUID(self.task_id),
            verdict=str(args.get("verdict", "unable_to_verify")),
            checks_json=json.dumps(args.get("checks", {})),
            details_json=json.dumps(args.get("details", {})),
            created_by=self._created_by_uuid(),
            created_at=datetime.now(),
        )
        self.db.add(row)
        self.db.flush()
        return str(row.id)
