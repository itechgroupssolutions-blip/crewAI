"""Deterministic profiling, quality assessment and cleaning proposals.

Proposed semantics are deterministic and documented — the quality score and
readiness assessment are heuristics over stored data, not measurements. Every
number is computed from the parsed rows and is reproducible.
"""

from __future__ import annotations

import re
from datetime import datetime

DATE_FORMATS = (
    "%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%m/%d/%Y", "%d/%m/%Y",
    "%b %d %Y", "%B %d %Y", "%Y/%m/%d", "%d-%b-%Y", "%b %d, %Y", "%B %d, %Y",
)
CURRENCY_SYMBOLS = ("$", "€", "£", "¥")
FORMULA_RE = re.compile(r"^\s*[=+\-@]")
DATE_RE = re.compile(r"^\s*\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}")

# Score bands (documented heuristic, not a measurement)
READY_SCORE = 85
NEEDS_CLEANING_SCORE = 60


def _parse_date(value: str) -> datetime | None:
    value = value.strip()
    if not value:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return None


def _is_numeric(value: str) -> bool:
    try:
        float(value.replace(",", "").replace("$", "").replace("%", ""))
    except ValueError:
        return False
    return True


def _column_kind(header: str, values: list[str]) -> str:
    non_empty = [v.strip() for v in values if v.strip()]
    if not non_empty:
        return "empty"
    lowered = header.lower()
    if re.search(r"date|time|created|updated", lowered):
        return "date"
    if re.search(r"currency|amount|price|cost|total|balance|revenue|payment|invoice", lowered):
        return "currency"
    if re.search(r"\b(id|code|ref|key|sku|num|count|qty|quantity|rate|pct|percent)", lowered):
        return "numeric" if sum(1 for v in non_empty if _is_numeric(v)) > len(non_empty) * 0.6 else "text"
    date_hits = sum(1 for v in non_empty if _parse_date(v) is not None)
    if date_hits > len(non_empty) * 0.5:
        return "date"
    numeric_hits = sum(1 for v in non_empty if _is_numeric(v))
    if numeric_hits > len(non_empty) * 0.7:
        return "numeric"
    currency_hits = sum(1 for v in non_empty if any(s in v for s in CURRENCY_SYMBOLS))
    if currency_hits > len(non_empty) * 0.3:
        return "currency"
    return "text"


def _detected_currency_symbols(values: list[str]) -> set[str]:
    return {s for v in values for s in CURRENCY_SYMBOLS if s in v}


def build_profile(header: list[str], rows: list[list[str]], ragged_rows: int = 0) -> dict:
    """Per-column profile: detected type, missing/unique/invalid rates."""
    total_rows = len(rows)
    columns = []
    for idx, name in enumerate(header):
        values = [(row[idx].strip() if idx < len(row) else "") for row in rows]
        non_empty = [v for v in values if v]
        missing = total_rows - len(non_empty)
        kind = _column_kind(name, values)
        invalid_dates = 0
        if kind == "date":
            invalid_dates = sum(1 for v in non_empty if _parse_date(v) is None)
        formula_like = sum(1 for v in non_empty if FORMULA_RE.match(v))
        currency_symbols = _detected_currency_symbols(non_empty)
        unique = len(set(non_empty))
        columns.append(
            {
                "name": name,
                "index": idx,
                "detected_type": kind,
                "missing_count": missing,
                "missing_pct": round(missing / total_rows * 100, 1) if total_rows else 0.0,
                "unique_count": unique,
                "invalid_date_count": invalid_dates,
                "formula_like_count": formula_like,
                "currency_symbols": sorted(currency_symbols),
                "inconsistent_currencies": len(currency_symbols) > 1,
                "sample_values": non_empty[:5],
            }
        )
    return {
        "columns": columns,
        "total_rows": total_rows,
        "ragged_rows": ragged_rows,
    }


def _quality(profile: dict, rows: list[list[str]], header: list[str]) -> dict:
    """Quality report: findings, score and readiness status."""
    total_rows = profile["total_rows"]
    findings: list[str] = []

    # Row-level integrity
    empty_rows = sum(1 for r in rows if all(not (c or "").strip() for c in r))
    if empty_rows:
        findings.append(f"{empty_rows} empty row{'s' if empty_rows != 1 else ''} (all cells blank)")
    seen: set[tuple] = set()
    duplicate_rows = 0
    for r in rows:
        key = tuple("" if c is None else c.strip().lower() for c in r)
        if key in seen:
            duplicate_rows += 1
        else:
            seen.add(key)
    if duplicate_rows:
        findings.append(f"{duplicate_rows} duplicated row{'s' if duplicate_rows != 1 else ''} (exact matches)")

    # Column-level integrity
    missing_pcts = []
    invalid_date_pcts = []
    formula_cells = 0
    inconsistent_currency_cols = 0
    for col in profile["columns"]:
        name = col["name"]
        missing_pcts.append(col["missing_pct"])
        if col["missing_count"]:
            findings.append(f"Column '{name}' is {col['missing_pct']:.0f}% missing")
        if col["invalid_date_count"]:
            findings.append(f"Column '{name}' has {col['invalid_date_count']} unparseable date value(s)")
            invalid_date_pcts.append(
                col["invalid_date_count"] / max(total_rows - col["missing_count"], 1) * 100
            )
        if col["formula_like_count"]:
            findings.append(
                f"Column '{name}' has {col['formula_like_count']} formula-like cell(s) "
                "— spreadsheet injection risk"
            )
            formula_cells += col["formula_like_count"]
        if col["inconsistent_currencies"]:
            findings.append(
                f"Column '{name}' mixes currencies ({', '.join(col['currency_symbols'])})"
            )
            inconsistent_currency_cols += 1

    # Weighted score (documented heuristic — not a measurement):
    avg_missing = sum(missing_pcts) / len(missing_pcts) if missing_pcts else 0.0
    dup_pct = duplicate_rows / total_rows * 100 if total_rows else 0.0
    invalid_date_pct = sum(invalid_date_pcts) / len(invalid_date_pcts) if invalid_date_pcts else 0.0
    formula_cell_pct = formula_cells / max(total_rows * len(header), 1) * 100
    empty_pct = empty_rows / total_rows * 100 if total_rows else 0.0

    score = 100.0
    score -= 25.0 * min(avg_missing / 100.0, 1.0)          # missing values
    score -= 15.0 * min(dup_pct / 100.0, 1.0)            # duplicates
    score -= 10.0 * min(invalid_date_pct / 100.0, 1.0)   # invalid dates
    score -= 10.0 * min(formula_cell_pct / 100.0, 1.0)   # formula-injection risk
    score -= 5.0 * min(empty_pct / 100.0, 1.0)            # empty rows
    currency_cols = [c for c in profile["columns"] if c["detected_type"] == "currency"]
    score -= 5.0 * min(inconsistent_currency_cols / max(len(currency_cols), 1), 1.0)
    score = max(0.0, min(100.0, score))

    if total_rows == 0:
        status = "not_ready"
    elif score >= READY_SCORE and len(findings) == 0:
        status = "ready"
    elif score >= NEEDS_CLEANING_SCORE:
        status = "needs_cleaning"
    else:
        status = "not_ready"

    return {
        "score": round(score, 1),
        "status": status,
        "findings": findings,
        "empty_rows": empty_rows,
        "duplicate_rows": duplicate_rows,
        "formula_cells": formula_cells,
        "inconsistent_currency_columns": inconsistent_currency_cols,
        "avg_missing_pct": round(avg_missing, 1),
    }


def build_proposal(profile: dict, quality: dict) -> dict:
    """Deterministic cleaning proposal (never applied silently)."""
    operations = []
    drop_cols = [c["name"] for c in profile["columns"] if c["detected_type"] == "empty"]
    if drop_cols:
        operations.append({
            "action": "drop_empty_columns",
            "columns": drop_cols,
            "detail": f"{len(drop_cols)} column(s) with zero non-empty values",
        })
    operations.append({
        "action": "strip_whitespace",
        "detail": "Trim leading/trailing whitespace on every cell (safe, always reversible)",
    })
    if quality["duplicate_rows"]:
        operations.append({
            "action": "dedupe_rows",
            "detail": f"{quality['duplicate_rows']} exact duplicate row(s) — keep the first occurrence",
        })
    if quality["empty_rows"]:
        operations.append({
            "action": "drop_empty_rows",
            "detail": f"{quality['empty_rows']} row(s) with all cells blank",
        })
    flag_only = [
        c["name"] for c in profile["columns"]
        if c["formula_like_count"] > 0
    ]
    return {
        "operations": operations,
        "flag_only": flag_only,
        "principle": (
            "Original bytes are never mutated. Cleaning applies only reversible, "
            "deterministic transformations to a derived clean CSV; every applied "
            "operation is recorded in the append-only cleaning log."
        ),
    }


def build_quality(profile: dict, rows: list[list[str]], header: list[str]) -> dict:
    """Public wrapper — the quality report from the profile + raw rows."""
    return _quality(profile, rows, header)
