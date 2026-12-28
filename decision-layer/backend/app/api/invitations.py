"""Invitation endpoints: issue, list, accept.

Invitations are single-use, 7-day-expiry tokens. The raw token is returned
exactly once at creation and never persisted — only its SHA-256 hash.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CompanyContext, get_company_ctx, get_current_user
from app.core.rate_limit import check_limit
from app.db.models import Company, Invitation, Profile, UserRole
from app.db.session import get_db
from app.schemas import (
    InvitationCreate,
    InvitationCreatedResponse,
    InvitationSummary,
    InviteAccept,
    InviteAcceptResponse,
)
from app.services.invitations import generate_token, hash_token

router = APIRouter(tags=["invitations"])


@router.post("/companies/{company_id}/invitations", status_code=201)
async def create_invitation(
    payload: InvitationCreate,
    ctx: CompanyContext = Depends(get_company_ctx),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if ctx.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Requires role: admin")

    # 20 invitations per company per minute — an admin rotating members is fine.
    check_limit("invite_create", f"company:{ctx.company.id}", 20, 60)

    if payload.email.strip().lower() == current_user.email.lower():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Cannot invite yourself")

    # A pending (unused + unexpired) invitation already exists: do not mint a
    # second valid token for the same address — the admin should resend/revoke.
    pending = db.scalar(
        select(Invitation).where(
            Invitation.company_id == ctx.company.id,
            Invitation.email == payload.email.strip().lower(),
            Invitation.used_at.is_(None),
            Invitation.expires_at > datetime.now(),
        )
    )
    if pending is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            detail="A pending invitation already exists for this email",
        )

    expires_at = datetime.now() + timedelta(days=payload.expires_in_days)
    raw_token, prefix, hashed = generate_token()

    invitation = Invitation(
        id=uuid.uuid4(),
        company_id=ctx.company.id,
        email=payload.email.strip().lower(),
        role=payload.role,
        token_hash=hashed,
        token_prefix=prefix,
        expires_at=expires_at,
        created_by=ctx.company.created_by,
        created_at=datetime.now(),
    )
    db.add(invitation)
    db.commit()
    db.refresh(invitation)

    return InvitationCreatedResponse(
        id=str(invitation.id),
        company_id=str(invitation.company_id),
        email=invitation.email,
        role=invitation.role,
        token=raw_token,
        token_prefix=prefix,
        expires_at=invitation.expires_at,
        used_at=None,
    ).model_dump(mode="json")


@router.get("/companies/{company_id}/invitations")
async def list_invitations(
    ctx: CompanyContext = Depends(get_company_ctx),
    db: Session = Depends(get_db),
):
    if ctx.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Requires role: admin")

    rows = db.execute(
        select(Invitation).where(Invitation.company_id == ctx.company.id).order_by(Invitation.created_at.desc())
    ).scalars().all()

    return [
        InvitationSummary(
            id=str(i.id),
            company_id=str(i.company_id),
            email=i.email,
            role=i.role,
            expires_at=i.expires_at,
            used_at=i.used_at,
            token_prefix=i.token_prefix,
        ).model_dump(mode="json")
        for i in rows
    ]


@router.post("/invitations/accept", status_code=200)
async def accept_invitation(
    payload: InviteAccept,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Accept an invitation token.

    Constraints (spec): single-use + 7-day expiry. The invitee's email must
    match the invited email — tokens are delivered out-of-band and gated by
    identity, never by possession alone.
    """
    # 20 token attempts per user per minute — invitation tokens are bearer
    # secrets; throttle guessing and brute force.
    check_limit("invite_accept", f"user:{current_user.id}", 20, 60)

    raw = payload.token.strip()
    hashed = hash_token(raw)

    invitation = db.scalar(select(Invitation).where(Invitation.token_hash == hashed))
    if invitation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Invitation not found")

    if invitation.used_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Invitation already used")
    if invitation.expires_at < datetime.now():
        raise HTTPException(status.HTTP_410_GONE, detail="Invitation expired")
    if invitation.email.lower() != current_user.email.lower():
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Invitation email does not match your account")

    # Grant membership
    existing = db.scalar(
        select(UserRole).where(
            UserRole.company_id == invitation.company_id,
            UserRole.user_id == current_user.id,
        )
    )
    if existing is not None:
        # Already a member — do not grant roles twice, but do mark used (idempotent).
        invitation.used_at = datetime.now()
        invitation.used_by = current_user.id
        db.commit()
        company = db.get(Company, invitation.company_id)
        return InviteAcceptResponse(
            company_id=str(invitation.company_id),
            company_name=company.name if company else "",
            role=invitation.role,
        ).model_dump(mode="json")

    db.add(UserRole(company_id=invitation.company_id, user_id=current_user.id, role=invitation.role))
    invitation.used_at = datetime.now()
    invitation.used_by = current_user.id
    db.commit()

    company = db.get(Company, invitation.company_id)
    return InviteAcceptResponse(
        company_id=str(invitation.company_id),
        company_name=company.name if company else "",
        role=invitation.role,
    ).model_dump(mode="json")
