"""FastAPI dependencies: identity, roles, company isolation.

Every request that touches company data resolves the company the user
belongs to and enforces isolation here — the database RLS is the second
guardrail, this is the first.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from fastapi import Depends, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Case, CaseMember, Company, Profile, UserRole
from app.db.session import get_db
from app.security import VerifiedUser, verify_authorization_header
from app.services.stages import access_at_least

_bearer = HTTPBearer(auto_error=False)


@dataclass
class CompanyContext:
    company: Company
    role: str


async def get_verified_user(credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> VerifiedUser:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    return verify_authorization_header(f"Bearer {credentials.credentials}")


async def get_current_user(
    verified: VerifiedUser = Depends(get_verified_user),
    db: Session = Depends(get_db),
) -> Profile:
    """Load (or create) the profile for the verified user."""
    try:
        user_id = uuid.UUID(verified.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid subject") from exc

    profile = db.get(Profile, user_id)
    if profile is None:
        profile = Profile(
            id=user_id,
            email=verified.email,
            display_name=None,
            created_at=datetime.now(),
        )
        db.add(profile)
        db.flush()
    return profile


def company_role(db: Session, company_id: uuid.UUID, user_id: uuid.UUID) -> str | None:
    role = db.scalar(
        select(UserRole.role).where(UserRole.company_id == company_id, UserRole.user_id == user_id)
    )
    return role


def get_company_context(company_id_raw: str, current_user: Profile, db: Session) -> CompanyContext:
    """Resolve a company and ensure the current user is a member of it."""
    try:
        cid = uuid.UUID(company_id_raw)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid company_id") from exc

    company = db.get(Company, cid)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Company not found")

    role = company_role(db, cid, current_user.id)
    if role is None:
        # Isolate: do not leak the existence of companies the caller cannot see.
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Company not found")

    return CompanyContext(company=company, role=role)


async def get_company_ctx(
    company_id: str = Path(..., description="Company ID in the path"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CompanyContext:
    """Resolve company from the path and require membership."""
    return get_company_context(company_id, current_user, db)


def require_company_role(*roles: str):
    """Require the current user to hold one of the given roles in the company."""

    def _checker(ctx: CompanyContext = Depends(get_company_ctx)) -> CompanyContext:
        if ctx.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {' or '.join(roles)}",
            )
        return ctx

    return _checker


def case_visible_to(db: Session, case_id: uuid.UUID, user_id: uuid.UUID, min_access: str) -> Case:
    """Return the case if the user may access it, else raise 404 (isolation)."""
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case not found")

    member = db.scalar(
        select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == user_id)
    )

    if member is not None:
        if not access_at_least(member.access_level, min_access):
            raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case not found")
        return case

    # Company admins/analysts have full access to company cases
    role = company_role(db, case.company_id, user_id)
    if role in ("admin", "analyst"):
        return case

    raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case not found")


async def get_viewable_case(
    case_id: str = Path(..., description="Case ID in the path"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Case:
    """Dependency: resolve a case the current user may read."""
    try:
        cid = uuid.UUID(case_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
    return case_visible_to(db, cid, current_user.id, "view")


async def get_editable_case(
    case_id: str = Path(..., description="Case ID in the path"),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Case:
    """Dependency: resolve a case the current user may edit."""
    try:
        cid = uuid.UUID(case_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid case_id") from exc
    return case_visible_to(db, cid, current_user.id, "edit")


def ensure_case_edit(case: Case, current_user: Profile, db: Session) -> None:
    """Raise 403 unless the user may edit the case (member or company admin/analyst)."""
    member = db.scalar(
        select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == current_user.id)
    )
    if member is not None and access_at_least(member.access_level, "edit"):
        return
    role = company_role(db, case.company_id, current_user.id)
    if role in ("admin", "analyst"):
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Requires edit access on the case")
