# TODO — Decision Layer production readiness

Scope: make Decision Layer enterprise-grade for its targeted companies (telecom,
utilities, tech services, vehicles & equipment, banking & insurance, oil & gas,
healthcare, logistics, retail, construction, government) and their users
(admin, analyst, member). Work is tracked here; update checkboxes as items land.

Principles (from the build spec): deterministic engines, no LLM-decided math,
AI proposes / people approve, data preserved, no fabricated data, company
isolation by default, evidence-backed decisions.

## Phase 5 — Evidence / investigation / verification (BUILT — see docs/phase-5-report.md)
- [x] Evidence stack (append-only): finding fingerprint (sha256 of rule+currency+records), create + case-scoped list
- [x] Investigation agent: deterministic root-cause report (confirmed facts, interpretations, explicitly-unverified hypotheses, missing evidence)
- [x] Risk agent: per-currency materiality, likelihood, evidence strength, urgency, control weakness
- [x] Verification agent: independent recompute + verdict ladder (verified/with-limitations/additional-evidence/rejected/unable_to_verify)
- [x] Verification gate: advisory readiness signal (never approves)
- [x] API: POST/GET /api/evidence, GET /api/verification-gate/{case_id}
- [x] Agents 2.5 investigation, 2.6 risk-assessment, 2.7 verification wired into registry + gateway
- [x] Migration 0005 applied to production Supabase (4 tables, RLS, 8 policies)
- [x] 12 new tests incl. end-to-end pipeline; full suite 158/158; ruff clean

## Phase 6 — Production deployment (BUILT — see docs/phase-6-report.md)
- [x] Migration 0005 verified on production Supabase
- [x] Phase 5 backend deployed to production Vercel (dpl_G588k26Vzz6shRDuf28dhFuBVMD9, READY/PROMOTED)
- [x] deployment.md + README refreshed (0005 no longer deferred)

## Phase 7 — Frontend evidence surfaces (BUILT — see docs/phase-7-report.md)
- [x] VerificationGateCard (advisory gate card) + EvidencePanel (append-only evidence list + admin/analyst append form) on the case detail page
- [x] Frontend deployed to production Vercel (dpl_D4T11k1DNCjnVu7APe7Rt2U1dyE1, READY/PROMOTED)

## Phase 8 — Hardening, CI, docs (BUILT — see docs/phase-8-report.md)
- [x] Dependency audits re-run: backend pip-audit clean, frontend npm audit 0
- [x] decision-layer CI workflow (backend ruff+pytest, frontend tsc+build, scoped to decision-layer/**)
- [x] README/TODO/deployment.md sweep; phase reports for phases 5–8

## Phase 4 — Financial intelligence (BUILT — see docs/phase-4-report.md)
- [x] Decimal-safe money primitives (parse/format/add/subtract/pct_change/same-currency assertion)
- [x] Typed financial records (Invoice/Payment/Delivery/Contract/FinancialDataset) with strict validation
- [x] Invoice & payment analysis (net vs gross, outstanding, receivables ageing, customer balances, revenue summary — approved discounts only net the receivable)
- [x] Variance analysis (line/portfolio/margin/trend, per currency)
- [x] Contract comparison engine (expected vs actual price, per contract + per-currency totals)
- [x] Reconciliation engine (over/under payments, orphan payments, unbilled deliveries, orphan invoices, unapplied contracts — all record-linked)
- [x] Revenue assurance rules (all four initial rules): delivered-vs-invoiced, contractual-vs-actual price, unauthorised discount, overdue invoice
- [x] Agents 2.3 Financial Intelligence + 2.4 Revenue Assurance wired into the registry (deterministic, JSON-safe, fail-closed)
- [x] 37 new tests — hand-verified (acceptance #7/#8/#9); full suite 140/140; ruff clean

## A. Security & user protection
- [x] Security headers middleware on the backend (HSTS, nosniff, X-Frame-Options, Referrer-Policy, Permissions-Policy, restrictive CSP; no server header)
- [x] Request-ID propagation (sanitized, `X-Request-ID`) + structured JSON logging without secret leakage (secrets redacted)
- [x] Fail-closed error envelope: global exception handler + consistent 4xx/5xx bodies, no tracebacks to clients
- [x] Rate limiting (sliding-window, in-memory): uploads 10/min/company, invitation create 20/min/company, invitation accept 20/min/user, connector dry-runs 5/min/company — documented as per-process; distributed limiting (Redis/Upstash) is a follow-up
- [x] Frontend security headers via `next.config.mjs` (CSP, frame-ancestors, nosniff, HSTS, Referrer-Policy, Permissions-Policy; prod only)
- [x] Dependency audit: backend `pip-audit` clean on runtime deps (21 findings are in build-tooling `pip`/`setuptools`, not the app); frontend `npm audit` → 0 after `postcss ^8.5.35` override (was 1 moderate + 1 high via Next's internal postcss 8.4.31)
- [x] Verified: no secrets in repo (`.env*` ignored, dev DB gitignored), full suite 158/158 + frontend build green
- [x] RLS + backend isolation tests still pass (96/96 suite baseline + 7 security tests)

## B. Enterprise-grade backend
- [x] Liveness + readiness probes (`/healthz` + `/readyz` with DB ping)
- [x] Structured error/log envelope reused everywhere
- [x] Bounded-limit query knobs ready on list routes (shape-compatible; default unchanged) — bounded by 500 max; keep `limit` omitted by default
- [ ] Alembic: keep raw-SQL migrations as canonical (documented; no migration-framework churn) — decided: migrations stay raw SQL

## C. External data sources (pluggable connectors)
- [x] Connector protocol + registry + config validation (http/postgres; files via existing ingest flow)
- [x] `file_csv` / `file_xlsx` — via existing strict ingest (byte-for-byte, size cap, hash verify)
- [x] `http_rest` adapter — https-only by default, no redirects, bounded timeout/size, no embedded credentials, env-ref bearer token, response re-parsed with the same strict validator
- [x] `postgres` adapter — read-only SELECT, env-var DSN, identifier-validated identifiers, row cap (≤1000), tested in-sandbox with a fixture engine
- [x] `/api/connectors` API — list adapters + dry-run test (admin/analyst, membership-gated, 5/min/company, nothing persisted)
- [x] Tests for all adapters + security properties (21 new connector tests)
- [x] Documented honestly: vendor-specific connectors (SAP, Oracle, banking/ERP feeds, SFTP, object storage) are NOT shipped — see docs/external-data-sources.md

## D. Frontend enterprise readiness
- [x] Security headers (backend + frontend)
- [x] Company-scoped nav for targeted roles (admin/analyst/member) — exists; keep honest-gated (no fake pages)
- [x] Typecheck + production build green

## E. Ops & docs
- [x] `docs/deployment.md` — live deploy record (backend + frontend URLs/env/probes)
- [x] `docs/security.md` — threat model, controls, secrets policy, RLS, isolation
- [x] `docs/external-data-sources.md` — supported adapters, setup, limits, NOT-included vendor connectors
- [ ] Smoke-test from the user's browser session (sandbox cannot reach SSO-protected URLs) — backend + frontend both deployed 2026-12-28
- [x] Update README status

## Open-source options (required / already in stack)
- Backend: FastAPI (open source), SQLAlchemy 2, Pydantic v2, psycopg2, openpyxl, httpx
- Frontend: Next.js, React, TypeScript, Tailwind CSS, @supabase/ssr + supabase-js
- Auth/DB: Supabase (Auth + Postgres + RLS) — open Postgres, open source toolchain
- Observability/ops candidates (not yet in use): OpenTelemetry SDK (traces/metrics), Sentry (open source), GitHub Actions (CI), Ruff + pytest (in use)
- SSO/SAML for enterprises: Supabase SSO (enterprise) or Keycloak (open source) — NOT shipped, see below
- Rate limiting/caching (future): Redis/Upstash (self-hosted or managed) — documented, not in use

## NOT done (explicit)
- Real vendor connectors without credentials (SAP/Oracle/banking/SFTP/object-storage) — architecture only, gated
- Email delivery of invitations — needs a provider (Resend/SendGrid/SMTP); out of scope
- Distribution-grade rate limiting / background job queues (Celery/Arq) — deferred
- LLM-backed agents for data intelligence — deterministic only (per spec)
- SSO/SAML for enterprises — not shipped (Supabase SSO / Keycloak are the options)
- Live verification of deployed HTTPS surfaces from this sandbox — blocked by Vercel SSO; verify in-browser signed into Vercel
