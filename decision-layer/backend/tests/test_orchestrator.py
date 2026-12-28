"""Phase 2 — orchestrator endpoints and engine tests.

Strategy: HTTP-level tests through the real API (company isolation, role
enforcement, idempotency, dependencies, recovery) plus direct engine tests
(retries, timeouts, parallel execution, tool permissions) via a custom registry.
"""

import json
import time
import uuid

from app.db.models import AgentMemory, AgentTask
from app.db.session import _SessionFactory
from app.services.orchestrator import Orchestrator
from app.services.orchestrator.contracts import TaskContract
from app.services.orchestrator.registry import (
    AgentExecutionError,
    AgentRegistry,
    AgentSpec,
)
from tests.conftest import create_case, create_company, new_user, user_headers

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def admin_user():
    return new_user("orchestrator-admin@example.com")


def setup_company(client, email="orchestrator-admin@example.com"):
    u = new_user(email)
    headers = user_headers(u["id"], u["email"])
    company = create_company(client, headers, name="Orchestrator Co")
    return u, headers, company


def submit(client, headers, company_id, tasks, **kwargs):
    return client.post(
        f"/api/orchestrator/tasks?company_id={company_id}",
        json={"tasks": tasks},
        headers=headers,
        **kwargs,
    )


def get_task(client, headers, company_id, task_id):
    resp = client.get(f"/api/orchestrator/tasks/{task_id}?company_id={company_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


# ---------------------------------------------------------------------------
# Submission validation + role enforcement
# ---------------------------------------------------------------------------

def test_submit_single_task_returns_pending(client):
    _u, headers, company = setup_company(client)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "Record observation", "input": {"key": "k1", "content": "v1"}},
    ])
    assert resp.status_code == 201, resp.text
    task = resp.json()["tasks"][0]
    assert task["status"] == "pending"
    assert task["attempts"] == 0
    assert task["agent_type"] == "memory-curator"


def test_submit_unknown_agent_rejected(client):
    _u, headers, company = setup_company(client)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "nonexistent-agent", "name": "x", "input": {}},
    ])
    assert resp.status_code == 422
    assert "Unknown agent type" in resp.json()["detail"]


def test_company_isolation_on_submit(client):
    _u, headers, _company = setup_company(client)
    other = new_user("other@example.com")
    other_headers = user_headers(other["id"], other["email"])
    other_company = create_company(client, other_headers, name="Other Co")
    resp = submit(client, headers, other_company["id"], [
        {"agent_type": "memory-curator", "name": "x", "input": {"key": "k", "content": "v"}},
    ])
    assert resp.status_code == 404


def test_submit_forbidden_for_non_admin_analyst(client):
    _u, headers, company = setup_company(client)
    # invite an executive into the company
    resp = client.post(f"/api/companies/{company['id']}/invitations", json={"email": "exec@example.com", "role": "executive"}, headers=headers)
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]
    exec_user = new_user("exec@example.com")
    exec_headers = user_headers(exec_user["id"], exec_user["email"])
    resp = client.post("/api/invitations/accept", json={"token": token}, headers=exec_headers)
    assert resp.status_code == 200, resp.text

    resp = submit(client, exec_headers, company["id"], [
        {"agent_type": "memory-curator", "name": "x", "input": {"key": "k", "content": "v"}},
    ])
    assert resp.status_code == 403


def test_submit_case_must_belong_to_company(client):
    _u, headers, company = setup_company(client)
    other = new_user("other-c@example.com")
    other_headers = user_headers(other["id"], other["email"])
    other_company = create_company(client, other_headers, name="Other Case Co")
    other_case = create_case(client, other_headers, other_company["id"], name="Other Case")
    resp = submit(client, headers, company["id"], [
        {"agent_type": "case-stage-review", "name": "x", "case_id": other_case["id"], "input": {"case_id": other_case["id"]}},
    ])
    assert resp.status_code == 422


def test_idempotency_key_replay_returns_same_task(client):
    _u, headers, company = setup_company(client)
    task_spec = {"agent_type": "memory-curator", "name": "Record once", "input": {"key": "idem-1", "content": "v"}, "idempotency_key": "idem-k1"}
    r1 = submit(client, headers, company["id"], [task_spec])
    assert r1.status_code == 201
    t1 = r1.json()["tasks"][0]
    r2 = submit(client, headers, company["id"], [task_spec])
    assert r2.status_code == 201
    t2 = r2.json()["tasks"][0]
    assert t1["id"] == t2["id"]

    # exactly one task in the company (idempotent replay must not duplicate)
    resp = client.get(f"/api/orchestrator/tasks?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_circular_dependency_rejected(client):
    _u, headers, company = setup_company(client)
    # idx refs: a depends on idx:1, b depends on idx:0 (a's key can't be referenced pre-submit;
    # dependency refs resolve to ids only after creation, so cycles can form via idx keys)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "a", "input": {"key": "a", "content": "x"}, "idempotency_key": "cyc-a", "dependencies": ["idx:1"]},
        {"agent_type": "memory-curator", "name": "b", "input": {"key": "b", "content": "x"}, "idempotency_key": "cyc-b", "dependencies": ["idx:0"]},
    ])
    # submission itself should succeed (refs resolve), but the run must reject the cycle
    assert resp.status_code == 201, resp.text
    tasks = resp.json()["tasks"]
    resp = client.post(f"/api/orchestrator/tasks/{tasks[0]['id']}/run?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    assert "cyclic" in resp.json()["report"]["error"].lower()


def test_unresolvable_dependency_rejected(client):
    _u, headers, company = setup_company(client)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "orphan", "input": {"key": "k", "content": "v"}, "dependencies": ["definitely-not-a-ref"]},
    ])
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Execution
# ---------------------------------------------------------------------------

def test_run_memory_curator_writes_memory(client):
    _u, headers, company = setup_company(client)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "Record", "input": {"key": "k1", "content": "v1"}},
    ])
    assert resp.status_code == 201
    task_id = resp.json()["tasks"][0]["id"]

    resp = client.post(f"/api/orchestrator/tasks/{task_id}/run?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    out = resp.json()
    assert out["task"]["status"] == "succeeded"
    assert out["task"]["output"]["recorded"] is True

    mem = client.get(f"/api/orchestrator/memory?company_id={company['id']}", headers=headers)
    assert mem.status_code == 200
    assert any(m["key"] == "k1" and m["content"] == "v1" for m in mem.json())


def test_dependency_chain_executes_in_order(client):
    _u, headers, company = setup_company(client)
    case = create_case(client, headers, company["id"], name="Chain Case")
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "first", "input": {"key": "chain-first", "content": "v"}, "case_id": case["id"], "idempotency_key": "chain-a"},
        {"agent_type": "case-stage-review", "name": "second", "input": {"case_id": case["id"]}, "case_id": case["id"], "dependencies": ["chain-a"]},
    ])
    assert resp.status_code == 201
    tasks = resp.json()["tasks"]
    dep_id = tasks[1]["id"]

    resp = client.post(f"/api/orchestrator/tasks/{dep_id}/run?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200
    out = resp.json()
    assert out["task"]["status"] == "succeeded"
    assert out["task"]["output"]["stage"] == "draft"
    dep_status = {d["name"]: d["status"] for d in out["dependencies"]}
    assert dep_status == {"first": "succeeded"}


def test_dependent_skipped_when_dependency_fails(client):
    # custom: submit a review task with a bad input (missing case_id) behind a
    # dep that fails mid-run. Use the direct engine for determinism.
    u, headers, company = setup_company(client)
    case = create_case(client, headers, company["id"], name="Skip Case")
    orch = Orchestrator()
    with _SessionFactory() as db:
        tasks = orch.submit(db, company_id=company["id"], created_by=uuid.UUID(u["id"]), contracts=[
            TaskContract(agent_type="memory-curator", name="bad", input={"key": "", "content": "x"}),
            TaskContract(agent_type="memory-curator", name="downstream", input={"key": "d", "content": "v"}, dependencies=["idx:0"]),
        ])
        dep_id = tasks[0].id
        downstream_id = tasks[1].id
        report = orch.execute([downstream_id])

    statuses = {t["name"]: t["status"] for t in report["tasks"]}
    assert statuses["bad"] in ("exhausted", "failed")
    assert statuses["downstream"] == "skipped_due_to_dependency"


def test_events_record_lifecycle(client):
    _u, headers, company = setup_company(client)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "Record", "input": {"key": "events-1", "content": "v"}},
    ])
    task_id = resp.json()["tasks"][0]["id"]
    resp = client.post(f"/api/orchestrator/tasks/{task_id}/run?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200

    detail = get_task(client, headers, company["id"], task_id)
    events = [e["event"] for e in detail["events"]]
    assert "started" in events
    assert "attempt" in events
    assert "succeeded" in events
    # seq is strictly increasing
    seqs = [e["seq"] for e in detail["events"]]
    assert seqs == sorted(seqs)


def test_overview_counters_and_agents(client):
    _u, headers, company = setup_company(client)
    submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "one", "input": {"key": "k-one", "content": "v"}},
        {"agent_type": "case-stage-review", "name": "two", "input": {"case_id": ""}},
    ])
    resp = client.get(f"/api/orchestrator/overview?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200
    out = resp.json()
    assert out["total"] == 2
    assert out["pending"] == 2
    assert "memory-curator" in out["by_agent"]
    assert "case-stage-review" in out["by_agent"]
    # Phase 2 shipped 2 agents; Phase 4 added 2 more — the Phase-2 set must be present
    assert {"memory-curator", "case-stage-review"} <= set(out["agents"])


def test_overview_agents_stats_shape_and_rates(client):
    """Per-agent stats: totals, success rate, avg execution time, last activity."""
    _u, headers, company = setup_company(client)
    case = create_case(client, headers, company["id"], name="Stats Case")
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "one", "input": {"key": "s-1", "content": "v"}},
        {"agent_type": "case-stage-review", "name": "two", "input": {"case_id": case["id"]}},
    ])
    tasks = resp.json()["tasks"]
    for task in tasks:
        resp = client.post(
            f"/api/orchestrator/tasks/{task['id']}/run?company_id={company['id']}",
            headers=headers,
        )
        assert resp.status_code == 200

    resp = client.get(f"/api/orchestrator/overview?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200
    out = resp.json()
    stats = {s["id"]: s for s in out["agents_stats"]}
    assert stats["memory-curator"]["total"] == 1
    assert stats["memory-curator"]["succeeded"] == 1
    assert stats["memory-curator"]["success_rate"] == 1.0
    assert stats["memory-curator"]["avg_execution_seconds"] is not None
    assert stats["memory-curator"]["last_activity_at"] is not None
    assert stats["case-stage-review"]["total"] == 1
    assert stats["case-stage-review"]["succeeded"] == 1
    assert stats["case-stage-review"]["success_rate"] == 1.0


def test_task_isolation_between_companies(client):
    _u, headers, company = setup_company(client)
    other = new_user("isolator@example.com")
    other_headers = user_headers(other["id"], other["email"])
    other_company = create_company(client, other_headers, name="Isolation Co")

    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "isolated", "input": {"key": "secret-k", "content": "secret v"}},
    ])
    task_id = resp.json()["tasks"][0]["id"]

    resp = client.get(f"/api/orchestrator/tasks/{task_id}?company_id={other_company['id']}", headers=other_headers)
    assert resp.status_code == 404

    mem = client.get(f"/api/orchestrator/memory?company_id={other_company['id']}", headers=other_headers)
    assert all(m["key"] != "secret-k" for m in mem.json())


def test_memory_not_written_outside_company(client):
    """A task bound to case X can only write memory in case X."""
    u, headers, company = setup_company(client)
    case = create_case(client, headers, company["id"], name="Isolated Case")
    orch = Orchestrator()

    with _SessionFactory() as db:
        cases_ = orch.submit(db, company_id=company["id"], created_by=uuid.UUID(u["id"]), contracts=[
            TaskContract(agent_type="memory-curator", name="write", input={"key": "iso-1", "content": "v"}, case_id=case["id"]),
        ])
        task = cases_[0]
        orch.execute([task.id])

    with _SessionFactory() as db:
        rows = db.execute(select(AgentMemory).where(AgentMemory.company_id == uuid.UUID(company["id"]))).scalars().all()
        assert any(r.key == "iso-1" and str(r.case_id) == case["id"] for r in rows)


from sqlalchemy import select  # noqa: E402  (used in the late test)

# ---------------------------------------------------------------------------
# Direct engine tests
# ---------------------------------------------------------------------------

def test_parallel_execution_runs_independent_tasks_concurrently(client):
    """4 independent tasks, each sleeping 0.25s — parallel execution < 4× sleep."""
    u, _headers, company = setup_company(client)

    def slow_executor(inputs, ctx):
        time.sleep(0.25)
        return {"ok": True, "for": inputs.get("x")}

    spec = AgentSpec(id="slow-test-agent", name="Slow", description="test", version="1", kind="test", capabilities=["test"], allowed_tools=[])

    reg = AgentRegistry()
    reg._specs["slow-test-agent"] = (spec, slow_executor)

    orch = Orchestrator(registry=reg, max_workers=4)
    with _SessionFactory() as db:
        contracts = [TaskContract(agent_type="slow-test-agent", name=f"t{i}", input={"x": i}) for i in range(4)]
        tasks = orch.submit(db, company_id=company["id"], created_by=uuid.UUID(u["id"]), contracts=contracts)
        start = time.time()
        report = orch.execute([t.id for t in tasks])
        elapsed = time.time() - start

    assert report["succeeded"] == 4
    assert elapsed < 4 * 0.25  # would be ~1.0s if serialized
    assert elapsed < 0.7


def test_retries_then_succeeds():
    """An executor that fails twice, then succeeds, is marked succeeded after 3 attempts."""
    calls = {"n": 0}

    def flaky_executor(inputs, ctx):
        calls["n"] += 1
        if calls["n"] < 3:
            raise AgentExecutionError(f"attempt-{calls['n']} failure")
        return {"recovered": True}

    spec = AgentSpec(id="flaky-agent", name="Flaky", description="test", version="1", kind="test", capabilities=["test"], allowed_tools=[])

    reg = AgentRegistry()
    reg._specs["flaky-agent"] = (spec, flaky_executor)

    company_id_str = str(uuid.uuid4())
    orch = Orchestrator(registry=reg, backoff_base=0.05)

    with _SessionFactory() as db:
        # need a company to exist for the task; reuse the real one
        from app.db.models import Company
        company = Company(id=uuid.UUID(company_id_str), name="Retry Co", slug=f"retry-{uuid.uuid4().hex[:6]}", created_by=uuid.uuid4())
        db.add(company)
        db.commit()
        tasks = orch.submit(db, company_id=company_id_str, created_by=uuid.uuid4(), contracts=[
            TaskContract(agent_type="flaky-agent", name="flaky", input={}, max_attempts=5),
        ])
        task_id = tasks[0].id
        report = orch.execute([task_id])

    assert report["succeeded"] == 1
    with _SessionFactory() as db:
        task = db.get(AgentTask, task_id)
        assert task.status == "succeeded"
        assert task.attempts == 3
        assert json.loads(task.output_json)["recovered"] is True


def test_persistent_failure_exhausts_attempts():
    def always_fail(inputs, ctx):
        raise AgentExecutionError("permanent")

    spec = AgentSpec(id="failing-agent", name="Failing", description="test", version="1", kind="test", capabilities=["test"], allowed_tools=[])

    reg = AgentRegistry()
    reg._specs["failing-agent"] = (spec, always_fail)

    company_id_str = str(uuid.uuid4())
    orch = Orchestrator(registry=reg, backoff_base=0.05)

    with _SessionFactory() as db:
        from app.db.models import Company
        company = Company(id=uuid.UUID(company_id_str), name="Fail Co", slug=f"fail-{uuid.uuid4().hex[:6]}", created_by=uuid.uuid4())
        db.add(company)
        db.commit()
        tasks = orch.submit(db, company_id=company_id_str, created_by=uuid.uuid4(), contracts=[
            TaskContract(agent_type="failing-agent", name="doomed", input={}, max_attempts=2),
        ])
        report = orch.execute([tasks[0].id])

    with _SessionFactory() as db:
        task = db.get(AgentTask, tasks[0].id)
        assert task.status == "exhausted"
        assert task.attempts == 2
        assert "permanent" in task.error


def test_timeout_marks_timed_out():
    def slow_forever_executor(inputs, ctx):
        time.sleep(30)
        return {}

    spec = AgentSpec(id="slow-timeout-agent", name="Slow", description="test", version="1", kind="test", capabilities=["test"], allowed_tools=[])

    reg = AgentRegistry()
    reg._specs["slow-timeout-agent"] = (spec, slow_forever_executor)

    company_id_str = str(uuid.uuid4())
    orch = Orchestrator(registry=reg, timeout_margin=0)

    with _SessionFactory() as db:
        from app.db.models import Company
        company = Company(id=uuid.UUID(company_id_str), name="Timeout Co", slug=f"t-{uuid.uuid4().hex[:6]}", created_by=uuid.uuid4())
        db.add(company)
        db.commit()
        tasks = orch.submit(db, company_id=company_id_str, created_by=uuid.uuid4(), contracts=[
            TaskContract(agent_type="slow-timeout-agent", name="timed-out", input={}, timeout_seconds=1),
        ])
        report = orch.execute([tasks[0].id])

    with _SessionFactory() as db:
        task = db.get(AgentTask, tasks[0].id)
        assert task.status == "timed_out"
        assert "Exceeded timeout" in task.error


def test_tool_gateway_denies_ungranted_tools():
    """An executor can never call a tool the agent was not granted."""
    def tool_misuse_executor(inputs, ctx):
        ctx.gateway.call("memory.write", {"key": "misuse", "content": "x"})
        return {}

    spec = AgentSpec(id="ungranted-agent", name="Ungranted", description="test", version="1", kind="test", capabilities=["test"], allowed_tools=["case.read"])

    reg = AgentRegistry()
    reg._specs["ungranted-agent"] = (spec, tool_misuse_executor)

    company_id_str = str(uuid.uuid4())
    orch = Orchestrator(registry=reg, backoff_base=0.02)
    with _SessionFactory() as db:
        from app.db.models import Company
        company = Company(id=uuid.UUID(company_id_str), name="Gateway Co", slug=f"g-{uuid.uuid4().hex[:6]}", created_by=uuid.uuid4())
        db.add(company)
        db.commit()
        tasks = orch.submit(db, company_id=company_id_str, created_by=uuid.uuid4(), contracts=[
            TaskContract(agent_type="ungranted-agent", name="misuse", input={}, max_attempts=1),
        ])
        orch.execute([tasks[0].id])

    with _SessionFactory() as db:
        task = db.get(AgentTask, tasks[0].id)
        assert task.status == "exhausted"
        assert "not granted" in task.error or "denied" in task.error


def test_recovery_does_not_rerun_succeeded_tasks(client):
    """Re-running a workflow: already-succeeded tasks are untouched."""
    _u, headers, company = setup_company(client)
    case = create_case(client, headers, company["id"], name="Recovery Case")
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "first", "input": {"key": "rec-1", "content": "v"}, "case_id": case["id"], "idempotency_key": "rec-k"},
        {"agent_type": "case-stage-review", "name": "second", "input": {"case_id": case["id"]}, "case_id": case["id"], "dependencies": ["rec-k"]},
    ])
    tasks = resp.json()["tasks"]
    first_id, second_id = tasks[0]["id"], tasks[1]["id"]

    resp = client.post(f"/api/orchestrator/tasks/{second_id}/run?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200
    out = resp.json()
    assert out["task"]["status"] == "succeeded"

    with _SessionFactory() as db:
        first_task = db.get(AgentTask, uuid.UUID(first_id))
        attempts_before = first_task.attempts

    # Re-run: succeeded first must NOT re-execute.
    resp = client.post(f"/api/orchestrator/tasks/{second_id}/run?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200
    with _SessionFactory() as db:
        first_task = db.get(AgentTask, uuid.UUID(first_id))
        assert first_task.attempts == attempts_before  # unchanged


def test_append_only_events_no_update_endpoints(client):
    _u, headers, company = setup_company(client)
    resp = submit(client, headers, company["id"], [
        {"agent_type": "memory-curator", "name": "Record", "input": {"key": "evt-1", "content": "v"}},
    ])
    task_id = resp.json()["tasks"][0]["id"]
    client.post(f"/api/orchestrator/tasks/{task_id}/run?company_id={company['id']}", headers=headers)
    for method in ("put", "patch", "delete"):
        resp = getattr(client, method)(f"/api/orchestrator/tasks/{task_id}/events", headers=headers)
        assert resp.status_code in (404, 405)
