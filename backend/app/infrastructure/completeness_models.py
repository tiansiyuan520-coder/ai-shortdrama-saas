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


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('OWNER', 'EDITOR', 'REVIEWER', 'VIEWER')",
            name="ck_organization_memberships_role",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'DISABLED')", name="ck_organization_memberships_status"
        ),
        UniqueConstraint("organization_id", "user_ref", name="uq_organization_memberships_user"),
        Index("ix_organization_memberships_user", "user_ref", "status"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    user_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProjectMembership(Base):
    __tablename__ = "project_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('OWNER', 'EDITOR', 'REVIEWER', 'VIEWER')",
            name="ck_project_memberships_role",
        ),
        CheckConstraint("status IN ('ACTIVE', 'DISABLED')", name="ck_project_memberships_status"),
        UniqueConstraint("project_id", "user_ref", name="uq_project_memberships_user"),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_project_memberships_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_memberships_project_scope",
            ondelete="CASCADE",
        ),
        Index("ix_project_memberships_user", "user_ref", "status"),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    user_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProjectTypeConversionEvent(Base):
    __tablename__ = "project_type_conversion_events"
    __table_args__ = (
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_project_type_conversion_events_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_type_conversion_events_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_project_type_conversion_events_project_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    from_type: Mapped[str] = mapped_column(String(30), nullable=False)
    to_type: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    profile_revision: Mapped[int] = mapped_column(Integer(), nullable=False)
    preview_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    counts: Mapped[dict[str, int]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ScriptParseDraft(Base):
    __tablename__ = "script_parse_drafts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'CONFIRMED', 'REJECTED')", name="ck_script_parse_drafts_status"
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_script_parse_drafts_scope_id"
        ),
        UniqueConstraint(
            "project_id", "idempotency_key", name="uq_script_parse_drafts_idempotency"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_script_parse_drafts_script_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_script_parse_drafts_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_parse_drafts_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_script_parse_drafts_project_created", "organization_id", "project_id", "created_at"
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    script_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    script_revision_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    source_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    confirmed_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StructuredScriptRewriteDraft(Base):
    __tablename__ = "structured_script_rewrite_drafts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'CONFIRMED', 'REJECTED')",
            name="ck_structured_script_rewrite_drafts_status",
        ),
        CheckConstraint(
            "target_type IN ('SCENE', 'CHARACTER', 'DIALOGUE')",
            name="ck_structured_script_rewrite_drafts_target_type",
        ),
        CheckConstraint(
            "source_digest ~ '^[0-9a-f]{64}$'",
            name="ck_structured_script_rewrite_drafts_source_digest",
        ),
        CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_structured_script_rewrite_drafts_request_digest",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_structured_script_rewrite_drafts_scope_id",
        ),
        UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_structured_script_rewrite_drafts_idempotency",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_structured_script_rewrite_drafts_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "source_structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_structured_script_rewrite_drafts_source_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_structured_script_rewrite_drafts_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "confirmed_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_structured_script_rewrite_drafts_confirmed_version_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_structured_script_rewrite_drafts_project_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_structured_script_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    instruction: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    summary: Mapped[str] = mapped_column(Text(), nullable=False)
    scene_heading: Mapped[str | None] = mapped_column(String(240))
    patches: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False)
    impact_summary: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    source_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    confirmed_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContinuityScanDraft(Base):
    __tablename__ = "continuity_scan_drafts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'CONFIRMED', 'REJECTED')", name="ck_continuity_scan_drafts_status"
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_continuity_scan_drafts_scope_id"
        ),
        UniqueConstraint(
            "project_id", "idempotency_key", name="uq_continuity_scan_drafts_idempotency"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_continuity_scan_drafts_episode_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_continuity_scan_drafts_project_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_continuity_scan_drafts_project_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    episode_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    input_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    findings: Mapped[list[dict[str, object]]] = mapped_column(JSONB, nullable=False, default=list)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    confirmed_issue_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MotionComicPanelDialogue(Base):
    __tablename__ = "motion_comic_panel_dialogues"
    __table_args__ = (
        UniqueConstraint("panel_version_id", "ordinal", name="uq_motion_dialogues_version_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_dialogues_panel_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    panel_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    bubble_type: Mapped[str] = mapped_column(String(30), nullable=False)
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    x: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    y: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    width: Mapped[int] = mapped_column(Integer(), nullable=False, default=100)
    height: Mapped[int] = mapped_column(Integer(), nullable=False, default=100)


class MotionComicPanelLayer(Base):
    __tablename__ = "motion_comic_panel_layers"
    __table_args__ = (
        UniqueConstraint("panel_version_id", "ordinal", name="uq_motion_layers_version_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_layers_panel_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    panel_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    layer_type: Mapped[str] = mapped_column(String(30), nullable=False)
    asset_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    media_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    note: Mapped[str] = mapped_column(Text(), nullable=False, default="")


class MotionComicPanelMotion(Base):
    __tablename__ = "motion_comic_panel_motions"
    __table_args__ = (
        UniqueConstraint("panel_version_id", "ordinal", name="uq_motion_motions_version_ordinal"),
        CheckConstraint("end_ms > start_ms", name="ck_motion_motions_time"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "panel_version_id"],
            [
                "motion_comic_panel_versions.organization_id",
                "motion_comic_panel_versions.project_id",
                "motion_comic_panel_versions.id",
            ],
            name="fk_motion_motions_panel_scope",
            ondelete="RESTRICT",
        ),
    )
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    panel_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)
    motion_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_ordinal: Mapped[int | None] = mapped_column(Integer())
    start_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    end_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    amount: Mapped[float] = mapped_column(nullable=False, default=0)
    direction: Mapped[str] = mapped_column(String(30), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
