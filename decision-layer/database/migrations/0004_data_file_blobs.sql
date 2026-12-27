-- =============================================================================
-- Decision Layer — re-architecture: preserve original bytes in the database
-- =============================================================================
-- Phase 3 originally wrote preserved original bytes to a filesystem path
-- (backend/data/uploads/...). A serverless/serverless-adjacent host cannot
-- persist files on disk, so the original bytes are now stored in a side
-- table. The app never writes to the filesystem on this path, so the behavior
-- is identical across dev (SQLite) and production (Postgres).
--
-- Posture matches the rest of the schema: the bytes are preserved on write and
-- never mutated; every read verifies the recorded hash.
-- =============================================================================

create table if not exists public.data_file_blobs (
  file_id    uuid primary key references public.data_files (id) on delete cascade,
  sha256     text not null,
  bytes      bytea not null,
  created_at timestamptz not null default now()
);

alter table public.data_file_blobs enable row level security;

create policy data_file_blobs_read_company_members on public.data_file_blobs
  for select using (
    file_id in (
      select id from public.data_files
      where company_id in (select company_id from public.user_roles where user_id = auth.uid())
    )
  );
create policy data_file_blobs_write_admin_analyst on public.data_file_blobs
  for all using (
    file_id in (
      select id from public.data_files
      where company_id in (select company_id from public.user_roles where user_id = auth.uid() and role in ('admin','analyst'))
    )
  );
