"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiError } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type {
  ApplyProposalResponse,
  DataFileDetailResponse,
  DataFileSummary,
  DataIntelligenceOverviewResponse,
  DataSourceSummary,
} from "@/lib/types";
import { dataFileStatusLabel, qualityStatusLabel } from "@/lib/types";

export default function DataIntelligencePage() {
  const { selected, accessToken, me } = useCompany();
  const role = me?.companies.find((c) => c.id === selected?.id)?.role;
  const canUpload = role === "admin" || role === "analyst";

  const [overview, setOverview] = useState<DataIntelligenceOverviewResponse | null>(null);
  const [files, setFiles] = useState<DataFileSummary[] | null>(null);
  const [sources, setSources] = useState<DataSourceSummary[] | null>(null);
  const [selectedFileId, setSelectedFileId] = useState<string | null>(null);
  const [detail, setDetail] = useState<DataFileDetailResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [cleaningId, setCleaningId] = useState<string | null>(null);
  const [sourceName, setSourceName] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const load = useCallback(async () => {
    if (!selected || !accessToken) return;
    setError(null);
    try {
      const [o, f, s] = await Promise.all([
        apiFetch<DataIntelligenceOverviewResponse>(`/api/data/overview?company_id=${selected.id}`, accessToken),
        apiFetch<DataFileSummary[]>(`/api/data/files?company_id=${selected.id}&limit=100`, accessToken),
        apiFetch<DataSourceSummary[]>(`/api/data/sources?company_id=${selected.id}`, accessToken),
      ]);
      setOverview(o);
      setFiles(f);
      setSources(s);
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load data intelligence");
    }
  }, [selected, accessToken]);

  useEffect(() => {
    load();
  }, [load]);

  const loadDetail = useCallback(
    async (fileId: string) => {
      if (!selected || !accessToken) return;
      setDetailError(null);
      try {
        setDetail(await apiFetch<DataFileDetailResponse>(`/api/data/files/${fileId}?company_id=${selected.id}`, accessToken));
      } catch (err) {
        setDetail(null);
        setDetailError((err as Error)?.message ?? "Failed to load file details");
      }
    },
    [selected, accessToken],
  );

  const handleUpload = useCallback(
    async (file: File) => {
      if (!selected || !accessToken) return;
      setUploading(true);
      setError(null);
      try {
        const formData = new FormData();
        formData.append("file", file);
        const query = new URLSearchParams({ company_id: selected.id });
        if (sourceName.trim()) query.set("source_name", sourceName.trim());
        const res = await fetch(`/api/data/files?${query.toString()}`, {
          method: "POST",
          headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
          body: formData,
        });
        if (!res.ok) {
          let detail = `Upload failed (${res.status})`;
          try {
            detail = ((await res.json()) as { detail?: string }).detail ?? detail;
          } catch { /* non-JSON error body */ }
          throw new ApiError(res.status, detail);
        }
        const uploaded = (await res.json()) as DataFileSummary;
        setSourceName("");
        await load();
        setSelectedFileId(uploaded.id);
        await loadDetail(uploaded.id);
      } catch (err) {
        setError((err as Error)?.message ?? "Failed to upload file");
      } finally {
        setUploading(false);
        if (fileInputRef.current) fileInputRef.current.value = "";
      }
    },
    [selected, accessToken, sourceName, load, loadDetail],
  );

  const handleApplyCleaning = useCallback(
    async (fileId: string) => {
      if (!selected || !accessToken) return;
      setCleaningId(fileId);
      setError(null);
      try {
        await apiFetch<ApplyProposalResponse>(`/api/data/files/${fileId}/apply-proposal?company_id=${selected.id}`, accessToken, { method: "POST" });
        await load();
        await loadDetail(fileId);
      } catch (err) {
        setError((err as Error)?.message ?? "Failed to apply cleaning proposal");
      } finally {
        setCleaningId(null);
      }
    },
    [selected, accessToken, load, loadDetail],
  );

  const handleDownload = useCallback(
    async (fileId: string, cleaned: boolean) => {
      if (!selected || !accessToken) return;
      setError(null);
      try {
        const query = new URLSearchParams({ company_id: selected.id });
        if (cleaned) query.set("cleaned", "true");
        const res = await fetch(`/api/data/files/${fileId}/download?${query.toString()}`, {
          headers: { Authorization: `Bearer ${accessToken}` },
        });
        if (!res.ok) {
          let detail = `Download failed (${res.status})`;
          try {
            detail = ((await res.json()) as { detail?: string }).detail ?? detail;
          } catch { /* non-JSON error body */ }
          throw new ApiError(res.status, detail);
        }
        const blob = await res.blob();
        const disposition = res.headers.get("Content-Disposition") ?? "";
        const match = disposition.match(/filename="?([^";]+)"?/);
        const filename = match ? match[1] : cleaned ? "cleaned.csv" : "download";
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
      } catch (err) {
        setError((err as Error)?.message ?? "Failed to download file");
      }
    },
    [selected, accessToken],
  );

  const onPickFile = useCallback(
    (event: React.ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      if (file) void handleUpload(file);
    },
    [handleUpload],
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
      {/* Data health dashboard */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Files" value={overview?.total_files ?? "—"} />
        <Stat label="Rows" value={overview?.total_rows?.toLocaleString() ?? "—"} />
        <Stat label="Avg quality" value={overview?.avg_quality_score !== null && overview?.avg_quality_score !== undefined ? `${overview.avg_quality_score}/100` : "—"} />
        <Stat label="Ready" value={overview ? `${overview.files_ready} / ${overview.total_files}` : "—"} tone="success" />
      </section>

      {overview && (
        <section className="card">
          <div className="border-b border-navy/10 px-5 py-4">
            <h2 className="font-display text-lg font-bold text-navy">Data health</h2>
            <p className="mt-1 text-xs text-slate-500">
              Quality readiness across preserved uploads. Cleaning never modifies the original file — it derives a new, logged clean CSV.
            </p>
          </div>
          <div className="grid gap-4 px-5 py-4 sm:grid-cols-3">
            <HealthTile label="Ready" count={overview.files_ready} tone="success" />
            <HealthTile label="Needs cleaning" count={overview.files_needing_cleaning} tone="warn" />
            <HealthTile label="Not ready" count={overview.files_not_ready} tone="danger" />
          </div>
          {overview.recent_files.length > 0 && (
            <ul className="divide-y divide-navy/5 border-t border-navy/10">
              {overview.recent_files.map((f) => (
                <li key={f.id} className="flex flex-wrap items-center gap-3 px-5 py-3 text-sm">
                  <span className="truncate font-medium text-navy">{f.original_name}</span>
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-500">{f.file_format}</span>
                  <span className="text-xs text-slate-400">{f.row_count.toLocaleString()} rows</span>
                  <span className="ml-auto text-xs text-slate-500">
                    {f.quality_score !== null ? `${f.quality_score}/100` : "—"} · {qualityStatusLabel(f.quality_status)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {error && <div className="card border-danger/30 p-4 text-sm text-danger">{error}</div>}

      {/* Upload */}
      {canUpload ? (
        <section className="card p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-display text-lg font-bold text-navy">Upload data</h2>
            <p className="text-xs text-slate-500">CSV or Excel (.xlsx), up to 20 MB. Original is preserved byte-for-byte.</p>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <label className="btn-primary cursor-pointer text-sm">
              Choose file
              <input
                ref={fileInputRef}
                type="file"
                accept=".csv,.xlsx"
                className="hidden"
                onChange={onPickFile}
              />
            </label>
            <input
              type="text"
              value={sourceName}
              onChange={(e) => setSourceName(e.target.value)}
              placeholder="Source name (optional)"
              className="rounded-lg border border-line bg-white px-3 py-1.5 text-sm text-navy"
              maxLength={200}
            />
            {uploading && <span className="text-sm text-slate-500">Uploading…</span>}
          </div>
          {sources && sources.length > 0 && (
            <p className="mt-3 text-xs text-slate-500">
              Existing sources: {sources.map((s) => s.name).join(" · ")}
            </p>
          )}
        </section>
      ) : (
        <section className="card p-5">
          <p className="text-sm text-slate-600">File upload requires the <strong>admin</strong> or <strong>analyst</strong> role.</p>
        </section>
      )}

      {/* Files list */}
      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-navy/10 px-5 py-4">
          <h2 className="font-display text-lg font-bold text-navy">Files</h2>
          <p className="text-xs text-slate-500">{canUpload ? "Select a file to inspect profile, quality and cleaning proposal." : "Read-only in your role."}</p>
        </div>
        {files === null ? (
          <div className="p-6 text-sm text-slate-500">Loading files…</div>
        ) : files.length === 0 ? (
          <div className="p-8 text-center">
            <h3 className="font-display text-base font-bold text-navy">No data yet</h3>
            <p className="mx-auto mt-2 max-w-md text-sm text-slate-600">
              Upload a CSV or Excel file to profile it, assess quality and prepare a cleaning proposal.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-navy/5">
            {files.map((f) => (
              <li key={f.id} className="px-5 py-3">
                <div className="flex flex-wrap items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium text-navy">{f.original_name}</p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      {f.file_format.toUpperCase()} · {f.row_count.toLocaleString()} rows · {f.column_count} columns
                      {f.rows_truncated ? " · rows capped at 50,000" : ""}
                    </p>
                  </div>
                  <span className="badge badge-neutral">{dataFileStatusLabel(f.status)}</span>
                  <span className={`badge ${(f.quality_score ?? 0) >= 85 ? "badge-succeeded" : (f.quality_score ?? 0) >= 60 ? "badge-approval" : "badge-failed"}`}>
                    {f.quality_score !== null ? `${f.quality_score}/100` : "—"} {qualityStatusLabel(f.quality_status)}
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      const next = selectedFileId === f.id ? null : f.id;
                      setSelectedFileId(next);
                      if (next) void loadDetail(next);
                      else setDetail(null);
                    }}
                    className="btn-ghost text-xs"
                  >
                    {selectedFileId === f.id ? "Hide" : "Inspect"}
                  </button>
                  {canUpload && f.status === "parsed" && (
                    <button type="button" disabled={cleaningId === f.id} onClick={() => void handleApplyCleaning(f.id)} className="btn-primary text-xs">
                      {cleaningId === f.id ? "Cleaning…" : "Apply cleaning"}
                    </button>
                  )}
                  <button type="button" onClick={() => void handleDownload(f.id, false)} className="btn-ghost text-xs">
                    Original
                  </button>
                  {f.status === "cleaned" && (
                    <button type="button" onClick={() => void handleDownload(f.id, true)} className="btn-ghost text-xs">
                      Clean CSV
                    </button>
                  )}
                </div>
                {selectedFileId === f.id && detail && <FileDetail detail={detail} />}
                {selectedFileId === f.id && !detail && detailError && (
                  <div className="mt-3 rounded-lg bg-red-50 p-3 text-xs text-danger">{detailError}</div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function FileDetail({ detail }: { detail: DataFileDetailResponse }) {
  const file = detail.file;
  const quality = detail.quality;
  const profile = detail.profile;
  const proposal = detail.proposal;

  return (
    <div className="mt-3 space-y-4 rounded-lg bg-mist/60 p-4 text-sm">
      {file.rows_truncated && (
        <p className="text-xs text-slate-500">Full data preserved on disk — only the first 50,000 rows are shown here.</p>
      )}
      {quality && (
        <div>
          <h3 className="font-semibold text-navy">Quality report ({quality.score}/100 — {qualityStatusLabel(quality.status)})</h3>
          {quality.findings.length === 0 ? (
            <p className="mt-1 text-xs text-slate-500">No findings — the file meets the readiness bar.</p>
          ) : (
            <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-slate-600">
              {quality.findings.map((finding) => (
                <li key={finding}>{finding}</li>
              ))}
            </ul>
          )}
          <p className="mt-1 text-xs text-slate-400">
            {quality.duplicate_rows} duplicates · {quality.empty_rows} empty rows · {quality.formula_cells} formula-like cells · avg missing {quality.avg_missing_pct}%
          </p>
        </div>
      )}
      {profile && (
        <div>
          <h3 className="font-semibold text-navy">Column profile</h3>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="text-[10px] uppercase tracking-wide text-slate-500">
                  <th className="pr-3 pb-1">Column</th>
                  <th className="pr-3 pb-1">Type</th>
                  <th className="pr-3 pb-1">Missing</th>
                  <th className="pr-3 pb-1">Unique</th>
                  <th className="pr-3 pb-1">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy/5">
                {profile.columns.map((col) => (
                  <tr key={col.name}>
                    <td className="py-1 pr-3 font-mono text-navy">{col.name}</td>
                    <td className="py-1 pr-3 text-slate-600">{col.detected_type}</td>
                    <td className="py-1 pr-3 text-slate-600">{col.missing_count} ({col.missing_pct}%)</td>
                    <td className="py-1 pr-3 text-slate-600">{col.unique_count}</td>
                    <td className="py-1 pr-3 text-slate-500">
                      {[
                        col.invalid_date_count ? `${col.invalid_date_count} invalid date(s)` : "",
                        col.formula_like_count ? `${col.formula_like_count} formula-like cell(s)` : "",
                        col.inconsistent_currencies ? `mixed currencies (${col.currency_symbols.join(", ")})` : "",
                      ].filter(Boolean).join(" · ") || "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {proposal && (
        <div>
          <h3 className="font-semibold text-navy">Cleaning proposal</h3>
          <ul className="mt-1 list-disc space-y-0.5 pl-5 text-xs text-slate-600">
            {proposal.operations.map((op) => (
              <li key={op.action}><strong className="font-mono">{op.action}</strong>{op.detail ? ` — ${op.detail}` : ""}</li>
            ))}
          </ul>
          <p className="mt-1 text-xs text-slate-400">{proposal.principle}</p>
          {proposal.flag_only.length > 0 && (
            <p className="mt-1 text-xs text-slate-500">Flagged for review (not rewritten): {proposal.flag_only.join(", ")}</p>
          )}
        </div>
      )}
      {detail.cleaning_log.length > 0 && (
        <div>
          <h3 className="font-semibold text-navy">Transformation log</h3>
          <ol className="mt-1 space-y-1 text-xs text-slate-600">
            {detail.cleaning_log.map((entry) => (
              <li key={entry.seq} className="flex gap-2">
                <span className="w-6 shrink-0 text-slate-400">#{entry.seq}</span>
                <span className="font-mono">{entry.action}</span>
                {entry.detail && Object.keys(entry.detail).length > 0 && (
                  <span className="truncate text-slate-400">{JSON.stringify(entry.detail)}</span>
                )}
                <span className="ml-auto text-slate-400">{entry.reversible ? "reversible" : "not reversible"}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
      {detail.rows_sample.length > 0 && (
        <div>
          <h3 className="font-semibold text-navy">Sample rows</h3>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <tbody className="divide-y divide-navy/5">
                {detail.rows_sample.slice(0, 10).map((row) => (
                  <tr key={row.row_index}>
                    <td className="py-1 pr-3 text-slate-400">#{row.row_index}</td>
                    <td className="py-1 text-slate-600">{row.cells.join(" · ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: string | number; tone?: "success" }) {
  return (
    <div className="card p-5">
      <p className="text-xs uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 font-display text-2xl font-bold ${tone === "success" ? "text-success" : "text-navy"}`}>{value}</p>
    </div>
  );
}

function HealthTile({ label, count, tone }: { label: string; count: number; tone: "success" | "warn" | "danger" }) {
  const cls = tone === "success" ? "text-success" : tone === "warn" ? "text-[#8a4b13]" : "text-danger";
  return (
    <div className="rounded-lg bg-mist/60 p-4 text-center">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
      <p className={`mt-1 font-display text-3xl font-bold ${cls}`}>{count}</p>
    </div>
  );
}
