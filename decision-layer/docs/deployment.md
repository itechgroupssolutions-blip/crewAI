# Production deployment — Decision Layer (2026-12-25)

## Live surfaces

| Surface | Project | Deployment | URL |
|---|---|---|---|
| Frontend | `decision-layer-frontend` (`prj_B52fnpbFdspRQEimeKVngSgkj4Hq`) | `dpl_EPrpGZ2ZgwFK5RGn8Us7j9zyzC5B` (READY/PROMOTED) | https://decision-layer-frontend.vercel.app |
| Backend | `decision-layer-backend` (`prj_xrOpUoJQ7DclyrlMqgadZe5iYuhY`) | `dpl_JBDwxxcNB9PSwUvYWczT2cbJWbV8` (READY/PROMOTED, fastapi) | https://decision-layer-backend.vercel.app |

Both deploy from branch `arena/bd41426a-crewai` (production target). Both are on the
"Silicone" team (`team_4ka7cqCemdbnrnTApSDCZkWv`).

## Backend runtime env (production)

- `DATABASE_URL` — Supabase Postgres (host `db.vfyrqvwvhekrnfgfukdw.supabase.co`), stored as
  a sensitive Vercel secret. Full value deliberately NOT committed to this repo.
- `AUTH_MODE=supabase` — backend verifies Supabase access tokens by calling
  Supabase Auth (`/auth/v1/user`); the anon key is never persisted anywhere in the repo.
- `SUPABASE_URL=https://vfyrqvwvhekrnfgfukdw.supabase.co`
- `SUPABASE_ANON_KEY` — the publishable (public) Supabase key
- `CORS_ORIGINS=https://decision-layer-frontend.vercel.app`

## Frontend runtime env (production)

- `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`
- `NEXT_PUBLIC_API_URL=https://decision-layer-backend.vercel.app`

## Database (production Supabase project `vfyrqvwvhekrnfgfukdw`, eu-west-1)

Migrations applied (project-managed): `0001_foundation` (baseline), `0002_agent_infrastructure`,
`0003_data_intelligence`, `0004_data_file_blobs` (applied 2026-12-25, verified via
`pg_tables` + `pg_policies`). RLS is enabled on all tables; 36 phase-2/3 policies + 2
data_file_blobs policies.

## Notes

- Backend is serverless: original file bytes live in the database (`data_file_blobs`),
  never the filesystem, so the deploy works on Vercel's read-only function filesystem.
  Every read is SHA-256 hash-verified; cleaning is reversible and traceable.
- The Vercel deployment is SSO-protected (all_except_custom_domains), like the frontend —
  verify in a browser signed into Vercel. The sandbox cannot reach these URLs.
- `backend/data/decision_layer.db` (dev) is local-only, gitignored, untouched.
