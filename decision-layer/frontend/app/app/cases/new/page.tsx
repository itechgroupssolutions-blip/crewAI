"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";

export default function NewCasePage() {
  const router = useRouter();
  const { selected, accessToken } = useCompany();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  if (!selected && accessToken) {
    return (
      <div className="card p-8 text-center">
        <p className="text-sm text-slate-600">No company selected.</p>
      </div>
    );
  }

  const submit = useCallback(async () => {
    if (!selected || !accessToken || !name.trim()) return;
    setError(null);
    setLoading(true);
    try {
      const created = await apiFetch<{ id: string }>("/api/cases", accessToken, {
        method: "POST",
        body: { company_id: selected.id, name: name.trim(), description: description.trim() },
      });
      router.replace(`/app/cases/${created.id}`);
    } catch (err) {
      setError((err as Error)?.message ?? "Could not create the case");
    } finally {
      setLoading(false);
    }
  }, [selected, accessToken, name, description, router]);

  return (
    <div className="mx-auto max-w-2xl">
      <Link href="/app/cases" className="text-sm font-semibold text-teal hover:underline">
        ← Back to cases
      </Link>
      <h2 className="mt-4 font-display text-2xl font-bold text-navy">New case</h2>
      <p className="mt-2 text-sm text-slate-600">
        A case is the unit of work: it holds the data, findings and decisions for one investigation.
      </p>

      <form
        className="card mt-6 space-y-5 p-6"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <label className="block">
          <span className="mb-1 block text-sm font-semibold text-navy">Case name</span>
          <input
            type="text"
            required
            minLength={2}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Q3 unbilled work investigation"
            className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-sm font-semibold text-navy">Description</span>
          <textarea
            rows={4}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="What investigation should this case run?"
            className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy outline-none transition focus:border-teal focus:ring-2 focus:ring-teal/30"
          />
        </label>

        {error && (
          <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
            {error}
          </p>
        )}

        <button type="submit" disabled={loading || !name.trim() || !selected} className="btn-primary disabled:opacity-60">
          {loading ? "Creating…" : "Create case"}
        </button>
      </form>
    </div>
  );
}
