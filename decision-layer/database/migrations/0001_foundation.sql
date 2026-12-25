-- =============================================================================
-- Decision Layer — Phase 1 foundation schema
-- Idempotent-ish: re-runnable with DROP ... IF EXISTS only on a fresh project.
-- Target: Supabase / Postgres 17 (auth.users exists). Backend tests use the
-- same model definitions against SQLite.
-- =============================================================================

create extension if not exists pgcrypto;

-- -----------------------------------------------------------------------------
-- Companies
-- -----------------------------------------------------------------------------
create table if not exists public.companies (
  id          uuid primary key default gen_random_uuid(),
  name        text not null check (length(trim(name)) > 0),
  slug        text not null unique check (slug ~ '^[a-z0-9][a-z0-9-]{1,63}$'),
  created_by  uuid not null references auth.users (id) on delete cascade,
  created_at  timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Profiles (1:1 with auth.users)
-- -----------------------------------------------------------------------------
create table if not exists public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text not null,
  display_name text,
  created_at  timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Company roles (one row per company per user; the user's role in a company)
-- -----------------------------------------------------------------------------
create table if not exists public.user_roles (
  company_id  uuid not null references public.companies (id) on delete cascade,
  user_id     uuid not null references auth.users (id) on delete cascade,
  role        text not null check (role in ('admin', 'analyst', 'executive', 'department_user')),
  created_at  timestamptz not null default now(),
  primary key (company_id, user_id)
);

-- -----------------------------------------------------------------------------
-- Business units and their members (schema; API lands in a later phase)
-- -----------------------------------------------------------------------------
create table if not exists public.business_units (
  id          uuid primary key default gen_random_uuid(),
  company_id  uuid not null references public.companies (id) on delete cascade,
  name        text not null check (length(trim(name)) > 0),
  created_at  timestamptz not null default now(),
  unique (company_id, name)
);

create table if not exists public.user_business_units (
  user_id           uuid not null references auth.users (id) on delete cascade,
  business_unit_id  uuid not null references public.business_units (id) on delete cascade,
  created_at        timestamptz not null default now(),
  primary key (user_id, business_unit_id)
);

-- -----------------------------------------------------------------------------
-- Invitations (single-use, 7-day expiring tokens)
-- Spec ref: "Invitation links that expire after seven days and work once."
-- -----------------------------------------------------------------------------
create table if not exists public.invitations (
  id          uuid primary key default gen_random_uuid(),
  company_id  uuid not null references public.companies (id) on delete cascade,
  email       text not null,
  role        text not null check (role in ('admin', 'analyst', 'executive', 'department_user')),
  token_hash  text not null unique,
  token_prefix text not null,
  expires_at  timestamptz not null,
  used_at     timestamptz,
  used_by     uuid references auth.users (id),
  created_by  uuid not null references auth.users (id) on delete cascade,
  created_at  timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Cases and stage history (append-only)
-- Case stage flow (spec): Draft → Data Ready → Findings → Action Proposed →
-- Approval → In Progress → Money Received → Closed
-- -----------------------------------------------------------------------------
create table if not exists public.cases (
  id              uuid primary key default gen_random_uuid(),
  company_id      uuid not null references public.companies (id) on delete cascade,
  name            text not null check (length(trim(name)) > 0),
  description     text not null default '',
  owner_user_id   uuid not null references auth.users (id) on delete cascade,
  stage           text not null default 'draft'
                  check (stage in ('draft', 'data_ready', 'findings', 'action_proposed',
                                   'approval', 'in_progress', 'money_received', 'closed')),
  created_by      uuid not null references auth.users (id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create table if not exists public.case_members (
  case_id    uuid not null references public.cases (id) on delete cascade,
  user_id    uuid not null references auth.users (id) on delete cascade,
  access_level text not null default 'view'
             check (access_level in ('view', 'comment', 'edit', 'approve')),
  created_by uuid not null references auth.users (id),
  created_at timestamptz not null default now(),
  primary key (case_id, user_id)
);

create table if not exists public.case_stages_history (
  id           uuid primary key default gen_random_uuid(),
  case_id      uuid not null references public.cases (id) on delete cascade,
  company_id   uuid not null references public.companies (id) on delete cascade,
  from_stage   text,
  to_stage     text not null,
  actor_user_id uuid not null references auth.users (id),
  note         text not null default '',
  created_at   timestamptz not null default now()
);

-- -----------------------------------------------------------------------------
-- Append-only guard: no UPDATE or DELETE on stage history
-- -----------------------------------------------------------------------------
create or replace function public.reject_stage_history_mutation()
returns trigger language plpgsql as $$
begin
  raise exception 'case_stages_history is append-only (no UPDATE/DELETE allowed)';
end;
$$;

drop trigger if exists reject_stage_history_updates on public.case_stages_history;
create trigger reject_stage_history_updates
  before update or delete on public.case_stages_history
  for each row execute function public.reject_stage_history_mutation();

-- -----------------------------------------------------------------------------
-- Indexes
-- -----------------------------------------------------------------------------
create index if not exists idx_companies_slug on public.companies (slug);
create index if not exists idx_profiles_email on public.profiles (email);
create index if not exists idx_user_roles_user on public.user_roles (user_id);
create index if not exists idx_user_roles_company on public.user_roles (company_id);
create index if not exists idx_business_units_company on public.business_units (company_id);
create index if not exists idx_user_business_units_bu on public.user_business_units (business_unit_id);
create index if not exists idx_invitations_company on public.invitations (company_id);
create index if not exists idx_invitations_token on public.invitations (token_hash);
create index if not exists idx_cases_company on public.cases (company_id);
create index if not exists idx_cases_owner on public.cases (owner_user_id);
create index if not exists idx_cases_stage on public.cases (company_id, stage);
create index if not exists idx_case_members_user on public.case_members (user_id);
create index if not exists idx_case_history_case on public.case_stages_history (case_id, created_at);
create index if not exists idx_case_history_company on public.case_stages_history (company_id);

-- -----------------------------------------------------------------------------
-- Row-level security
-- -----------------------------------------------------------------------------
alter table public.companies             enable row level security;
alter table public.profiles              enable row level security;
alter table public.user_roles             enable row level security;
alter table public.business_units         enable row level security;
alter table public.user_business_units    enable row level security;
alter table public.invitations            enable row level security;
alter table public.cases                  enable row level security;
alter table public.case_members           enable row level security;
alter table public.case_stages_history    enable row level security;

-- Remember: these helpers are security definer, so the internal lookups run
-- as the function owner (the table owner) and do not recurse through RLS.

-- Helper: is the calling user a member (any role) of the given company?
create or replace function public.is_company_member(target_company uuid)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (
    select 1 from public.user_roles r
    where r.company_id = target_company and r.user_id = auth.uid()
  );
$$;

-- Helper: current user's role in a company (null when not a member)
create or replace function public.company_role(target_company uuid)
returns text language sql stable security definer set search_path = public as $$
  select role from public.user_roles r
  where r.company_id = target_company and r.user_id = auth.uid()
  limit 1;
$$;

-- Helper: current user's case access level (null if not a case member)
create or replace function public.case_access_level(target_case uuid)
returns text language sql stable security definer set search_path = public as $$
  select access_level from public.case_members m
  where m.case_id = target_case and m.user_id = auth.uid()
  limit 1;
$$;

-- Helper: company id for a case (never exposed to policies that must not recurse)
create or replace function public.case_company_id(target_case uuid)
returns uuid language sql stable security definer set search_path = public as $$
  select company_id from public.cases c where c.id = target_case limit 1;
$$;

-- business_unit_company_id: company id for a business unit
create or replace function public.business_unit_company_id(target_business_unit uuid)
returns uuid language sql stable security definer set search_path = public as $$
  select company_id from public.business_units bu where bu.id = target_business_unit limit 1;
$$;

-- Helper: does the calling user have at least min_access in a case?
-- Company admins/analysts have full access to company cases.
create or replace function public.case_has_access(target_case uuid, min_access text)
returns boolean language plpgsql stable security definer set search_path = public as $$
declare
  access_levels text[] := array['view', 'comment', 'edit', 'approve'];
  current text;
begin
  if array_position(access_levels, min_access) is null then
    return false;
  end if;
  current := public.case_access_level(target_case);
  if current is not null then
    return array_position(access_levels, current) >= array_position(access_levels, min_access);
  end if;
  if public.company_role(public.case_company_id(target_case)) in ('admin', 'analyst') then
    return true;
  end if;
  return false;
end;
$$;

-- Helper: does the calling user share a company with the given profile?
create or replace function public.is_same_company_member(target_profile uuid)
returns boolean language sql stable security definer set search_path = public as $$
  select exists (
    select 1
    from public.user_roles r1
    join public.user_roles r2 on r2.company_id = r1.company_id
    where r1.user_id = auth.uid() and r2.user_id = target_profile
  );
$$;

-- Companies
drop policy if exists companies_select on public.companies;
create policy companies_select on public.companies
  for select using (public.is_company_member(id));
drop policy if exists companies_insert on public.companies;
create policy companies_insert on public.companies
  for insert with check (created_by = auth.uid());
drop policy if exists companies_update on public.companies;
create policy companies_update on public.companies
  for update using (public.company_role(id) = 'admin')
  with check (public.company_role(id) = 'admin');

-- Profiles: own row + same-company teammates
drop policy if exists profiles_select on public.profiles;
create policy profiles_select on public.profiles
  for select using (id = auth.uid() or public.is_same_company_member(id));
drop policy if exists profiles_update_own on public.profiles;
create policy profiles_update_own on public.profiles
  for update using (id = auth.uid()) with check (id = auth.uid());

-- User roles: visible to company members; admin manages; a fresh member
-- can insert their own first row (e.g. first company admin)
drop policy if exists user_roles_select on public.user_roles;
create policy user_roles_select on public.user_roles
  for select using (public.is_company_member(company_id));
drop policy if exists user_roles_insert on public.user_roles;
create policy user_roles_insert on public.user_roles
  for insert with check (
    public.company_role(company_id) = 'admin'
    or (user_id = auth.uid() and public.company_role(company_id) is null)
  );
drop policy if exists user_roles_update on public.user_roles;
create policy user_roles_update on public.user_roles
  for update using (public.company_role(company_id) = 'admin')
  with check (public.company_role(company_id) = 'admin');
drop policy if exists user_roles_delete on public.user_roles;
create policy user_roles_delete on public.user_roles
  for delete using (public.company_role(company_id) = 'admin');

-- Business units: company-member visibility
drop policy if exists business_units_select on public.business_units;
create policy business_units_select on public.business_units
  for select using (public.is_company_member(company_id));
drop policy if exists business_units_insert on public.business_units;
create policy business_units_insert on public.business_units
  for insert with check (public.company_role(company_id) in ('admin', 'analyst'));

drop policy if exists user_business_units_select on public.user_business_units;
create policy user_business_units_select on public.user_business_units
  for select using (public.is_company_member(
    public.business_unit_company_id(business_unit_id)
  ));

-- Invitations: company admins only
drop policy if exists invitations_select on public.invitations;
create policy invitations_select on public.invitations
  for select using (public.company_role(company_id) = 'admin');
drop policy if exists invitations_insert on public.invitations;
create policy invitations_insert on public.invitations
  for insert with check (public.company_role(company_id) = 'admin');
drop policy if exists invitations_update on public.invitations;
create policy invitations_update on public.invitations
  for update using (public.company_role(company_id) = 'admin');
drop policy if exists invitations_delete on public.invitations;
create policy invitations_delete on public.invitations
  for delete using (public.company_role(company_id) = 'admin');

-- Cases: visible to case members or company admin/analyst
drop policy if exists cases_select on public.cases;
create policy cases_select on public.cases
  for select using (public.case_has_access(id, 'view'));
drop policy if exists cases_insert on public.cases;
create policy cases_insert on public.cases
  for insert with check (public.company_role(company_id) in ('admin', 'analyst'));
drop policy if exists cases_update on public.cases;
create policy cases_update on public.cases
  for update using (public.case_has_access(id, 'edit'))
  with check (public.case_has_access(id, 'edit'));
drop policy if exists cases_delete on public.cases;
create policy cases_delete on public.cases
  for delete using (public.company_role(company_id) = 'admin');

-- Case members: visible under case visibility; manage with edit access
drop policy if exists case_members_select on public.case_members;
create policy case_members_select on public.case_members
  for select using (public.case_has_access(case_id, 'view'));
drop policy if exists case_members_insert on public.case_members;
create policy case_members_insert on public.case_members
  for insert with check (public.case_has_access(case_id, 'edit'));
drop policy if exists case_members_update on public.case_members;
create policy case_members_update on public.case_members
  for update using (public.case_has_access(case_id, 'edit'));
drop policy if exists case_members_delete on public.case_members;
create policy case_members_delete on public.case_members
  for delete using (public.case_has_access(case_id, 'edit'));

-- Stage history: visible under case visibility; append-only (insert only)
drop policy if exists case_history_select on public.case_stages_history;
create policy case_history_select on public.case_stages_history
  for select using (public.case_has_access(case_id, 'view'));
drop policy if exists case_history_insert on public.case_stages_history;
create policy case_history_insert on public.case_stages_history
  for insert with check (public.case_has_access(case_id, 'edit'));
-- (no UPDATE/DELETE policies — append-only, mirrored by the trigger)

-- Revoke default client write paths; the backend service role bypasses RLS.
revoke all on public.companies from anon, authenticated;
revoke all on public.profiles from anon;
revoke all on public.user_roles from anon;
revoke all on public.business_units from anon;
revoke all on public.user_business_units from anon;
revoke all on public.invitations from anon;
revoke all on public.cases from anon;
revoke all on public.case_members from anon;
revoke all on public.case_stages_history from anon;
