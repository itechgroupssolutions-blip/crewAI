"""Phase 2 — central agent infrastructure.

A deterministic, permission-controlled, auditable execution environment for
specialist agents:

- structured task contracts (validated before they run)
- an agent registry (capabilities + granted tools per agent kind)
- DAG scheduling: dependencies, parallel execution, retries + recovery, timeouts
- shared, company-scoped memory across agents
- permission-controlled tool gateway (every tool call is checked)
- append-only event audit trail + monitoring counters

Contains no financial calculations and no approval logic — that belongs to the
financial engines and to humans. This module is infrastructure only.
"""
from app.services.orchestrator.contracts import (
    BatchContract,
    GatewayContext,
    TaskContract,
    TaskRecord,
    TaskStatus,
)
from app.services.orchestrator.gateway import TOOL_SPECS, GatewayError, ToolGateway
from app.services.orchestrator.orchestrator import Orchestrator
from app.services.orchestrator.registry import (
    AgentRegistry,
    AgentSpec,
    get_registry,
)

__all__ = [
    "TOOL_SPECS",
    "AgentRegistry",
    "AgentSpec",
    "BatchContract",
    "GatewayContext",
    "GatewayError",
    "Orchestrator",
    "TaskContract",
    "TaskRecord",
    "TaskStatus",
    "ToolGateway",
    "get_registry",
]
