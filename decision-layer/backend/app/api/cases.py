"""Case endpoints: create, list, detail, update, stage transitions, members, history."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import (
    company_role,
    ensure_case_edit,
    get_company_context,
    get_current_user,
    get_editable_case,
    get_viewable_case,
)
from app.db.models import Case, CaseMember, CaseStageHistory, Profile
from app.db.session import get_db
from app.schemas import (
    CaseCreate,
    CaseHistoryItem,
    CaseListItem,
    CaseMemberAdd,
    CaseMemberResponse,
    CaseResponse,
    CaseUpdate,
    StageTransition,
)
from app.services.stages import (
    access_rank,
    next_stage_allowed,
    STAGE_FLOW,
)

router = APIRouter(prefix="/cases", tags=["cases"])

_STAGE_KEYS = list(STAGE_FLOW)


def _case_history_items(db: Session, case: Case) -> list[CaseHistoryItem]:
    rows = db.execute(
        select(CaseStageHistory)
        .where(CaseStageHistory.case_id == case.id)
        .order_by(CaseStageHistory.created_at.asc())
    ).scalars().all()
    return [
        CaseHistoryItem(
            id=str(h.id),
            from_stage=h.from_stage,
            to_stage=h.to_stage,
            actor_user_id=str(h.actor_user_id),
            note=h.note,
            created_at=h.created_at,
        )
        for h in rows
    ]


def _member_items(db: Session, case: Case) -> list[CaseMemberResponse]:
    rows = db.execute(
        select(CaseMember).where(CaseMember.case_id == case.id).order_by(CaseMember.created_at)
    ).scalars().all()
    return [
        CaseMemberResponse(
            case_id=str(m.case_id),
            user_id=str(m.user_id),
            access_level=m.access_level,
            created_by=str(m.created_by),
            created_at=m.created_at,
        )
        for m in rows
    ]


def _case_response(db: Session, case: Case) -> CaseResponse:
    return CaseResponse(
        id=str(case.id),
        company_id=str(case.company_id),
        name=case.name,
        description=case.description,
        owner_user_id=str(case.owner_user_id),
        stage=case.stage,
        created_by=str(case.created_by) if case.created_by else None,
        created_at=case.created_at,
        updated_at=case.updated_at,
        members=_member_items(db, case),
        history=_case_history_items(db, case),
    )


@router.post("", status_code=201)
async def create_case(
    payload: CaseCreate,
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a case (admin/analyst only). The creator becomes the owner and an edit-level member."""
    try:
        uuid.UUID(payload.company_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid company_id") from exc

    ctx = get_company_context(payload.company_id, current_user, db)

    if ctx.role not in ("admin", "analyst"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Case creation requires role: admin or analyst")

    case = Case(
        id=uuid.uuid4(),
        company_id=ctx.company.id,
        name=payload.name.strip(),
        description=payload.description,
        owner_user_id=current_user.id,
        stage="draft",
        created_by=current_user.id,
        created_at=datetime.now(),
        updated_at=datetime.now(),
    )
    db.add(case)
    db.flush()

    db.add(CaseMember(case_id=case.id, user_id=current_user.id, access_level="edit", created_by=current_user.id))
    db.add(
        CaseStageHistory(
            id=uuid.uuid4(),
            case_id=case.id,
            company_id=ctx.company.id,
            from_stage=None,
            to_stage="draft",
            actor_user_id=current_user.id,
            note="Case created",
            created_at=datetime.now(),
        )
    )

    db.commit()
    db.refresh(case)

    return _case_response(db, case).model_dump(mode="json")


@router.get("")
async def list_cases(
    company_id: str = Query(...),
    stage: str | None = Query(default=None),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List visible cases for a company (isolation + visibility enforced)."""
    ctx = get_company_context(company_id, current_user, db)

    stmt = select(Case).where(Case.company_id == ctx.company.id)
    if stage is not None:
        stmt = stmt.where(Case.stage == stage)
    if ctx.role not in ("admin", "analyst"):
        # Restrict to cases the caller is a member of
        visible = db.scalars(
            select(CaseMember.case_id).where(CaseMember.user_id == current_user.id)
        ).all()
        if visible:
            stmt = stmt.where(Case.id.in_(visible))
        else:
            stmt = stmt.where(Case.id.in_([]))

    stmt = stmt.order_by(Case.updated_at.desc())
    rows = db.execute(stmt).scalars().all()

    items: list[dict] = []
    for case in rows:
        member = db.scalar(
            select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == current_user.id)
        )
        if member is not None and access_rank(member.access_level) < 1:
            continue
        if member is None and ctx.role not in ("admin", "analyst"):
            continue

        member_count = db.scalar(
            select(func.count()).select_from(CaseMember).where(CaseMember.case_id == case.id)
        ) or 0
        items.append(
            CaseListItem(
                id=str(case.id),
                company_id=str(case.company_id),
                name=case.name,
                description=case.description,
                owner_user_id=str(case.owner_user_id),
                stage=case.stage,
                created_at=case.created_at,
                updated_at=case.updated_at,
                member_count=member_count,
            ).model_dump(mode="json")
        )

    return items


@router.get("/{case_id}")
async def get_case_detail(
    case: Case = Depends(get_viewable_case),
    db: Session = Depends(get_db),
):
    return _case_response(db, case).model_dump(mode="json")


@router.patch("/{case_id}")
async def update_case(
    payload: CaseUpdate,
    case: Case = Depends(get_editable_case),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update case name/description (edit access)."""
    if payload.name is not None:
        case.name = payload.name.strip()
    if payload.description is not None:
        case.description = payload.description
    case.updated_at = datetime.now()
    db.commit()
    db.refresh(case)
    return _case_response(db, case).model_dump(mode="json")


@router.post("/{case_id}/stage-transitions")
async def transition_stage(
    payload: StageTransition,
    case: Case = Depends(get_editable_case),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Move a case to a later stage. History is appended, never rewritten."""
    if not next_stage_allowed(case.stage, payload.to_stage):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Cannot transition from {case.stage!r} to {payload.to_stage!r}",
        )

    from_stage = case.stage
    case.stage = payload.to_stage
    case.updated_at = datetime.now()

    db.add(
        CaseStageHistory(
            id=uuid.uuid4(),
            case_id=case.id,
            company_id=case.company_id,
            from_stage=from_stage,
            to_stage=payload.to_stage,
            actor_user_id=current_user.id,
            note=payload.note,
            created_at=datetime.now(),
        )
    )
    db.commit()
    db.refresh(case)

    return _case_response(db, case).model_dump(mode="json")


@router.get("/{case_id}/history")
async def list_case_history(
    case: Case = Depends(get_viewable_case),
    db: Session = Depends(get_db),
):
    return [item.model_dump(mode="json") for item in _case_history_items(db, case)]


@router.get("/{case_id}/members")
async def list_case_members(
    case: Case = Depends(get_viewable_case),
    db: Session = Depends(get_db),
):
    return [m.model_dump(mode="json") for m in _member_items(db, case)]


@router.post("/{case_id}/members", status_code=201)
async def add_case_member(
    payload: CaseMemberAdd,
    case: Case = Depends(get_editable_case),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Add a company member to a case (edit access)."""
    ensure_case_edit(case, current_user, db)

    try:
        target_id = uuid.UUID(payload.user_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid user_id") from exc

    # Target must be a member of the same company (no cross-company adds)
    target_role = company_role(db, case.company_id, target_id)
    if target_role is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="User not found in this company")

    existing = db.scalar(
        select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == target_id)
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="User is already a case member")

    db.add(
        CaseMember(case_id=case.id, user_id=target_id, access_level=payload.access_level, created_by=current_user.id)
    )
    db.commit()

    new_member = db.scalar(
        select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == target_id)
    )
    return CaseMemberResponse(
        case_id=str(new_member.case_id),
        user_id=str(new_member.user_id),
        access_level=new_member.access_level,
        created_by=str(new_member.created_by),
        created_at=new_member.created_at,
    ).model_dump(mode="json")


@router.delete("/{case_id}/members/{user_id}", status_code=200)
async def remove_case_member(
    user_id: str,
    case: Case = Depends(get_editable_case),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a case member (edit access). The last edit-level member cannot be removed."""
    ensure_case_edit(case, current_user, db)

    try:
        target_id = uuid.UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Invalid user_id") from exc

    target = db.scalar(
        select(CaseMember).where(CaseMember.case_id == case.id, CaseMember.user_id == target_id)
    )
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Case member not found")

    # Do not remove the last edit-level member
    edit_rows = db.scalars(
        select(CaseMember).where(
            CaseMember.case_id == case.id,
            CaseMember.access_level.in_(["edit", "approve"]),
        )
    ).all()
    if target.access_level in ("edit", "approve") and len(edit_rows) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Cannot remove the last edit-level member")

    db.delete(target)
    db.commit()
    return {"status": "removed", "user_id": user_id}
