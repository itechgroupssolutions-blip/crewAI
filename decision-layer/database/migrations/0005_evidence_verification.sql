-- =============================================================================
-- Decision Layer — Phase 5: evidence, investigation, risk, verification
-- Target: Supabase / Postgres 17. Backend tests use the same model definitions
-- against SQLite.
--
-- Four new tables, all company-scoped:
--   evidence_items      — append-only evidence records tied to finding fingerprints
--   investigation_reports — deterministic root-cause reports, one per finding per task
--   risk_assessments    — deterministic per-finding risk factors, one per finding per task
--   verification_results — independent recompute + verdict, one per finding per task
--
-- Invariants (enforced in the application layer):
--   * Evidence is append-only — corrections are new records, never rewrites.
--   * Investigation reports, risk assessments, and verification results are
--     replace-one-per (company, task, finding) — a finding's current state is
--     the latest report, never a history of rewrites.
-- =============================================================================

create table if not exists public.evidence_items (
  id              uuid primary key default gen_random_uuid(),
  company_id      uuid not null references public.companies (id) on delete cascade,
  case_id         uuid references public.cases (id) on delete cascade,
  finding_key     text not null,
  claim           text not null,
  category        text not null,
  source_records_json text not null default '[]',
  note            text,
  created_by      uuid not null,
  created_at      timestamptz not null default now()
);

create index if not exists ix_evidence_items_company on public.evidence_items (company_id);
create index if not exists ix_evidence_items_case on public.evidence_items (case_id);
create index if not exists ix_evidence_items_finding_key on public.evidence_items (finding_key);

create table if not exists public.investigation_reports (
  id                       uuid primary key default gen_random_uuid(),
  company_id               uuid not null references public.companies (id) on delete cascade,
  case_id                  uuid references public.cases (id) on delete cascade,
  finding_key              text not null,
  agent_task_id            uuid references public.agent_tasks (id) on delete set null,
  status                   text not null,
  confirmed_facts_json     text not null default '[]',
  supported_interpretations_json text not null default '[]',
  unverified_hypotheses_json text not null default '[]',
  missing_information_json text not null default '[]',
  root_causes_json         text not null default '[]',
  created_by               uuid not null,
  created_at               timestamptz not null default now(),
  unique (company_id, agent_task_id, finding_key)
);

create index if not exists ix_investigation_reports_company on public.investigation_reports (company_id);
create index if not exists ix_investigation_reports_case on public.investigation_reports (case_id);
create index if not exists ix_investigation_reports_finding_key on public.investigation_reports (finding_key);
create index if not exists ix_investigation_reports_task on public.investigation_reports (agent_task_id);

create table if not exists public.risk_assessments (
  id              uuid primary key default gen_random_uuid(),
  company_id      uuid not null references public.companies (id) on delete cascade,
  case_id         uuid references public.cases (id) on delete cascade,
  finding_key     text not null,
  agent_task_id   uuid references public.agent_tasks (id) on delete set null,
  overall         text not null,
  factors_json    text not null default '{}',
  created_by      uuid not null,
  created_at      timestamptz not null default now(),
  unique (company_id, agent_task_id, finding_key)
);

create index if not exists ix_risk_assessments_company on public.risk_assessments (company_id);
create index if not exists ix_risk_assessments_case on public.risk_assessments (case_id);
create index if not exists ix_risk_assessments_finding_key on public.risk_assessments (finding_key);

create table if not exists public.verification_results (
  id              uuid primary key default gen_random_uuid(),
  company_id      uuid not null references public.companies (id) on delete cascade,
  case_id         uuid references public.cases (id) on delete cascade,
  finding_key     text not null,
  agent_task_id   uuid references public.agent_tasks (id) on delete set null,
  verdict         text not null,
  checks_json     text not null default '{}',
  details_json    text not null default '{}',
  created_by      uuid not null,
  created_at      timestamptz not null default now(),
  unique (company_id, agent_task_id, finding_key)
);

create index if not exists ix_verification_results_company on public.verification_results (company_id);
create index if not exists ix_verification_results_case on public.verification_results (case_id);
create index if not exists ix_verification_results_finding_key on public.verification_results (finding_key);
create index if not exists ix_verification_results_task on public.verification_results (agent_task_id);

-- RLS: company-scoped, admin/analyst can manage; members may read.
alter table public.evidence_items          enable row level security;
alter table public.investigation_reports   enable row level security;
alter table public.risk_assessments        enable row level security;
alter table public.verification_results    enable row level security;

create policy "evidence_items_read_company_members" on public.evidence_items
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "evidence_items_write_admin_analyst" on public.evidence_items
  for all using (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));

create policy "investigation_reports_read_company_members" on public.investigation_reports
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "investigation_reports_write_admin_analyst" on public.investigation_reports
  for all using (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));

create policy "risk_assessments_read_company_members" on public.risk_assessments
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "risk_assessments_write_admin_analyst" on public.risk_assessments
  for all using (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));

create policy "verification_results_read_company_members" on public.verification_results
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "verification_results_write_admin_analyst" on public.verification_results
  for all using (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));
