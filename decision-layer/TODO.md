# TODO — Decision Layer production readiness

Scope: make Decision Layer enterprise-grade for its targeted companies (telecom,
utilities, tech services, vehicles & equipment, banking & insurance, oil & gas,
healthcare, logistics, retail, construction, government) and their users
(admin, analyst, member). Work is tracked here; update checkboxes as items land.

Principles (from the build spec): deterministic engines, no LLM-decided math,
AI proposes / people approve, data preserved, no fabricated data, company
isolation by default, evidence-backed decisions.

## A. Security & user protection
- [ ] Security headers middleware on the backend (HSTS, CSP-ish stance, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy; no server header)
- [ ] Request-ID propagation (`X-Request-ID`) + structured JSON logging without secret leakage
- [ ] Fail-closed error envelope: global exception handler + consistent 4xx/5xx bodies, no tracebacks to clients
- [ ] Rate limiting (in-memory token bucket) on auth-sensitive and expensive endpoints — documented as per-instance; distributed limiting noted as a follow-up (Upstash/Redis)
- [ ] Frontend security headers via `next.config.mjs` (strict CSP, frame-ancestors, nosniff, Referrer-Policy, Permissions-Policy)
- [ ] Dependency audit: `pip-audit` on backend, `npm audit` on frontend — record results, fix or document honestly
- [ ] Verify: no secrets in the repo (`.env*` ignored, no keys in logs), full suite + frontend build green
- [ ] Confirm RLS + backend isolation tests still pass after changes

## B. Enterprise-grade backend
- [ ] Liveness + readiness probes (`/healthz` + `/readyz` with DB ping)
- [ ] Structured error/log envelope reused everywhere
- [ ] Pagination helpers for list endpoints (bounded pages, backward-compatible)
- [ ] Alembic: keep raw-SQL migrations as canonical (document; no migration framework churn)

## C. External data sources
Design: a pluggable connector framework (`app/services/connectors/`). Adapters
are validated, sized-limited and time-bounded; company-scoped; evidence-preserving.
- [ ] Connector protocol + registry + config validation (`external_data_sources` concept, defaults: files)
- [ ] `file_csv` / `file_xlsx` adapters (reuse existing ingest — byte-for-byte, size cap)
- [ ] `http_rest` adapter (REST API: URL allowlist, method/header/timeout/size limits, never returns error bodies with secrets, never retries blindly)
- [ ] `postgres` adapter (external read-only Postgres/Supabase-style connection via DSN, bounded rows) — tested in-sandbox with SQLite-backed fixture engine
- [ ] `/api/connectors` backed endpoints: list adapters, test a dry-run connection
- [ ] Tests for all adapters + security properties
- [ ] Documented honestly: vendor-specific connectors (SAP, Oracle, banking/ERP feeds, SFTP, object storage) are gated on credentials and are NOT shipped

## D. Frontend enterprise readiness
- [ ] Security headers (see A) — backend + frontend
- [ ] Company-scoped nav for targeted roles (admin/analyst/member) — exists; keep honest-gated (no fake pages)
- [ ] Typecheck + production build green

## E. Ops & docs
- [ ] `docs/deployment.md` refreshed (backend + frontend URLs, env contracts, probes)
- [ ] `docs/security.md` — threat model, controls, secrets policy, RLS, isolation
- [ ] `docs/external-data-sources.md` — supported adapters, setup, limits, NOT-included vendor connectors
- [ ] Deploy to Vercel again (backend+frontend) and smoke-test from the user's browser session (sandbox cannot reach SSO-protected URLs)
- [ ] Update README status

## Open-source options (required / already in stack)
- Backend: FastAPI (open source), SQLAlchemy 2, Pydantic v2, psycopg2/libpq, openpyxl, httpx
- Frontend: Next.js, React, TypeScript, Tailwind CSS, @supabase/ssr + supabase-js
- Auth/DB: Supabase (Auth + Postgres + bundled RLS) — open Postgres, open source toolchain
- Observability/ops candidates (not yet required): OpenTelemetry SDK (traces/metrics), Sentry (open-source error tracking), UptimeRobot/Better Uptime (status checks), GitHub Actions (CI), Ruff + pytest (already in use)
- SSO/SAML for enterprises (Phase 2+): Supabase SSO/SAML (enterprise tier) or Keycloak (open source) — NOT shipped yet, see docs
- Rate limiting/caching (future): Redis/Upstash (self-hosted or managed) — documented, not in use

## NOT done (explicit)
- Real vendor connectors without credentials (SAP/Oracle/banking/SFTP/object-storage) — architecture only
- Email delivery of invitations — needs a provider (Resend/SendGrid/SMTP); out of scope
- Distribution-grade rate limiting / background job queues (Celery/Arq) — deferred to the deploy-adjacent phase
- LLM-backed agents for data intelligence — deterministic only (per spec)
