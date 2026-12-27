# Decision Layer — Phase 2 Report

**Phase:** 2 — Agent infrastructure
**Date:** 2026-12-25
**Branch:** `arena/bd41426a-crewai`
**Status:** BUILT AND VERIFIED — case workspace integration complete.

---

## What was built

### Orchestrator (`backend/app/services/orchestrator/`)

A standalone agent infrastructure layer (built on the engine from this repository — CrewAI — but kept framework-agnostic: the spec explicitly wants deterministic guarantees, so the scheduler is hand-built and dependency-injected).

- **Task contracts** (`contracts.py`): `TaskContract` (agent type, name, JSON-object input, case scope, dependencies, priority, max attempts, timeout, idempotency key, tags) and `BatchContract` (a DAG), validated by Pydantic. Dependencies may reference: a sibling task by idempotency key, by batch temp-key `idx:<n>`, or an already-existing task id.
- **Agent registry** (`registry.py`): `AgentSpec` (id/name/description/version/kind/capabilities/allowed tools), `AgentRegistry` + `get_registry()`. Built-in agents:
  - `case-stage-review` — read-only case review: stage, forward options, member/history counts, a **human-facing proposal** (never an approval). Grants `case.read`.
  - `memory-curator` — records a structured observation into shared company memory. Grants `memory.write`.
- **Tool gateway** (`gateway.py`): `TOOL_SPECS` + `ToolGateway` — the only way an executor may touch data. Per-agent grants; a call to a tool the agent was not granted raises `GatewayError` and is recorded as `gateway_denied`, never a crash.
- **Scheduler** (`orchestrator.py`):
  - `submit()` — idempotent replay (same company + same idempotency key returns the existing task, no duplicate), dependency resolution (existing dependencies are kept; only newly-created tasks are resolved), cycle detection (rejects cyclic DAGs), status enforcement.
  - `execute()` — walks DAG levels, runs each level's tasks in a `ThreadPoolExecutor` (max 4 workers), skips a task whose dependency did not succeed (`skipped_due_to_dependency`), retries with exponential backoff (default `max_attempts=3`), marks a task `timed_out` on a hard timeout (abandoned thread guarded against clobbering the terminal status), marks `exhausted` after all attempts fail, fresh-session terminal guards so a late thread never re-opens or re-writes a terminal task.
  - Append-only `agent_events` per task (seq, event, detail) — enforced by a trigger/uniqueness constraint, and by no update endpoints.
- **Shared memory** (`storage in agent_memory`): company-scoped, optionally case-scoped key/value observations with full provenance (source agent + task).

### API (`backend/app/api/orchestrator.py`)

Registered under `/api/orchestrator`, company-scoped membership-verified:

| Endpoint | Role |
| --- | --- |
| `POST /tasks` | admin/analyst — submit task(s); idempotent replay |
| `POST /tasks/{id}/run` | admin/analyst — execute a task (and its newly-created deps) |
| `GET /tasks?company_id=…` | member — list tasks |
| `GET /tasks/{id}` | member — detail + audit-trail events |
| `GET /overview?company_id=…` | member — counters by status/agent |
| `GET /memory?company_id=…` | member read, admin/analyst write |

### Storage & schema

`backend/app/db/models.py`: `AgentTask` (unique `company_id` + `idempotency_key`), `AgentEvent` (unique `task_id` + `seq`, append-only), `AgentMemory` (indexed per company/case/key). Dev path via `init_db()`; production path is **migration `database/migrations/0002_agent_infrastructure.sql`** (tables + RLS member-read policies + append-only trigger) — **not yet applied to any live database**, and there is no live database yet (backend deploy deferred, see below).

### Monitoring (`GET /api/orchestrator/overview`)

Extended the overview endpoint with per-agent stats in `agents_stats`: total/succeeded/failed/pending/skipped, `success_rate`, `avg_execution_seconds` (over fully-elapsed tasks), and `last_activity_at`. Token-consumption monitoring is intentionally absent — deterministic executors do not call an LLM yet; when LLM-backed agents arrive the metric belongs there.

### Frontend (`frontend/app/app/agent-operations/` + case workspace)

Agent Operations page (in the live nav): overview stat cards, **agent-performance section** (per-agent success-rate bar, avg execution time, last activity), task list (status badge, attempts, case link, detail drawer with JSON output + audit trail), admin/analyst-gated Run button, shared-memory browser. `lib/types.ts` types + `globals.css` badge styles added; build + typecheck pass.

**Case-workspace integration** (`components/AgentReviewPanel.tsx` + `AgentStatusBadge.tsx`): the case detail page embeds an **Agent review** panel between case info and the stage transitions. It submits and runs a `case-stage-review` task for that case (admin/analyst), shows the proposal (recommended next stage, stage position, member/history counts, audit-trail events) with a status badge, and links through to Agent Operations. It is proposal-only by design: no agent can approve or advance a case — stage moves stay human actions on the page.

Shared `AgentStatusBadge` component reused by the Agent Operations page and the case workspace.

### Tests & tooling

- `tests/test_orchestrator.py` — 22 tests: submit validation, company isolation, idempotent replay, cyclic DAG rejection, DAG execution, retry/exhaustion/timeout, parallel execution, tool-permission denial, recovery (no re-run of succeeded tasks), event sequencing, overview counters.
- Full backend suite: **62 passed** (including Phase 1's 40). Ruff configured (`pyproject.toml`) and clean.

---

## Not built / deferred

- **Backend deployment** — deferred per the user's frontend-only-now decision: production Supabase credentials are not in the sandbox. When credentials arrive, apply `database/migrations/0002_agent_infrastructure.sql`, deploy the backend, and remove the frontend's dependency on localhost-only routes.
- Live Supabase auth smoke — not testable from the sandbox (outbound Supabase is blocked).

## What the frontend will need before calling the API in production

The production `next.config` proxy passes `/api/*` to `localhost:8471` during development only; production deploys use `NEXT_PUBLIC_API_URL` (Vercel) — unchanged by Phase 2.

## Verified evidence

- `python3 -m pytest tests/ -q` → **63 passed** (backend, including per-agent stats shape/rates).
- `npm run typecheck` / `npm run build` → clean (frontend).
- Live smoke through the frontend preview proxy: 2-task DAG submit → run → both succeeded, memory row written, overview counters exact; case-workspace panel flow — submit + run `case-stage-review` for a case → succeeded with proposal output, audit events recorded, case page serves 200; overview endpoint returns per-agent stats (`case-stage-review` 2 tasks 100%, `memory-curator` 1 task 100%) live.

## Next steps

1. Apply migration `0002_agent_infrastructure.sql` to the production Supabase DB (when deploy happens).
2. Backend deployment + production Supabase credentials (user decision: frontend-only now).
3. Phase 3 (data intelligence) — awaiting sign-off.
