"""Team endpoints: list company members, change roles (admin)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CompanyContext, get_company_ctx, get_current_user
from app.db.models import Profile, UserRole
from app.db.session import get_db
from app.schemas import TeamMember
from app.services.stages import COMPANY_ROLES

router = APIRouter(tags=["team"])


@router.get("/companies/{company_id}/members")
async def list_members(
    ctx: CompanyContext = Depends(get_company_ctx),
    db: Session = Depends(get_db),
):
    """List all members of a company with their roles."""
    rows = db.execute(
        select(UserRole.user_id, UserRole.role, UserRole.created_at, Profile.email, Profile.display_name)
        .join(Profile, Profile.id == UserRole.user_id)
        .where(UserRole.company_id == ctx.company.id)
        .order_by(UserRole.created_at)
    ).all()

    return [
        TeamMember(
            user_id=str(user_id),
            email=email,
            display_name=display_name,
            role=role,
            created_at=created_at,
        ).model_dump(mode="json")
        for user_id, role, created_at, email, display_name in rows
    ]


class RoleUpdate(BaseModel):
    role: str



@router.patch("/companies/{company_id}/members/{user_id}")
async def update_member_role(
    user_id: str,
    payload: RoleUpdate,
    ctx: CompanyContext = Depends(get_company_ctx),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Change a member's role (admin only).

    Guard: an admin cannot demote the last admin of the company (would lock the
    company out of admin administration).
    """
    if ctx.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Requires role: admin")

    if payload.role not in COMPANY_ROLES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=f"Role must be one of {COMPANY_ROLES}")

    try:
        target_id = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid user_id") from exc

    existing = db.scalar(
        select(UserRole).where(UserRole.company_id == ctx.company.id, UserRole.user_id == target_id)
    )
    if existing is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Member not found in this company")

    if existing.role == "admin" and payload.role != "admin":
        admin_count = db.scalar(
            select(func.count()).select_from(UserRole).where(
                UserRole.company_id == ctx.company.id,
                UserRole.role == "admin",
            )
        )
        if not admin_count or admin_count <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, detail="Cannot demote the last admin")

    existing.role = payload.role
    db.commit()

    return {"user_id": user_id, "role": payload.role}
