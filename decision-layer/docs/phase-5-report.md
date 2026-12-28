# Decision Layer — Phase 5 Report

**Phase:** 5 — Investigation, evidence, risk, verification
**Date:** 2026-12-28
**Branch:** `arena/bd41426a-crewai`
**Status:** BUILT AND VERIFIED — backend only, **158/158 tests**, ruff clean. Live verification pending browser sign-in (SSO-gated). Migration `0005_evidence_verification.sql` written, not yet applied (deferred deploy).

---

## What was built

### New tables (`backend/app/db/models.py`, migration `database/migrations/0005_evidence_verification.sql`)

| Table | Invariant |
|---|---|
| `evidence_items` | **Append-only** — corrections are new records, never rewrites. `finding_key` = deterministic fingerprint. |
| `investigation_reports` | One per (company, task, finding) — replace-one semantics; unique `(company_id, agent_task_id, finding_key)` |
| `risk_assessments` | One per (company, task, finding) — unique same triple |
| `verification_results` | One per (company, task, finding) — unique same triple |

### New services (`backend/app/services/`)

| Module | Responsibility |
|---|---|
| `evidence.py` | `finding_fingerprint` (sha256 of rule + currency + sorted record ids, [:32]), `create_evidence` (admin/analyst, append-only), `list_evidence` (case-scoped, filters `case_id`/`finding_key`/`category`, limit 100), `serialize_evidence`. `finding_key` is the deterministic join key between findings and evidence. |
| `investigation.py` | Deterministic, rule-specific root-cause report: confirmed facts (only what the finding states), supported interpretations (deterministic statements), unverified hypotheses (explicitly labelled unverified), missing information (what evidence is absent), root causes (rule-specific, record-linked). Status ∈ `insufficient_evidence` / `ready_for_review`. |
| `verification.py` | **Independent recomputation** — re-parses the dataset via the Phase 4 engines and re-runs the finding's rule from scratch (never trusts the finding's numbers). Verdict ladder: `critical fail → rejected`; `0 evidence → requires_additional_evidence`; `weak checks → verified_with_limitations`; `else → verified`; recompute failure → `unable_to_verify`. |
| `risk.py` | Deterministic risk factors: materiality (per-currency, never summed), likelihood (ageing-bucket based), evidence strength (grounded in the evidence list), urgency (days overdue / due date), control weakness (rule-specific), overall = worst of urgency + strength. No arbitrary thresholds. |
| `verification_gate.py` | `gate_for_case` / `gate_for_company` — advisory readiness signal: verified / with-limitations / additional-evidence / rejected / unable-to-verify / evidence-item counts. **Never approves anything.** |

### New agents (wired in `registry.py`, granted tools in `gateway.py`)

| Agent | Engine | Granted tools |
|---|---|---|
| **Investigation** (`investigation`) | investigation.py | `evidence.list` + `investigation.report` |
| **Risk-Assessment** (`risk-assessment`) | risk.py | `evidence.list` + `risk.assessment` |
| **Verification** (`verification`) | verification.py | `evidence.list` + `verification.result` |

All three replace the current record per (company, task, finding) and carry `created_by` = the real task creator.

### New API (`backend/app/api/evidence.py`, mounted in `main.py`)

| Route | Auth | Effect |
|---|---|---|
| `POST /api/evidence` | admin/analyst | Append evidence (201) |
| `GET /api/evidence` | member | List evidence for a case (case isolation: cross-case reads → 404) |
| `GET /api/verification-gate/{case_id}` | member | Gate for a case (same isolation) |

### Tests (`backend/tests/test_evidence_verification.py` — 12 tests)

- Case-bound agent runs (investigation / risk / verification / gate) — contract-level `case_id` binding
- Append + list evidence (201/200, case + finding-key filters)
- Investigation: insufficient evidence without evidence; evidence → ready-for-review; links to records
- Verification: catches a deliberately wrong finding (amount mismatch → `rejected`); without evidence → `requires_additional_evidence`; with evidence + correct finding → `verified`; contract-level verification rejects over-claimed amounts
- Risk: critical-rule high materiality; evidence-strength adjusts overall
- Gate: reflects verified/with-limitations/rejected counts; insufficient when no findings
- `test_phase5_end_to_end_pipeline` — milestone acceptance: revenue-assurance → investigation (missing evidence) → analyst appends evidence → independent verification confirms → gate reads persisted verdicts

Full backend suite: **158 passed** (146 baseline + 12 new). Ruff clean (`app/`, `tests/`).

---

## Not built / deferred

- **Frontend Phase 7 surfaces** — unchanged.
- **`verified_loss` / `recovered_money` states** — never set by agents; require human evidence.
- **`unable_to_verify` as a gate-blocker** — advisory only; the gate surfaces counts, never gates a workflow.
- **Migration not applied to any live database** — deferred deploy constraint (same as Phase 3/4).

## Known limitations

- The verification agent recomputes the finding's rule independently, but only for the three rules it can recompute deterministically (overdue-invoice, unauthorised-discount, delivered-vs-invoiced, contractual-vs-actual-price). Findings for other rules report `unable_to_verify` (with a reason) rather than a wrong verdict.
- The `investigation` agent reports missing information based on what the finding itself states; it cannot detect evidence that exists but is not linked to the finding. The analyst supplies evidence; the agent reports what is absent.
- The `risk` agent is deterministic but not tuned to any specific materiality model; all thresholds are rule-specific and documented.
- The verification gate is a readiness signal, not an approval gate. **It never approves, confirms, or authorizes.**

## Defects found and fixed during Phase 5

- `payment_date` → `paid_date` in the overdue test dataset (record parsing rejected the field, making the whole dataset unparseable).
- `case_id` contract not bound at task creation → Phase 5 tables persisted rows with `case_id=None`, silently zeroing the gate.
- Leaked rows across tests — `conftest.py` teardown extended to the four Phase 5 tables.
- Arbitrary `>= $10000` materiality bump removed from risk.py (overall = worst(urgency, strength)).
- Blind `except Exception` in verification.py narrowed to `(ValueError, TypeError)`.
- Duplicated currency suffix in investigation.py removed.

## Next steps

1. Phase 6 — production readiness (deployment/migrations/monitoring).
2. Phase 7 — frontend surfaces.
3. Phase 8 — hardening, CI, docs.
