from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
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


class GovernanceScoped:
    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    project_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey("projects.id", ondelete="RESTRICT"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Prompt(Base, GovernanceScoped):
    __tablename__ = "prompts"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('SCRIPT', 'EPISODE', 'SCENE', 'SHOT', 'STORYBOARD', "
            "'ASSET', 'ASSET_VERSION', 'CHARACTER_STATE')",
            name="ck_prompts_target_type",
        ),
        CheckConstraint("status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')", name="ck_prompts_status"),
        CheckConstraint("revision >= 1", name="ck_prompts_revision"),
        UniqueConstraint(
            "project_id",
            "purpose",
            "target_type",
            "target_id",
            name="uq_prompts_project_target_purpose",
        ),
        UniqueConstraint("organization_id", "project_id", "id", name="uq_prompts_scope_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "purpose",
            "target_type",
            "target_id",
            "id",
            name="uq_prompts_scope_purpose_target_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_prompts_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            ["prompt_versions.prompt_id", "prompt_versions.id"],
            name="fk_prompts_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    purpose: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class PromptVersion(Base, GovernanceScoped):
    __tablename__ = "prompt_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_prompt_versions_number"),
        CheckConstraint("schema_version >= 1", name="ck_prompt_versions_schema"),
        CheckConstraint(
            "content_digest ~ '^[0-9a-f]{64}$'", name="ck_prompt_versions_content_digest"
        ),
        CheckConstraint("basis_digest ~ '^[0-9a-f]{64}$'", name="ck_prompt_versions_basis_digest"),
        UniqueConstraint("prompt_id", "version_no", name="uq_prompt_versions_number"),
        UniqueConstraint("prompt_id", "id", name="uq_prompt_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_prompt_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prompt_id"],
            ["prompts.organization_id", "prompts.project_id", "prompts.id"],
            name="fk_prompt_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    prompt_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    instruction: Mapped[str] = mapped_column(Text(), nullable=False)
    negative_prompt: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    adapter_key: Mapped[str] = mapped_column(String(80), nullable=False, default="")
    adapter_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    generation_purpose: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    generation_task_ref: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")


class PromptReferenceSlot(Base, GovernanceScoped):
    __tablename__ = "prompt_reference_slots"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('ASSET_VERSION', 'ASSET_VARIANT_VERSION', "
            "'CHARACTER_STATE_VERSION', 'CHARACTER_OUTFIT_VERSION', "
            "'STRUCTURED_SCRIPT_VERSION', 'SCENE_VERSION', 'SHOT_VERSION', "
            "'STORYBOARD_VERSION', 'PROMPT_VERSION', "
            "'PRODUCTION_ARTIFACT_VERSION', 'MEDIA')",
            name="ck_prompt_reference_slots_source_type",
        ),
        CheckConstraint("ordinal >= 0", name="ck_prompt_reference_slots_ordinal"),
        CheckConstraint(
            "source_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_prompt_reference_slots_digest",
        ),
        UniqueConstraint(
            "prompt_version_id",
            "slot_key",
            name="uq_prompt_reference_slots_key",
        ),
        UniqueConstraint(
            "prompt_version_id",
            "ordinal",
            name="uq_prompt_reference_slots_ordinal",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prompt_version_id"],
            [
                "prompt_versions.organization_id",
                "prompt_versions.project_id",
                "prompt_versions.id",
            ],
            name="fk_prompt_reference_slots_version_scope",
            ondelete="RESTRICT",
        ),
    )
    prompt_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    slot_key: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    required: Mapped[bool] = mapped_column(nullable=False, default=True)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    source_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)


class PromptConstraint(Base, GovernanceScoped):
    __tablename__ = "prompt_constraints"
    __table_args__ = (
        CheckConstraint(
            "constraint_type IN ('NEGATIVE', 'CONTINUITY', 'CONTENT', 'PLATFORM')",
            name="ck_prompt_constraints_type",
        ),
        CheckConstraint("ordinal >= 0", name="ck_prompt_constraints_ordinal"),
        UniqueConstraint(
            "prompt_version_id",
            "constraint_type",
            "ordinal",
            name="uq_prompt_constraints_type_ordinal",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prompt_version_id"],
            [
                "prompt_versions.organization_id",
                "prompt_versions.project_id",
                "prompt_versions.id",
            ],
            name="fk_prompt_constraints_version_scope",
            ondelete="RESTRICT",
        ),
    )
    prompt_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    constraint_type: Mapped[str] = mapped_column(String(20), nullable=False)
    text: Mapped[str] = mapped_column(Text(), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)


class ReviewDecision(Base, GovernanceScoped):
    __tablename__ = "review_decisions"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('STRUCTURED_SCRIPT_VERSION', 'ASSET_VERSION', "
            "'ASSET_VARIANT_VERSION', 'CHARACTER_STATE_VERSION', "
            "'CHARACTER_OUTFIT_VERSION', 'SCENE_VERSION', 'SHOT_VERSION', "
            "'STORYBOARD_VERSION', 'PROMPT_VERSION', 'PRODUCTION_ARTIFACT_VERSION')",
            name="ck_review_decisions_target_type",
        ),
        CheckConstraint(
            "decision IN ('APPROVED', 'REJECTED', 'CHANGES_REQUESTED')",
            name="ck_review_decisions_decision",
        ),
        CheckConstraint(
            "target_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_review_decisions_content_digest",
        ),
        CheckConstraint(
            "target_basis_digest ~ '^[0-9a-f]{64}$'",
            name="ck_review_decisions_basis_digest",
        ),
        CheckConstraint(
            "pg_column_size(extra_evidence) <= 16384",
            name="ck_review_decisions_evidence_size",
        ),
        CheckConstraint(
            "extra_evidence_schema_version >= 1",
            name="ck_review_decisions_evidence_schema",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_review_decisions_scope_id"
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "supersedes_review_id",
            name="uq_review_decisions_supersedes",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "supersedes_review_id"],
            [
                "review_decisions.organization_id",
                "review_decisions.project_id",
                "review_decisions.id",
            ],
            name="fk_review_decisions_supersedes_scope",
            ondelete="RESTRICT",
        ),
    )
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    target_basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    review_type: Mapped[str] = mapped_column(String(80), nullable=False)
    decision: Mapped[str] = mapped_column(String(30), nullable=False)
    reviewer_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    reviewer_role: Mapped[str] = mapped_column(String(80), nullable=False)
    note: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    decided_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    supersedes_review_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    extra_evidence: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    extra_evidence_schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    extra_evidence_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")


class ReviewEvidenceRef(Base, GovernanceScoped):
    __tablename__ = "review_evidence_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_review_evidence_refs_ordinal"),
        CheckConstraint(
            "source_type IN ('ASSET_VERSION', 'ASSET_VARIANT_VERSION', "
            "'CHARACTER_STATE_VERSION', 'CHARACTER_OUTFIT_VERSION', "
            "'STRUCTURED_SCRIPT_VERSION', 'SCENE_VERSION', 'SHOT_VERSION', "
            "'STORYBOARD_VERSION', 'PROMPT_VERSION', "
            "'PRODUCTION_ARTIFACT_VERSION', 'MEDIA')",
            name="ck_review_evidence_refs_source_type",
        ),
        CheckConstraint(
            "source_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_review_evidence_refs_digest",
        ),
        UniqueConstraint(
            "review_id",
            "source_type",
            "source_id",
            "source_version_id",
            "role",
            name="uq_review_evidence_refs_target",
        ),
        UniqueConstraint("review_id", "ordinal", name="uq_review_evidence_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "review_id"],
            [
                "review_decisions.organization_id",
                "review_decisions.project_id",
                "review_decisions.id",
            ],
            name="fk_review_evidence_refs_review_scope",
            ondelete="RESTRICT",
        ),
    )
    review_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)


class ProductionVersionLock(Base, GovernanceScoped):
    __tablename__ = "production_version_locks"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('STRUCTURED_SCRIPT_VERSION', 'ASSET_VERSION', "
            "'ASSET_VARIANT_VERSION', 'CHARACTER_STATE_VERSION', "
            "'CHARACTER_OUTFIT_VERSION', 'SCENE_VERSION', 'SHOT_VERSION', "
            "'STORYBOARD_VERSION', 'PROMPT_VERSION', 'PRODUCTION_ARTIFACT_VERSION')",
            name="ck_production_version_locks_target_type",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'RELEASED')",
            name="ck_production_version_locks_status",
        ),
        CheckConstraint(
            "target_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_version_locks_content_digest",
        ),
        CheckConstraint(
            "target_basis_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_version_locks_basis_digest",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_production_version_locks_scope_id"
        ),
        Index(
            "uq_production_version_locks_active_target",
            "organization_id",
            "project_id",
            "target_type",
            "target_version_id",
            unique=True,
            postgresql_where="status = 'ACTIVE'",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "review_decision_id"],
            [
                "review_decisions.organization_id",
                "review_decisions.project_id",
                "review_decisions.id",
            ],
            name="fk_production_version_locks_review_scope",
            ondelete="RESTRICT",
        ),
    )
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    target_basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    review_decision_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    locked_by: Mapped[str] = mapped_column(String(120), nullable=False)
    lock_reason: Mapped[str] = mapped_column(Text(), nullable=False)
    released_by: Mapped[str | None] = mapped_column(String(120))
    release_reason: Mapped[str | None] = mapped_column(Text())
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductionVersionLockEvent(Base, GovernanceScoped):
    __tablename__ = "production_version_lock_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('LOCKED', 'RELEASED')",
            name="ck_production_version_lock_events_type",
        ),
        UniqueConstraint("lock_id", "seq", name="uq_production_version_lock_events_seq"),
        CheckConstraint("seq >= 1", name="ck_production_version_lock_events_seq"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "lock_id"],
            [
                "production_version_locks.organization_id",
                "production_version_locks.project_id",
                "production_version_locks.id",
            ],
            name="fk_production_version_lock_events_lock_scope",
            ondelete="RESTRICT",
        ),
    )
    lock_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    seq: Mapped[int] = mapped_column(Integer(), nullable=False)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str] = mapped_column(Text(), nullable=False)


class ContinuityIssue(Base, GovernanceScoped):
    __tablename__ = "continuity_issues"
    __table_args__ = (
        CheckConstraint(
            "issue_type IN ('CHARACTER', 'COSTUME', 'PROP', 'SPACE', 'TIME', "
            "'KNOWLEDGE', 'DIALOGUE', 'VISUAL')",
            name="ck_continuity_issues_type",
        ),
        CheckConstraint(
            "severity IN ('INFO', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="ck_continuity_issues_severity",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'WAIVED')",
            name="ck_continuity_issues_status",
        ),
        UniqueConstraint(
            "organization_id", "project_id", "id", name="uq_continuity_issues_scope_id"
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_continuity_issues_project_scope",
            ondelete="RESTRICT",
        ),
    )
    episode_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    scene_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    shot_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    asset_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    issue_type: Mapped[str] = mapped_column(String(20), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str] = mapped_column(Text(), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")
    source_version_type: Mapped[str | None] = mapped_column(String(40))
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    downstream_version_type: Mapped[str | None] = mapped_column(String(40))
    downstream_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    resolved_by: Mapped[str | None] = mapped_column(String(120))
    resolution_note: Mapped[str | None] = mapped_column(Text())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ContinuityIssueEvidenceRef(Base, GovernanceScoped):
    __tablename__ = "continuity_issue_evidence_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_continuity_issue_evidence_refs_ordinal"),
        CheckConstraint(
            "source_type IN ('ASSET_VERSION', 'ASSET_VARIANT_VERSION', "
            "'CHARACTER_STATE_VERSION', 'CHARACTER_OUTFIT_VERSION', "
            "'STRUCTURED_SCRIPT_VERSION', 'SCENE_VERSION', 'SHOT_VERSION', "
            "'STORYBOARD_VERSION', 'PROMPT_VERSION', "
            "'PRODUCTION_ARTIFACT_VERSION', 'MEDIA')",
            name="ck_continuity_issue_evidence_refs_source_type",
        ),
        CheckConstraint(
            "source_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_continuity_issue_evidence_refs_digest",
        ),
        UniqueConstraint(
            "issue_id",
            "source_type",
            "source_id",
            "source_version_id",
            "role",
            name="uq_continuity_issue_evidence_refs_target",
        ),
        UniqueConstraint("issue_id", "ordinal", name="uq_continuity_issue_evidence_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "issue_id"],
            [
                "continuity_issues.organization_id",
                "continuity_issues.project_id",
                "continuity_issues.id",
            ],
            name="fk_continuity_issue_evidence_refs_issue_scope",
            ondelete="RESTRICT",
        ),
    )
    issue_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)


class ContinuityIssueEvent(Base, GovernanceScoped):
    __tablename__ = "continuity_issue_events"
    __table_args__ = (
        CheckConstraint("seq >= 1", name="ck_continuity_issue_events_seq"),
        CheckConstraint(
            "status IN ('OPEN', 'ACKNOWLEDGED', 'RESOLVED', 'WAIVED')",
            name="ck_continuity_issue_events_status",
        ),
        UniqueConstraint("issue_id", "seq", name="uq_continuity_issue_events_seq"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "issue_id"],
            [
                "continuity_issues.organization_id",
                "continuity_issues.project_id",
                "continuity_issues.id",
            ],
            name="fk_continuity_issue_events_issue_scope",
            ondelete="RESTRICT",
        ),
    )
    issue_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    seq: Mapped[int] = mapped_column(Integer(), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str] = mapped_column(Text(), nullable=False)


class ProductionArtifact(Base, GovernanceScoped):
    __tablename__ = "production_artifacts"
    __table_args__ = (
        CheckConstraint(
            "currency_status IN ('CURRENT', 'STALE', 'BLOCKED', 'MISSING')",
            name="ck_production_artifacts_currency",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_production_artifacts_status",
        ),
        CheckConstraint("revision >= 1", name="ck_production_artifacts_revision"),
        UniqueConstraint(
            "project_id",
            "artifact_type",
            "target_type",
            "target_id",
            "name",
            name="uq_production_artifacts_target_name",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_artifacts_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_production_artifacts_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["id", "current_version_id"],
            [
                "production_artifact_versions.artifact_id",
                "production_artifact_versions.id",
            ],
            name="fk_production_artifacts_current_version",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    current_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    currency_status: Mapped[str] = mapped_column(String(20), nullable=False, default="MISSING")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ProductionArtifactVersion(Base, GovernanceScoped):
    __tablename__ = "production_artifact_versions"
    __table_args__ = (
        CheckConstraint("version_no >= 1", name="ck_production_artifact_versions_number"),
        CheckConstraint(
            "payload_schema_version >= 1",
            name="ck_production_artifact_versions_schema",
        ),
        CheckConstraint(
            "pg_column_size(payload) <= 16384",
            name="ck_production_artifact_versions_payload_size",
        ),
        CheckConstraint(
            "content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_artifact_versions_content_digest",
        ),
        CheckConstraint(
            "basis_digest ~ '^[0-9a-f]{64}$'",
            name="ck_production_artifact_versions_basis_digest",
        ),
        UniqueConstraint(
            "artifact_id", "version_no", name="uq_production_artifact_versions_number"
        ),
        UniqueConstraint("artifact_id", "id", name="uq_production_artifact_versions_parent_id"),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_production_artifact_versions_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_production_artifact_versions_parent_scope",
            ondelete="RESTRICT",
        ),
    )
    artifact_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    payload_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    payload_schema_version: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    summary: Mapped[str] = mapped_column(Text(), nullable=False, default="")
    content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    basis_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False, default="development-user")


class ArtifactInput(Base, GovernanceScoped):
    __tablename__ = "artifact_inputs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_artifact_inputs_ordinal"),
        CheckConstraint(
            "source_type IN ('ASSET_VERSION', 'ASSET_VARIANT_VERSION', "
            "'CHARACTER_STATE_VERSION', 'CHARACTER_OUTFIT_VERSION', "
            "'STRUCTURED_SCRIPT_VERSION', 'SCENE_VERSION', 'SHOT_VERSION', "
            "'STORYBOARD_VERSION', 'PROMPT_VERSION', "
            "'PRODUCTION_ARTIFACT_VERSION', 'MEDIA')",
            name="ck_artifact_inputs_source_type",
        ),
        CheckConstraint(
            "source_content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_artifact_inputs_digest",
        ),
        UniqueConstraint(
            "artifact_version_id",
            "ordinal",
            name="uq_artifact_inputs_ordinal",
        ),
        UniqueConstraint(
            "artifact_version_id",
            "source_type",
            "source_id",
            "source_version_id",
            "role",
            name="uq_artifact_inputs_target_role",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_artifact_inputs_version_scope",
            ondelete="RESTRICT",
        ),
    )
    artifact_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    source_content_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)


class ArtifactMediaRef(Base, GovernanceScoped):
    __tablename__ = "artifact_media_refs"
    __table_args__ = (
        CheckConstraint("ordinal >= 0", name="ck_artifact_media_refs_ordinal"),
        CheckConstraint("media_sha256 ~ '^[0-9a-f]{64}$'", name="ck_artifact_media_refs_digest"),
        UniqueConstraint(
            "artifact_version_id", "media_id", "role", name="uq_artifact_media_refs_target"
        ),
        UniqueConstraint("artifact_version_id", "ordinal", name="uq_artifact_media_refs_ordinal"),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_artifact_media_refs_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_artifact_media_refs_media_scope",
            ondelete="RESTRICT",
        ),
    )
    artifact_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(80), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)


class ArtifactDependencyEdge(Base, GovernanceScoped):
    __tablename__ = "artifact_dependency_edges"
    __table_args__ = (
        CheckConstraint(
            "(upstream_artifact_version_id IS NOT NULL)::integer + "
            "(upstream_business_version_id IS NOT NULL)::integer = 1",
            name="ck_artifact_dependency_edges_upstream",
        ),
        CheckConstraint(
            "upstream_artifact_version_id IS NULL OR "
            "upstream_artifact_version_id <> downstream_artifact_version_id",
            name="ck_artifact_dependency_edges_no_self",
        ),
        CheckConstraint("ordinal >= 0", name="ck_artifact_dependency_edges_ordinal"),
        CheckConstraint(
            "upstream_business_type IS NULL OR upstream_business_type IN "
            "('ASSET_VERSION', 'ASSET_VARIANT_VERSION', 'CHARACTER_STATE_VERSION', "
            "'CHARACTER_OUTFIT_VERSION', 'STRUCTURED_SCRIPT_VERSION', "
            "'SCENE_VERSION', 'SHOT_VERSION', 'STORYBOARD_VERSION', "
            "'PROMPT_VERSION', 'PRODUCTION_ARTIFACT_VERSION', 'MEDIA')",
            name="ck_artifact_dependency_edges_business_type",
        ),
        UniqueConstraint(
            "downstream_artifact_version_id",
            "relation_type",
            "upstream_artifact_version_id",
            "upstream_business_version_id",
            name="uq_artifact_dependency_edges_target",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "upstream_artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_artifact_dependency_edges_upstream_artifact_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "downstream_artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_artifact_dependency_edges_downstream_artifact_scope",
            ondelete="RESTRICT",
        ),
    )
    upstream_artifact_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    upstream_business_type: Mapped[str | None] = mapped_column(String(40))
    upstream_business_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    upstream_business_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    downstream_artifact_version_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    relation_type: Mapped[str] = mapped_column(String(80), nullable=False)
    ordinal: Mapped[int] = mapped_column(Integer(), nullable=False)


class ArtifactStaleEvent(Base, GovernanceScoped):
    __tablename__ = "artifact_stale_events"
    __table_args__ = (
        CheckConstraint(
            "trigger_type IN ('BUSINESS_VERSION', 'ARTIFACT_VERSION', 'RECALCULATION')",
            name="ck_artifact_stale_events_trigger",
        ),
        CheckConstraint(
            "previous_status IN ('CURRENT', 'STALE', 'BLOCKED', 'MISSING')",
            name="ck_artifact_stale_events_previous",
        ),
        CheckConstraint(
            "new_status IN ('CURRENT', 'STALE', 'BLOCKED', 'MISSING')",
            name="ck_artifact_stale_events_new",
        ),
        CheckConstraint("propagation_depth >= 0", name="ck_artifact_stale_events_depth"),
        UniqueConstraint(
            "artifact_id",
            "propagation_key",
            name="uq_artifact_stale_events_once",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_artifact_stale_events_artifact_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_artifact_stale_events_version_scope",
            ondelete="RESTRICT",
        ),
    )
    artifact_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    source_version_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    previous_status: Mapped[str] = mapped_column(String(20), nullable=False)
    new_status: Mapped[str] = mapped_column(String(20), nullable=False)
    propagation_depth: Mapped[int] = mapped_column(Integer(), nullable=False)
    propagation_key: Mapped[str] = mapped_column(String(200), nullable=False)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False)


def _governance_tables() -> set[str]:
    return {
        "prompts",
        "prompt_versions",
        "prompt_reference_slots",
        "prompt_constraints",
        "review_decisions",
        "review_evidence_refs",
        "production_version_locks",
        "production_version_lock_events",
        "continuity_issues",
        "continuity_issue_evidence_refs",
        "continuity_issue_events",
        "production_artifacts",
        "production_artifact_versions",
        "artifact_inputs",
        "artifact_media_refs",
        "artifact_dependency_edges",
        "artifact_stale_events",
    }


_GOVERNANCE_TABLES = _governance_tables()


def _append_governance_scope_contracts() -> None:
    for table_name in _GOVERNANCE_TABLES:
        table = Base.metadata.tables[table_name]
        has_scope_unique = any(
            isinstance(constraint, UniqueConstraint)
            and tuple(column.name for column in constraint.columns)
            == ("organization_id", "project_id", "id")
            for constraint in table.constraints
        )
        if not has_scope_unique:
            table.append_constraint(
                UniqueConstraint(
                    "organization_id",
                    "project_id",
                    "id",
                    name=f"uq_{table_name}_scope_id",
                )
            )
        has_project_fk = any(
            isinstance(constraint, ForeignKeyConstraint)
            and tuple(column.name for column in constraint.columns)
            == ("organization_id", "project_id")
            and tuple(element.target_fullname for element in constraint.elements)
            == ("projects.organization_id", "projects.id")
            for constraint in table.constraints
        )
        if not has_project_fk:
            table.append_constraint(
                ForeignKeyConstraint(
                    ["organization_id", "project_id"],
                    ["projects.organization_id", "projects.id"],
                    name=f"fk_{table_name}_org_project_scope",
                    ondelete="RESTRICT",
                )
            )


_append_governance_scope_contracts()
