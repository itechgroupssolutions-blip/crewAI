"""Overview endpoint: company-level signal (counts + recent activity)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.models import Case, CaseStageHistory, Profile, UserRole
from app.db.session import get_db
from app.schemas import CaseHistoryItem
from app.services.stages import STAGE_FLOW

router = APIRouter(tags=["overview"])


@router.get("/overview")
async def overview(
    company_id: str = Query(...),
    current_user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Overview signal for the given company (member-only)."""
    from app.api.deps import get_company_context

    ctx = get_company_context(company_id, current_user, db)

    rows = db.execute(
        select(Case.stage, func.count())
        .where(Case.company_id == ctx.company.id)
        .group_by(Case.stage)
    ).all()
    counts = {stage: 0 for stage in STAGE_FLOW}
    for stage, count in rows:
        counts[stage] = count

    member_count = db.scalar(
        select(func.count()).select_from(UserRole).where(UserRole.company_id == ctx.company.id)
    ) or 0

    recent = db.execute(
        select(CaseStageHistory)
        .where(CaseStageHistory.company_id == ctx.company.id)
        .order_by(CaseStageHistory.created_at.desc())
        .limit(10)
    ).scalars().all()

    recent_items = [
        CaseHistoryItem(
            id=str(h.id),
            from_stage=h.from_stage,
            to_stage=h.to_stage,
            actor_user_id=str(h.actor_user_id),
            note=h.note,
            created_at=h.created_at,
        )
        for h in recent
    ]

    return {
        "company_id": str(ctx.company.id),
        "company_name": ctx.company.name,
        "company_slug": ctx.company.slug,
        "case_counts": counts,
        "total_cases": sum(counts.values()),
        "total_members": member_count,
        "stage_distribution": {s: counts[s] for s in STAGE_FLOW},
        "recent_history": [item.model_dump(mode="json") for item in recent_items],
    }
