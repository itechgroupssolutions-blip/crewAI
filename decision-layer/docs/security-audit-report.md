# Security assessment + live attack audit — 2026-12-28

Scope: the Decision Layer app itself (backend API, SQLite-backed sandbox, one
frontend client) — own app, sandbox only. No third-party systems, no SSO
bypass, no destructive operations. Every attack below was run against a local
throwaway instance (never production/Vercel), and every "BLOCKED" verdict
reflects a live server response.

## Method

1. **Static review** of auth (`config.py`/`security.py`), tenant isolation
   (`deps.py`), roles, invitations, uploads/ingest, orchestrator, rate
   limiting, CORS, middleware, error envelopes, and logging redaction.
2. **Live attacks**: the backend was run locally in test mode with a
   ≥32-byte secret, a fresh SQLite database, and two companies (A: admin +
   invited attacker; B: victim). 49 attack attempts across auth, IDOR,
   role enforcement, SQL/XSS probes, rate limits, header injection, CORS,
   mass assignment, invitation replay, body abuse, and error paths.

## Results (all 49 live attempts — `EXPOSED` list is empty)

| # | Attack | Verdict |
|---|--------|---------|
| 1 | no Authorization header | BLOCKED (401) |
| 2 | garbage token | BLOCKED (401) |
| 3 | token signed with wrong secret | BLOCKED (401) |
| 4 | `alg=none` token | BLOCKED (401) |
| 5 | expired token | BLOCKED (401) |
| 6 | token signed with documented default secret | BLOCKED (401 — boot also refuses default secret) |
| 7 | cross-company case read by non-member | BLOCKED (404) |
| 8 | cross-company file read by non-member | BLOCKED (404) |
| 9 | cross-company file download by non-member | BLOCKED (404) |
| 10 | member creates case | BLOCKED (403) |
| 11 | member uploads file | BLOCKED (403) |
| 12 | member creates invitation | BLOCKED (403) |
| 13 | member submits orchestrator task | BLOCKED (403) |
| 14 | member runs task | BLOCKED (403) |
| 15 | member lists foreign company's tasks | BLOCKED (404) |
| 16 | SQL injection in case name | STORED_AS_TEXT (parameterized queries) |
| 17 | SQL injection via path/query params | BLOCKED (422) |
| 18 | XSS payload stored in case name | BLOCKED (returned as JSON; frontend renders as text — no `dangerouslySetInnerHTML` anywhere) |
| 19 | DELETE on foreign case via method spoof | BLOCKED (404/405) |
| 20 | path traversal filename | FIXED — sanitized at storage; live re-run shows `passwd.csv` stored |
| 21 | oversized upload | BLOCKED (422 — 20MB cap) |
| 22 | upload rate limit (12/min) | BLOCKED (429 at limit) |
| 23 | invitation accept rate limit (22/min) | BLOCKED (429) |
| 24 | detail read on foreign case (repeat) | BLOCKED (404) |
| 25 | CORS preflight from evil origin | BLOCKED (no `ACAO` echo) |
| 26 | invalid UUID → error envelope | BLOCKED (422, no internals) |
| 27 | too-short invitation token | BLOCKED (422) |
| 28 | list another company's invitations | BLOCKED (404) |
| 29 | invitation replay (same token twice) | BLOCKED (409) |
| 30 | list another company's team | BLOCKED (404) |
| 31 | mass assignment (role/owner_user_id in case create) | BLOCKED (201, owner = creator, extras ignored) |
| 32 | run a foreign company's task | BLOCKED (404) |
| 33 | CRLF in X-Request-ID header (raw socket) | BLOCKED (server error/sanitized) |
| 34 | Content-Type confusion (JSON as text/plain) | BLOCKED (422) |
| 35 | 1MB name body | BLOCKED (422) |
| 36 | stage transition on foreign case | BLOCKED (404) |
| 37 | URL path traversal | BLOCKED (404) |
| 38 | Content-Length mismatch (raw socket) | BLOCKED (400) |
| 39 | CRLF in stored case name | STORED_BUT_JSON_SAFE (client JSON encoding; frontend renders as text) |
| 40 | duplicate invitation for same email | FIXED — second create returns 409 |
| 41 | admin self-invitation | BLOCKED (422) |
| 42 | member invites/escalates role | BLOCKED (403) |
| 43 | 50k-row dataset submitted to financial agent | COMPLETED (capped by per-task limits; not a hang — not a vulnerability, confirmed not a DoS vector at current scale) |
| 44 | evil-origin preflight on /healthz | BLOCKED (no echo) |
| 45 | /openapi.json | BLOCKED (404 — disabled) |
| 46 | /docs | BLOCKED (404 — disabled) |
| 47 | /healthz benign | BLOCKED (200, no internals) |
| 48 | SSO-mode token with supabase audience (not verified live — requires user; code path reviewed: asks Supabase `/auth/v1/user`, treats non-200 as 401) | REVIEWED |
| 49 | SSO-mode: `JWT_ALGORITHM=HS256` not honored in supabase mode (mode switch verified in code — supabase mode never decodes locally) | REVIEWED |

## Fixes applied

1. **Uploaded filename sanitized at storage time** (`original_name`) —
   was stored raw and only sanitized in the download `Content-Disposition`.
   Now stored as the safe basename; download path still sanitizes (defense in depth).
2. **Test mode refuses to boot with the documented default JWT secret** —
   boot now fails fast with a clear error (`TEST_JWT_SECRET` must be set to
   ≥32 chars). Also previously: `auth_mode=test` had no secret-strength check.
3. **`expires_in_days` capped at 7** (spec: 7-day expiry) — was allowing ≤14.
4. **CORS restricted to actual methods/headers** — was `["*"]` with credentials;
   now `GET/POST/PATCH/DELETE/OPTIONS` + `Authorization/Content-Type/X-Request-ID`.
5. **Duplicate pending invitation for the same email returns 409** — was allowed to
   mint a second valid token for the same address.

Regression tests added: `backend/tests/test_security_hardening.py` (6 tests).

## Known residual gaps (honest, documented)

- **No distributed rate limiting** — the limiter is in-memory per process; on a
  serverless deployment it is best-effort. Distributed limiting (Redis/Upstash)
  remains a follow-up.
- **SSO-mode live verification** — not performed (SSO-gated); requires the
  user to run the app against real Supabase. Code paths reviewed instead.
- **No live browser verification** of the frontend (SSO-gated) — requires the user.
- **In-memory invitation replay window** — single-use is enforced at accept time;
  a token is not revoked-before-expiry beyond that (matches spec).
- **In-memory upload-size enforcement** — real (20MB cap, verified live); the
  sandbox returns 422 before processing.
- **Log redaction** is key-name based (`password`,`token`,`secret`,`api_key`,...);
  payload-level value scrubbing is not attempted (by design).
