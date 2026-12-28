"""Phase 3 — data intelligence endpoints.

Upload, profile, quality-assess and clean CSV/XLSX files; register data sources;
download the preserved original (immutable) or the derived clean CSV.

Roles:
- upload / apply cleaning / create sources: admin, analyst
- list / read / download / overview: any company member
"""
from __future__ import annotations

import hashlib
import json
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_company_context, get_current_user
from app.core.rate_limit import check_limit
from app.db.models import DataCleaningLog, DataFile, DataFileBlob, DataRow, DataSource, Profile
from app.db.session import get_db
from app.schemas import SourceCreate
from app.services.data_intelligence import (
    IngestError,
    apply_proposal,
    build_profile,
    build_proposal,
    build_quality,
    parse_upload,
    sanitize_upload_filename,
)
from app.services.data_intelligence.clean import clean_csv_bytes
from app.services.data_intelligence.ingest import MAX_ROWS_STORED

router = APIRouter(prefix="/data", tags=["data-intelligence"])


def _read_blob(db: Session, file_id: uuid.UUID) -> bytes:
    """Read the preserved original bytes for a file (never touches the filesystem)."""
    blob = db.get(DataFileBlob, file_id)
    if blob is None or blob.bytes is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Preserved original is missing — refusing to clean",
        )
    if hashlib.sha256(blob.bytes).hexdigest() != blob.sha256:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Preserved original failed verification",
        )
    return bytes(blob.bytes)


def _company_or_404(company_id: str, current_user: Profile, db: Session):
    return get_company_context(company_id, current_user, db)


def _file_summary(f: DataFile) -> dict:
    return {
        "id": str(f.id),
        "company_id": str(f.company_id),
        "source_id": str(f.source_id) if f.source_id else None,
        "original_name": f.original_name,
        "content_type": f.content_type,
        "file_format": f.file_format,
        "size_bytes": f.size_bytes,
        "sha256": f.sha256,
        "status": f.status,
        "row_count": f.row_count,
        "rows_stored": f.rows_stored,
        "rows_truncated": f.rows_truncated,
        "column_count": f.column_count,
        "quality_score": f.quality_score,
        "quality_status": f.quality_status,
        "cleaned_row_count": f.cleaned_row_count,
        "error": f.error,
        "created_by": str(f.created_by),
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


def _get_file_or_404(file_id: str, company_id: str, db: Session) -> DataFile:
    try:
        fid = uuid.UUID(file_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid file id") from exc
    f = db.get(DataFile, fid)
    if f is None or str(f.company_id) != company_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="File not found")
    return f


def _parse_json(raw: str | None):
    return json.loads(raw) if raw else None


# -- data sources --

@router.get("/sources")
async def list_sources(
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    rows = db.execute(
        select(DataSource, func.count(DataFile.id))
        .select_from(DataSource)
        .outerjoin(DataFile, DataFile.source_id == DataSource.id)
        .where(DataSource.company_id == ctx.company.id)
        .group_by(DataSource.id)
        .order_by(DataSource.name)
    ).all()
    return [
        {
            "id": str(s.id),
            "name": s.name,
            "description": s.description,
            "file_count": n,
            "created_at": s.created_at.isoformat() if s.created_at else None,
        }
        for s, n in rows
    ]


@router.post("/sources", status_code=201)
async def create_source(
    body: SourceCreate,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Source creation requires role: admin or analyst")
    source = DataSource(
        company_id=ctx.company.id,
        name=body.name,
        description=body.description,
        created_by=current_user.id,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return {
        "id": str(source.id),
        "name": source.name,
        "description": source.description,
        "created_at": source.created_at.isoformat() if source.created_at else None,
    }


# -- file intake --

@router.post("/files", status_code=201)
async def upload_file(
    file: UploadFile,
    company_id: str = Query(...),
    source_name: str | None = Query(None),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="File upload requires role: admin or analyst")

    # Uploads are expensive + exfiltration-prone: 10 per company per minute.
    check_limit("data_upload", f"company:{ctx.company.id}", 10, 60)

    original_name = sanitize_upload_filename(file.filename or "upload")
    try:
        content = await file.read(21 * 1024 * 1024 + 2)
    finally:
        await file.close()

    try:
        parsed = parse_upload(original_name, content)
    except IngestError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    # Resolve/create a data source (optional, by name)
    source = None
    if source_name and source_name.strip():
        source = db.scalar(
            select(DataSource).where(
                DataSource.company_id == ctx.company.id,
                func.lower(DataSource.name) == source_name.strip().lower(),
            )
        )
        if source is None:
            source = DataSource(
                company_id=ctx.company.id,
                name=source_name.strip()[:200],
                description="",
                created_by=current_user.id,
            )
            db.add(source)
            db.commit()
            db.refresh(source)

    profile = build_profile(parsed.header, parsed.rows, parsed.ragged_rows)
    quality = build_quality(profile, parsed.rows, parsed.header)
    proposal = build_proposal(profile, quality)

    file_id = uuid.uuid4()
    f = DataFile(
        id=file_id,
        company_id=ctx.company.id,
        source_id=source.id if source else None,
        original_name=original_name[:500],
        content_type=file.content_type or "application/octet-stream",
        file_format=parsed.file_format,
        size_bytes=parsed.size_bytes,
        sha256=parsed.sha256,
        status="uploaded",
        row_count=parsed.rows_total,
        rows_stored=min(len(parsed.rows), MAX_ROWS_STORED),
        rows_truncated=parsed.rows_truncated,
        column_count=len(parsed.header),
        quality_score=quality["score"],
        quality_status=quality["status"],
        profile_json=json.dumps(profile),
        quality_json=json.dumps(quality),
        proposal_json=json.dumps(proposal),
        created_by=current_user.id,
    )
    db.add(f)
    for idx, row in enumerate(parsed.rows[:MAX_ROWS_STORED]):
        db.add(DataRow(file_id=file_id, row_index=idx, cells_json=json.dumps(row)))
    db.commit()

    # Preserve original bytes byte-for-byte in the database. Never re-written;
    # the hash is verified immediately so a broken original is never served.
    try:
        db.add(DataFileBlob(file_id=file_id, sha256=parsed.sha256, bytes=content))
        db.flush()
    except Exception as exc:
        f.status = "failed"
        f.error = "Could not preserve the original file"
        db.commit()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not preserve the original file",
        ) from exc

    stored = db.get(DataFileBlob, file_id)
    if stored is None or hashlib.sha256(bytes(stored.bytes)).hexdigest() != parsed.sha256:
        f.status = "failed"
        f.error = "Preserved file failed verification"
        if stored is not None:
            db.delete(stored)
        db.commit()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Preserved file failed verification",
        )

    f.status = "parsed"
    db.commit()
    return _file_summary(f)


@router.get("/files")
async def list_files(
    company_id: str = Query(...),
    source_id: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    stmt = select(DataFile).where(DataFile.company_id == ctx.company.id)
    if source_id:
        try:
            stmt = stmt.where(DataFile.source_id == uuid.UUID(source_id))
        except ValueError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid source_id") from exc
    if status:
        stmt = stmt.where(DataFile.status == status)
    stmt = stmt.order_by(DataFile.created_at.desc()).limit(limit)
    return [_file_summary(f) for f in db.execute(stmt).scalars().all()]


@router.get("/files/{file_id}")
async def get_file(
    file_id: str,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    f = _get_file_or_404(file_id, str(ctx.company.id), db)
    rows = db.execute(
        select(DataRow).where(DataRow.file_id == f.id).order_by(DataRow.row_index).limit(50)
    ).scalars().all()
    return {
        "file": _file_summary(f),
        "profile": _parse_json(f.profile_json),
        "quality": _parse_json(f.quality_json),
        "proposal": _parse_json(f.proposal_json),
        "cleaning_log": _cleaning_log_items(db, f.id),
        "rows_sample": [
            {"row_index": r.row_index, "cells": json.loads(r.cells_json or "[]")} for r in rows
        ],
    }


@router.post("/files/{file_id}/apply-proposal")
async def apply_cleaning(
    file_id: str,
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Cleaning requires role: admin or analyst")
    f = _get_file_or_404(file_id, str(ctx.company.id), db)

    if f.status == "cleaned":
        return {"file": _file_summary(f), "already_cleaned": True}
    if f.status not in ("parsed",):
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"Cannot clean a file in status {f.status!r}")

    content = _read_blob(db, f.id)

    proposal = _parse_json(f.proposal_json) or {}
    reparsed = parse_upload(f.original_name, content)  # authoritative re-parse of preserved bytes
    _header, _rows, stats = apply_proposal(reparsed.header, reparsed.rows, proposal)

    # append-only log entries
    next_seq = (
        db.execute(
            select(func.count()).select_from(DataCleaningLog).where(DataCleaningLog.file_id == f.id)
        ).scalar()
        or 0
    ) + 1
    for i, op in enumerate(stats["operations"]):
        db.add(DataCleaningLog(
            company_id=ctx.company.id,
            file_id=f.id,
            seq=next_seq + i,
            action=op["action"],
            column_name=None,
            detail_json=json.dumps(op.get("detail") or {}),
            reversible=bool(op.get("reversible", True)),
            created_by=current_user.id,
        ))

    f.status = "cleaned"
    f.cleaned_row_count = stats["rows_cleaned"]
    db.commit()
    return {
        "file": _file_summary(f),
        "stats": {
            "rows_input": stats["rows_input"],
            "rows_cleaned": stats["rows_cleaned"],
            "operations_applied": stats["operations_applied"],
        },
        "already_cleaned": False,
    }


@router.get("/files/{file_id}/download")
async def download_file(
    file_id: str,
    company_id: str = Query(...),
    cleaned: bool = Query(False),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    f = _get_file_or_404(file_id, str(ctx.company.id), db)
    content = _read_blob(db, f.id)

    if not cleaned:
        # Original bytes preserved byte-for-byte; filename sanitized against headers
        return Response(
            content=content,
            media_type="application/octet-stream",
            headers={"Content-Disposition": f'attachment; filename="{sanitize_upload_filename(f.original_name)}"'},
        )

    # Derived clean CSV (only for cleaned files)
    if f.status != "cleaned":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="Apply the cleaning proposal before downloading the clean CSV",
        )
    reparsed = parse_upload(f.original_name, content)
    proposal = _parse_json(f.proposal_json) or {}
    header, rows, stats = apply_proposal(reparsed.header, reparsed.rows, proposal)
    csv_bytes = clean_csv_bytes(header, rows)
    base = sanitize_upload_filename(f.original_name)
    name = (base.rsplit(".", 1)[0] if "." in base else base) + ".clean.csv"
    return Response(
        content=csv_bytes,
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Rows-Input": str(stats["rows_input"]),
            "X-Rows-Cleaned": str(stats["rows_cleaned"]),
        },
    )


@router.get("/overview")
async def overview(
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ctx = _company_or_404(company_id, current_user, db)
    files = db.execute(select(DataFile).where(DataFile.company_id == ctx.company.id)).scalars().all()
    rows_total = sum(f.row_count or 0 for f in files)
    stored_rows = sum(f.rows_stored or 0 for f in files)
    scores = [f.quality_score for f in files if f.quality_score is not None]
    by_status: dict[str, int] = {}
    for f in files:
        by_status[f.status] = by_status.get(f.status, 0) + 1
    recent = sorted(files, key=lambda f: f.created_at, reverse=True)[:5]
    return {
        "company_id": str(ctx.company.id),
        "total_files": len(files),
        "total_rows": rows_total,
        "rows_stored": stored_rows,
        "files_by_status": by_status,
        "avg_quality_score": round(sum(scores) / len(scores), 1) if scores else None,
        "files_ready": sum(1 for f in files if f.quality_status == "ready"),
        "files_needing_cleaning": sum(1 for f in files if f.quality_status == "needs_cleaning"),
        "files_not_ready": sum(1 for f in files if f.quality_status == "not_ready"),
        "recent_files": [
            {
                "id": str(f.id),
                "original_name": f.original_name,
                "file_format": f.file_format,
                "status": f.status,
                "quality_score": f.quality_score,
                "quality_status": f.quality_status,
                "row_count": f.row_count,
                "created_at": f.created_at.isoformat() if f.created_at else None,
            }
            for f in recent
        ],
    }


def _cleaning_log_items(db: Session, file_id: uuid.UUID) -> list[dict]:
    rows = db.execute(
        select(DataCleaningLog).where(DataCleaningLog.file_id == file_id).order_by(DataCleaningLog.seq)
    ).scalars().all()
    return [
        {
            "seq": r.seq,
            "action": r.action,
            "column_name": r.column_name,
            "detail": json.loads(r.detail_json) if r.detail_json else None,
            "reversible": r.reversible,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
