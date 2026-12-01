from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import Base


class TextGenerationDraft(Base):
    __tablename__ = "text_generation_drafts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'ACCEPTED', 'REJECTED')",
            name="ck_text_generation_drafts_status",
        ),
        CheckConstraint(
            "task_type IN ("
            "'STORY_DIRECTION_CARD', 'CHARACTER_CARD', 'EPISODE_OUTLINE', 'SCRIPT_DRAFT', "
            "'STORYBOARD_BREAKDOWN', 'CONTINUITY_CHECK', 'LOCAL_REWRITE')",
            name="ck_text_generation_drafts_task_type",
        ),
        CheckConstraint(
            "target_type IN ('PROJECT', 'SCRIPT', 'EPISODE', 'ASSET', 'STORYBOARD', 'SHOT')",
            name="ck_text_generation_drafts_target_type",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_text_generation_drafts_scope_id",
        ),
        UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_text_generation_drafts_idempotency",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_text_generation_drafts_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_text_generation_drafts_project_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
        Index(
            "ix_text_generation_drafts_project_target",
            "project_id",
            "target_type",
            "target_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    current_revision_no: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    accepted_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    accepted_version_type: Mapped[str | None] = mapped_column(String(40))
    accept_mode: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TextGenerationDraftRevision(Base):
    __tablename__ = "text_generation_draft_revisions"
    __table_args__ = (
        CheckConstraint(
            "origin IN ('MODEL', 'USER_EDIT')",
            name="ck_text_generation_draft_revisions_origin",
        ),
        CheckConstraint(
            "task_profile IN ('FAST', 'DEEP')",
            name="ck_text_generation_draft_revisions_task_profile",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ERROR')",
            name="ck_text_generation_draft_revisions_status",
        ),
        UniqueConstraint(
            "draft_id",
            "revision_no",
            name="uq_text_generation_draft_revisions_draft_revision",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_text_generation_draft_revisions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "draft_id"],
            [
                "text_generation_drafts.organization_id",
                "text_generation_drafts.project_id",
                "text_generation_drafts.id",
            ],
            name="fk_text_generation_draft_revisions_draft_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_text_generation_draft_revisions_draft",
            "draft_id",
            "revision_no",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    draft_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    revision_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    origin: Mapped[str] = mapped_column(String(20), nullable=False, default="MODEL")
    task_profile: Mapped[str] = mapped_column(String(20), nullable=False, default="FAST")
    input_summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    context_refs: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    structured_payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    diff_vs_previous: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    model_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    input_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    request_id: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    error_code: Mapped[str | None] = mapped_column(String(80))
    error_summary: Mapped[str | None] = mapped_column(Text())
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
