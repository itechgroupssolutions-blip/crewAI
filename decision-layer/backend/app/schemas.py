"""Pydantic request/response models for the Decision Layer API."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.services.stages import COMPANY_ROLES, STAGE_FLOW

_STAGE_SET = set(STAGE_FLOW)


# ---------------------------------------------------------------------------
# Auth / profile
# ---------------------------------------------------------------------------
class MeResponse(BaseModel):
    id: str
    email: str
    display_name: str | None = None
    companies: list["CompanySummary"] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Companies
# ---------------------------------------------------------------------------
class CompanySummary(BaseModel):
    id: str
    name: str
    slug: str
    role: str


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=64)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    slug: str | None = Field(default=None, min_length=2, max_length=64)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v):
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("Name is required")
        return v


class CompanyResponse(BaseModel):
    id: str
    name: str
    slug: str
    created_at: datetime
    role: str


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------
class InvitationCreate(BaseModel):
    email: EmailStr
    role: str
    expires_in_days: int = Field(default=7, ge=1, le=14)

    @field_validator("role")
    @classmethod
    def _role_valid(cls, v: str) -> str:
        if v not in COMPANY_ROLES:
            raise ValueError(f"Role must be one of {COMPANY_ROLES}")
        return v


class InvitationCreatedResponse(BaseModel):
    id: str
    company_id: str
    email: str
    role: str
    token: str  # revealed once — store it yourself; we never persist the raw token
    token_prefix: str
    expires_at: datetime
    used_at: datetime | None = None


class InvitationSummary(BaseModel):
    id: str
    company_id: str
    email: str
    role: str
    expires_at: datetime
    used_at: datetime | None = None
    token_prefix: str


class InviteAccept(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class InviteAcceptResponse(BaseModel):
    company_id: str
    company_name: str
    role: str


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------
class CaseCreate(BaseModel):
    company_id: str
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=5000)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v


class CaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class StageTransition(BaseModel):
    to_stage: str
    note: str = Field(default="", max_length=2000)

    @field_validator("to_stage")
    @classmethod
    def _stage_valid(cls, v: str) -> str:
        if v not in _STAGE_SET:
            raise ValueError(f"Stage must be one of {sorted(_STAGE_SET)}")
        return v


class CaseHistoryItem(BaseModel):
    id: str
    from_stage: str | None = None
    to_stage: str
    actor_user_id: str
    note: str
    created_at: datetime


class CaseMemberAdd(BaseModel):
    user_id: str
    access_level: str = "view"

    @field_validator("access_level")
    @classmethod
    def _access_valid(cls, v: str) -> str:
        if v not in ("view", "comment", "edit", "approve"):
            raise ValueError("Access level must be one of view/comment/edit/approve")
        return v


class CaseMemberResponse(BaseModel):
    case_id: str
    user_id: str
    access_level: str
    created_by: str
    created_at: datetime


class CaseResponse(BaseModel):
    id: str
    company_id: str
    name: str
    description: str
    owner_user_id: str
    stage: str
    created_by: str | None
    created_at: datetime
    updated_at: datetime
    members: list[CaseMemberResponse] = Field(default_factory=list)
    history: list[CaseHistoryItem] = Field(default_factory=list)


class CaseListItem(BaseModel):
    id: str
    company_id: str
    name: str
    description: str
    owner_user_id: str
    stage: str
    created_at: datetime
    updated_at: datetime
    member_count: int = 0


# ---------------------------------------------------------------------------
# Team / overview
# ---------------------------------------------------------------------------
class TeamMember(BaseModel):
    user_id: str
    email: str
    display_name: str | None
    role: str
    created_at: datetime


class OverviewResponse(BaseModel):
    company_id: str
    company_name: str
    company_slug: str
    case_counts: dict[str, int]
    total_cases: int
    total_members: int
    stage_distribution: dict[str, int]
    recent_history: list[CaseHistoryItem]


class SourceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("description")
    @classmethod
    def _desc_trim(cls, v: str) -> str:
        return v.strip()
