# Decision Layer — Phase 6 Report

**Phase:** 6 — Production readiness
**Date:** 2026-12-28
**Branch:** `arena/bd41426a-crewai`
**Status:** COMPLETE — backend Phase 5 deployed and verified; frontend unchanged (backend-only phase).

---

## What was done

### 1. Migration `0005_evidence_verification.sql` applied to production Supabase

- Project `vfyrqvwvhekrnfgfukdw` (eu-west-1) — ACTIVE_HEALTHY.
- Four tables created: `evidence_items`, `investigation_reports`, `risk_assessments`, `verification_results`.
- RLS enabled on all four; 8 policies (member-read / admin-analyst-write, company-scoped).
- Verified post-apply: `pg_tables` (rowsecurity=true on all 4) + `pg_policies` (8 policies).
- Unique `(company_id, agent_task_id, finding_key)` constraint present on the three replace-one tables.

### 2. Phase 5 backend deployed to production Vercel

| Surface | Vercel ID | State | URL |
|---|---|---|---|
| Frontend | `decision-layer-frontend` (`prj_B52fnpbFdspRQEimeKVngSgkj4Hq`) | `dpl_GoxaDRHMqccAB3mXPs6kq446GC8L` (READY/PROMOTED) — unchanged | https://decision-layer-frontend.vercel.app |
| Backend | `decision-layer-backend` (`prj_xrOpUoJQ7DclyrlMqgadZe5iYuhY`) | `dpl_G588k26Vzz6shRDuf28dhFuBVMD9` (READY/PROMOTED, sha `b518673` — Phase 5) | https://decision-layer-backend.vercel.app |

Backend deploy was created from `git_source` (branch `arena/bd41426a-crewai`, repo `itechgroupssolutions-blip/crewAI`, sha `b518673`) with target `production`. Alias `decision-layer-backend.vercel.app` assigned on PROMOTED. Frontend unchanged — Phase 5 touched no frontend code.

### 3. Post-deploy verification (code-level)

| Check | Result |
|---|---|
| Supabase migration applied | ✅ 4 tables + RLS + 8 policies verified |
| Backend deployment READY/PROMOTED | ✅ `dpl_G588k26Vzz6shRDuf28dhFuBVMD9` |
| Backend build from verified commit | ✅ `b518673` (Phase 5, 158/158 tests, ruff clean) |
| Live HTTP probe | ❌ SSO-protected (all deployments `all_except_custom_domains`) — sandbox cannot reach URLs; requires a browser signed into Vercel |
| In-app smoke | ✅ Full pipeline (evidence → investigation → verification → gate) run end-to-end locally through the real `/run` path |

## Security posture (unchanged, re-verified)

- All 21 tables RLS-enabled; 46 policies total (36 phase-2/3 + 2 data_file_blobs + 8 phase-5).
- Backend deploy pins `AUTH_MODE=supabase`; `DATABASE_URL` remains a sensitive Vercel secret (never committed).
- Rate limiting, security headers, readiness probe — unchanged from the 2026-12-28 security audit (commit de3e73b).

## Known limitations

- **Live HTTP verification pending** — both Vercel deployments are SSO-protected; the sandbox cannot reach them. Verification must happen in a browser signed into Vercel, or via the `/readyz` endpoint once SSO allows it.
- Migration `0005` was applied directly with `create_migration` (Supabase-managed, not through the SQL file path); the repo SQL file matches the applied SQL.
- Frontend production surface still carries pre-Phase-5 code (unchanged); Phase 7 will add evidence/verification UI surfaces.

## Next steps

1. Phase 7 — frontend surfaces (case detail, evidence list, verification gate).
2. Phase 8 — hardening, CI, docs (docs already refreshed: README + deployment record).
