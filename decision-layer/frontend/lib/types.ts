/** Shared API types for the Decision Layer frontend. */

export interface CompanySummary {
  id: string;
  name: string;
  slug: string;
  role: string;
}

export interface MeResponse {
  id: string;
  email: string;
  display_name: string | null;
  companies: CompanySummary[];
}

export interface CompanyResponse {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  role: string;
}

export interface CaseMemberResponse {
  case_id: string;
  user_id: string;
  access_level: string;
  created_by: string;
  created_at: string;
}

export interface CaseHistoryItem {
  id: string;
  from_stage: string | null;
  to_stage: string;
  actor_user_id: string;
  note: string;
  created_at: string;
}

export interface CaseResponse {
  id: string;
  company_id: string;
  name: string;
  description: string;
  owner_user_id: string;
  stage: string;
  created_by: string | null;
  created_at: string;
  updated_at: string;
  members: CaseMemberResponse[];
  history: CaseHistoryItem[];
}

export interface CaseListItem {
  id: string;
  company_id: string;
  name: string;
  description: string;
  owner_user_id: string;
  stage: string;
  created_at: string;
  updated_at: string;
  member_count: number;
}

export interface TeamMember {
  user_id: string;
  email: string;
  display_name: string | null;
  role: string;
  created_at: string;
}

export interface OverviewResponse {
  company_id: string;
  company_name: string;
  company_slug: string;
  case_counts: Record<string, number>;
  total_cases: number;
  total_members: number;
  stage_distribution: Record<string, number>;
  recent_history: CaseHistoryItem[];
}

export interface InviteCreatedResponse {
  id: string;
  company_id: string;
  email: string;
  role: string;
  token: string;
  token_prefix: string;
  expires_at: string;
  used_at: string | null;
}

export const STAGE_FLOW = [
  "draft",
  "data_ready",
  "findings",
  "action_proposed",
  "approval",
  "in_progress",
  "money_received",
  "closed",
] as const;

export const STAGE_LABELS: Record<string, string> = {
  draft: "Draft",
  data_ready: "Data Ready",
  findings: "Findings",
  action_proposed: "Action Proposed",
  approval: "Approval",
  in_progress: "In Progress",
  money_received: "Money Received",
  closed: "Closed",
};

export const ACCESS_LEVELS = ["view", "comment", "edit", "approve"] as const;

export const ROLE_LABELS: Record<string, string> = {
  admin: "Admin",
  analyst: "Analyst",
  executive: "Executive",
  department_user: "Department User",
};

export const NAV_PHASE_LABELS: Record<string, string> = {
  "intelligence-centre": "Phase 2",
  "investigation-centre": "Phase 2",
  "financial-analysis": "Phase 4",
  "risk-and-forecasts": "Phase 6",
  "decisions": "Phase 6",
  "reports": "Phase 7",
  "agent-operations": "Phase 2",
  "data-intelligence": "Phase 3",
  "workflow": "Phase 7",
  "decision-ledger": "Phase 6",
  "team": "Live",
  "settings": "Live",
};

/* ------------------------------------------------------------------- */
/* Phase 2 — orchestrator                                                */
/* ------------------------------------------------------------------- */

export interface TaskSummary {
  id: string;
  company_id: string;
  case_id: string | null;
  agent_type: string;
  name: string;
  input: Record<string, unknown>;
  dependencies: string[];
  priority: number;
  max_attempts: number;
  timeout_seconds: number;
  status: string;
  attempts: number;
  output: Record<string, unknown> | null;
  error: string | null;
  idempotency_key: string | null;
  tags: string[];
  created_by: string;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface TaskEvent {
  seq: number;
  event: string;
  detail: Record<string, unknown> | null;
  created_at: string | null;
}

export interface TaskDetailResponse {
  task: TaskSummary;
  events: TaskEvent[];
}

export interface TaskSubmitResponse {
  tasks: TaskSummary[];
}

export interface AgentStats {
  id: string;
  total: number;
  succeeded: number;
  failed: number;
  pending: number;
  skipped: number;
  success_rate: number;
  avg_execution_seconds: number | null;
  last_activity_at: string | null;
}

export interface OrchestratorOverviewResponse {
  company_id: string;
  total: number;
  by_status: Record<string, number>;
  by_agent: Record<string, number>;
  agents_stats: AgentStats[];
  succeeded: number;
  failed: number;
  pending: number;
  skipped: number;
  agents: string[];
}

export interface MemoryEntry {
  id: string;
  key: string;
  content: string;
  case_id: string | null;
  source_agent_id: string;
  source_task_id: string | null;
  created_at: string | null;
}

export function taskStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    pending: "Pending",
    queued: "Queued",
    running: "Running",
    succeeded: "Succeeded",
    failed: "Failed",
    exhausted: "Exhausted",
    timed_out: "Timed out",
    cancelled: "Cancelled",
    skipped_due_to_dependency: "Skipped",
  };
  return labels[status] ?? status;
}

/* ------------------------------------------------------------------- */
/* Phase 3 — data intelligence                                           */
/* ------------------------------------------------------------------- */

export interface DataFileSummary {
  id: string;
  company_id: string;
  source_id: string | null;
  original_name: string;
  content_type: string;
  file_format: string;
  size_bytes: number;
  sha256: string;
  status: string;
  row_count: number;
  rows_stored: number;
  rows_truncated: boolean;
  column_count: number;
  quality_score: number | null;
  quality_status: string | null;
  cleaned_row_count: number | null;
  error: string | null;
  created_by: string;
  created_at: string | null;
}

export interface ColumnProfile {
  name: string;
  index: number;
  detected_type: string;
  missing_count: number;
  missing_pct: number;
  unique_count: number;
  invalid_date_count: number;
  formula_like_count: number;
  currency_symbols: string[];
  inconsistent_currencies: boolean;
  sample_values: string[];
}

export interface DataProfile {
  columns: ColumnProfile[];
  total_rows: number;
  ragged_rows: number;
}

export interface DataQuality {
  score: number;
  status: string;
  findings: string[];
  empty_rows: number;
  duplicate_rows: number;
  formula_cells: number;
  inconsistent_currency_columns: number;
  avg_missing_pct: number;
}

export interface CleaningOperation {
  action: string;
  columns?: string[];
  detail?: string;
}

export interface CleaningProposal {
  operations: CleaningOperation[];
  flag_only: string[];
  principle: string;
}

export interface CleaningLogEntry {
  seq: number;
  action: string;
  column_name: string | null;
  detail: Record<string, unknown> | null;
  reversible: boolean;
  created_at: string | null;
}

export interface RowSample {
  row_index: number;
  cells: string[];
}

export interface DataFileDetailResponse {
  file: DataFileSummary;
  profile: DataProfile | null;
  quality: DataQuality | null;
  proposal: CleaningProposal | null;
  cleaning_log: CleaningLogEntry[];
  rows_sample: RowSample[];
}

export interface DataSourceSummary {
  id: string;
  name: string;
  description: string;
  file_count: number;
  created_at: string | null;
}

export interface DataIntelligenceOverviewResponse {
  company_id: string;
  total_files: number;
  total_rows: number;
  rows_stored: number;
  files_by_status: Record<string, number>;
  avg_quality_score: number | null;
  files_ready: number;
  files_needing_cleaning: number;
  files_not_ready: number;
  recent_files: Array<{
    id: string;
    original_name: string;
    file_format: string;
    status: string;
    quality_score: number | null;
    quality_status: string | null;
    row_count: number;
    created_at: string | null;
  }>;
}

export interface ApplyProposalResponse {
  file: DataFileSummary;
  stats?: {
    rows_input: number;
    rows_cleaned: number;
    operations_applied: string[];
  };
  already_cleaned: boolean;
}

export function qualityStatusLabel(status: string | null): string {
  const labels: Record<string, string> = {
    ready: "Ready",
    needs_cleaning: "Needs cleaning",
    not_ready: "Not ready",
  };
  return status ? (labels[status] ?? status) : "—";
}

export function dataFileStatusLabel(status: string): string {
  const labels: Record<string, string> = {
    uploaded: "Uploaded",
    parsed: "Parsed",
    cleaned: "Cleaned",
    failed: "Failed",
  };
  return labels[status] ?? status;
}

/* ------------------------------------------------------------------- */
/* Phase 5 — evidence & verification                                    */
/* ------------------------------------------------------------------- */

export interface EvidenceItem {
  id: string;
  company_id: string;
  case_id: string | null;
  finding_key: string;
  claim: string;
  category: string; // supporting | contradicting | missing_evidence
  source_records: Array<Record<string, unknown>>;
  note: string | null;
  created_by: string;
  created_at: string | null;
}

export interface VerificationGateResponse {
  gate: string; // passed | failed | insufficient_evidence
  total_findings: number;
  verified: number;
  verified_with_limitations: number;
  requires_additional_evidence: number;
  rejected: number;
  unable_to_verify: number;
  evidence_items: number;
  summary: string;
  note: string;
}

export const EVIDENCE_CATEGORIES = [
  "supporting",
  "contradicting",
  "missing_evidence",
] as const;

export type EvidenceCategory = (typeof EVIDENCE_CATEGORIES)[number];

export function evidenceCategoryLabel(category: string): string {
  const labels: Record<string, string> = {
    supporting: "Supporting",
    contradicting: "Contradicting",
    missing_evidence: "Missing evidence",
  };
  return labels[category] ?? category;
}

export const EVIDENCE_CATEGORY_STYLES: Record<string, string> = {
  supporting: "border-teal/40 bg-teal/10 text-teal",
  contradicting: "border-danger/40 bg-danger/10 text-danger",
  missing_evidence: "border-gold/50 bg-gold/15 text-navy",
};

export function gateStatusLabel(gate: string): string {
  const labels: Record<string, string> = {
    passed: "Ready for review",
    failed: "Not ready",
    insufficient_evidence: "Insufficient evidence",
  };
  return labels[gate] ?? gate;
}

export const GATE_STATUS_STYLES: Record<string, string> = {
  passed: "border-success/40 bg-success/10 text-success",
  failed: "border-danger/40 bg-danger/10 text-danger",
  insufficient_evidence: "border-gold/50 bg-gold/15 text-navy",
};
