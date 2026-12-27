-- =============================================================================
-- Decision Layer — Phase 2: agent infrastructure schema
-- Idempotent-ish: re-runnable on a fresh project.
-- Target: Supabase / Postgres 17. Backend tests use the same model definitions
-- against SQLite.
--
-- Three new tables, all company-scoped:
--   agent_tasks  — validated task contracts + current status (created once,
--                  transitions by the orchestrator, never deleted)
--   agent_events — append-only event log per task (no UPDATE/DELETE)
--   agent_memory — shared, company-scoped memory written by agents
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Agent tasks (the unit of work the orchestrator executes)
-- -----------------------------------------------------------------------------
create table if not exists public.agent_tasks (
  id                  uuid primary key default gen_random_uuid(),
  company_id          uuid not null references public.companies (id) on delete cascade,
  case_id             uuid references public.cases (id) on delete cascade,
  agent_type          text not null,
  name                text not null check (length(trim(name)) > 0),
  input_json          text not null default '{}',
  dependencies_json   text not null default '[]',
  priority            int  not null default 0,
  max_attempts        int  not null default 3,
  timeout_seconds     int  not null default 60,
  idempotency_key     text,
  tags_json           text not null default '[]',
  status              text not null default 'pending',
  attempts            int  not null default 0,
  output_json         text,
  error               text,
  created_by          uuid not null references auth.users (id) on delete cascade,
  created_at          timestamptz not null default now(),
  started_at          timestamptz,
  finished_at         timestamptz
);

create unique index if not exists uq_agent_tasks_company_idempotency
  on public.agent_tasks (company_id, idempotency_key)
  where idempotency_key is not null;

create index if not exists ix_agent_tasks_company_status on public.agent_tasks (company_id, status);
create index if not exists ix_agent_tasks_case on public.agent_tasks (case_id);
create index if not exists ix_agent_tasks_agent_type on public.agent_tasks (agent_type);

-- -----------------------------------------------------------------------------
-- Agent events (append-only audit trail — no UPDATE/DELETE by convention;
-- enforced by not creating update/delete policies for this table)
-- -----------------------------------------------------------------------------
create table if not exists public.agent_events (
  id          uuid primary key default gen_random_uuid(),
  company_id  uuid not null references public.companies (id) on delete cascade,
  task_id     uuid not null references public.agent_tasks (id) on delete cascade,
  seq         int  not null,
  event       text not null,
  detail_json text,
  created_at  timestamptz not null default now()
);

create index if not exists ix_agent_events_task on public.agent_events (task_id, seq);
create unique index if not exists uq_agent_events_task_seq on public.agent_events (task_id, seq);

create or replace function public.reject_agent_events_updates()
returns trigger as $$
begin
  raise exception 'agent_events is append-only';
end;
$$ language plpgsql;

drop trigger if exists reject_agent_events_updates on public.agent_events;
create trigger reject_agent_events_updates
  before update or delete on public.agent_events
  for each row execute function public.reject_agent_events_updates();

-- -----------------------------------------------------------------------------
-- Agent memory (shared, company-scoped observations written by agents)
-- -----------------------------------------------------------------------------
create table if not exists public.agent_memory (
  id               uuid primary key default gen_random_uuid(),
  company_id       uuid not null references public.companies (id) on delete cascade,
  case_id          uuid references public.cases (id) on delete cascade,
  key              text not null,
  content          text not null default '',
  source_agent_id  text not null default '',
  source_task_id   uuid references public.agent_tasks (id) on delete set null,
  created_at       timestamptz not null default now()
);

create index if not exists ix_agent_memory_company_case on public.agent_memory (company_id, case_id);
create index if not exists ix_agent_memory_key on public.agent_memory (company_id, key);

-- -----------------------------------------------------------------------------
-- RLS — same posture as the rest of the product: any company member may read,
-- writes are backend-scoped (service role). No direct client writes.
-- -----------------------------------------------------------------------------
alter table public.agent_tasks enable row level security;
alter table public.agent_events enable row level security;
alter table public.agent_memory enable row level security;

create policy agent_tasks_read on public.agent_tasks for select using (
  company_id in (select company_id from public.user_roles where user_id = auth.uid())
);

create policy agent_events_read on public.agent_events for select using (
  company_id in (select company_id from public.user_roles where user_id = auth.uid())
);

create policy agent_memory_read on public.agent_memory for select using (
  company_id in (select company_id from public.user_roles where user_id = auth.uid())
);
