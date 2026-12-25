# Decision Layer — Phase 1 Report

**Phase:** 1 — Architecture and foundation
**Date:** 2026-12-25
**Branch:** `arena/bd41426a-crewai`
**Status:** COMPLETE — waiting for authorisation before Phase 2.

---

## What was built

### Database (Supabase project `decision-layer`, `eu-west-1`, Postgres 17)

- Migration `0001_foundation.sql` applied and verified.
- 9 tables with FK constraints, indexes and RLS policies:
  - `companies` (+ unique slug)
  - `profiles` (1:1 with `auth.users`)
  - `user_roles` (company-scoped: admin / analyst / executive / department_user)
  - `business_units` + `user_business_units` (schema only — API in a later phase)
  - `invitations` (single-use, 7-day expiring; raw tokens never stored)
  - `cases` (Draft → Data Ready → Findings → Action Proposed → Approval → In Progress → Money Received → Closed)
  - `case_members` (access levels: view / comment / edit / approve)
  - `case_stages_history` (append-only — BEFORE UPDATE/DELETE trigger + no UPDATE/DELETE policies)
- 26 RLS policies + helpers (`is_company_member`, `company_role`, `case_access_level`, `case_has_access`, `is_same_company_member`, `business_unit_company_id`, `case_company_id`).
- Backend service role bypasses RLS — authorization is enforced in the backend code (`app/api/deps.py`), RLS is a second guardrail.

### Backend (`decision-layer/backend/`)

FastAPI + SQLAlchemy 2 + Pydantic v2. Verified by 40 tests (SQLite) + HTTP smoke test through the frontend proxy.

- JWT verification: Supabase mode (`GET /auth/v1/user` with the publishable anon key — no JWT secret shipped) or local test mode (offline dev/tests only, env-gated).
- Company isolation enforced server-side: every company-scoped query checks membership; non-members get a 404, not a leak.
- Company lifecycle: create (creator becomes admin), list, get, update, summary.
- Invitations: admin creates (raw token returned once), single-use redeem with email match, 7-day expiry (configurable), list.
- Cases: create (admin/analyst only), list (visibility-scoped), get, patch (edit access), stage transitions (forward-only, append-only history), members (add/remove with last-edit-member protection, cross-company adds blocked), history.
- Team: list members, admin role changes (cannot demote the last admin).
- Overview: company-level counts + recent audit trail.
- `/api/health` + `/healthz`.

### Frontend (`decision-layer/frontend/`)

Next.js 15 + React 19 + TypeScript + Tailwind CSS + `@supabase/ssr`. Clean production build (`npm run build` — 11 routes) and TypeScript (`npm run typecheck` — 0 errors).

- Public homepage: value proposition, how it works, illustrative case lifecycle (labeled as illustrative), trust/security, CTAs — no authenticated navigation (per the spec).
- Sign-in / sign-up: Supabase email/password via `@supabase/ssr` (browser), clear error states, redirect honoring `?next=`, email-confirmation state.
- Authenticated shell: sidebar with all 13 nav items (Overview and Cases are Live; Intelligence Centre / Investigations / Financial Analysis / Risk & Forecasts / Decisions / Reports / Agent Operations / Workflow / Decision Ledger carry phase badges — shown as informational, not as broken links). TopBar with sign-out.
- Overview page: stat cards, stage distribution, recent audit trail, create-company form (empty state).
- Cases page: filters (stage chip), list, create page, detail page (stage transitions with note, edit, members add/remove with role-aware UI, append-only audit trail).
- Team page: members + admin role control.
- Settings page: company profile + admin-only rename (guarded).
- Design tokens: CSS custom properties + Tailwind (navy/teal/gold/cream palette, system font stack, focus-ring accessibility).
- 11 pages prerendered cleanly in the production build.

### Tooling / repo

- `app/api` routers are separated per concern; `app/api/deps.py` holds the isolation and authorization logic so it is reused by every route.
- `docs/phase-1-architecture-assessment.md` — repository and target-architecture assessment + Phase 1 implementation plan.
- Root `.gitignore`: added one targeted negation (`decision-layer/backend/app/db/`) so the backend's application models are never silently ignored by the repo's existing `db/` rule. See `.gitignore` diff.
- Backend `.env.example` + `.gitignore`; frontend `.env.example` + `.gitignore`. `.env.local` holds the real public publishable key and is never committed.

## Tests executed and results

| Check | Result |
|---|---|
| `python -m pytest tests/ -q` (backend, 40 tests) | **40/40 PASS** in 1.5s |
| `python3 -m ruff check app tests --select F` | **clean** |
| `npm run typecheck` (frontend) | **clean** |
| `npm run build` (frontend) | **11 routes compiled and prerendered** |
| Live stack smoke test (uvicorn on :8471 + Next dev on :3000, through the /api proxy) | **PASS** — company creation, case creation, stage transition with history, overview/members/isolation all verified over HTTP |
| Supabase migration applied + verified (tables, RLS, policies, trigger) | **PASS** — 9 tables, 26 policies, 1 append-only trigger (UPDATE + DELETE events) |

## Known limitations

- **Supabase Auth is verified through the Auth API at request time** — from this sandbox, `supabase.co` is not reachable (outbound only to github/pypi/npm), so live sign-in flows against the real project could not be exercised here. Authentication logic is covered by 40 backend tests in the test-JWT mode, and the UI builds and runs; the browser sign-in flow against the live project is NOT TESTED here and must be verified in deployment.
- **Invitation tokens are not delivered by email** (no mail provider in this environment). The admin receives the raw token once at creation and shares it out of band; that is deliberate Phase 1 behavior, not a hidden placeholder.
- **Local preview backend** (`decision-layer/backend/data/`) is SQLite in `AUTH_MODE=test`; this exists purely for local demo/dev. Production requires `AUTH_MODE=supabase` + Postgres (see README).
- **Runbook for production** (env vars, migration tooling, `.env.local` values) is documented in `README.md` but not automatically deployable from this session — no deploy was performed (no request, and deployment is Phase 8).
- Remaining npm audit finding: `postcss` transitive via Next.js (build-time only; no runtime impact on the app). Upgrading to the fixed Next.js major is a breaking change deferred to a dedicated upgrade phase — do not force-upgrade in Phase 1.
- The `business_units` schema exists but the UI/API for it is intentionally deferred (Phase 3/5).

## Outstanding defects

- None found in the Phase 1 scope.
- Noted but not fixed (by design): `npm audit` findings in the build toolchain (see above).

## Next implementation phase

**Phase 2 — Agent infrastructure**: central orchestrator + agent registry, structured task contracts, dependencies/parallel execution, retries/recovery, shared memory, permission-controlled tools (against CrewAI, the framework in this repository). Explicitly **not started** — awaiting your authorisation.

---

## Required Phase 1 output (spec checklist)

- ✅ What was built — see above.
- ✅ Architecture changes — see `docs/phase-1-architecture-assessment.md`.
- ✅ Agents implemented — **none** (Phase 1 is foundation; agents begin in Phase 2 by design).
- ✅ Services implemented — deterministic case stage machine, invitation token hashing, JWT verification, company-isolation checks.
- ✅ Database changes — 9 tables, 26 RLS policies, append-only trigger, indexes.
- ✅ Tests executed and results — 40/40 PASS + frontend typecheck/build + HTTP smoke.
- ✅ Known limitations — see above.
- ✅ Outstanding defects — none in scope.
- ✅ Next implementation phase — Phase 2 (awaiting authorisation).
