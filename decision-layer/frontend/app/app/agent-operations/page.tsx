"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type {
  MemoryEntry,
  OrchestratorOverviewResponse,
  TaskDetailResponse,
  TaskSummary,
} from "@/lib/types";
import AgentStatusBadge from "@/components/AgentStatusBadge";


export default function AgentOperationsPage() {
  const { selected, accessToken, me } = useCompany();
  const role = me?.companies.find((c) => c.id === selected?.id)?.role;
  const canRun = role === "admin" || role === "analyst";

  const [tasks, setTasks] = useState<TaskSummary[] | null>(null);
  const [overview, setOverview] = useState<OrchestratorOverviewResponse | null>(null);
  const [memory, setMemory] = useState<MemoryEntry[] | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [detail, setDetail] = useState<TaskDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!selected || !accessToken) return;
    setError(null);
    try {
      const [t, o, m] = await Promise.all([
        apiFetch<TaskSummary[]>(`/api/orchestrator/tasks?company_id=${selected.id}`, accessToken),
        apiFetch<OrchestratorOverviewResponse>(`/api/orchestrator/overview?company_id=${selected.id}`, accessToken),
        apiFetch<MemoryEntry[]>(`/api/orchestrator/memory?company_id=${selected.id}`, accessToken),
      ]);
      setTasks(t);
      setOverview(o);
      setMemory(m);
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load agent operations");
    }
  }, [selected, accessToken]);

  useEffect(() => {
    load();
  }, [load]);

  const loadDetail = useCallback(
    async (taskId: string) => {
      if (!selected || !accessToken) return;
      try {
        setDetail(await apiFetch<TaskDetailResponse>(`/api/orchestrator/tasks/${taskId}?company_id=${selected.id}`, accessToken));
      } catch (err) {
        setError((err as Error)?.message ?? "Failed to load task detail");
      }
    },
    [selected, accessToken],
  );

  const runTask = useCallback(
    async (taskId: string) => {
      if (!selected || !accessToken) return;
      setBusyId(taskId);
      setError(null);
      try {
        await apiFetch(`/api/orchestrator/tasks/${taskId}/run?company_id=${selected.id}`, accessToken, { method: "POST" });
        await load();
        if (selectedTaskId === taskId) await loadDetail(taskId);
      } catch (err) {
        setError((err as Error)?.message ?? "Failed to run task");
      } finally {
        setBusyId(null);
      }
    },
    [selected, accessToken, load, selectedTaskId, loadDetail],
  );

  if (!selected) {
    return (
      <div className="card p-8 text-center">
        <p className="text-sm text-slate-600">No company selected.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Total tasks" value={overview?.total ?? "—"} />
        <Stat label="Pending" value={overview?.pending ?? "—"} tone="pending" />
        <Stat label="Succeeded" value={overview?.succeeded ?? "—"} tone="success" />
        <Stat label="Failed / skipped" value={overview ? overview.failed + overview.skipped : "—"} tone="danger" />
      </div>

      {error && (
        <div className="card border-danger/30 p-4 text-sm text-danger">{error}</div>
      )}

      {/* Per-agent monitoring: success rate, avg execution time, last activity */}
      {overview && overview.agents_stats.length > 0 && (
        <section className="card">
          <div className="border-b border-navy/10 px-5 py-4">
            <h2 className="font-display text-lg font-bold text-navy">Agent performance</h2>
            <p className="mt-1 text-xs text-slate-500">
              Success rates and execution time, computed from tasks in this company. No token-consumption data exists yet — deterministic executors do not call an LLM.
            </p>
          </div>
          <ul className="divide-y divide-navy/5">
            {overview.agents_stats.map((a) => (
              <li key={a.id} className="grid gap-2 px-5 py-4 sm:grid-cols-[1.4fr_1fr_1fr_1fr]">
                <div>
                  <p className="font-mono text-sm font-semibold text-navy">{a.id}</p>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {a.total} task{a.total === 1 ? "" : "s"} · {a.succeeded} succeeded · {a.failed} failed
                    {a.pending ? ` · ${a.pending} pending` : ""}
                    {a.skipped ? ` · ${a.skipped} skipped` : ""}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Success rate</p>
                  <div className="mt-1 h-2 w-full max-w-36 overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-teal"
                      style={{ width: `${Math.round(a.success_rate * 100)}%` }}
                    />
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">{Math.round(a.success_rate * 100)}%</p>
                </div>
                <div className="text-xs text-slate-500 sm:self-center">
                  {a.avg_execution_seconds !== null ? (
                    <>
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Avg execution</p>
                      <p className="mt-0.5 text-navy">{a.avg_execution_seconds}s</p>
                    </>
                  ) : (
                    <p className="text-slate-400">No completed tasks yet</p>
                  )}
                </div>
                <div className="text-xs text-slate-500 sm:self-center">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Last activity</p>
                  <p className="mt-0.5 text-navy">
                    {a.last_activity_at ? new Date(a.last_activity_at).toLocaleString() : "—"}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy/10 px-5 py-4">
          <h2 className="font-display text-lg font-bold text-navy">Tasks</h2>
          <p className="text-xs text-slate-500">
            {canRun ? "Admin/analyst: run a task below." : "Read-only in your role."}
          </p>
        </div>
        {tasks === null ? (
          <div className="p-6 text-sm text-slate-500">Loading tasks…</div>
        ) : tasks.length === 0 ? (
          <div className="p-8 text-center">
            <h3 className="font-display text-base font-bold text-navy">No tasks yet</h3>
            <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
              Tasks are submitted to the orchestrator by admins and analysts. Nothing runs until a task is created.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-navy/5">
            {tasks.map((task) => (
              <li key={task.id} className="px-5 py-3">
                <div className="flex flex-wrap items-center gap-3">
                  <AgentStatusBadge status={task.status} />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-navy">{task.name}</p>
                    <p className="truncate text-xs text-slate-500">
                      {task.agent_type} · {task.attempts} attempt{task.attempts === 1 ? "" : "s"}
                      {task.case_id ? " · case linked" : ""}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => { setSelectedTaskId(selectedTaskId === task.id ? null : task.id); if (selectedTaskId !== task.id) loadDetail(task.id); }}
                    className="btn-ghost text-xs"
                  >
                    {selectedTaskId === task.id ? "Hide" : "Details"}
                  </button>
                  {canRun && (
                    <button
                      type="button"
                      disabled={busyId === task.id}
                      onClick={() => runTask(task.id)}
                      className="btn-primary text-xs"
                    >
                      {busyId === task.id ? "Running…" : "Run"}
                    </button>
                  )}
                </div>
                {selectedTaskId === task.id && detail && (
                  <div className="mt-3 rounded-lg bg-mist/60 p-3 text-xs">
                    {detail.task.error && <p className="mb-2 text-danger">Error: {detail.task.error}</p>}
                    {detail.task.output && (
                      <pre className="mb-2 max-h-40 overflow-auto rounded bg-white p-2 text-[11px]">{JSON.stringify(detail.task.output, null, 2)}</pre>
                    )}
                    <p className="mb-1 font-semibold uppercase tracking-wide text-slate-500">Audit trail</p>
                    {detail.events.length === 0 ? (
                      <p className="text-slate-500">No events yet — the task has not run.</p>
                    ) : (
                      <ol className="space-y-1">
                        {detail.events.map((event) => (
                          <li key={event.seq} className="flex gap-2 text-slate-600">
                            <span className="w-6 shrink-0 text-slate-400">#{event.seq}</span>
                            <span className="font-mono">{event.event}</span>
                            {event.detail && <span className="truncate text-slate-400">{JSON.stringify(event.detail)}</span>}
                          </li>
                        ))}
                      </ol>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card">
        <div className="border-b border-navy/10 px-5 py-4">
          <h2 className="font-display text-lg font-bold text-navy">Shared memory</h2>
          <p className="mt-1 text-xs text-slate-500">Observations recorded by agents in this company.</p>
        </div>
        {memory === null ? (
          <div className="p-6 text-sm text-slate-500">Loading memory…</div>
        ) : memory.length === 0 ? (
          <div className="p-6 text-center text-sm text-slate-500">No observations recorded yet.</div>
        ) : (
          <ul className="max-h-72 divide-y divide-navy/5 overflow-auto">
            {memory.map((entry) => (
              <li key={entry.id} className="px-5 py-3">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-navy">{entry.key}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-500">{entry.source_agent_id}</span>
                  <span className="ml-auto text-xs text-slate-400">{entry.created_at?.slice(0, 19).replace("T", " ")}</span>
                </div>
                <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">{entry.content}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: number | string; tone?: "pending" | "success" | "danger" }) {
  const toneClass = tone === "success" ? "text-success" : tone === "danger" ? "text-danger" : "text-navy";
  return (
    <div className="card p-5">
      <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 font-display text-2xl font-bold ${toneClass}`}>{value}</p>
    </div>
  );
}
