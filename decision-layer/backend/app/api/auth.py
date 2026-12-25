"""Auth / identity endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.api.deps import get_current_user
from app.db.models import Company, Profile, UserRole
from app.db.session import get_db
from app.schemas import CompanySummary, MeResponse
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

router = APIRouter(prefix="/me", tags=["auth"])


@router.get("")
async def me(
    profile: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Current user + their companies (id, name, slug, role)."""
    rows = db.execute(
        select(Company, UserRole.role)
        .join(UserRole, UserRole.company_id == Company.id)
        .where(UserRole.user_id == profile.id)
        .order_by(Company.name)
    ).all()

    companies = [
        CompanySummary(id=str(c.id), name=c.name, slug=c.slug, role=role)
        for c, role in rows
    ]

    return JSONResponse(
        content=MeResponse(
            id=str(profile.id),
            email=profile.email,
            display_name=profile.display_name,
            companies=companies,
        ).model_dump(mode="json"),
        status_code=200,
    )
