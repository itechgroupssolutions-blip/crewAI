# Decision Layer

Enterprise financial-intelligence and decision-support platform.

**AI investigates and recommends. Code calculates. People approve.**

This document is the canonical entry point. See also:

- [`docs/phase-1-architecture-assessment.md`](docs/phase-1-architecture-assessment.md) — repository/infrastructure assessment and implementation plan
- [`docs/phase-1-report.md`](docs/phase-1-report.md) — Phase 1 build, test and verification report
- [`docs/phase-2-report.md`](docs/phase-2-report.md) — Phase 2 build, test and verification report
- [`docs/phase-3-report.md`](docs/phase-3-report.md) — Phase 3 build, test and verification report
- [`docs/phase-4-report.md`](docs/phase-4-report.md) — Phase 4 build, test and verification report
- [`docs/phase-5-report.md`](docs/phase-5-report.md) — Phase 5 build, test and verification report
- [`docs/phase-6-report.md`](docs/phase-6-report.md) — Phase 6 deployment and verification record
- [`docs/phase-7-report.md`](docs/phase-7-report.md) — Phase 7 frontend surfaces record

## Status

**Phases 1–8 — BUILT and verified (2026-12-28). Production deployment live (see docs/deployment.md).**

- Supabase project `decision-layer` provisioned (`eu-west-1`, PostgreSQL 17), RLS + append-only stage-history trigger applied and verified.
- FastAPI backend with JWT verification, company isolation, roles, invitations, the case workspace, a central agent orchestrator (task contracts, agent registry, permission-checked tool gateway, DAG scheduler with retries/timeouts/recovery, shared memory), a data-intelligence module (CSV/XLSX ingestion with byte-for-byte original preservation, profiling, quality assessment, deterministic cleaning proposal, append-only transformation log) **and** a pluggable external-source connector framework (`http_rest`, `postgres` — validated, bounded, credential-safe) — tested (**158 tests**) and smoke-verified.
- Next.js frontend: public homepage, sign-in/sign-up, authenticated shell (Overview, Cases, Agent Operations, Data Intelligence, Team, Settings), security headers, live build. Case detail page carries the evidence panel (append-only) + verification gate card (advisory).

**Security + ops (production):** security headers middleware, request-ID propagation, structured JSON logging with secret redaction, global error envelope, sliding-window rate limiting on expensive endpoints, `/readyz` readiness probe — see `docs/security.md`. Runtime dependency audit clean (backend); frontend npm audit at 0.

**Phase 4 (financial intelligence):** deterministic engines under `backend/app/services/financial/` (money, records, invoice/payment analysis, variance, contract comparison, reconciliation, revenue assurance rules, JSON-safe output) wired to agents 2.3 (Financial Intelligence) and 2.4 (Revenue Assurance). Every calculation is decimal-safe, per-currency, and independently hand-verified — see `docs/phase-4-report.md`.

**Phases 5–8 (2026-12-28):** evidence/investigation/verification agents (Phase 5), production deployment of backend + frontend (Phases 6/7), frontend evidence surfaces on the case detail page (Phase 7), hardening + CI (Phase 8). See docs/phase-5-report.md, docs/phase-6-report.md, docs/phase-7-report.md, docs/phase-8-report.md.

## Architecture

```
decision-layer/
  database/migrations/   canonical PostgreSQL schema (applied to Supabase)
  backend/               FastAPI · SQLAlchemy 2 · Pydantic v2
    app/api/             routers: auth, companies, invitations, cases, team, overview, orchestrator, data_intelligence, evidence
    app/db/              engine/session + SQLAlchemy models
    app/services/        deterministic case stage machine, invitation tokens, orchestrator, data_intelligence, financial, evidence/investigation/risk/verification (Phase 5)
    app/services/orchestrator/  task contracts, agent registry, tool gateway, scheduler
    app/services/financial/        deterministic money, records, invoices/payments, variance, contracts, reconciliation, revenue assurance rules
    app/security.py      JWT verification (Supabase Auth API, or local in tests)
    tests/               pytest suite (SQLite) — 158 tests
  frontend/              Next.js 15 · React 19 · TypeScript · Tailwind CSS
    app/                 public pages + /app authenticated shell
    components/          AuthGate, Sidebar, TopBar, CaseStageBadge, AgentReviewPanel, AgentStatusBadge, VerificationGateCard, EvidencePanel (Phase 7)
    lib/                 API client, Supabase browser client, session hook, context
```

The public homepage never loads the authenticated application's navigation. The
authenticated shell (`/app/*`) contains Overview, Cases (list / create / detail
with stage transitions, members, append-only audit trail), Team (roles) and
Settings. Navigation items for later phases are shown with phase badges — they
are deliberately not links to unimplemented pages.

## Setup

### Prerequisites

- Node 22+, Python 3.11+
- A Supabase project (provisioned automatically — ref `vfyrqvwvhekrnfgfukdw`)

### Backend

```bash
cd decision-layer/backend
cp .env.example .env          # then edit .env
pip install -e ".[test]"
python -m pytest tests/ -q    # 158 tests
uvicorn app.main:app --host 0.0.0.0 --port 8471
```

`.env` (gitignored) — minimum for local dev:

```bash
DATABASE_URL=sqlite:///./data/decision_layer.db
AUTH_MODE=test
TEST_JWT_SECRET=<local test secret>
CORS_ORIGINS=http://localhost:3000
```

**Production** (Supabase): set `DATABASE_URL=postgresql+psycopg2://postgres:<password>@db.<ref>.supabase.co:5432/postgres`, `AUTH_MODE=supabase`, `SUPABASE_URL=https://<ref>.supabase.co`, `SUPABASE_ANON_KEY=<publishable anon key>`, `CORS_ORIGINS=<your frontend origin>`.

The backend verifies Supabase JWTs by calling `GET {SUPABASE_URL}/auth/v1/user` with the publishable anon key — no JWT secret is shipped to the backend or the frontend.

### Frontend

```bash
cd decision-layer/frontend
cp .env.example .env.local    # then fill in the public values
npm install
npm run dev                   # http://localhost:3000
```

`.env.local` (gitignored) — public values:

```bash
NEXT_PUBLIC_SUPABASE_URL=https://<your-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<publishable anon key>   # safe for the browser
```

The dev server proxies `/api/*` to the backend on `127.0.0.1:8471` (see `next.config.mjs`). All API traffic is same-origin; the frontend never calls the backend through a hardcoded address. In production, set `NEXT_PUBLIC_API_URL` to the hosted backend origin or keep the same-origin rewrite to your API host.

### Database

The canonical schema lives in `database/migrations/` and is applied to Supabase with the project's migration tool:

- `0001_foundation.sql` — Phase 1: 9 tables, RLS policies, indexes, append-only trigger on `case_stages_history`.
- `0002_agent_infrastructure.sql` — Phase 2: `agent_tasks`, `agent_events` (append-only), `agent_memory` + RLS member-read policies. **Applied 2026-12-25** to production.
- `0003_data_intelligence.sql` — Phase 3: `data_sources`, `data_files`, `data_rows`, `data_cleaning_log` (append-only) + RLS member-read / admin-analyst-write policies. **Applied 2026-12-25** to production.
- `0004_data_file_blobs.sql` — Phase 4: `data_file_blobs` (original bytes stored in-DB, hash-verified). **Applied 2026-12-25** to production.
- `0005_evidence_verification.sql` — Phase 5: `evidence_items` (append-only), `investigation_reports`, `risk_assessments`, `verification_results` (replace-one-per-task-finding) + RLS member-read / admin-analyst-write policies. **Applied 2026-12-28** to production (verified: 4 tables, RLS, 8 policies).

After provisioning, verify with:

```sql
select tablename, rowsecurity from pg_tables where schemaname = 'public';
select policyname from pg_policies where schemaname = 'public';
```

## Auth model

- Email/password via Supabase Auth (signup and sign-in enabled in the project).
- The browser holds the session (httpOnly cookies via `@supabase/ssr`).
- The backend re-verifies every request and enforces role + case-level permissions on top of RLS. The user's `company_id` is never trusted from the client.
- A new signup gets a profile; creating a company makes the user the company admin (one role per company).
- Invitations: single-use, 7-day-expiry tokens, stored only as SHA-256 hashes, returned to the admin at creation. The invited user must sign in with the invited email to redeem. Email delivery of tokens is out of scope for Phase 1 (no mail provider configured) — the admin shares the token out of band.

## What is NOT in this phase

Phase 6+ (decision ledger, forecasts, reports, workflow automation). Every authenticated navigation item for those phases shows a phase badge in the shell rather than a fake page.

Shipped: deterministic financial engines (Phase 4), evidence/investigation/risk/verification agents + gate (Phase 5), production deployment of backend (Phase 6) and frontend (Phase 7), frontend evidence surfaces, and decision-layer CI (Phase 8).

Not shipped (honestly): vendor connectors (SAP/Oracle/ERP/banking/SFTP/object storage), invitation email delivery, SSO/SAML, distributed rate limiting, LLM-backed data agents. See TODO.md.

Not tested (labeled NOT TESTED per the spec): live SSO-protected HTTP verification of production URLs (browser sign-in required), real Supabase signup/signin flows in the deployed environment, mail delivery of invitation tokens, production database performance. See the Phase 1–7 reports for the exact lists.
