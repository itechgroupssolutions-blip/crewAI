"""Structured task contracts for the orchestrator.

A TaskContract is the unit of work: it names the agent kind, carries the
input, any declared dependencies and retry policy. Everything the orchestrator
knows about a task comes from the validated contract — nothing is inferred
from free text.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class TaskStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXHAUSTED = "exhausted"
    TIMED_OUT = "timed_out"
    CANCELLED = "cancelled"


# Statuses from which a task still makes sense to resume/re-run.
RESUMABLE_STATUSES = {TaskStatus.PENDING, TaskStatus.FAILED, TaskStatus.TIMED_OUT, TaskStatus.EXHAUSTED}


class TaskContract(BaseModel):
    """Validated contract a caller submits to the orchestrator."""

    agent_type: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    input: dict[str, Any] = Field(default_factory=dict)
    case_id: str | None = None
    # Client-provided ids (temp keys) of the tasks this one depends on, in the same batch.
    dependencies: list[str] = Field(default_factory=list, max_length=64)
    priority: int = Field(default=0, ge=0, le=10)
    max_attempts: int = Field(default=3, ge=1, le=10)
    timeout_seconds: int = Field(default=60, ge=1, le=600)
    idempotency_key: str | None = Field(default=None, max_length=128)
    tags: list[str] = Field(default_factory=list, max_length=16)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("input")
    @classmethod
    def _input_is_object(cls, v: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(v, dict):
            raise ValueError("Input must be a JSON object")  # noqa: TRY004 - pydantic validators raise ValueError
        return v


class BatchContract(BaseModel):
    """A set of related tasks submitted for one workflow (DAG)."""

    tasks: list[TaskContract] = Field(min_length=1, max_length=64)


class TaskRecord(BaseModel):
    """The stored task as seen by callers."""

    id: str
    company_id: str
    case_id: str | None = None
    agent_type: str
    name: str
    input: dict[str, Any] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    priority: int = 0
    max_attempts: int = 3
    timeout_seconds: int = 60
    idempotency_key: str | None = None
    tags: list[str] = Field(default_factory=list)
    status: str = TaskStatus.PENDING.value
    attempts: int = 0
    output: dict[str, Any] | None = None
    error: str | None = None
    created_by: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None


class GatewayContext:
    """What an executor receives: the gateway + task context."""

    def __init__(
        self,
        gateway: Any,
        company_id: str,
        task_id: str,
        agent_type: str,
        case_id: str | None,
        user_id: str | None,
    ):
        self.gateway = gateway
        self.company_id = company_id
        self.task_id = task_id
        self.agent_type = agent_type
        self.case_id = case_id
        self.user_id = user_id
