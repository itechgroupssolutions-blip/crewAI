"use client";

import { useCallback, useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { TeamMember } from "@/lib/types";
import { ROLE_LABELS } from "@/lib/types";

const ROLE_CYCLE = ["admin", "analyst", "executive", "department_user"];

export default function TeamPage() {
  const { selected, accessToken, me } = useCompany();
  const [members, setMembers] = useState<TeamMember[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const isAdmin = me?.companies.find((c) => c.id === selected?.id)?.role === "admin";

  const load = useCallback(async () => {
    if (!selected || !accessToken) return;
    setError(null);
    try {
      const data = await apiFetch<TeamMember[]>(`/api/companies/${selected.id}/members`, accessToken);
      setMembers(data);
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load team");
    }
  }, [selected, accessToken]);

  useEffect(() => {
    load();
  }, [load]);

  const changeRole = useCallback(
    async (userId: string, role: string) => {
      if (!selected || !accessToken) return;
      setBusy(userId);
      setError(null);
      try {
        await apiFetch(`/api/companies/${selected.id}/members/${userId}`, accessToken, {
          method: "PATCH",
          body: { role },
        });
        await load();
      } catch (err) {
        setError((err as Error)?.message ?? "Could not update role");
      } finally {
        setBusy(null);
      }
    },
    [selected, accessToken, load],
  );

  if (!selected) {
    return (
      <div className="card p-8 text-center">
        <p className="text-sm text-slate-600">No company selected.</p>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="font-display text-2xl font-bold text-navy">Team</h2>
        <p className="mt-1 text-sm text-slate-600">
          {selected.name} — members and their roles. Role changes target the whole company.
        </p>
      </div>

      {error && (
        <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </p>
      )}

      {members === null ? (
        <div className="card animate-pulse p-6" aria-hidden="true">
          <div className="h-6 w-48 rounded bg-mist" />
          <div className="mt-3 h-12 w-full rounded bg-mist" />
        </div>
      ) : (
        <ul className="card divide-y divide-line">
          {members.map((member) => (
            <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-4 px-5 py-4">
              <div>
                <p className="text-sm font-semibold text-navy">{member.display_name ?? member.email}</p>
                <p className="text-xs text-slate-500">{member.email}</p>
              </div>
              <div className="flex items-center gap-3">
                <span className="rounded-full border border-line px-3 py-1 text-xs font-semibold uppercase tracking-wide text-slate-600">
                  {ROLE_LABELS[member.role] ?? member.role}
                </span>
                {isAdmin && (
                  <select
                    value={member.role}
                    onChange={(e) => changeRole(member.user_id, e.target.value)}
                    disabled={busy === member.user_id}
                    aria-label={`Role for ${member.email}`}
                    className="rounded-lg border border-line bg-white px-3 py-1.5 text-sm text-navy"
                  >
                    {ROLE_CYCLE.map((role) => (
                      <option key={role} value={role}>{ROLE_LABELS[role]}</option>
                    ))}
                  </select>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}

      {!isAdmin && (
        <p className="text-xs text-slate-500">Roles can only be changed by a company admin.</p>
      )}
    </div>
  );
}
