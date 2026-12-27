import { taskStatusLabel } from "@/lib/types";

/* Task status badges (Phase 2) */
const STATUS_BADGE: Record<string, string> = {
  pending: "badge-pending",
  queued: "badge-pending",
  running: "badge-running",
  succeeded: "badge-succeeded",
  failed: "badge-failed",
  exhausted: "badge-failed",
  timed_out: "badge-timed-out",
  cancelled: "badge-skipped",
  skipped_due_to_dependency: "badge-skipped",
};

export default function AgentStatusBadge({ status }: { status: string }) {
  return (
    <span className={`badge ${STATUS_BADGE[status] ?? "badge-pending"}`}>{taskStatusLabel(status)}</span>
  );
}
