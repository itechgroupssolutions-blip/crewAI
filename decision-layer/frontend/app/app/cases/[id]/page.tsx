"use client";

import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { useCompany } from "@/lib/CompanyContext";
import type { CaseListItem, CaseResponse, TeamMember } from "@/lib/types";
import { STAGE_FLOW, STAGE_LABELS, ACCESS_LEVELS, ROLE_LABELS } from "@/lib/types";
import CaseStageBadge from "@/components/CaseStageBadge";
import AgentReviewPanel from "@/components/AgentReviewPanel";
import VerificationGateCard from "@/components/VerificationGateCard";
import EvidencePanel from "@/components/EvidencePanel";

export default function CaseDetailPage() {
  const router = useRouter();
  const params = useParams<{ id: string }>();
  const caseId = params?.id;
  const { selected, accessToken } = useCompany();

  const [caseData, setCaseData] = useState<CaseResponse | null>(null);
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busyStage, setBusyStage] = useState<string | null>(null);
  const [editingStage, setEditingStage] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => {
    if (!caseId || !accessToken) return;
    try {
      const data = await apiFetch<CaseResponse>(`/api/cases/${caseId}`, accessToken);
      setCaseData(data);
      setEditName(data.name);
      setEditDesc(data.description);
      if (selected) {
        const team = await apiFetch<TeamMember[]>(`/api/companies/${selected.id}/members`, accessToken);
        setMembers(team);
      }
    } catch (err) {
      setError((err as Error)?.message ?? "Failed to load case");
    }
  }, [caseId, accessToken, selected]);

  useEffect(() => {
    reload();
  }, [reload]);

  const nextStages = useMemo(() => {
    if (!caseData) return [];
    const idx = STAGE_FLOW.indexOf(caseData.stage as (typeof STAGE_FLOW)[number]);
    if (idx === -1 || caseData.stage === "closed") return [];
    return STAGE_FLOW.slice(idx + 1);
  }, [caseData]);

  const transition = useCallback(
    async (target: string) => {
      if (!caseData || !accessToken) return;
      setBusyStage(target);
      setError(null);
      try {
        await apiFetch<CaseResponse>(`/api/cases/${caseData.id}/stage-transitions`, accessToken, {
          method: "POST",
          body: { to_stage: target, note: note.trim() },
        });
        setNote("");
        await reload();
      } catch (err) {
        setError((err as Error)?.message ?? "Stage transition failed");
      } finally {
        setBusyStage(null);
      }
    },
    [caseData, accessToken, note, reload],
  );

  const saveEdits = useCallback(async () => {
    if (!caseData || !accessToken) return;
    setBusy(true);
    setError(null);
    try {
      await apiFetch<CaseResponse>(`/api/cases/${caseData.id}`, accessToken, {
        method: "PATCH",
        body: { name: editName.trim(), description: editDesc.trim() },
      });
      setEditingStage(false);
      await reload();
    } catch (err) {
      setError((err as Error)?.message ?? "Could not save changes");
    } finally {
      setBusy(false);
    }
  }, [caseData, accessToken, editName, editDesc, reload]);

  const addMember = useCallback(
    async (targetUserId: string, level: string) => {
      if (!caseData || !accessToken) return;
      setBusy(true);
      setError(null);
      try {
        await apiFetch(`/api/cases/${caseData.id}/members`, accessToken, {
          method: "POST",
          body: { user_id: targetUserId, access_level: level },
        });
        await reload();
      } catch (err) {
        setError((err as Error)?.message ?? "Could not add member");
      } finally {
        setBusy(false);
      }
    },
    [caseData, accessToken, reload],
  );

  const removeMember = useCallback(
    async (targetUserId: string) => {
      if (!caseData || !accessToken) return;
      setBusy(true);
      setError(null);
      try {
        await apiFetch(`/api/cases/${caseData.id}/members/${targetUserId}`, accessToken, {
          method: "DELETE",
        });
        await reload();
      } catch (err) {
        setError((err as Error)?.message ?? "Could not remove member");
      } finally {
        setBusy(false);
      }
    },
    [caseData, accessToken, reload],
  );

  if (error && !caseData) {
    return (
      <div className="card border-danger/30 p-8 text-center">
        <p className="stat-label">Case unavailable</p>
        <h2 className="mt-2 font-display text-xl font-bold text-navy">This case could not be loaded</h2>
        <p className="mt-2 text-sm text-slate-600">{error}</p>
        <Link href="/app/cases" className="btn-secondary mt-6 inline-flex">Back to cases</Link>
      </div>
    );
  }

  if (!caseData) {
    return (
      <div className="card animate-pulse p-6" aria-hidden="true">
        <div className="h-6 w-48 rounded bg-mist" />
        <div className="mt-3 h-4 w-64 rounded bg-mist" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/app/cases" className="text-sm font-semibold text-teal hover:underline">
          ← All cases
        </Link>
        <CaseStageBadge stage={caseData.stage} />
      </div>

      <div className="card p-6">
        {editingStage ? (
          <div className="space-y-4">
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy">Name</span>
              <input
                type="text"
                required
                minLength={2}
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-sm font-semibold text-navy">Description</span>
              <textarea
                rows={3}
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
                className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy"
              />
            </label>
            <div className="flex gap-3">
              <button onClick={saveEdits} disabled={busy} className="btn-primary disabled:opacity-60">
                {busy ? "Saving…" : "Save changes"}
              </button>
              <button onClick={() => setEditingStage(false)} className="btn-secondary">Cancel</button>
            </div>
          </div>
        ) : (
          <>
            <h2 className="font-display text-2xl font-bold text-navy">{caseData.name}</h2>
            {caseData.description && <p className="mt-2 text-slate-600">{caseData.description}</p>}
            <div className="mt-4 flex flex-wrap gap-4 text-xs text-slate-500">
              <span>Created {new Date(caseData.created_at).toLocaleString()}</span>
              <span>Updated {new Date(caseData.updated_at).toLocaleString()}</span>
            </div>
            <button onClick={() => setEditingStage(true)} className="mt-4 text-sm font-semibold text-teal hover:underline">
              Edit case
            </button>
          </>
        )}
      </div>

      {/* Agent review — the case-stage-review agent proposes; a human decides */}
      <AgentReviewPanel caseId={caseData.id} caseName={caseData.name} />

      {/* Verification gate + evidence — advisory; never approves */}
      <VerificationGateCard caseId={caseData.id} />
      <EvidencePanel caseId={caseData.id} />

      {/* Transitions */}
      <div className="card p-6">
        <h3 className="font-display text-lg font-bold text-navy">Move to next stage</h3>
        <p className="mt-1 text-sm text-slate-600">
          Stage moves are forward-only and append to the audit trail — the trail can never be rewritten.
        </p>

        <label className="mt-4 block">
          <span className="mb-1 block text-sm font-semibold text-navy">Note (optional)</span>
          <input
            type="text"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Why are you moving this stage?"
            className="w-full rounded-lg border border-line bg-white px-3 py-2.5 text-navy"
          />
        </label>

        <div className="mt-4 flex flex-wrap gap-3">
          {nextStages.length === 0 ? (
            <p className="text-sm text-slate-500">
              This case is in its final stage. It can no longer move forward.
            </p>
          ) : (
            nextStages.map((stage) => (
              <button
                key={stage}
                onClick={() => transition(stage)}
                disabled={busyStage !== null}
                className="btn-secondary disabled:opacity-60"
              >
                → {STAGE_LABELS[stage]}
              </button>
            ))
          )}
        </div>
        {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
      </div>

      {/* Members */}
      <div className="card p-6">
        <h3 className="font-display text-lg font-bold text-navy">Members</h3>
        <ul className="mt-3 divide-y divide-line">
          {caseData.members.map((member) => {
            const team = members.find((m) => m.user_id === member.user_id);
            return (
              <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="text-sm font-semibold text-navy">{team?.display_name ?? team?.email ?? member.user_id}</p>
                  <p className="text-xs text-slate-500">{team?.email ?? "—"}</p>
                </div>
                <div className="flex items-center gap-3">
                  <span className="rounded-full border border-line px-2.5 py-1 text-xs font-semibold uppercase tracking-wide text-slate-600">
                    {member.access_level}
                  </span>
                  <button
                    onClick={() => removeMember(member.user_id)}
                    disabled={busy}
                    className="text-xs font-semibold text-danger hover:underline disabled:opacity-50"
                  >
                    Remove
                  </button>
                </div>
              </li>
            );
          })}
        </ul>

        <MemberAdder
          members={members}
          onAdd={addMember}
          existingIds={new Set(caseData.members.map((m) => m.user_id))}
          disabled={busy}
        />
      </div>

      {/* History */}
      <div className="card p-6">
        <h3 className="font-display text-lg font-bold text-navy">Audit trail</h3>
        <p className="mt-1 text-sm text-slate-600">
          Append-only history of every stage move. Entries can never be edited or deleted.
        </p>
        <ol className="mt-4 space-y-3">
          {caseData.history.map((entry) => (
            <li key={entry.id} className="flex gap-3 border-l-2 border-teal/40 pl-4">
              <div>
                <p className="text-sm font-semibold text-navy">
                  {entry.from_stage ? `${STAGE_LABELS[entry.from_stage] ?? entry.from_stage} → ` : ""}
                  <span className="text-teal">{STAGE_LABELS[entry.to_stage] ?? entry.to_stage}</span>
                </p>
                <p className="text-xs text-slate-500">
                  {new Date(entry.created_at).toLocaleString()}
                  {entry.note ? ` · ${entry.note}` : ""}
                </p>
              </div>
            </li>
          ))}
        </ol>
      </div>
    </div>
  );
}

function MemberAdder({
  members,
  onAdd,
  existingIds,
  disabled,
}: {
  members: TeamMember[];
  onAdd: (userId: string, level: string) => void;
  existingIds: Set<string>;
  disabled: boolean;
}) {
  const [userId, setUserId] = useState("");
  const [level, setLevel] = useState<string>("view");

  const candidates = members.filter((m) => !existingIds.has(m.user_id));

  return (
    <div className="mt-5 rounded-lg border border-line bg-mist p-4">
      <h4 className="text-sm font-bold text-navy">Add a member</h4>
      {candidates.length === 0 ? (
        <p className="mt-2 text-sm text-slate-500">No other company members to add.</p>
      ) : (
        <form
          className="mt-3 flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (userId) onAdd(userId, level);
            setUserId("");
          }}
        >
          <select
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            className="flex-1 min-w-52 rounded-lg border border-line bg-white px-3 py-2 text-sm text-navy"
            required
          >
            <option value="" disabled>Select a member…</option>
            {candidates.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.display_name ?? m.email} ({ROLE_LABELS[m.role] ?? m.role})
              </option>
            ))}
          </select>
          <select
            value={level}
            onChange={(e) => setLevel(e.target.value)}
            className="rounded-lg border border-line bg-white px-3 py-2 text-sm text-navy"
          >
            {ACCESS_LEVELS.map((l) => (
              <option key={l} value={l}>{l}</option>
            ))}
          </select>
          <button type="submit" disabled={disabled || !userId} className="btn-secondary disabled:opacity-60">
            Add
          </button>
        </form>
      )}
    </div>
  );
}
