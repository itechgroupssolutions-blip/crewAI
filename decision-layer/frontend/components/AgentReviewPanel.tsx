"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { TaskDetailResponse, TaskSummary } from "@/lib/types";
import AgentStatusBadge from "@/components/AgentStatusBadge";
import Link from "next/link";

/**
 * Agent review — a case-workspace integration.
 *
 * The case-stage-review agent reads the case's state and produces a human-facing
 * proposal. It proposes only: this component never moves a stage, and a stage
 * move stays a human action on this page. No agent can approve or advance a
 * case.
 */
export default function AgentReviewPanel({ caseId, caseName }: { caseId: string; caseName: string }) {
  const { selected, accessToken, me } = useCompany();
  const role = me?.companies.find((c) => c.id === selected?.id)?.role;
  const canRun = role === "admin" || role === "analyst";

  const [tasks, setTasks] = useState<TaskSummary[]>([]);
  const [detail, setDetail] = useState<TaskDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const load = useCallback(async () => {
    if (!selected || !accessToken || !caseId) return;
    setError(null);
    try {
      const all = await apiFetch<TaskSummary[]>(`/api/orchestrator/tasks?company_id=${selected.id}`, accessToken);
      const mine = all
        .filter((t) => t.case_id === caseId && t.agent_type === "case-stage-review")
        .sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? ""));
      setTasks(mine);
      const latest = mine[0];
      if (latest) {
        const d = await apiFetch<TaskDetailResponse>(`/api/orchestrator/tasks/${latest.id}?company_id=${selected.id}`, accessToken);
        setDetail(d);
      } else {
        setDetail(null);
      }
      setLoaded(true);
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load agent review");
    }
  }, [selected, accessToken, caseId]);

  useEffect(() => {
    setLoaded(false);
    setDetail(null);
    setTasks([]);
    load();
  }, [load]);

  const runReview = useCallback(async () => {
    if (!selected || !accessToken || !caseId) return;
    setBusy(true);
    setError(null);
    try {
      const submitted = await apiFetch<{ tasks: TaskSummary[] }>(
        `/api/orchestrator/tasks?company_id=${selected.id}`,
        accessToken,
        {
          method: "POST",
          body: {
            tasks: [
              {
                agent_type: "case-stage-review",
                name: `Review — ${caseName}`,
                input: { case_id: caseId },
                case_id: caseId,
                idempotency_key: `agent-review-${caseId}-${Date.now()}`,
              },
            ],
          },
        },
      );
      const taskId = submitted.tasks[0]?.id;
      if (!taskId) throw new Error("Review submission returned no task");
      await apiFetch(`/api/orchestrator/tasks/${taskId}/run?company_id=${selected.id}`, accessToken, {
        method: "POST",
      });
      await load();
    } catch (err) {
      setError((err as Error)?.message ?? "Agent review failed");
    } finally {
      setBusy(false);
    }
  }, [selected, accessToken, caseId, caseName, load]);

  const output = (detail?.task.output ?? null) as Record<string, unknown> | null;
  const task = detail?.task ?? tasks[0] ?? null;
  const hasTasks = tasks.length > 0;

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy/10 bg-mist/50 px-6 py-4">
        <div>
          <h3 className="font-display text-lg font-bold text-navy">Agent review</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            case-stage-review — a read-only review of this case&apos;s state.
          </p>
        </div>
        {canRun && !busy && (
          <button type="button" onClick={runReview} className="btn-primary">
            {tasks.length > 0 ? "Run another review" : "Run agent review"}
          </button>
        )}
        {busy && <span className="text-sm text-slate-500">Reviewing…</span>}
      </div>

      <div className="space-y-4 px-6 py-5">
        <p className="rounded-lg border border-teal/30 bg-teal/5 px-3 py-2 text-xs text-slate-600">
          The agent <strong>proposes</strong> — a human decides. No agent can approve or advance a case; the stage moves
          you control below.
        </p>

        {error && <p role="alert" className="text-sm text-danger">{error}</p>}

        {loaded && !hasTasks && !busy && (
          <div className="py-2 text-center">
            <p className="text-sm text-slate-500">No agent review has been run for this case yet.</p>
          </div>
        )}

        {task && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <AgentStatusBadge status={task.status} />
              <span className="text-xs text-slate-500">
                {task.attempts} attempt{task.attempts === 1 ? "" : "s"}
                {task.finished_at ? ` · finished ${new Date(task.finished_at).toLocaleString()}` : ""}
              </span>
              <span className="ml-auto flex items-center gap-2">
                <Link href="/app/agent-operations" className="text-xs font-semibold text-slate-400 hover:text-teal hover:underline">
                  Open in Agent Operations
                </Link>
              </span>
            </div>

            {task.error && <p className="text-sm text-danger">Error: {task.error}</p>}

            {output ? (
              <div className="rounded-lg border border-line bg-white p-4">
                <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-teal">
                  <span aria-hidden="true">⚠</span> Proposal — human review required
                </p>
                <p className="mt-2 whitespace-pre-wrap text-sm text-slate-700">{String(output.note ?? "")}</p>
                <dl className="mt-3 grid gap-2 text-xs text-slate-500 sm:grid-cols-2">
                  {output.recommended_next_stage ? (
                    <div>
                      <dt className="font-semibold uppercase tracking-wide">Recommended next stage</dt>
                      <dd className="mt-0.5 font-semibold text-navy">{String(output.recommended_next_stage)}</dd>
                    </div>
                  ) : null}
                  {typeof output.stage_index === "number" ? (
                    <div>
                      <dt className="font-semibold uppercase tracking-wide">Stage</dt>
                      <dd className="mt-0.5 text-navy">
                        {String(output.stage ?? "—")} ({output.stage_index + 1}/8)
                      </dd>
                    </div>
                  ) : null}
                  {typeof output.member_count === "number" ? (
                    <div>
                      <dt className="font-semibold uppercase tracking-wide">Members</dt>
                      <dd className="mt-0.5 text-navy">{output.member_count}</dd>
                    </div>
                  ) : null}
                  {typeof output.history_count === "number" ? (
                    <div>
                      <dt className="font-semibold uppercase tracking-wide">Audit-trail entries</dt>
                      <dd className="mt-0.5 text-navy">{output.history_count}</dd>
                    </div>
                  ) : null}
                </dl>
              </div>
            ) : (
              task.status === "succeeded" ? (
                <p className="text-sm text-slate-500">This review completed but returned no structured output.</p>
              ) : null
            )}

            {detail && detail.events.length > 0 && (
              <details className="text-xs">
                <summary className="cursor-pointer font-semibold text-slate-500 hover:text-navy">
                  Audit trail ({detail.events.length} events)
                </summary>
                <ol className="mt-2 space-y-1 pl-4">
                  {detail.events.map((event) => (
                    <li key={event.seq} className="flex gap-2 text-slate-500">
                      <span className="w-6 shrink-0 text-slate-400">#{event.seq}</span>
                      <span className="font-mono text-navy">{event.event}</span>
                      {event.detail ? (
                        <span className="truncate text-slate-400">{JSON.stringify(event.detail)}</span>
                      ) : null}
                    </li>
                  ))}
                </ol>
              </details>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
