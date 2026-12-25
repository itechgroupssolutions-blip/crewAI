"""Company endpoints: create, list, get, update, summary."""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CompanyContext, get_company_ctx, get_current_user
from app.db.models import Case, Company, Profile, UserRole
from app.db.session import get_db
from app.schemas import CompanyCreate, CompanyResponse, CompanyUpdate
from app.services.stages import STAGE_FLOW

router = APIRouter(prefix="/companies", tags=["companies"])

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
_STAGE_KEYS = list(STAGE_FLOW)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or "company"


def _ensure_unique_slug(db: Session, base: str) -> str:
    slug = _SLUG_RE.match(base) and base or _slugify(base)
    candidate = slug
    suffix = 2
    while db.scalar(select(Company.id).where(Company.slug == candidate)) is not None:
        candidate = f"{slug}-{suffix}"
        suffix += 1
    return candidate


@router.post("", response_model=CompanyResponse, status_code=201)
async def create_company(
    payload: CompanyCreate,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a company. The creator becomes the company's admin."""
    base_slug = _slugify(payload.slug or payload.name)
    slug = _ensure_unique_slug(db, base_slug)

    company = Company(
        id=uuid.uuid4(),
        name=payload.name.strip(),
        slug=slug,
        created_by=current_user.id,
        created_at=datetime.now(),
    )
    db.add(company)
    db.flush()
    db.add(UserRole(company_id=company.id, user_id=current_user.id, role="admin"))
    db.commit()
    db.refresh(company)

    return CompanyResponse(
        id=str(company.id),
        name=company.name,
        slug=company.slug,
        created_at=company.created_at,
        role="admin",
    )


@router.get("")
async def list_companies(
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List the companies the current user belongs to (isolation)."""
    rows = db.execute(
        select(Company, UserRole.role)
        .join(UserRole, UserRole.company_id == Company.id)
        .where(UserRole.user_id == current_user.id)
        .order_by(Company.name)
    ).all()

    return [
        CompanyResponse(
            id=str(c.id),
            name=c.name,
            slug=c.slug,
            created_at=c.created_at,
            role=role,
        ).model_dump(mode="json")
        for c, role in rows
    ]


@router.get("/{company_id}")
async def get_company(ctx: CompanyContext = Depends(get_company_ctx)):
    """Company details (member-only)."""
    company = ctx.company
    return CompanyResponse(
        id=str(company.id),
        name=company.name,
        slug=company.slug,
        created_at=company.created_at,
        role=ctx.role,
    ).model_dump(mode="json")


@router.patch("/{company_id}")
async def update_company(
    payload: CompanyUpdate,
    ctx: CompanyContext = Depends(get_company_ctx),
    db: Session = Depends(get_db),
):
    """Update a company (admin only)."""
    if ctx.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Requires role: admin")

    company = ctx.company

    if payload.name is not None:
        company.name = payload.name.strip()
    if payload.slug is not None:
        if not _SLUG_RE.match(payload.slug):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid slug")
        slug_taken = db.scalar(
            select(Company.id).where(Company.slug == payload.slug, Company.id != company.id)
        )
        if slug_taken is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Slug already in use")
        company.slug = payload.slug

    db.commit()
    db.refresh(company)

    return CompanyResponse(
        id=str(company.id),
        name=company.name,
        slug=company.slug,
        created_at=company.created_at,
        role=ctx.role,
    ).model_dump(mode="json")


@router.get("/{company_id}/summary")
async def company_summary(
    ctx: CompanyContext = Depends(get_company_ctx),
    db: Session = Depends(get_db),
):
    """Company signal: total cases, pending (not closed or money-received) cases."""
    rows = db.execute(
        select(Case.stage, func.count())
        .where(Case.company_id == ctx.company.id)
        .group_by(Case.stage)
    ).all()

    counts = {stage: 0 for stage in _STAGE_KEYS}
    for stage, count in rows:
        counts[stage] = count

    pending = sum(v for stage, v in counts.items() if stage not in ("closed", "money_received"))

    return {
        "company_id": str(ctx.company.id),
        "company_name": ctx.company.name,
        "company_slug": ctx.company.slug,
        "case_counts": counts,
        "total_cases": sum(counts.values()),
        "pending_cases": pending,
    }
