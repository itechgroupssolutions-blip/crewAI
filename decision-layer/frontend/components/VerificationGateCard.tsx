"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { VerificationGateResponse } from "@/lib/types";
import { gateStatusLabel, GATE_STATUS_STYLES } from "@/lib/types";

/**
 * Verification gate for a case.
 *
 * The gate is a human-facing readiness signal: how many findings carry
 * verified / with-limitations / additional-evidence / rejected / unable-to-verify
 * verdicts. It NEVER approves anything — a passing gate is a signal for a human
 * to review, not a decision.
 */
export default function VerificationGateCard({ caseId }: { caseId: string }) {
  const { selected, accessToken } = useCompany();
  const [gate, setGate] = useState<VerificationGateResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    if (!selected || !accessToken || !caseId) return;
    setBusy(true);
    setError(null);
    try {
      const data = await apiFetch<VerificationGateResponse>(
        `/api/verification-gate/${caseId}?company_id=${selected.id}`,
        accessToken,
      );
      setGate(data);
    } catch (err) {
      setGate(null);
      setError((err as Error)?.message ?? "Failed to load verification gate");
    } finally {
      setBusy(false);
    }
  }, [selected, accessToken, caseId]);

  useEffect(() => {
    load();
  }, [load]);

  const counts: Array<[string, number]> = gate
    ? [
        ["Verified", gate.verified],
        ["With limitations", gate.verified_with_limitations],
        ["Needs more evidence", gate.requires_additional_evidence],
        ["Rejected", gate.rejected],
        ["Cannot verify", gate.unable_to_verify],
      ]
    : [];

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy/10 bg-mist/50 px-6 py-4">
        <div>
          <h3 className="font-display text-lg font-bold text-navy">Verification gate</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Advisory readiness signal — never approves anything.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={busy}
          className="btn-secondary px-3 py-1.5 text-xs"
        >
          {busy ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      <div className="space-y-4 px-6 py-5">
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}

        {!error && !gate && !busy && (
          <p className="text-sm text-slate-500">No verification results recorded for this case yet.</p>
        )}

        {gate && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-bold uppercase tracking-wide ${GATE_STATUS_STYLES[gate.gate] ?? "border-line bg-mist text-navy"}`}
              >
                {gateStatusLabel(gate.gate)}
              </span>
              <span className="text-xs text-slate-500">
                {gate.total_findings} finding{gate.total_findings === 1 ? "" : "s"}
              </span>
            </div>

            {gate.summary && <p className="text-sm text-slate-700">{gate.summary}</p>}

            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              {counts.map(([label, value]) => (
                <div key={label} className="rounded-lg border border-line bg-white px-3 py-2">
                  <dt className="text-[10px] font-bold uppercase tracking-wide text-slate-500">{label}</dt>
                  <dd className="mt-0.5 font-display text-xl font-bold text-navy">{value}</dd>
                </div>
              ))}
            </dl>

            <div className="flex items-center justify-between rounded-lg border border-line bg-mist px-3 py-2 text-xs text-slate-500">
              <span>
                Evidence items: <span className="font-semibold text-navy">{gate.evidence_items}</span>
              </span>
              <span>{gate.note}</span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
