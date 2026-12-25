import { STAGE_LABELS } from "@/lib/types";

/** Case stage badge — color-coded by stage. */
export default function CaseStageBadge({ stage }: { stage: string }) {
  return (
    <span className={`badge badge-${stage}`}>
      <span className="tick" style={{ background: "currentColor" }} aria-hidden="true" />
      {STAGE_LABELS[stage] ?? stage}
    </span>
  );
}
