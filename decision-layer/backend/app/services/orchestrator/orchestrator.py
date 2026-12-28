"""The central orchestrator.

DAG-aware execution of structured task contracts:

- dependency resolution (topological levels; cycles/orphans rejected up front)
- parallel execution of tasks in the same level (thread pool)
- per-task retries with exponential backoff
- per-task timeouts (a task exceeding its budget is marked timed_out)
- idempotency: resubmitting an idempotency_key returns the existing task
- recovery: re-running a workflow re-checks state; succeeded tasks are never re-executed

Every state transition and attempt is recorded to the append-only events
table (seq, event, detail). No financial logic lives here — the orchestrator
schedules and observes; it never calculates or approves anything itself.
"""

from __future__ import annotations

import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AgentEvent, AgentTask, Case
from app.db.session import _SessionFactory
from app.services.orchestrator.contracts import TaskContract, TaskStatus
from app.services.orchestrator.gateway import GatewayError, ToolGateway
from app.services.orchestrator.registry import (
    AgentExecutionError,
    GatewayContext,
    get_registry,
)


def _now() -> datetime:
    return datetime.now()


def _event(db: Session, task: AgentTask, event: str, detail: dict | None = None) -> None:
    latest = db.scalar(
        select(AgentEvent.seq).where(AgentEvent.task_id == task.id).order_by(AgentEvent.seq.desc()).limit(1)
    )
    seq = (latest or 0) + 1
    db.add(AgentEvent(
        company_id=task.company_id,
        task_id=task.id,
        seq=seq,
        event=event,
        detail_json=json.dumps(detail) if detail else None,
        created_at=_now(),
    ))
    db.flush()


class Orchestrator:
    def __init__(
        self,
        max_workers: int = 4,
        backoff_base: float = 0.15,
        max_backoff: float = 2.0,
        registry=None,
        session_factory=None,
        timeout_margin: int = 5,
    ):
        self.max_workers = max_workers
        self.backoff_base = backoff_base
        self.max_backoff = max_backoff
        self.registry = registry or get_registry()
        self.session_factory = session_factory or _SessionFactory
        self.timeout_margin = timeout_margin

    # ------------------------------------------------------------------
    # Submission
    # ------------------------------------------------------------------
    def submit(
        self,
        db: Session,
        *,
        company_id: str,
        contracts: list[TaskContract],
        created_by: uuid.UUID,
    ) -> list[AgentTask]:
        """Validate and persist task contracts.

        Dependencies may reference (a) an idempotency key supplied by an
        earlier task in the same batch, (b) a client temp key equal to the
        batch array index position ('idx:<n>'), or (c) an already-existing
        task id (string). Anything else is rejected.

        Resubmitting an idempotency_key that already exists replays the same
        task (with an idempotent_replay event) instead of creating a duplicate.
        """
        # Validate against the registry and the company.
        for contract in contracts:
            if not self.registry.knows(contract.agent_type):
                raise ValueError(f"Unknown agent type: {contract.agent_type!r}")
            if not isinstance(contract.input, dict):
                raise ValueError("input must be a JSON object")  # noqa: TRY004 - validation error is ValueError
            if contract.case_id:
                try:
                    case_uuid = uuid.UUID(contract.case_id)
                except ValueError as exc:
                    raise ValueError("Invalid case_id") from exc
                case = db.get(Case, case_uuid)
                if case is None or str(case.company_id) != str(company_id):
                    raise ValueError("case_id does not belong to this company")

        # Build a lookup of idempotent keys + temp keys for dependency resolution.
        key_index: dict[str, tuple[int, str]] = {}
        for i, contract in enumerate(contracts):
            if contract.idempotency_key:
                key_index[contract.idempotency_key] = (i, "key")
            key_index[f"idx:{i}"] = (i, "idx")

        # First pass: create missing rows, keep suffix ordering stable.
        tasks: list[AgentTask] = []
        newly_created: list[tuple[int, AgentTask, TaskContract]] = []
        for i, contract in enumerate(contracts):
            if contract.idempotency_key:
                existing = db.scalar(
                    select(AgentTask).where(
                        AgentTask.company_id == uuid.UUID(company_id),
                        AgentTask.idempotency_key == contract.idempotency_key,
                    )
                )
                if existing is not None:
                    # Idempotent replay — add an audit event and return the existing task.
                    _event(db, existing, "idempotent_replay", {"cause": "resubmit_with_same_key"})
                    tasks.append(existing)
                    continue
            task = AgentTask(
                company_id=uuid.UUID(company_id),
                case_id=uuid.UUID(contract.case_id) if contract.case_id else None,
                agent_type=contract.agent_type,
                name=contract.name,
                input_json=json.dumps(contract.input),
                dependencies_json="[]",
                priority=contract.priority,
                max_attempts=contract.max_attempts,
                timeout_seconds=contract.timeout_seconds,
                idempotency_key=contract.idempotency_key,
                tags_json=json.dumps(contract.tags),
                status=TaskStatus.PENDING.value,
                attempts=0,
                created_by=created_by,
                created_at=_now(),
            )
            db.add(task)
            # flush so ids are assigned for dependency resolution
            db.flush()
            tasks.append(task)
            newly_created.append((i, task, contract))

        # Second pass: resolve dependency references to real task ids.
        # NOTE: dependencies referencing existing tasks are already ids.
        for i, task, contract in newly_created:
            resolved: list[str] = []
            for ref in contract.dependencies:
                target_task_id = self._resolve_ref(ref, key_index, tasks, i, db, company_id)
                resolved.append(target_task_id)
            task.dependencies_json = json.dumps(resolved)

        db.commit()
        return tasks

    def _resolve_ref(
        self,
        ref: str,
        key_index: dict[str, tuple[int, str] | None],
        tasks: list[AgentTask],
        own_index: int,
        db: Session,
        company_id: str,
    ) -> str:
        """Resolve a dependency reference to a real task id.

        Returns the string id. Raises ValueError if the ref is unresolvable.
        """
        # 1) client temp key pointing at a task in this batch
        hit = key_index.get(ref)
        if hit is not None:
            dep_index, _kind = hit
            if dep_index == own_index:
                raise ValueError("A task cannot depend on itself")
            return str(tasks[dep_index].id)
        # 2) already-existing task id in this company
        try:
            existing_id = uuid.UUID(ref)
            existing = db.get(AgentTask, existing_id)
            if existing is not None and str(existing.company_id) == str(company_id):
                return str(existing.id)
        except ValueError:
            pass
        raise ValueError(f"Dependency ref {ref!r} cannot be resolved in this batch")

    # ------------------------------------------------------------------
    # Scheduling
    # ------------------------------------------------------------------
    def _levels(self, db: Session, task_ids: list[uuid.UUID]) -> list[list[AgentTask]]:
        """Return topological levels of tasks. Raises ValueError on cycles."""
        closure: dict[uuid.UUID, AgentTask] = {}
        queue = list(task_ids)
        while queue:
            tid = queue.pop()
            if tid in closure:
                continue
            t = db.get(AgentTask, tid)
            if t is None:
                raise ValueError(f"Task {tid} not found")
            closure[t.id] = t
            for dep_str in json.loads(t.dependencies_json or "[]"):
                dep_uuid = uuid.UUID(dep_str)
                if dep_uuid not in closure:
                    queue.append(dep_uuid)

        # Validate graph edges.
        for t in closure.values():
            for dep_str in json.loads(t.dependencies_json or "[]"):
                dep_uuid = uuid.UUID(dep_str)
                if dep_uuid not in closure:
                    raise ValueError(f"Dependency {dep_uuid} of task {t.id} not found")
                if dep_uuid == t.id:
                    raise ValueError(f"Task {t.id} depends on itself")

        # Topological levels.
        in_degree: dict[uuid.UUID, int] = {t.id: 0 for t in closure.values()}
        dependents: dict[uuid.UUID, list[uuid.UUID]] = {t.id: [] for t in closure.values()}
        for t in closure.values():
            for dep_str in json.loads(t.dependencies_json or "[]"):
                dep_uuid = uuid.UUID(dep_str)
                in_degree[t.id] += 1
                dependents[dep_uuid].append(t.id)

        current = [tid for tid, d in in_degree.items() if d == 0]
        levels: list[list[AgentTask]] = []
        remaining = set(closure.keys())
        while current:
            levels.append([closure[tid] for tid in current])
            next_current = []
            for tid in current:
                remaining.discard(tid)
                for dependent in dependents[tid]:
                    in_degree[dependent] -= 1
                    if in_degree[dependent] == 0:
                        next_current.append(dependent)
            current = next_current

        if remaining:
            raise ValueError("Cyclic dependency graph")

        return levels

    def execute(self, task_ids: list[uuid.UUID]) -> dict[str, Any]:
        """Run the given tasks (plus their dependency closure) and return a report.

        Recovery semantics: succeeded tasks are never re-executed. Tasks whose
        dependencies did not all succeed in this run are marked skipped.
        """
        with self.session_factory() as db:
            try:
                levels = self._levels(db, task_ids)
            except ValueError as exc:
                return {"error": str(exc), "tasks": [], "total": 0, "succeeded": 0, "failed": 0, "skipped": 0}

            report_tasks: list[dict[str, Any]] = []

            for level in levels:
                # Refresh in-memory state — the orchestration session may hold
                # stale objects while worker threads have committed updates.
                db.expire_all()
                spendable: list[AgentTask] = []
                for t in level:
                    dep_ids = {uuid.UUID(d) for d in json.loads(t.dependencies_json or "[]")}
                    deps = [db.get(AgentTask, d) for d in dep_ids]
                    all_ok = all(d is not None and d.status == TaskStatus.SUCCEEDED.value for d in deps)
                    if all_ok:
                        spendable.append(t)
                        continue
                    # Skip and record.
                    with self.session_factory() as d2:
                        dep = d2.get(AgentTask, t.id)
                        if dep is not None and dep.status != TaskStatus.SUCCEEDED.value:
                            dep.status = "skipped_due_to_dependency"
                            dep.finished_at = _now()
                            _event(d2, dep, "skipped", {"reason": "dependency not succeeded"})
                            d2.commit()
                            report_tasks.append(self._summary_from_obj(dep))
                if not spendable:
                    continue

                # NOTE: abandoned (timed-out) threads are not joined; their
                # late writes are guarded inside _run_task against clobbering
                # terminal states. This is the honest timeout trade-off — a
                # hard-kill of the executor thread is not possible from a
                # thread pool.
                pool = ThreadPoolExecutor(max_workers=max(1, min(self.max_workers, len(spendable))))
                try:
                    futures = {pool.submit(self._run_task, t.id): t for t in spendable}
                    for future, task in futures.items():
                        try:
                            future.result(timeout=task.timeout_seconds + self.timeout_margin)
                        except Exception:  # noqa: BLE001 - any async failure of a future is treated as a timeout
                            # Timeout (or a swallowed thread error). Mark the
                            # task timed_out; the abandoned thread is guarded
                            # against overwriting this status afterwards.
                            with self.session_factory() as d4:
                                dep = d4.get(AgentTask, task.id)
                                if dep is not None and dep.status != TaskStatus.SUCCEEDED.value:
                                    dep.status = TaskStatus.TIMED_OUT.value
                                    dep.finished_at = _now()
                                    dep.error = f"Exceeded timeout of {dep.timeout_seconds}s"
                                    _event(d4, dep, "timed_out", {"timeout_seconds": dep.timeout_seconds})
                                    d4.commit()
                finally:
                    pool.shutdown(wait=False, cancel_futures=True)

                with self.session_factory() as d3:
                    for t in spendable:
                        refreshed = d3.get(AgentTask, t.id)
                        report_tasks.append(self._summary_from_obj(refreshed))

            return {
                "total": len(report_tasks),
                "succeeded": sum(1 for t in report_tasks if t["status"] == TaskStatus.SUCCEEDED.value),
                "failed": sum(
                    1 for t in report_tasks
                    if t["status"] in (TaskStatus.FAILED.value, TaskStatus.EXHAUSTED.value, TaskStatus.TIMED_OUT.value)
                ),
                "skipped": sum(1 for t in report_tasks if t["status"] == "skipped_due_to_dependency"),
                "tasks": report_tasks,
            }

    def _summary_from_obj(self, t: AgentTask) -> dict[str, Any]:
        return {
            "id": str(t.id),
            "agent_type": t.agent_type,
            "name": t.name,
            "status": t.status,
            "attempts": t.attempts,
            "error": t.error,
            "case_id": str(t.case_id) if t.case_id else None,
            "started_at": t.started_at.isoformat() if t.started_at else None,
            "finished_at": t.finished_at.isoformat() if t.finished_at else None,
        }

    # ------------------------------------------------------------------
    # Single task execution (called in the thread pool)
    # ------------------------------------------------------------------
    def _run_task(self, task_id: uuid.UUID) -> None:
        with self.session_factory() as db:
            task = db.get(AgentTask, task_id)
            if task is None:
                return
            if task.status == TaskStatus.SUCCEEDED.value:
                return  # never re-execute succeeded

            try:
                spec, executor = self.registry.get(task.agent_type)
            except KeyError:
                task.status = TaskStatus.FAILED.value
                task.finished_at = _now()
                task.error = f"Unknown agent type: {task.agent_type!r}"
                db.commit()
                return

            if task.started_at is None:
                task.started_at = _now()
            task.status = TaskStatus.RUNNING.value
            _event(db, task, "started", {"attempt": task.attempts + 1})
            db.commit()

            gateway = ToolGateway(
                db,
                str(task.company_id),
                str(task.id),
                task.agent_type,
                str(task.case_id) if task.case_id else None,
                spec.allowed_tools,
                str(task.created_by),
            )
            context = GatewayContext(
                gateway,
                str(task.company_id),
                str(task.id),
                task.agent_type,
                str(task.case_id) if task.case_id else None,
                str(task.created_by),
            )

            max_attempts = max(1, task.max_attempts)
            final_error: str | None = None
            for attempt in range(1, max_attempts + 1):
                task.attempts = attempt
                _event(db, task, "attempt", {"attempt": attempt, "max_attempts": max_attempts})
                db.commit()
                try:
                    result = executor(json.loads(task.input_json or "{}"), context)
                except Exception as exc:  # noqa: BLE001 - any executor failure is recorded, then retried
                    final_error = str(exc)
                    if isinstance(exc, GatewayError):
                        _event(db, task, "gateway_denied", {"attempt": attempt, "tool": exc.tool, "reason": exc.reason})
                    elif isinstance(exc, AgentExecutionError):
                        _event(db, task, "executor_error", {"attempt": attempt, "error": str(exc)})
                    else:
                        _event(db, task, "executor_crashed", {"attempt": attempt, "error": final_error})
                    db.commit()
                    if attempt < max_attempts:
                        time.sleep(min(self.backoff_base * (2 ** (attempt - 1)), self.max_backoff))
                    continue
                # Do not clobber a terminal status set by the scheduler (e.g. timed_out).
                with self.session_factory() as d7:
                    fresh = d7.get(AgentTask, task.id)
                    skipped_terminal = (TaskStatus.TIMED_OUT.value, "skipped_due_to_dependency")
                    if fresh is not None and fresh.status in skipped_terminal:
                        return
                task.output_json = json.dumps(result)
                task.status = TaskStatus.SUCCEEDED.value
                task.finished_at = _now()
                task.error = None
                _event(db, task, "succeeded", {"attempt": attempt})
                db.commit()
                return

            with self.session_factory() as d5:
                # Do not clobber a terminal status (timed_out / skipped) set by the scheduler.
                fresh = d5.get(AgentTask, task.id)
                if fresh is None:
                    return
                clobbered = (TaskStatus.TIMED_OUT.value, "skipped_due_to_dependency", TaskStatus.SUCCEEDED.value)
                if fresh.status in clobbered:
                    return
                fresh.status = TaskStatus.EXHAUSTED.value
                fresh.finished_at = _now()
                fresh.error = final_error or "Task exhausted"
                _event(d5, fresh, "exhausted", {"attempts": max_attempts, "error": fresh.error})
                d5.commit()
