"""SQLAlchemy models for the Phase 1 foundation.

These mirror database/migrations/0001_foundation.sql exactly (the SQL file is
the canonical schema for Supabase). Columns are intentionally identical so a
Supabase-backed app and the SQLite-backed tests behave the same.

IDs are UUIDs (stored as CHAR(32) in SQLite, native uuid in Postgres).
Stage history is append-only (the Supabase migration adds a trigger; the
backend never updates or deletes rows).
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def new_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(64), unique=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    roles: Mapped[list[UserRole]] = relationship(back_populates="company")
    cases: Mapped[list[Case]] = relationship(back_populates="company")


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    email: Mapped[str] = mapped_column(String(320))
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class UserRole(Base):
    __tablename__ = "user_roles"

    __table_args__ = {"sqlite_autoincrement": False}  # noqa: RUF012 - SQLAlchemy composite-PK idiom

    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    role: Mapped[str] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    company: Mapped[Company] = relationship(back_populates="roles")


class BusinessUnit(Base):
    __tablename__ = "business_units"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class UserBusinessUnit(Base):
    __tablename__ = "user_business_units"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    business_unit_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("business_units.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(32))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    token_prefix: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    company: Mapped[Company] = relationship(lazy="joined")


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    stage: Mapped[str] = mapped_column(String(32), default="draft")
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(), onupdate=lambda: datetime.now()
    )

    company: Mapped[Company] = relationship(back_populates="cases")
    members: Mapped[list[CaseMember]] = relationship(back_populates="case", cascade="all, delete-orphan")
    history: Mapped[list[CaseStageHistory]] = relationship(back_populates="case", cascade="all, delete-orphan")


class CaseMember(Base):
    __tablename__ = "case_members"

    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    access_level: Mapped[str] = mapped_column(String(16), default="view")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    case: Mapped[Case] = relationship(back_populates="members")


class CaseStageHistory(Base):
    __tablename__ = "case_stages_history"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    case_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("cases.id", ondelete="CASCADE"))
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id", ondelete="CASCADE"))
    from_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_stage: Mapped[str] = mapped_column(String(32))
    actor_user_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    note: Mapped[str] = mapped_column(Text, default="", server_default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    case: Mapped[Case] = relationship(back_populates="history")


# ---------------------------------------------------------------------------
# Phase 2 — agent infrastructure
# ---------------------------------------------------------------------------
class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    agent_type: Mapped[str] = mapped_column(String(64), index=True)
    name: Mapped[str] = mapped_column(String(200))
    input_json: Mapped[str] = mapped_column(Text, default="{}")
    dependencies_json: Mapped[str] = mapped_column(Text, default="[]")
    priority: Mapped[int] = mapped_column(nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(nullable=False, default=3)
    timeout_seconds: Mapped[int] = mapped_column(nullable=False, default=60)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(nullable=False, default=0)
    output_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("company_id", "idempotency_key", name="uq_agent_tasks_company_idempotency"),
    )


class AgentEvent(Base):
    __tablename__ = "agent_events"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("agent_tasks.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(nullable=False, index=True)
    event: Mapped[str] = mapped_column(String(64), index=True)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class AgentMemory(Base):
    __tablename__ = "agent_memory"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    key: Mapped[str] = mapped_column(String(256), index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    source_agent_id: Mapped[str] = mapped_column(String(64), default="")
    source_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


# ---------------------------------------------------------------------------
# Phase 3 — data intelligence
# ---------------------------------------------------------------------------
class DataSource(Base):
    """A logical grouping of a company's data files (e.g. "billing feed")."""

    __tablename__ = "data_sources"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    files: Mapped[list[DataFile]] = relationship(back_populates="source")


class DataFile(Base):
    """An uploaded source file: original bytes preserved, parsed + profiled."""

    __tablename__ = "data_files"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("data_sources.id", ondelete="SET NULL"), nullable=True, index=True
    )
    original_name: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(128))
    file_format: Mapped[str] = mapped_column(String(16))
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="uploaded")
    row_count: Mapped[int | None] = mapped_column(nullable=True)
    rows_stored: Mapped[int] = mapped_column(default=0)
    rows_truncated: Mapped[bool] = mapped_column(default=False)
    column_count: Mapped[int | None] = mapped_column(nullable=True)
    quality_score: Mapped[float | None] = mapped_column(nullable=True)
    quality_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    profile_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    proposal_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    cleaned_row_count: Mapped[int | None] = mapped_column(nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    source: Mapped[DataSource | None] = relationship(back_populates="files")
    rows: Mapped[list[DataRow]] = relationship(back_populates="file", cascade="all, delete-orphan")
    blob: Mapped[DataFileBlob | None] = relationship(back_populates="file", cascade="all, delete-orphan")


class DataFileBlob(Base):
    """Original bytes of an uploaded file, preserved byte-for-byte.

    Kept in a side table (not inline on data_files) so list/detail queries
    never read it. Stored in the database so the app works in a serverless,
    read-only-filesystem environment without external storage infrastructure.
    """

    __tablename__ = "data_file_blobs"

    file_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("data_files.id", ondelete="CASCADE"), primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    file: Mapped[DataFile] = relationship(back_populates="blob")


class DataRow(Base):
    """A single parsed row of a file's raw data (capped, never mutated)."""

    __tablename__ = "data_rows"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    file_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("data_files.id", ondelete="CASCADE"), index=True)
    row_index: Mapped[int] = mapped_column(nullable=False)
    cells_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())

    file: Mapped[DataFile] = relationship(back_populates="rows")


class DataCleaningLog(Base):
    """Append-only record of every cleaning transformation applied to a file."""

    __tablename__ = "data_cleaning_log"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("data_files.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(64))
    column_name: Mapped[str | None] = mapped_column(String(256), nullable=True)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    reversible: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


# ---------------------------------------------------------------------------
# Phase 5 — investigation & verification
# ---------------------------------------------------------------------------
class EvidenceItem(Base):
    """Append-only evidence record tied to a finding fingerprint.

    Evidence is the traceable support for a finding: what was claimed, from
    which source records, and by whom. It is never rewritten — a correction
    is a new record (the investigation report lists missing evidence).
    """

    __tablename__ = "evidence_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    finding_key: Mapped[str] = mapped_column(String(512), index=True)
    claim: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32))  # supporting | contradicting | missing_evidence
    source_records_json: Mapped[str] = mapped_column(Text, default="[]")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class InvestigationReport(Base):
    """Deterministic investigation report for one finding.

    Every conclusion carries its source records; hypotheses are explicitly
    labelled unverified and are never presented as facts.
    """

    __tablename__ = "investigation_reports"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "agent_task_id", "finding_key",
            name="uq_investigation_reports_task_finding",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    finding_key: Mapped[str] = mapped_column(String(512), index=True)
    agent_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(48))
    confirmed_facts_json: Mapped[str] = mapped_column(Text, default="[]")
    supported_interpretations_json: Mapped[str] = mapped_column(Text, default="[]")
    unverified_hypotheses_json: Mapped[str] = mapped_column(Text, default="[]")
    missing_information_json: Mapped[str] = mapped_column(Text, default="[]")
    root_causes_json: Mapped[str] = mapped_column(Text, default="[]")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class RiskAssessment(Base):
    """Deterministic risk assessment for one finding — factors, never magic scores."""

    __tablename__ = "risk_assessments"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "agent_task_id", "finding_key",
            name="uq_risk_assessments_task_finding",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    finding_key: Mapped[str] = mapped_column(String(512), index=True)
    agent_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    overall: Mapped[str] = mapped_column(String(16))  # low | medium | high
    factors_json: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())


class VerificationResult(Base):
    """Independent verification of a finding — the outcome of the verification gate.

    verdict is one of: verified | verified_with_limitations |
    requires_additional_evidence | rejected | unable_to_verify.
    """

    __tablename__ = "verification_results"

    __table_args__ = (
        UniqueConstraint(
            "company_id", "agent_task_id", "finding_key",
            name="uq_verification_results_task_finding",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("cases.id", ondelete="CASCADE"), nullable=True, index=True
    )
    finding_key: Mapped[str] = mapped_column(String(512), index=True)
    agent_task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    verdict: Mapped[str] = mapped_column(String(48))
    checks_json: Mapped[str] = mapped_column(Text, default="{}")
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now())
