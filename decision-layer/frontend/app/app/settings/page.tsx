"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/types";
import { useCompany } from "@/lib/CompanyContext";
import type { CompanyResponse } from "@/lib/types";

export default function SettingsPage() {
  const { selected, accessToken, me } = useCompany();
  const [company, setCompany] = useState<CompanyResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);

  const myRole = me?.companies.find((c) => c.id === selected?.id)?.role ?? null;
  const isAdmin = myRole === "admin";

  useEffect(() => {
    let cancelled = false;
    if (!selected || !accessToken) return;
    apiFetch<CompanyResponse>(`/api/companies/${selected.id}`, accessToken)
      .then((c) => {
        if (cancelled) return;
        setCompany(c);
        setName(c.name);
        setSlug(c.slug);
      })
      .catch((err) => !cancelled && setError((err as Error)?.message ?? "Failed to load company"));
    return () => {
      cancelled = true;
    };
  }, [selected, accessToken]);

  const save = async () => {
    if (!selected || !accessToken || !name.trim()) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      const updated = await apiFetch<CompanyResponse>(`/api/companies/${selected.id}`, accessToken, {
        method: "PATCH",
        body: { name: name.trim(), slug: slug.trim() || undefined },
      });
      setCompany(updated);
      setName(updated.name);
      setSlug(updated.slug);
      setSaved(true);
    } catch (err) {
      setError((err as Error)?.message ?? "Could not save settings");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-2xl space-y-5">
      <div>
        <h2 className="font-display text-2xl font-bold text-navy">Settings</h2>
        <p className="mt-1 text-sm text-slate-600">Company profile and workspace identity.</p>
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </p>
      )}

      {company ? (
        <div className="card p-6">
          <h3 className="font-display text-lg font-bold text-navy">Company</h3>
          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-slate-500">Slug</dt>
              <dd className="font-mono text-navy">{company.slug}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-slate-500">Created</dt>
              <dd className="text-navy">{new Date(company.created_at).toLocaleString()}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-slate-500">Your role</dt>
              <dd className="text-navy">{ROLE_LABELSSafe(company.role)}</dd>
            </div>
          </dl>

          {isAdmin ? (
            <div className="mt-6 border-t border-line pt-5">
              <h4 className="text-sm font-bold text-navy">Edit company (admin)</h4>
              <div className="mt-3 grid gap-3">
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Name</span>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block text-xs font-semibold uppercase tracking-wide text-slate-500">Slug</span>
                  <input
                    type="text"
                    value={slug}
                    onChange={(e) => setSlug(e.target.value)}
                    className="w-full rounded-lg border border-line bg-white px-3 py-2.5 font-mono text-navy"
                    placeholder="acme-holdings"
                  />
                </label>
                <button onClick={save} disabled={busy || !name.trim()} className="btn-primary self-start disabled:opacity-60">
                  {busy ? "Saving…" : "Save changes"}
                </button>
                {saved && <p className="text-sm text-success">Saved.</p>}
              </div>
            </div>
          ) : (
            <p className="mt-4 text-xs text-slate-500">Only a company admin can rename the company.</p>
          )}
        </div>
      ) : (
        <div className="card animate-pulse p-6" aria-hidden="true">
          <div className="h-6 w-40 rounded bg-mist" />
          <div className="mt-4 h-12 w-full rounded bg-mist" />
        </div>
      )}
    </div>
  );
}

function ROLE_LABELSSafe(role: string): string {
  return ROLE_LABELS[role] ?? role;
}
