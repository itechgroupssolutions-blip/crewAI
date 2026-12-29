"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { EvidenceItem } from "@/lib/types";
import { EVIDENCE_CATEGORIES, EVIDENCE_CATEGORY_STYLES, evidenceCategoryLabel } from "@/lib/types";

/**
 * Evidence panel for a case.
 *
 * Evidence is append-only: a correction is a new record, never a rewrite.
 * The case page owns the list; analysts (admin/analyst roles) can append
 * evidence linked to a finding fingerprint. The list is grouped visually by
 * category — supporting / contradicting / missing evidence.
 */
export default function EvidencePanel({ caseId }: { caseId: string }) {
  const { selected, accessToken, me } = useCompany();
  const role = me?.companies.find((c) => c.id === selected?.id)?.role;
  const canAppend = role === "admin" || role === "analyst";

  const [items, setItems] = useState<EvidenceItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);

  const [claim, setClaim] = useState("");
  const [findingKey, setFindingKey] = useState("");
  const [category, setCategory] = useState<string>("supporting");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    if (!selected || !accessToken || !caseId) return;
    setError(null);
    try {
      const data = await apiFetch<EvidenceItem[]>(
        `/api/evidence?company_id=${selected.id}&case_id=${caseId}`,
        accessToken,
      );
      setItems(data);
      setLoaded(true);
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load evidence");
    }
  }, [selected, accessToken, caseId]);

  useEffect(() => {
    load();
  }, [load]);

  const submit = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      if (!selected || !accessToken || !caseId) return;
      setBusy(true);
      setError(null);
      try {
        await apiFetch(`/api/evidence?company_id=${selected.id}`, accessToken, {
          method: "POST",
          body: {
            case_id: caseId,
            finding_key: findingKey.trim(),
            claim: claim.trim(),
            category,
            note: note.trim() || null,
            source_records: [],
          },
        });
        setClaim("");
        setFindingKey("");
        setNote("");
        await load();
      } catch (err) {
        setError((err as Error)?.message ?? "Could not append evidence");
      } finally {
        setBusy(false);
      }
    },
    [selected, accessToken, caseId, findingKey, claim, category, note, load],
  );

  const groups = EVIDENCE_CATEGORIES.map((c) => ({
    category: c,
    items: items.filter((i) => i.category === c),
  })).filter((g) => g.items.length > 0);

  return (
    <div className="card overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy/10 bg-mist/50 px-6 py-4">
        <div>
          <h3 className="font-display text-lg font-bold text-navy">Evidence</h3>
          <p className="mt-0.5 text-xs text-slate-500">
            Append-only record of what supports, contradicts or is missing.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="btn-secondary px-3 py-1.5 text-xs"
        >
          Refresh
        </button>
      </div>

      <div className="space-y-4 px-6 py-5">
        {error && <p role="alert" className="text-sm text-danger">{error}</p>}

        {loaded && items.length === 0 && (
          <p className="text-sm text-slate-500">
            No evidence for this case yet. Evidence is appended by analysts or the verification pipeline.
          </p>
        )}

        {groups.map((group) => (
          <section key={group.category} aria-label={evidenceCategoryLabel(group.category)}>
            <h4 className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
              {evidenceCategoryLabel(group.category)} ({group.items.length})
            </h4>
            <ul className="mt-2 space-y-2">
              {group.items.map((item) => (
                <li key={item.id} className="rounded-lg border border-line bg-white px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${EVIDENCE_CATEGORY_STYLES[item.category] ?? "border-line bg-mist text-navy"}`}
                    >
                      {evidenceCategoryLabel(item.category)}
                    </span>
                    {item.created_at && (
                      <span className="text-[11px] text-slate-500">
                        {new Date(item.created_at).toLocaleString()}
                      </span>
                    )}
                  </div>
                  <p className="mt-1.5 text-sm text-slate-700">{item.claim}</p>
                  <p className="mt-1 text-[11px] text-slate-400">
                    finding <code className="rounded bg-mist px-1 py-0.5 font-mono">{item.finding_key.slice(0, 12)}…</code>
                  </p>
                  {item.note && <p className="mt-1 text-xs italic text-slate-500">{item.note}</p>}
                </li>
              ))}
            </ul>
          </section>
        ))}

        {canAppend && (
          <form onSubmit={submit} className="rounded-lg border border-line bg-mist p-4">
            <h4 className="text-sm font-bold text-navy">Append evidence (append-only)</h4>
            <p className="mt-1 text-xs text-slate-500">
              Corrections are new records — existing evidence is never rewritten.
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-navy">Claim (required)</span>
                <input
                  type="text"
                  required
                  minLength={1}
                  maxLength={4000}
                  value={claim}
                  onChange={(e) => setClaim(e.target.value)}
                  placeholder="What does this evidence establish?"
                  className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-navy"
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-navy">Finding fingerprint (required)</span>
                <input
                  type="text"
                  required
                  minLength={1}
                  maxLength={512}
                  value={findingKey}
                  onChange={(e) => setFindingKey(e.target.value)}
                  placeholder="32-char hex fingerprint of the finding"
                  className="w-full rounded-lg border border-line bg-white px-3 py-2 font-mono text-xs text-navy"
                />
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-navy">Category</span>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-navy"
                >
                  {EVIDENCE_CATEGORIES.map((c) => (
                    <option key={c} value={c}>{evidenceCategoryLabel(c)}</option>
                  ))}
                </select>
              </label>
              <label className="block">
                <span className="mb-1 block text-xs font-semibold text-navy">Note (optional)</span>
                <input
                  type="text"
                  maxLength={4000}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Context for the record"
                  className="w-full rounded-lg border border-line bg-white px-3 py-2 text-sm text-navy"
                />
              </label>
            </div>
            <button type="submit" disabled={busy || !claim.trim() || !findingKey.trim()} className="btn-primary mt-3 disabled:opacity-60">
              {busy ? "Appending…" : "Append evidence"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
