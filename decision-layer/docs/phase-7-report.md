# Decision Layer — Phase 7 Report

**Phase:** 7 — Frontend surfaces (evidence + verification)
**Date:** 2026-12-28
**Branch:** `arena/bd41426a-crewai`
**Status:** COMPLETE — evidence panel + verification gate on the case detail page; deployed to production.

---

## What was built

### New components (`frontend/components/`)

| Component | What it does |
|---|---|
| `VerificationGateCard.tsx` | Advisory gate for the case: status badge (passed / failed / insufficient_evidence), per-verdict counts (verified, with limitations, needs-more-evidence, rejected, cannot-verify), evidence-item count, summary text, advisory note. Reads `GET /api/verification-gate/{case_id}`. |
| `EvidencePanel.tsx` | Append-only evidence list, grouped by category (supporting / contradicting / missing evidence), with timestamps and finding-fingerprint references. Admin/analyst roles get an append form (claim + finding fingerprint + category + note). Reads `GET /api/evidence?company_id=…&case_id=…`. |

### Wired into the case detail page (`app/app/cases/[id]/page.tsx`)

Both panels sit directly under the Agent Review panel — the verification/evidence story reads top-to-bottom on the case page without navigation.

### Types + labels (`frontend/lib/types.ts`)

`EvidenceItem`, `VerificationGateResponse`, `EVIDENCE_CATEGORIES`, category + gate-status label/styling helpers. `tsc --noEmit` clean; `next build` clean (13 routes).

### Deployed

| Surface | Deployment | State | URL |
|---|---|---|---|
| Frontend | `dpl_D4T11k1DNCjnVu7APe7Rt2U1dyE1` (sha `29c392d`, Phase 7) | READY/PROMOTED | https://decision-layer-frontend.vercel.app |
| Backend | `dpl_G588k26Vzz6shRDuf28dhFuBVMD9` (sha `b518673`, Phase 5) — unchanged | READY/PROMOTED | https://decision-layer-backend.vercel.app |

Frontend alias `decision-layer-frontend.vercel.app` assigned on PROMOTED.

## Behaviour notes (honest, not cosmetic)

- The evidence panel is **append-only**: it renders what the backend holds; it never rewrites or deletes evidence. Corrections are new records.
- The append form posts the finding fingerprint + claim; the finding fingerprint is the analyst's responsibility (it comes from the verification/agent output). The UI states this in the placeholder text and does not fabricate one.
- The verification gate is **advisory**: it renders counts and a summary, never an approval control. The advisory note is printed on the card itself.
- No `dangerouslySetInnerHTML`, no `eval`, no fake data anywhere.

## Known limitations

- Live HTTP verification pending — both deployments are SSO-protected; sandbox cannot reach the URLs.
- Case-level evidence is listed, but the panel does not yet link individual verification results to findings (the gate is case-level; per-finding drill-down lives in Agent Operations).
- The case detail page is the only evidence surface; the Overview/sidebar retain Phase badges for locks (no new nav item — the evidence tab lives on the case page where verification runs).

## Next steps

1. Phase 8 — hardening, CI, docs (dependency audits, PR hygiene, final docs sweep).
