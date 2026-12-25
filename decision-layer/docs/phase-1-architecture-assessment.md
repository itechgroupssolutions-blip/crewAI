# Decision Layer — Phase 1 Architecture Assessment & Implementation Plan

**Date:** 2026-12-25 · **Phase:** 1 — Architecture and foundation · **Applies to:** branch `arena/bd41426a-crewai`

This document satisfies Phase 1 step 2 of the build spec: *"Produce an architecture assessment and implementation plan. Build the foundation. Test the foundation and document the results."*

---

## 1. What is in the repository today

The checkout is **CrewAI** — an open-source Python framework for multi-agent systems (not a product). It provides:

| Component | Where | What it gives Decision Layer |
|---|---|---|
| `crewai` core (`lib/crewai/src/crewai`) | `agents/`, `crews/`, `crew.py` | Role-playing agents, sequential/hierarchical Crews |
| `crewai.flow` (`lib/crewai/src/crewai/flow`) | `dsl.py`, `runtime.py`, `persistence.py` | Event-driven, stateful, checkpoint-able orchestration — the right engine for the orchestrator (Phase 2) |
| Shared memory (`crewai.memory`) | `storage/`, `recall_flow.py` | Phase 2 shared-intelligence/memory layer |
| `crewai` CLI/devtools | `lib/cli`, `lib/devtools` | Framework tooling (untouched) |
| Docs/tests | `docs/`, `conftest.py` | Reference |

What is **missing** (and is the product): any authentication, company isolation, roles, cases, financial engines, agents, reports, dashboards. CrewAI is the **engine**, not the product.

## 2. Target architecture (baseline from the spec)

```
┌─ decision-layer/frontend  Next.js 15 · React · TypeScript · Tailwind CSS
│    Public homepage (no auth nav) → sign-in/up → /app/* authenticated shell
│    Supabase JS client (email/password) — public anon key only
├─ decision-layer/backend   Python 3.11+ · FastAPI · SQLAlchemy 2 · Pydantic v2
│    Verified Supabase JWT (via /auth/v1/user) → authorization + company isolation
│    Owns every write; frontend never touches the database directly
├─ decision-layer/database  PostgreSQL (Supabase) · RLS + append-only ledger triggers
│    Private storage (Phase 3) · migrations in decision-layer/database/migrations/
└─ CrewAI framework (this repo) — agent engine from Phase 2 onward
     Orchestrator + specialist agents = Crews/Flows with checkpointing;
     not decorative UI cards.
```

Auth is **Supabase Auth** (email/password, signup enabled in the project we provisioned). The frontend talks to Supabase Auth directly; **all data flows through the FastAPI backend**, which re-checks identity, roles and company isolation on every request (defense-in-depth behind RLS).

Key design decisions:

- **One database project** (`decision-layer`, Supabase `eu-west-1`, Postgres 17), RLS enabled. Backend writes with the service role (server-side only), so authz is enforced in code + enforced again by RLS. Never ship the service key to the frontend.
- **SQLite-compatible SQLAlchemy models** for the app and tests; the canonical schema is the SQL migration in `database/migrations/` applied to Supabase.
- **Cases** are the unit of work (`Draft → Data Ready → Findings → Action Proposed → Approval → In Progress → Money Received → Closed`), recorded in append-only `case_stages_history`.
- **Separation of duties** (proposer ≠ approver ≠ receipt) is enforced in Phase 6; the schema and stage machine are built in Phase 1 so that can be layered on without schema churn.
- **No sample-data fabrication**: the frontend shows live API state and empty states, never invented numbers.

## 3. Phase 1 scope (this document)

- ✅ Repository/infrastructure assessment (this doc)
- ✅ Database foundation: `companies`, `profiles`, `user_roles`, `business_units`, `user_business_units`, `invitations`, `cases`, `case_members`, `case_stages_history` — with FK constraints, indexes, RLS, append-only history + trigger guard
- ✅ Authentication: Supabase email/password; `/api/me`; company selection; invitation flow (7-day single-use tokens, work once)
- ✅ Company isolation + roles (`admin`, `analyst`, `executive`, `department_user`) and case access levels (`view`, `comment`, `edit`, `approve`) enforced server-side
- ✅ Public homepage (no auth nav) + sign-in/sign-up + authenticated shell with all navigation routes (Phase-gated badges; real Overview, Cases, Case detail, Team)
- ✅ Design tokens (CSS variables + Tailwind) shared across pages
- ✅ Backend tests (auth, isolation, roles, cases, invitations, append-only history) and a clean frontend production build
- ❌ Sync nothing to third parties (no deploys, no tickets) — that comes later

## 4. Implementation plan (Phase 1)

1. `database/migrations/0001_foundation.sql` → apply via Supabase migration tool → verify tables/RLS.
2. Backend: FastAPI app (`decision-layer/backend/app/`) with config, db, models, schemas, security, api routers, services.
3. Backend tests (pytest + SQLite): `test_auth.py`, `test_companies.py`, `test_cases.py`, `test_invitations.py`, `test_isolation.py`.
4. Frontend: Next.js app (`decision-layer/frontend/`) — homepage, auth pages, authenticated shell (Overview/Cases/Team), design tokens, API client.
5. Tooling: `.env.example` files, README, phase report.
6. `npm run build` for frontend; `pytest` for backend; document results honestly.

## 5. Explicit non-goals for Phase 1

Agents/orchestration (Phase 2), ingestion (Phase 3), financial engines (Phase 4), verification/risk (Phase 5), decisions/ledger (Phase 6), KPI dashboards/reports (Phase 7), security hardening/prod sizing (Phase 8). **Do not skip ahead.**

## 6. Deferred by design

- Business-unit API and invitation token email delivery (tokens returned/displayed to admins in Phase 1; no email provider is configured — this is documented, not hidden).
- `case_stages_history` triggers + `case_members` are enforced by RLS and backend code; append-only semantics also guarded by a BEFORE UPDATE/DELETE trigger in the migration.
- MFA/session policies: Supabase project defaults (refresh-token rotation on, 1h JWT); harden in Phase 8.
