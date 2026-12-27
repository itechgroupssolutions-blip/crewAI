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
