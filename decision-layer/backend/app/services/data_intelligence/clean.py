"""Apply the cleaning proposal, deriving a clean CSV from the preserved original.

The original file on disk is never mutated. The clean dataset is derived by
parsing the preserved bytes and applying the documented transformations. Every
applied operation is recorded in the append-only cleaning log.
"""

from __future__ import annotations

import csv
import io

_CLEAN_TRANSFORMATIONS = ("drop_empty_columns", "strip_whitespace", "dedupe_rows", "drop_empty_rows")


def apply_proposal(header: list[str], rows: list[list[str]], proposal: dict) -> tuple[list[str], list[list[str]], dict]:
    """Apply the deterministic cleaning transforms to parsed data.

    Returns (clean_header, clean_rows, stats). Stats carry per-operation counts
    used for the cleaning log. The proposal's flag_only columns are NOT
    rewritten — they are flagged for human review only.
    """
    actions = {op["action"] for op in proposal.get("operations", [])}
    kept_indices = list(range(len(header)))
    operations = []

    if "drop_empty_columns" in actions:
        drop = {
            name
            for op in proposal["operations"]
            if op["action"] == "drop_empty_columns"
            for name in op.get("columns", [])
        }
        kept_indices = [i for i, h in enumerate(header) if h not in drop]
        operations.append({
            "action": "drop_empty_columns",
            "detail": {"dropped_columns": [header[i] for i in range(len(header)) if i not in kept_indices]},
            "reversible": True,
        })

    # strip whitespace on every cell (always reversible, applied whenever any op is)
    rows_before = len(rows)
    rows = [[c.strip() for c in row] for row in rows]
    operations.append({
        "action": "strip_whitespace",
        "detail": {"cells_normalized": sum(len(r) for r in rows)},
        "reversible": True,
    })

    if "dedupe_rows" in actions:
        seen: set[tuple] = set()
        deduped = []
        for row in rows:
            key = tuple(row)
            if key not in seen:
                seen.add(key)
                deduped.append(row)
        operations.append({
            "action": "dedupe_rows",
            "detail": {
                "rows_before": len(rows),
                "rows_after": len(deduped),
                "duplicates_removed": len(rows) - len(deduped),
            },
            "reversible": True,
        })
        rows = deduped

    if "drop_empty_rows" in actions:
        before = len(rows)
        rows = [r for r in rows if any(cell.strip() for cell in r)]
        operations.append({
            "action": "drop_empty_rows",
            "detail": {"rows_before": before, "rows_after": len(rows), "empty_rows_removed": before - len(rows)},
            "reversible": True,
        })

    # final column selection
    if len(kept_indices) != len(header):
        header = [header[i] for i in kept_indices]
        rows = [[r[i] for i in kept_indices if i < len(r)] for r in rows]

    stats = {
        "rows_input": rows_before,
        "rows_cleaned": len(rows),
        "operations": operations,
        "operations_applied": [op["action"] for op in operations],
    }
    return header, rows, stats


def clean_csv_bytes(header: list[str], rows: list[list[str]]) -> bytes:
    """Serialize the derived clean dataset to CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")
