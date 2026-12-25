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
  "workflow": "Phase 7",
  "decision-ledger": "Phase 6",
  "team": "Live",
  "settings": "Live",
};
