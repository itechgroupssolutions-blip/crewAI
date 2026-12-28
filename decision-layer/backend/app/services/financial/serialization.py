"""JSON-safe serialization for financial engine outputs.

The orchestrator persists agent outputs via plain json.dumps, so every
Decimal, date or datetime in an engine result must be converted by this
module before the result crosses that boundary — never by string coercion
at the point of use.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal


def json_safe(value):
    """Recursively convert a value into a JSON-serializable primitive.

    Decimal → string (the canonical 2dp representation produced by the engines
    keeps precision under json round-tripping), date/datetime → ISO string,
    set → sorted list, dict/list → recursively converted.
    """
    if isinstance(value, Decimal):
        # String form keeps cents exact; str(Decimal("1.00")) == "1.00".
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, set):
        return sorted(json_safe(v) for v in value)
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def json_safe_dict(value):
    return {str(k): json_safe(v) for k, v in value.items()}
