# External data sources

Decision Layer connects to external systems through small, validated, bounded adapters in
`app/services/connectors/`. The file-upload flow (CSV/XLSX via `POST /api/data/files`) remains the primary
source; connectors cover external systems.

## Supported adapters (shipped, tested)

| Kind | Fetch | Notes |
|---|---|---|
| `http_rest` | `GET` (httpx, streaming, no redirect following) | https by default (`http` only with explicit `allow_insecure_http`); scheme validation; credential-free URLs; bearer token read from env ref; timeout, size cap; response re-parsed with the same strict CSV/XLSX validators as uploads. |
| `postgres` | `SELECT *` / `SELECT cols` (read-only, single query) | DSN read from env ref (`dsn_ref`) at fetch time — never stored; identifier-validated table/columns; row cap (≤ 1000); client-side parse via the same rules. SQLite fixture supported for tests. |

## Not shipped (honestly) — gated on vendor credentials + validation work

SAP / ERP exports · Oracle · banking/payment feeds (Plaid, Fiserv, etc.) · SFTP transfer · object storage
(S3/GCS/Azure) · general HTTP POST/PUT connectors (e.g. REST POST) — all require vendor-specific adapters,
credentials and legal review; out of scope for this release. The registry (`app/services/connectors/registry.py`)
is the intended place to add them.

## API

- `GET /api/connectors?company_id={id}` — list available adapters (members).
- `POST /api/connectors/{kind}/test?company_id={id}` — dry-run fetch for admins/analysts (5/min/company).
  Nothing is persisted; errors are returned as `{ok: false, detail}` without tracebacks.

## Security properties (all adapters)

- No credentials in `config`; bearer tokens/DSNs only from env variables named by the config.
- URLs never embed credentials; no redirects to arbitrary hosts; bounded timeouts and sizes.
- Companies are isolated; list/test are membership-gated; nothing is persisted.
- `config` is a bounded JSON object (≤ 4 KB); adapter-level knobs are validated (ints clamped, identifiers regex-matched).

## Example configs

http_rest:
```json
{ "url": "https://api.vendor.example.com/feed.csv",
  "bearer_token_env": "VENDOR_API_TOKEN",
  "timeout_seconds": 10,
  "max_bytes": 10485760 }
```

postgres:
```json
{ "dsn_ref": "EXTERNAL_ERP_DSN",
  "table": "invoices_export",
  "columns": ["id", "amount", "status"],
  "limit": 100 }
```
