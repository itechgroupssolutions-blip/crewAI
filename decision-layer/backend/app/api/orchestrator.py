"""Orchestration endpoints: submit, list, run, inspect, monitor, shared memory.

Roles:
- submit/run: admin, analyst
- list/detail/overview/memory: any company member (read-only)
"""
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_company_context, get_current_user
from app.db.models import AgentEvent, AgentMemory, AgentTask, Profile
from app.db.session import get_db
from app.services.orchestrator import Orchestrator
from app.services.orchestrator.contracts import BatchContract

router = APIRouter(prefix="/orchestrator", tags=["orchestrator"])

_orch = Orchestrator()


def _company_or_404(company_id: str, current_user: Profile, db: Session):
    return get_company_context(company_id, current_user, db)


def _task_summary(task: AgentTask) -> dict:
    return {
        "id": str(task.id),
        "company_id": str(task.company_id),
        "case_id": str(task.case_id) if task.case_id else None,
        "agent_type": task.agent_type,
        "name": task.name,
        "input": json.loads(task.input_json or "{}"),
        "dependencies": json.loads(task.dependencies_json or "[]"),
        "priority": task.priority,
        "max_attempts": task.max_attempts,
        "timeout_seconds": task.timeout_seconds,
        "status": task.status,
        "attempts": task.attempts,
        "output": json.loads(task.output_json) if task.output_json else None,
        "error": task.error,
        "idempotency_key": task.idempotency_key,
        "tags": json.loads(task.tags_json or "[]"),
        "created_by": str(task.created_by),
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }


def _events_for(db: Session, task_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(AgentEvent).where(AgentEvent.task_id == task_id).order_by(AgentEvent.seq.asc())
    ).scalars().all()
    return [
        {
            "seq": r.seq,
            "event": r.event,
            "detail": json.loads(r.detail_json) if r.detail_json else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/tasks", status_code=201)
async def submit_tasks(
    body: BatchContract,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Submit one or more task contracts to the orchestrator."""
    ctx = _company_or_404(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Task submission requires role: admin or analyst")
    try:
        tasks = _orch.submit(db, company_id=str(ctx.company.id), contracts=body.tasks, created_by=current_user.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
    return {"tasks": [_task_summary(t) for t in tasks]}


@router.post("/tasks/{task_id}/run")
async def run_task(
    task_id: str,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run the given task (and its dependency closure).

    Recovery semantics: succeeded tasks are never re-executed; a failed/
    timed-out/exhausted task is re-run.
    """
    ctx = _company_or_404(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Task execution requires role: admin or analyst")
    try:
        tid = uuid.UUID(task_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid task id") from exc
    task = db.get(AgentTask, tid)
    if task is None or str(task.company_id) != str(ctx.company.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Task not found")

    closure: list[AgentTask] = [task]
    seen: set[uuid.UUID] = {task.id}
    pending = [task.id]
    while pending:
        current = pending.pop()
        for dep_str in json.loads(db.get(AgentTask, current).dependencies_json or "[]"):
            dep_uuid = uuid.UUID(dep_str)
            if dep_uuid in seen:
                continue
            seen.add(dep_uuid)
            dep = db.get(AgentTask, dep_uuid)
            if dep is None:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Task dependency is missing")
            closure.append(dep)
            pending.append(dep_uuid)

    report = _orch.execute([t.id for t in closure])
    db.expire_all()
    return {
        "task": _task_summary(db.get(AgentTask, tid)),
        "dependencies": [_task_summary(t) for t in closure if t.id != tid],
        "report": report,
    }


@router.get("/tasks")
async def list_tasks(
    company_id: str = Query(...),
    status_filter: str | None = Query(None, alias="status"),
    case_id: str | None = Query(None),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    stmt = select(AgentTask).where(AgentTask.company_id == ctx.company.id)
    if status_filter:
        stmt = stmt.where(AgentTask.status == status_filter)
    if case_id:
        try:
            stmt = stmt.where(AgentTask.case_id == uuid.UUID(case_id))
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
    stmt = stmt.order_by(AgentTask.created_at.desc()).limit(200)
    rows = db.execute(stmt).scalars().all()
    return [_task_summary(t) for t in rows]


@router.get("/tasks/{task_id}")
async def get_task(
    task_id: str,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    try:
        tid = uuid.UUID(task_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid task id") from exc
    task = db.get(AgentTask, tid)
    if task is None or str(task.company_id) != str(ctx.company.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Task not found")
    return {"task": _task_summary(task), "events": _events_for(db, task.id)}


@router.get("/overview")
async def overview(
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Monitoring counters for the company, including per-agent stats."""
    ctx = _company_or_404(company_id, current_user, db)
    rows = db.execute(
        select(AgentTask.status, func.count())
        .where(AgentTask.company_id == ctx.company.id)
        .group_by(AgentTask.status)
    ).all()
    by_status = {s: n for s, n in rows}
    agent_rows = db.execute(
        select(AgentTask.agent_type, AgentTask.status, func.count())
        .where(AgentTask.company_id == ctx.company.id)
        .group_by(AgentTask.agent_type, AgentTask.status)
    ).all()
    task_rows = db.execute(
        select(AgentTask.agent_type, AgentTask.started_at, AgentTask.finished_at)
        .where(AgentTask.company_id == ctx.company.id)
    ).all()

    by_agent: dict[str, dict] = {}
    for a, status_name, n in agent_rows:
        entry = by_agent.setdefault(
            a,
            {"total": 0, "succeeded": 0, "failed": 0, "pending": 0, "skipped": 0},
        )
        entry["total"] += n
        if status_name == "succeeded":
            entry["succeeded"] += n
        elif status_name in ("failed", "exhausted", "timed_out"):
            entry["failed"] += n
        elif status_name in ("pending", "queued", "running"):
            entry["pending"] += n
        elif status_name == "skipped_due_to_dependency":
            entry["skipped"] += n

    # Average execution time + last activity per agent (both over fully-elapsed tasks).
    durations: dict[str, list[float]] = {}
    last_activity: dict[str, object] = {}
    for agent_type, started_at, finished_at in task_rows:
        if finished_at is not None and started_at is not None:
            seconds = (finished_at - started_at).total_seconds()
            durations.setdefault(agent_type, []).append(seconds)
        activity = finished_at or started_at
        if activity is not None:
            prev = last_activity.get(agent_type)
            if prev is None or activity > prev:
                last_activity[agent_type] = activity

    agents_stats = []
    for a in sorted(by_agent):
        entry = by_agent[a]
        seq_durations = durations.get(a, [])
        success_rate = round(entry["succeeded"] / entry["total"], 3) if entry["total"] else 0.0
        agents_stats.append(
            {
                "id": a,
                "total": entry["total"],
                "succeeded": entry["succeeded"],
                "failed": entry["failed"],
                "pending": entry["pending"],
                "skipped": entry["skipped"],
                "success_rate": success_rate,
                "avg_execution_seconds": round(sum(seq_durations) / len(seq_durations), 2) if seq_durations else None,
                "last_activity_at": last_activity[a].isoformat() if last_activity.get(a) else None,
            }
        )

    total = sum(by_status.values())
    return {
        "company_id": str(ctx.company.id),
        "total": total,
        "by_status": by_status,
        "by_agent": {a: by_agent[a]["total"] for a in by_agent},
        "agents_stats": agents_stats,
        "succeeded": by_status.get("succeeded", 0),
        "failed": by_status.get("failed", 0) + by_status.get("exhausted", 0) + by_status.get("timed_out", 0),
        "pending": by_status.get("pending", 0) + by_status.get("queued", 0) + by_status.get("running", 0),
        "skipped": by_status.get("skipped_due_to_dependency", 0),
        "agents": [spec.id for spec in _orch.registry.list()],
    }


@router.get("/memory")
async def list_memory(
    company_id: str = Query(...),
    case_id: str | None = Query(None),
    key: str | None = Query(None),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Shared agent memory (read-only)."""
    ctx = _company_or_404(company_id, current_user, db)
    stmt = select(AgentMemory).where(AgentMemory.company_id == ctx.company.id)
    if case_id:
        try:
            stmt = stmt.where(AgentMemory.case_id == uuid.UUID(case_id))
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
    if key:
        stmt = stmt.where(AgentMemory.key == key)
    stmt = stmt.order_by(AgentMemory.created_at.desc()).limit(200)
    rows = db.execute(stmt).scalars().all()
    return [
        {
            "id": str(r.id),
            "key": r.key,
            "content": r.content,
            "case_id": str(r.case_id) if r.case_id else None,
            "source_agent_id": r.source_agent_id,
            "source_task_id": str(r.source_task_id) if r.source_task_id else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
