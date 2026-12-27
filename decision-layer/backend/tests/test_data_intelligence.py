"""Phase 3 — data intelligence tests.

Acceptance criteria (spec):
- CSV and Excel uploads work
- invalid files are rejected
- cleaning preserves originals
"""

import io
import json
import uuid

import pytest
from openpyxl import Workbook

from tests.conftest import create_company, new_user, user_headers


def _xlsx_bytes(sheets: list[list[list]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    for row in sheets[0]:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


CSV_CONTENT = (
    b"name,date,price\n"
    b"Alice,2026-01-01,$1,200\n"
    b"Bob,2026-01-02,$900\n"
    b"Alice,2026-01-01,$1,200\n"  # exact duplicate
)


def setup_company(client, email="data-admin@example.com"):
    u = new_user(email)
    headers = user_headers(u["id"], u["email"])
    company = create_company(client, headers, name="Data Intelligence Co")
    return u, headers, company


def upload_csv(client, headers, company_id, content=CSV_CONTENT, filename="sales.csv"):
    return client.post(
        f"/api/data/files?company_id={company_id}",
        files={"file": (filename, content, "text/csv")},
        headers=headers,
    )


def test_csv_upload_succeeds(client):
    _u, headers, company = setup_company(client)
    resp = upload_csv(client, headers, company["id"])
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["file_format"] == "csv"
    assert body["row_count"] == 3
    assert body["column_count"] == 3
    assert body["status"] == "parsed"
    assert body["quality_status"] in ("ready", "needs_cleaning", "not_ready")


def test_xlsx_upload_succeeds(client):
    _u, headers, company = setup_company(client)
    content = _xlsx_bytes([[
        ["name", "date"],
        ["Alice", "2026-01-01"],
        ["Bob", "2026-01-02"],
    ]])
    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("people.xlsx", content, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["file_format"] == "xlsx"
    assert resp.json()["row_count"] == 2


def test_invalid_file_rejected(client):
    _u, headers, company = setup_company(client)
    # empty file
    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("empty.csv", b"", "text/csv")},
        headers=headers,
    )
    assert resp.status_code == 422
    # unsupported extension
    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 422
    # corrupt xlsx
    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("corrupt.xlsx", b"this is not a zip archive", "application/octet-stream")},
        headers=headers,
    )
    assert resp.status_code == 422


def test_oversized_file_rejected(client):
    _u, headers, company = setup_company(client)
    big = b"name\n" + b"x\n" * (21 * 1024 * 1024 // 2)
    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("big.csv", big, "text/csv")},
        headers=headers,
    )
    assert resp.status_code == 422


def test_original_bytes_preserved_and_downloadable(client):
    _u, headers, company = setup_company(client)
    resp = upload_csv(client, headers, company["id"])
    assert resp.status_code == 201
    file_id = resp.json()["id"]

    dl = client.get(f"/api/data/files/{file_id}/download?company_id={company['id']}", headers=headers)
    assert dl.status_code == 200
    assert dl.content == CSV_CONTENT  # byte-for-byte preserved, not re-serialized


def test_company_isolation_on_file_read(client):
    _u, headers, company = setup_company(client)
    resp = upload_csv(client, headers, company["id"])
    file_id = resp.json()["id"]

    other = new_user("other-data@example.com")
    other_headers = user_headers(other["id"], other["email"])
    resp = client.get(f"/api/data/files/{file_id}?company_id={company['id']}", headers=other_headers)
    assert resp.status_code == 404


def test_upload_forbidden_for_viewer(client):
    _u, headers, company = setup_company(client)
    resp = client.post(
        f"/api/companies/{company['id']}/invitations",
        json={"email": "executive-view@example.com", "role": "executive"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]
    viewer = new_user("executive-view@example.com")
    viewer_headers = user_headers(viewer["id"], viewer["email"])
    accept = client.post("/api/invitations/accept", json={"token": token}, headers=viewer_headers)
    assert accept.status_code == 200, accept.text

    resp = client.post(
        f"/api/data/files?company_id={company['id']}",
        files={"file": ("sales.csv", CSV_CONTENT, "text/csv")},
        headers=viewer_headers,
    )
    assert resp.status_code == 403


def test_apply_cleaning_and_download_clean_csv(client):
    _u, headers, company = setup_company(client)
    resp = upload_csv(client, headers, company["id"])
    assert resp.status_code == 201, resp.text
    file_id = resp.json()["id"]

    cleaned = client.post(
        f"/api/data/files/{file_id}/apply-proposal?company_id={company['id']}",
        headers=headers,
    )
    assert cleaned.status_code == 200, cleaned.text
    assert cleaned.json()["file"]["status"] == "cleaned"
    assert cleaned.json()["stats"]["rows_cleaned"] == 2

    clean_csv = client.get(
        f"/api/data/files/{file_id}/download?company_id={company['id']}&cleaned=true",
        headers=headers,
    )
    assert clean_csv.status_code == 200
    lines = clean_csv.text.strip().splitlines()
    assert lines[0] == "name,date,price"
    assert len(lines) == 3  # header + 2 deduped rows

    # cleaning log is append-only and reflects the operations actually applied
    detail = client.get(f"/api/data/files/{file_id}?company_id={company['id']}", headers=headers)
    assert detail.status_code == 200
    log = detail.json()["cleaning_log"]
    actions = [entry["action"] for entry in log]
    assert "strip_whitespace" in actions
    assert "dedupe_rows" in actions
    for entry in log:
        assert entry["reversible"] is True


def test_cleaning_preserves_original_and_is_idempotent(client):
    _u, headers, company = setup_company(client)
    resp = upload_csv(client, headers, company["id"])
    file_id = resp.json()["id"]

    first = client.post(f"/api/data/files/{file_id}/apply-proposal?company_id={company['id']}", headers=headers)
    assert first.status_code == 200
    original_after_first = client.get(
        f"/api/data/files/{file_id}/download?company_id={company['id']}", headers=headers
    )
    assert original_after_first.content == CSV_CONTENT

    second = client.post(f"/api/data/files/{file_id}/apply-proposal?company_id={company['id']}", headers=headers)
    assert second.status_code == 200
    assert second.json().get("already_cleaned") is True
    again = client.get(f"/api/data/files/{file_id}/download?company_id={company['id']}", headers=headers)
    assert again.content == CSV_CONTENT


def test_sources_create_and_list(client):
    _u, headers, company = setup_company(client)
    resp = client.post(
        f"/api/data/sources?company_id={company['id']}",
        json={"name": "Sales exports", "description": "Monthly CSVs"},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == "Sales exports"

    listed = client.get(f"/api/data/sources?company_id={company['id']}", headers=headers)
    assert listed.status_code == 200
    assert any(s["name"] == "Sales exports" for s in listed.json())


def test_overview_shape(client):
    _u, headers, company = setup_company(client)
    upload_csv(client, headers, company["id"])
    resp = client.get(f"/api/data/overview?company_id={company['id']}", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_files"] == 1
    assert body["total_rows"] == 3
    assert body["files_by_status"] == {"parsed": 1}
    assert body["avg_quality_score"] is not None


def test_detail_includes_profile_quality_and_proposal(client):
    _u, headers, company = setup_company(client)
    resp = upload_csv(client, headers, company["id"])
    file_id = resp.json()["id"]
    detail = client.get(f"/api/data/files/{file_id}?company_id={company['id']}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert body["profile"]["total_rows"] == 3
    assert isinstance(body["profile"]["columns"], list)
    assert body["quality"]["status"] in ("ready", "needs_cleaning", "not_ready")
    assert "operations" in body["proposal"]
    assert body["file"]["id"] == file_id
