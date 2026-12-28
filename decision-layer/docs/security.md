# Security — Decision Layer

Decision Layer is an enterprise multi-tenant application for financial intelligence. This document is the threat
model and the controls that exist today. It is reviewed alongside code changes, not once.

## Threat model summary

| Threat | Control |
|---|---|
| Cross-tenant data leak | Backend company isolation (`get_company_context`, `case_visible_to`) + Postgres RLS as second layer. 37 policies, all tables RLS-enabled. |
| Identity spoofing | Supabase Auth (email/password, OIDC-ready). Backend re-verifies every request via Supabase Auth `/auth/v1/user` — the JWT secret is never shipped to the frontend or backend. `AUTH_MODE=supabase` fails fast if `SUPABASE_URL`/`SUPABASE_ANON_KEY` are missing. |
| Privilege escalation | Roles: `admin` → full company; `analyst` → analysis/cleaning; `member` → read-only. Enforced in the backend AND RLS; company_id never trusted from the client. |
| Data integrity | Original uploaded files are immutable: preserved byte-for-byte in the database (`data_file_blobs`), SHA-256-verified on every read. Cleaning produces a derived CSV, never mutates the source. Append-only `data_cleaning_log`, `agent_events`, `case_stages_history`. |
| Secrets in the repo | None: `.env*` and `data/` are gitignored. Secrets live in the environment (Vercel env vars: `DATABASE_URL` as `sensitive`, publishable `SUPABASE_ANON_KEY` as `plain` — by design). No service-role key anywhere. Invitation tokens are stored only as SHA-256 hashes. |
| Network | HTTPS in production (Vercel) + HSTS, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, restrictive `Permissions-Policy`, `frame-ancestors 'none'` from the backend and the frontend; CSP on the frontend (`default-src 'self'`, `connect-src 'self' https://*.supabase.co <api-origin>`). |
| DoS / rate abuse | Sliding-window in-memory rate limiter: file uploads 10/min/company, invitation create 20/min/company, invitation accept 20/min/user, connector dry-runs 5/min/company. **Honest limitation:** per-process — on a horizontally scaled / serverless deployment, real distributed limiting needs Redis/Upstash (see TODO). |
| Untrusted uploads | Extension + 20 MB cap before parsing; content sniffing; strict UTF-8 (no guessed decoding); openpyxl read-only parsing; user filenames never used as paths (server-generated names); blob write + hash verification; 21 MB streaming cap. |
| External data sources | Connectors (see `docs/external-data-sources.md`): scheme allowlist (https by default), no embedded credentials, no blind redirect following, timeout + hard size cap, env-var references for tokens/DSNs, no secrets in logs (redacted), company-scoped, bounded dry-runs. |
| Error leakage | Global exception handler returns `{"detail": "Internal server error"}`; no tracebacks to clients; 422 validation bodies use field-level errors only; access logs use JSON structured lines with secrets redacted. |
| Logging/analytics tampering | Append-only ledgers + the foundation append-only trigger on `case_stages_history`. |

## What is NOT in place (honest, not hidden)

- **SSO/SAML** — not shipped. Supabase SSO (enterprise) or Keycloak (open source) is the right path; documented in TODO.
- **Distributed rate limiting / background queues** — deferred; needs Redis/Upstash + a worker.
- **Distributed tracing/observability** — structured JSON logs exist; OpenTelemetry tracing/metrics are not wired.
- **TLS termination verification, WAF** — Vercel edge terminates; a WAF/CDN ruleset is out of scope here.
- **Formal pen-test/audit** — not done; that requires an external review.

## Secrets policy

- Production `DATABASE_URL`: stored as `sensitive` in Vercel; never in git, never in `.env` in git.
- Local dev: `.env` gitignored; `.env.example` documents the exact format.
- `backend/data/` (dev DB + preserved uploads) gitignored — never committed.
- Rotate passwords/secrets on any suspicion; verify production values via `list_env_vars` (never decrypt).

## Authentication flow (production)

Browser → Supabase Auth (email/password; signup/sign-in enabled) → browser keeps session (`@supabase/ssr` httpOnly cookies) → frontend attaches `Authorization: Bearer <access_token>` → backend calls Supabase Auth `/auth/v1/user` to verify → backend enforces role + company isolation → RLS as the second guardrail.
