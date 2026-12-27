-- =============================================================================
-- Decision Layer — Phase 3: data intelligence schema
-- Target: Supabase / Postgres 17. Backend tests use the same model definitions
-- against SQLite.
--
-- Four new tables, all company-scoped:
--   data_sources      — logical groups of a company's files (optional)
--   data_files        — original bytes preserved + parsed/profiled metadata
--   data_rows         — capped, derived row sample per file (never mutated)
--   data_cleaning_log — append-only transformation log (no UPDATE/DELETE)
--
-- Invariants (enforced in the application layer):
--   * Original bytes are preserved byte-for-byte and never mutated.
--   * Every cleaning transformation is recorded in the append-only log.
--   * The cleaning log is never updated or deleted.
-- =============================================================================

create table if not exists public.data_sources (
  id          uuid primary key default gen_random_uuid(),
  company_id  uuid not null references public.companies (id) on delete cascade,
  name        text not null check (length(trim(name)) > 0),
  description text not null default '',
  created_by  uuid not null references auth.users (id) on delete cascade,
  created_at  timestamptz not null default now()
);

create index if not exists ix_data_sources_company on public.data_sources (company_id);

create table if not exists public.data_files (
  id               uuid primary key default gen_random_uuid(),
  company_id       uuid not null references public.companies (id) on delete cascade,
  source_id        uuid references public.data_sources (id) on delete set null,
  original_name    text not null,
  content_type     text not null default '',
  file_format      text not null,
  size_bytes       int  not null,
  sha256           text not null,
  status           text not null default 'uploaded',
  row_count        int,
  rows_stored      int  not null default 0,
  rows_truncated   boolean not null default false,
  column_count     int,
  quality_score    float8,
  quality_status   text,
  profile_json     text,
  quality_json     text,
  proposal_json    text,
  cleaned_row_count int,
  error            text,
  created_by       uuid not null references auth.users (id) on delete cascade,
  created_at       timestamptz not null default now()
);

create index if not exists ix_data_files_company on public.data_files (company_id);
create index if not exists ix_data_files_company_created on public.data_files (company_id, created_at desc);
create index if not exists ix_data_files_source on public.data_files (source_id);
create index if not exists ix_data_files_status on public.data_files (company_id, status);

create table if not exists public.data_rows (
  id           uuid primary key default gen_random_uuid(),
  file_id      uuid not null references public.data_files (id) on delete cascade,
  row_index    int  not null,
  cells_json   text not null default '[]',
  created_at   timestamptz not null default now()
);

create unique index if not exists uq_data_rows_file_index on public.data_rows (file_id, row_index);
create index if not exists ix_data_rows_file on public.data_rows (file_id);

create table if not exists public.data_cleaning_log (
  id           uuid primary key default gen_random_uuid(),
  company_id   uuid not null references public.companies (id) on delete cascade,
  file_id      uuid not null references public.data_files (id) on delete cascade,
  seq          int  not null,
  action       text not null,
  column_name  text,
  detail_json  text,
  reversible   boolean not null default true,
  created_by   uuid not null references auth.users (id) on delete cascade,
  created_at   timestamptz not null default now()
);

create unique index if not exists uq_data_cleaning_log_file_seq
  on public.data_cleaning_log (file_id, seq);
create index if not exists ix_data_cleaning_log_company on public.data_cleaning_log (company_id);

-- RLS: company-scoped, admin/analyst can manage; members may read.
alter table public.data_sources      enable row level security;
alter table public.data_files        enable row level security;
alter table public.data_rows         enable row level security;
alter table public.data_cleaning_log enable row level security;

create policy "data_sources_read_company_members" on public.data_sources
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "data_sources_write_admin_analyst" on public.data_sources
  for all using (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));

create policy "data_files_read_company_members" on public.data_files
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "data_files_write_admin_analyst" on public.data_files
  for all using (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));

create policy "data_rows_read_company_members" on public.data_rows
  for select using (
    file_id in (select id from public.data_files where company_id in (
      select company_id from public.user_roles where user_id = auth.uid()
    ))
  );

create policy "data_cleaning_log_read_company_members" on public.data_cleaning_log
  for select using (company_id in (select company_id from public.user_roles where user_id = auth.uid()));
create policy "data_cleaning_log_insert_admin_analyst" on public.data_cleaning_log
  for insert with check (company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst')));
