"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { CaseListItem } from "@/lib/types";
import { STAGE_FLOW, STAGE_LABELS } from "@/lib/types";
import CaseStageBadge from "@/components/CaseStageBadge";

export default function CasesPage() {
  const { selected, accessToken, loading: companyLoading } = useCompany();
  const [cases, setCases] = useState<CaseListItem[] | null>(null);
  const [filter, setFilter] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!selected || !accessToken) return;
    setError(null);
    try {
      const params = new URLSearchParams({ company_id: selected.id });
      if (filter) params.set("stage", filter);
      const data = await apiFetch<CaseListItem[]>(`/api/cases?${params.toString()}`, accessToken);
      setCases(data);
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load cases");
    }
  }, [selected, accessToken, filter]);

  useEffect(() => {
    load();
  }, [load]);

  const counts = useMemo(() => {
    const map = new Map<string, number>();
    (cases ?? []).forEach((c) => map.set(c.stage, (map.get(c.stage) ?? 0) + 1));
    return map;
  }, [cases]);

  if (companyLoading) return <CasesSkeleton />;

  if (!selected) {
    return (
      <div className="card p-8 text-center">
        <h2 className="font-display text-xl font-bold text-navy">No company selected</h2>
        <p className="mt-2 text-sm text-slate-600">Create a company from the Overview page to start a case.</p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-2xl font-bold text-navy">Cases</h2>
          <p className="mt-1 text-sm text-slate-600">
            {selected.name} — cases the workspace can see and edit.
          </p>
        </div>
        <Link href="/app/cases/new" className="btn-primary">
          New case
        </Link>
      </div>

      {/* Stage filter chips */}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filter by stage">
        <FilterChip active={filter === ""} onClick={() => setFilter("")} label="All" count={cases?.length ?? 0} />
        {STAGE_FLOW.map((stage) => (
          <FilterChip
            key={stage}
            active={filter === stage}
            onClick={() => setFilter(filter === stage ? "" : stage)}
            label={STAGE_LABELS[stage]}
            count={counts.get(stage) ?? 0}
          />
        ))}
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </p>
      )}

      {cases === null ? (
        <CasesSkeleton />
      ) : cases.length === 0 ? (
        <div className="card p-10 text-center">
          <h3 className="font-display text-lg font-bold text-navy">No cases here yet</h3>
          <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
            {filter
              ? `No cases are in the ${STAGE_LABELS[filter]} stage. Try a different filter or create a new case.`
              : "Start a case by naming the investigation you want to run."}
          </p>
          <Link href="/app/cases/new" className="btn-primary mt-5 inline-flex">
            Create a case
          </Link>
        </div>
      ) : (
        <ul className="grid gap-4">
          {cases.map((caseItem) => (
            <li key={caseItem.id}>
              <Link href={`/app/cases/${caseItem.id}`} className="card block p-5 transition hover:border-teal hover:shadow-lift">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="font-display text-lg font-bold text-navy">{caseItem.name}</h3>
                    {caseItem.description && (
                      <p className="mt-1 line-clamp-2 text-sm text-slate-600">{caseItem.description}</p>
                    )}
                  </div>
                  <CaseStageBadge stage={caseItem.stage} />
                </div>
                <p className="mt-3 text-xs text-slate-500">
                  {caseItem.member_count} member{caseItem.member_count === 1 ? "" : "s"} · Updated{" "}
                  {new Date(caseItem.updated_at).toLocaleString()}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function FilterChip({
  active,
  onClick,
  label,
  count,
}: {
  active: boolean;
  onClick: () => void;
  label: string;
  count: number;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
        active
          ? "border-teal bg-teal text-white"
          : "border-line bg-white text-navy hover:border-teal hover:text-teal"
      }`}
    >
      {label} <span className="ml-1 opacity-75">{count}</span>
    </button>
  );
}

function CasesSkeleton() {
  return (
    <div className="space-y-4" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="card h-28 animate-pulse p-5">
          <div className="h-5 w-40 rounded bg-mist" />
          <div className="mt-3 h-4 w-64 rounded bg-mist" />
        </div>
      ))}
    </div>
  );
}
