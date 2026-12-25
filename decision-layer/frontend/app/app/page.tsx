"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { OverviewResponse } from "@/lib/types";
import { STAGE_LABELS } from "@/lib/types";
import CaseStageBadge from "@/components/CaseStageBadge";

export default function OverviewPage() {
  const { selected, accessToken, loading: companyLoading } = useCompany();
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!selected || !accessToken) return;
    apiFetch<OverviewResponse>(`/api/overview?company_id=${selected.id}`, accessToken)
      .then((data) => !cancelled && setOverview(data))
      .catch((err) => !cancelled && setError(err.message ?? "Failed to load overview"));
    return () => {
      cancelled = true;
    };
  }, [selected, accessToken]);

  if (companyLoading) return <SkeletonCards />;

  if (!selected) {
    return (
      <div className="card p-8 text-center">
        <h2 className="font-display text-xl font-bold text-navy">No company yet</h2>
        <p className="mt-2 text-sm text-slate-600">
          Create your first company to start your first case.
        </p>
        <NewCompanyForm />
      </div>
    );
  }

  if (error) {
    return (
      <div className="card border-danger/30 p-8 text-center">
        <h2 className="font-display text-xl font-bold text-danger">Couldn&apos;t load the overview</h2>
        <p className="mt-2 text-sm text-slate-600">{error}</p>
      </div>
    );
  }

  if (!overview) return <SkeletonCards />;

  const pendingCases = Object.entries(overview.case_counts)
    .filter(([stage]) => !["closed", "money_received"].includes(stage))
    .reduce((sum, [, count]) => sum + count, 0);

  const distribution = Object.entries(overview.case_counts).filter(([, count]) => count > 0);

  return (
    <div className="space-y-6">
      {/* Welcome strip */}
      <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-teal">{overview.company_name}</p>
          <h2 className="mt-1 font-display text-2xl font-bold text-navy">Welcome back</h2>
          <p className="mt-1 text-sm text-slate-600">
            {overview.total_members} member{overview.total_members === 1 ? "" : "s"} · {overview.total_cases} case{overview.total_cases === 1 ? "" : "s"}
          </p>
        </div>
        <Link href="/app/cases" className="btn-primary">
          Open cases
        </Link>
      </div>

      {/* Stat cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Total cases" value={overview.total_cases} hint="All active and closed" />
        <StatCard label="Pending cases" value={pendingCases} hint="Not closed or received" />
        <StatCard label="Cases in review" value={(overview.case_counts["findings"] ?? 0) + (overview.case_counts["action_proposed"] ?? 0) + (overview.case_counts["approval"] ?? 0)} hint="Findings → Approval" />
        <StatCard label="Team members" value={overview.total_members} hint="Across this company" />
      </div>

      {/* Distribution + recent history */}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="card p-6 lg:col-span-3">
          <h3 className="font-display text-lg font-bold text-navy">Stage distribution</h3>
          <p className="mt-1 text-sm text-slate-600">Cases per stage, live from the case workspace.</p>
          <ul className="mt-4 space-y-3">
            {distribution.length === 0 && (
              <li className="text-sm text-slate-500">
                No cases yet — the distribution will fill as cases progress.
              </li>
            )}
            {distribution.map(([stage, count]) => {
              const total = overview.total_cases || 1;
              const pct = Math.round((count / total) * 100);
              return (
                <li key={stage}>
                  <div className="mb-1 flex items-center justify-between text-sm">
                    <span className="font-medium text-navy">{STAGE_LABELS[stage] ?? stage}</span>
                    <span className="text-slate-600">{count} · {pct}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-mist">
                    <div className="h-full rounded-full bg-teal" style={{ width: `${pct}%` }} aria-hidden="true" />
                  </div>
                </li>
              );
            })}
          </ul>
        </div>

        <div className="card p-6 lg:col-span-2">
          <h3 className="font-display text-lg font-bold text-navy">Recent activity</h3>
          <p className="mt-1 text-sm text-slate-600">Audit trail of stage transitions.</p>
          <ul className="mt-4 space-y-3">
            {overview.recent_history.length === 0 && (
              <li className="text-sm text-slate-500">No activity yet.</li>
            )}
            {overview.recent_history.slice(0, 8).map((entry) => (
              <li key={entry.id} className="border-b border-line/70 pb-3 last:border-0 last:pb-0">
                <p className="text-sm font-medium text-navy">
                  {entry.from_stage ? `${STAGE_LABELS[entry.from_stage] ?? entry.from_stage} → ` : ""}
                  {STAGE_LABELS[entry.to_stage] ?? entry.to_stage}
                </p>
                <p className="text-xs text-slate-500">
                  {new Date(entry.created_at).toLocaleString()}
                  {entry.note ? ` · ${entry.note}` : ""}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

function StatCard({ label, value, hint }: { label: string; value: number; hint: string }) {
  return (
    <div className="stat-card">
      <p className="stat-label">{label}</p>
      <p className="stat-value mt-2">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{hint}</p>
    </div>
  );
}

function SkeletonCards() {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-hidden="true">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="stat-card animate-pulse">
          <div className="h-3 w-20 rounded bg-mist" />
          <div className="mt-3 h-8 w-12 rounded bg-mist" />
        </div>
      ))}
    </div>
  );
}

function NewCompanyForm() {
  const { accessToken } = useCompany();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const create = async () => {
    if (!accessToken) return;
    setError(null);
    setLoading(true);
    try {
      await apiFetch("/api/companies", accessToken, {
        method: "POST",
        body: { name: name.trim() },
      });
      window.location.reload();
    } catch (err) {
      setError((err as Error)?.message ?? "Could not create company");
    } finally {
      setLoading(false);
    }
  };

  return (
    <form
      className="mx-auto mt-6 flex max-w-md flex-col gap-3 text-left"
      onSubmit={(e) => {
        e.preventDefault();
        create();
      }}
    >
      <label className="block">
        <span className="mb-1 block text-sm font-semibold text-navy">Company name</span>
        <input
          type="text"
          required
          minLength={2}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="Acme Holdings"
          className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-danger">{error}</p>
      )}
      <button type="submit" disabled={loading || !name.trim()} className="btn-primary self-start disabled:opacity-60">
        {loading ? "Creating…" : "Create company"}
      </button>
    </form>
  );
}
