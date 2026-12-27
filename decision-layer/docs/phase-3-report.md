# Decision Layer — Phase 3 Report

**Phase:** 3 — Data intelligence
**Date:** 2026-12-25
**Branch:** `arena/bd41426a-crewai`
**Status:** BUILT AND VERIFIED — backend + frontend, 75/75 tests, live smoke through the preview proxy.

---

## What was built

### Backend (`backend/app/services/data_intelligence/` + `backend/app/api/data_intelligence.py`)

Read-only, deterministic ingestion and profiling of CSV/XLSX files. **The original file is never modified, never re-written, and is never re-serialized.**

- **Ingestion** (`ingest.py`): extension + 20 MB size validation, BOM-tolerant CSV parsing (strict UTF-8 — no guessing at bad bytes), openpyxl-based XLSX parsing (first worksheet with data, read-only), deterministic header sanitization/de-duplication (`name`, `name_2`, …), row normalization (ragged rows padded/truncated with a `ragged_rows` count), SHA-256 of the preserved original. `IngestError` for anything invalid — no crashes.
- **Profiling** (`analyze.py`): per-column profile — detected type (date/numeric/currency/text/empty, with formula-injection heuristics), missing count/%, unique count, invalid-date count, formula-like cell count, currency-symbol detection (mixed currencies flagged), sample values.
- **Quality assessment** (`analyze.py`): documented heuristic score (0–100) with explicit findings — empty rows, duplicate rows, missing values %, invalid dates, formula-injection risk, inconsistent currencies. Status: `ready` (≥85 with no findings) / `needs_cleaning` (≥60) / `not_ready`. Not a measurement — deterministic, reproducible.
- **Cleaning proposal** (`analyze.py`): `drop_empty_columns`, `strip_whitespace`, `dedupe_rows` (keep first occurrence), `drop_empty_rows`; formula-like cells are flagged for human review, never rewritten. The proposal is attached to the file record and is never applied silently.
- **Cleaning** (`clean.py`): the proposal is applied to the **preserved original bytes** (re-parsed authoritatively — never to a re-serialized view), producing a derived clean CSV. Every applied operation is recorded in the append-only `data_cleaning_log` (seq, action, detail, reversible). Original bytes are unchanged — verified by byte-level diff in the live smoke test.
- **API** (`/api/data`):

| Endpoint | Role |
| --- | --- |
| `POST /sources` | admin/analyst |
| `GET /sources` | members |
| `POST /files` (multipart) | admin/analyst |
| `GET /files` | members (filter by `source_id`, `status`) |
| `GET /files/{id}` | members — file + profile + quality + proposal + cleaning log + 50-row sample |
| `POST /files/{id}/apply-proposal` | admin/analyst (idempotent) |
| `GET /files/{id}/download?cleaned=false` | members — original bytes (immutable, sanitized filename) |
| `GET /files/{id}/download?cleaned=true` | members — derived clean CSV (only after cleaning) |
| `GET /overview` | members — totals, quality readiness breakdown, recent files |

### Storage & schema

`data_sources`, `data_files` (status: `uploaded → parsed → cleaned`; `failed`), `data_rows` (capped at 50,000 rows, never mutated), `data_cleaning_log` (append-only, unique `(file_id, seq)`). Original bytes preserved in `backend/data/uploads/<company_id>/<file_id>/<file_id>.<format>` (gitignored via `data/`), hash-verified on write. Dev path via `init_db()`; production path is **migration `database/migrations/0003_data_intelligence.sql`** (tables + RLS member-read / admin-analyst-write policies + append-only log index) — **not yet applied to any live database**.

Upload security: user filenames are never used as paths (server-generated names), sizes validated before parsing (20 MB cap), content types sanity-checked, and a naive streaming read cap (`21 MB + 2`) limits the worst-case memory per upload.

### Frontend (`frontend/app/app/data-intelligence/`)

New live nav item **Data Intelligence** (sidebar icon, title, `data-intelligence` nav label). The page shows:

- **Data health dashboard** — files, rows, avg quality score, ready/needs-cleaning/not-ready tiles, recent files.
- **Upload card** (admin/analyst) — file picker (CSV/XLSX) + optional source name + upload state; viewer-gated with a clear "requires admin or analyst" note.
- **Files list** — format, rows, column count, status badge, quality badge (score/readiness), inspect/apply-cleaning/download actions.
- **File detail** — quality report with findings, column profile table, cleaning proposal, transformation log (seq/action/detail/reversible), 10-row sample, 50k-row truncation note.

Downloads go through an authenticated `fetch` → blob → `a.download` flow (the API requires the Supabase Bearer token).

### Tests

`tests/test_data_intelligence.py` — 12 tests: CSV upload, XLSX upload (openpyxl-generated), invalid file rejection (empty, unsupported extension, corrupt XLSX), oversized file rejection, byte-for-byte preservation + download, company isolation, role enforcement (executive forbidden), cleaning → clean CSV download + append-only log, idempotent re-apply + original unchanged, sources create/list, overview shape, detail payload shape.

Full backend suite: **75 passed** (was 63; +12). Ruff clean. Frontend `typecheck` clean, `next build` clean (new `/app/data-intelligence` route).

---

## Not built / deferred

- **Legacy `.xls`** — rejected (unsupported by openpyxl; `xlrd` not installed). CSV + `.xlsx` only; the API rejects other extensions with a clear 422.
- **Cleaning semantics beyond the deterministic four** — no value-level scrubbing (trimming/casing/format normalization of dates, numeric standardization, date validation fixing) beyond the documented proposal; flagged columns (formula injection, mixed currencies) are reported, never silently rewritten.
- **Migration `0003_data_intelligence.sql` not applied** — needs production Supabase credentials (deploy still deferred).
- **Token-consumption/LLM monitoring** — deterministic executors do not call an LLM; not applicable.

## Verified evidence

- `python3 -m pytest tests/ -q` → **75 passed** (backend).
- Frontend: typecheck clean, production build clean with `/app/data-intelligence` route (5.63 kB).
- Live smoke through the preview backend (:8471) with a minted local test JWT: CSV upload → quality score + proposal → apply cleaning (3 → 2 rows, `strip_whitespace` + `dedupe_rows` in the log) → original bytes preserved (byte-for-byte `diff` clean) → overview counters exact; XLSX upload → 100/100 ready, profile columns detected; corrupt XLSX rejected with `422 "File is not a valid XLSX archive"`.

## Next steps

1. Apply migration `0003_data_intelligence.sql` when the backend deploys.
2. When LLM-backed data agents arrive, add token-consumption monitoring there.
