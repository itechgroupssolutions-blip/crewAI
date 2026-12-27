"""Read-only ingestion: validate, preserve and parse CSV/XLSX uploads.

Security:
- Extension and size are validated before parsing.
- Uploads are written to a server-generated stored name derived from the file
  id — user-controlled filenames can never escape the uploads directory or
  collide.
- Original bytes are preserved byte-for-byte and kept immutable.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import zipfile
from dataclasses import dataclass

MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB — spec Part 9: size validation
ALLOWED_EXTENSIONS = {".csv": "csv", ".xlsx": "xlsx"}

# Rows kept in the data_rows table (the full parsed data is always preserved
# on disk; the row table is a capped, derived view for the detail page and
# health dashboard).
MAX_ROWS_STORED = 50_000


class IngestError(ValueError):
    """Raised when an upload fails validation — never a crash."""


@dataclass
class IngestedData:
    header: list[str]
    rows: list[list[str]]  # normalized to header width, raw values (NOT sanitized)
    file_format: str
    size_bytes: int
    sha256: str
    rows_total: int = 0
    rows_truncated: bool = False
    ragged_rows: int = 0


def sanitize_upload_filename(filename: str) -> str:
    """Reduce a user-supplied name to a safe basename (never a path)."""
    name = filename.replace("\\", "/").split("/")[-1].strip()
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)[:128]
    return name or "upload"


def _strip_header_name(name: str | None, index: int) -> str:
    name = (name or "").strip()
    return name if name else f"column_{index + 1}"


def _unique_headers(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for n in names:
        count = seen.get(n, 0)
        seen[n] = count + 1
        out.append(n if count == 0 else f"{n}_{count + 1}")
    return out


def _split_csv(content: bytes) -> tuple[list[str], list[list[str]], int]:
    text = content.decode("utf-8-sig", errors="strict")  # tolerate BOM, never guess at bad bytes
    reader = csv.reader(io.StringIO(text))
    header_row: list[str] | None = None
    rows: list[list[str]] = []
    ragged_rows = 0
    for i, record in enumerate(reader):
        if record is None:
            continue
        if i == 0:
            header_row = [str(c).strip() for c in record]
            continue
        cells = [str(c) for c in record]
        if header_row is None:
            header_row = []
        if len(cells) != len(header_row or []):
            ragged_rows += 1
        rows.append(cells)
    if header_row is None:
        raise IngestError("CSV has no header row")
    if all(not c.strip() for c in header_row):
        raise IngestError("CSV has an empty header row")
    n = len(header_row)
    for row in rows:
        if len(row) < n:
            row.extend([""] * (n - len(row)))
        elif len(row) > n:
            del row[n:]
    if not rows:
        raise IngestError("CSV contains no data rows")
    return _unique_headers([_strip_header_name(c, i) for i, c in enumerate(header_row)]), rows, ragged_rows


def _split_xlsx(content: bytes) -> tuple[list[str], list[list[str]], int]:
    """Parse an XLSX using openpyxl (read-only, values only)."""
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover - dependency is declared in pyproject
        raise IngestError("Excel parsing is unavailable") from exc

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except zipfile.BadZipFile as exc:
        raise IngestError("File is not a valid XLSX archive") from exc
    except Exception as exc:
        raise IngestError(f"File is not a valid XLSX: {exc}") from exc

    sheet = None
    for ws in wb.worksheets:
        # First worksheet with at least one non-empty row
        rows = list(ws.iter_rows(values_only=True))
        rows = [list(r) for r in rows if any(v is not None and str(v).strip() for v in r)]
        if rows:
            sheet = rows
            break
    wb.close()
    if sheet is None:
        raise IngestError("XLSX contains no data")

    header_raw = sheet[0]
    header_row = [("" if v is None else str(v).strip()) for v in header_raw]
    if all(not h for h in header_row):
        raise IngestError("XLSX has an empty header row")
    n = len(header_row)
    rows: list[list[str]] = []
    ragged_rows = 0
    for record in sheet[1:]:
        cells = [("" if v is None else _cell_to_str(v)) for v in record]
        if len(cells) != n:
            ragged_rows += 1
        if len(cells) < n:
            cells.extend([""] * (n - len(cells)))
        elif len(cells) > n:
            cells = cells[:n]
        rows.append(cells)
    if not rows:
        raise IngestError("XLSX contains no data rows")
    return _unique_headers([_strip_header_name(h, i) for i, h in enumerate(header_row)]), rows, ragged_rows


def _cell_to_str(value) -> str:
    import datetime

    if value is None:
        return ""
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat() if not isinstance(value, datetime.datetime) else value.strftime("%Y-%m-%d")
    return str(value).strip()


def parse_upload(filename: str, content: bytes) -> IngestedData:
    """Validate + parse an upload. Returns the parsed data. Raises IngestError."""
    if not filename or not filename.strip():
        raise IngestError("No filename provided")
    if len(content) == 0:
        raise IngestError("Empty file")
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise IngestError(
            f"File is too large ({len(content)} bytes — limit is {MAX_FILE_SIZE_BYTES} bytes)"
        )

    name = sanitize_upload_filename(filename)
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    file_format = ALLOWED_EXTENSIONS.get(ext)
    if file_format is None:
        raise IngestError(
            f"Unsupported file type '{ext or '(none)'}' — supported: .csv, .xlsx"
        )

    sha256 = hashlib.sha256(content).hexdigest()
    if file_format == "csv":
        header, rows, ragged = _split_csv(content)
    else:
        header, rows, ragged = _split_xlsx(content)

    rows_total = len(rows)
    truncated = rows_total > MAX_ROWS_STORED

    return IngestedData(
        header=header,
        rows=rows,
        file_format=file_format,
        size_bytes=len(content),
        sha256=sha256,
        rows_total=rows_total,
        rows_truncated=truncated,
        ragged_rows=ragged,
    )
