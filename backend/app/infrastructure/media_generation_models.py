from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database_models import DEFAULT_ORGANIZATION_ID, Base


class MediaGenerationJob(Base):
    __tablename__ = "media_generation_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('QUEUED', 'SUBMITTING', 'SUBMITTED', 'DOWNLOADING', "
            "'COMMITTING', 'SIMULATING', 'SUCCEEDED', 'SIMULATED_SUCCEEDED', "
            "'FAILED', 'DOWNLOAD_FAILED', 'TIMED_OUT', 'CANCELLED')",
            name="ck_media_generation_jobs_status",
        ),
        CheckConstraint(
            "target_type IN ('ASSET', 'SCENE', 'SHOT', 'STORYBOARD')",
            name="ck_media_generation_jobs_target_type",
        ),
        CheckConstraint(
            "length(provider_key) > 0 AND length(model_key) > 0",
            name="ck_media_generation_jobs_provider_model",
        ),
        CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_media_generation_jobs_request_digest",
        ),
        CheckConstraint(
            "media_type IN ('IMAGE', 'VIDEO')",
            name="ck_media_generation_jobs_media_type",
        ),
        CheckConstraint(
            "width >= 1 AND height >= 1 AND "
            "((media_type = 'IMAGE' AND image_count = 1 AND video_count IS NULL) OR "
            "(media_type = 'VIDEO' AND image_count = 0 AND video_count BETWEEN 1 AND 4))",
            name="ck_media_generation_jobs_dimensions_count",
        ),
        CheckConstraint(
            "(media_type = 'IMAGE' AND generation_mode IS NULL "
            "AND duration_seconds IS NULL AND fps IS NULL "
            "AND audio_enabled IS NULL AND video_count IS NULL "
            "AND first_frame_media_id IS NULL AND last_frame_media_id IS NULL) OR "
            "(media_type = 'VIDEO' AND generation_mode IN "
            "('TEXT_TO_VIDEO', 'IMAGE_TO_VIDEO', 'FIRST_LAST_FRAME') "
            "AND duration_seconds BETWEEN 1 AND 30 AND fps BETWEEN 12 AND 60 "
            "AND audio_enabled IS NOT NULL AND video_count BETWEEN 1 AND 4)",
            name="ck_media_generation_jobs_video_parameters",
        ),
        CheckConstraint("revision >= 1", name="ck_media_generation_jobs_revision"),
        CheckConstraint(
            "pg_column_size(capability_snapshot) <= 16384",
            name="ck_media_generation_jobs_capability_size",
        ),
        UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_media_generation_jobs_project_idempotency",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_jobs_scope_id",
        ),
        UniqueConstraint(
            "production_task_id",
            name="uq_media_generation_jobs_production_task",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_media_generation_jobs_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "production_task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_media_generation_jobs_task_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prompt_version_id"],
            [
                "prompt_versions.organization_id",
                "prompt_versions.project_id",
                "prompt_versions.id",
            ],
            name="fk_media_generation_jobs_prompt_version_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "prompt_id"],
            ["prompts.organization_id", "prompts.project_id", "prompts.id"],
            name="fk_media_generation_jobs_prompt_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "first_frame_media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_media_generation_jobs_first_frame_media_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "last_frame_media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_media_generation_jobs_last_frame_media_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_media_generation_jobs_scope_created",
            "organization_id",
            "project_id",
            "created_at",
        ),
        Index(
            "ix_media_generation_jobs_scope_status",
            "organization_id",
            "project_id",
            "status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    production_task_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    prompt_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    prompt_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_type: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    generation_mode: Mapped[str | None] = mapped_column(String(30))
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    provider_model_id: Mapped[UUID | None] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey(
            "media_provider_models.id",
            name="fk_media_generation_jobs_provider_model",
            ondelete="RESTRICT",
        ),
    )
    model_key: Mapped[str] = mapped_column(String(160), nullable=False)
    endpoint_url: Mapped[str] = mapped_column(String(500), nullable=False)
    capability_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    requested_size: Mapped[str] = mapped_column(String(40), nullable=False)
    width: Mapped[int] = mapped_column(Integer(), nullable=False)
    height: Mapped[int] = mapped_column(Integer(), nullable=False)
    seed: Mapped[int | None] = mapped_column(Integer())
    image_count: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    video_count: Mapped[int | None] = mapped_column(Integer())
    duration_seconds: Mapped[int | None] = mapped_column(Integer())
    fps: Mapped[int | None] = mapped_column(Integer())
    audio_enabled: Mapped[bool | None] = mapped_column(Boolean())
    first_frame_media_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    last_frame_media_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="QUEUED")
    provider_request_id: Mapped[str | None] = mapped_column(String(200))
    provider_result_url: Mapped[str | None] = mapped_column(String(2048))
    error_class: Mapped[str | None] = mapped_column(String(80))
    error_code: Mapped[str | None] = mapped_column(String(120))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    requested_by: Mapped[str] = mapped_column(String(120), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer(), nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class MediaGenerationAttempt(Base):
    __tablename__ = "media_generation_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SUBMITTING', 'SUBMITTED', 'DOWNLOADING', 'COMMITTING', "
            "'SIMULATING', 'SUCCEEDED', 'SIMULATED_SUCCEEDED', "
            "'FAILED', 'TIMED_OUT', 'ABANDONED')",
            name="ck_media_generation_attempts_status",
        ),
        CheckConstraint("attempt_no >= 1", name="ck_media_generation_attempts_no"),
        CheckConstraint(
            "http_status IS NULL OR (http_status >= 100 AND http_status <= 599)",
            name="ck_media_generation_attempts_http_status",
        ),
        CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_media_generation_attempts_duration",
        ),
        UniqueConstraint(
            "job_id",
            "attempt_no",
            name="uq_media_generation_attempts_job_number",
        ),
        UniqueConstraint(
            "production_task_attempt_id",
            name="uq_media_generation_attempts_production_attempt",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_attempts_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_generation_attempts_job_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "production_task_attempt_id",
            ],
            [
                "production_task_attempts.organization_id",
                "production_task_attempts.project_id",
                "production_task_attempts.id",
            ],
            name="fk_media_generation_attempts_production_attempt_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_media_generation_attempts_job_created",
            "job_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    job_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    production_task_attempt_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False
    )
    attempt_no: Mapped[int] = mapped_column(Integer(), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="SUBMITTING")
    provider_request_id: Mapped[str | None] = mapped_column(String(200))
    provider_result_url: Mapped[str | None] = mapped_column(String(2048))
    http_status: Mapped[int | None] = mapped_column(Integer())
    error_class: Mapped[str | None] = mapped_column(String(80))
    error_code: Mapped[str | None] = mapped_column(String(120))
    error_summary: Mapped[str | None] = mapped_column(String(500))
    submission_possible: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    response_digest: Mapped[str | None] = mapped_column(String(64))
    duration_ms: Mapped[int | None] = mapped_column(Integer())
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class MediaGenerationEvent(Base):
    __tablename__ = "media_generation_events"
    __table_args__ = (
        CheckConstraint("seq >= 1", name="ck_media_generation_events_seq"),
        CheckConstraint(
            "pg_column_size(payload) <= 16384",
            name="ck_media_generation_events_payload_size",
        ),
        UniqueConstraint(
            "job_id",
            "seq",
            name="uq_media_generation_events_job_seq",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_events_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_generation_events_job_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "media_generation_attempts.organization_id",
                "media_generation_attempts.project_id",
                "media_generation_attempts.id",
            ],
            name="fk_media_generation_events_attempt_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_media_generation_events_job_seq",
            "job_id",
            "seq",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    job_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    attempt_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    seq: Mapped[int] = mapped_column(Integer(), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    actor_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MediaGenerationOutput(Base):
    __tablename__ = "media_generation_outputs"
    __table_args__ = (
        CheckConstraint("output_index >= 0", name="ck_media_generation_outputs_index"),
        CheckConstraint("size_bytes >= 1", name="ck_media_generation_outputs_size"),
        CheckConstraint(
            "width >= 1 AND height >= 1",
            name="ck_media_generation_outputs_dimensions",
        ),
        CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_media_generation_outputs_sha256",
        ),
        CheckConstraint(
            "mime_type IN ('image/png', 'image/jpeg', 'image/webp', 'video/mp4', 'video/webm')",
            name="ck_media_generation_outputs_mime",
        ),
        CheckConstraint(
            "media_type IN ('IMAGE', 'VIDEO')",
            name="ck_media_generation_outputs_media_type",
        ),
        UniqueConstraint(
            "job_id",
            "output_index",
            name="uq_media_generation_outputs_job_index",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_outputs_scope_id",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_generation_outputs_job_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "media_generation_attempts.organization_id",
                "media_generation_attempts.project_id",
                "media_generation_attempts.id",
            ],
            name="fk_media_generation_outputs_attempt_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_media_generation_outputs_media_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_media_generation_outputs_artifact_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_media_generation_outputs_artifact_version_scope",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    job_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    attempt_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    output_index: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    media_type: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    mime_type: Mapped[str] = mapped_column(String(80), nullable=False)
    output_format: Mapped[str] = mapped_column(String(20), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger(), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int] = mapped_column(Integer(), nullable=False)
    height: Mapped[int] = mapped_column(Integer(), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer())
    fps: Mapped[int | None] = mapped_column(Integer())
    audio_enabled: Mapped[bool | None] = mapped_column(Boolean())
    background: Mapped[str | None] = mapped_column(String(30))
    provider_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    download_final_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MediaProviderUsage(Base):
    __tablename__ = "media_provider_usage"
    __table_args__ = (
        CheckConstraint(
            "generated_images >= 0 AND generated_videos >= 0 AND input_images >= 0 "
            "AND input_tokens >= 0 "
            "AND output_tokens >= 0 AND total_tokens >= 0",
            name="ck_media_provider_usage_quantities",
        ),
        CheckConstraint(
            "media_type IN ('IMAGE', 'VIDEO')",
            name="ck_media_provider_usage_media_type",
        ),
        CheckConstraint("execution_ms >= 0", name="ck_media_provider_usage_execution"),
        CheckConstraint(
            "cost_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL', 'SIMULATED_NO_CHARGE')",
            name="ck_media_provider_usage_cost_status",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_provider_usage_scope_id",
        ),
        UniqueConstraint(
            "attempt_id",
            name="uq_media_provider_usage_attempt",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_provider_usage_job_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "media_generation_attempts.organization_id",
                "media_generation_attempts.project_id",
                "media_generation_attempts.id",
            ],
            name="fk_media_provider_usage_attempt_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "output_id"],
            [
                "media_generation_outputs.organization_id",
                "media_generation_outputs.project_id",
                "media_generation_outputs.id",
            ],
            name="fk_media_provider_usage_output_scope",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    job_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    attempt_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    output_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    model_key: Mapped[str] = mapped_column(String(160), nullable=False)
    media_type: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    generated_images: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    generated_videos: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    input_images: Mapped[int] = mapped_column(Integer(), nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(BigInteger(), nullable=False, default=0)
    width: Mapped[int] = mapped_column(Integer(), nullable=False)
    height: Mapped[int] = mapped_column(Integer(), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer())
    fps: Mapped[int | None] = mapped_column(Integer())
    audio_enabled: Mapped[bool | None] = mapped_column(Boolean())
    execution_ms: Mapped[int] = mapped_column(Integer(), nullable=False)
    cost_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNPRICED")
    currency: Mapped[str | None] = mapped_column(String(12))
    provider_cost_minor: Mapped[int | None] = mapped_column(BigInteger())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MediaProviderModel(Base):
    __tablename__ = "media_provider_models"
    __table_args__ = (
        CheckConstraint("length(provider_key) > 0", name="ck_media_provider_models_provider"),
        CheckConstraint("length(model_key) > 0", name="ck_media_provider_models_model"),
        CheckConstraint(
            "media_type IN ('IMAGE', 'VIDEO')",
            name="ck_media_provider_models_media_type",
        ),
        CheckConstraint(
            "verification_status IN ('UNVERIFIED', 'VERIFIED', 'SIMULATED_ONLY', 'DEPRECATED')",
            name="ck_media_provider_models_verification",
        ),
        CheckConstraint(
            "pricing_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL', 'SIMULATED_NO_CHARGE')",
            name="ck_media_provider_models_pricing",
        ),
        CheckConstraint(
            "pg_column_size(capability_snapshot) <= 32768",
            name="ck_media_provider_models_capability_size",
        ),
        UniqueConstraint(
            "provider_key",
            "model_key",
            name="uq_media_provider_models_provider_model",
        ),
        Index(
            "ix_media_provider_models_provider_status",
            "provider_key",
            "enabled",
            "verification_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    model_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    provider_model_key: Mapped[str] = mapped_column(String(200), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    media_type: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    enabled: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    verification_status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNVERIFIED"
    )
    capability_snapshot: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    pricing_status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNPRICED")
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class ProjectImageModel(Base):
    __tablename__ = "media_project_image_models"
    __table_args__ = (
        CheckConstraint(
            "NOT is_default OR enabled",
            name="ck_media_project_image_models_default_enabled",
        ),
        CheckConstraint(
            "media_type IN ('IMAGE', 'VIDEO')",
            name="ck_media_project_image_models_media_type",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "provider_model_id",
            name="uq_media_project_image_models_project_model",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_media_project_image_models_project_scope",
            ondelete="CASCADE",
        ),
        Index(
            "ix_media_project_image_models_project_enabled",
            "organization_id",
            "project_id",
            "enabled",
        ),
        Index(
            "uq_media_project_image_models_default",
            "organization_id",
            "project_id",
            "media_type",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_type: Mapped[str] = mapped_column(String(20), nullable=False, default="IMAGE")
    provider_model_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True),
        ForeignKey(
            "media_provider_models.id",
            name="fk_media_project_image_models_provider_model",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    enabled: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class MediaCandidateAdoption(Base):
    __tablename__ = "media_candidate_adoptions"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('ASSET', 'SCENE', 'SHOT', 'STORYBOARD')",
            name="ck_media_candidate_adoptions_target_type",
        ),
        CheckConstraint(
            "adoption_role IN ("
            "'CHARACTER_CONCEPT', 'CHARACTER_TURNAROUND', 'CHARACTER_EXPRESSION', "
            "'CHARACTER_COSTUME', 'SCENE_REFERENCE', 'PROP_REFERENCE', "
            "'STORYBOARD_STILL', 'SHOT_FIRST_FRAME', 'SHOT_LAST_FRAME', "
            "'SHOT_VIDEO_CLIP', 'STORYBOARD_VIDEO_PREVIEW')",
            name="ck_media_candidate_adoptions_role",
        ),
        CheckConstraint(
            "status IN ('ADOPTED', 'REJECTED')",
            name="ck_media_candidate_adoptions_status",
        ),
        CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_media_candidate_adoptions_digest",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_candidate_adoptions_scope_id",
        ),
        UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_media_candidate_adoptions_project_idempotency",
        ),
        UniqueConstraint(
            "project_id",
            "output_id",
            "adoption_role",
            name="uq_media_candidate_adoptions_output_role",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_media_candidate_adoptions_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_candidate_adoptions_job_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "output_id"],
            [
                "media_generation_outputs.organization_id",
                "media_generation_outputs.project_id",
                "media_generation_outputs.id",
            ],
            name="fk_media_candidate_adoptions_output_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_media_candidate_adoptions_media_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_media_candidate_adoptions_artifact_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_media_candidate_adoptions_artifact_version_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_media_candidate_adoptions_project_target",
            "project_id",
            "target_type",
            "target_id",
            "status",
        ),
        Index(
            "ix_media_candidate_adoptions_project_job",
            "project_id",
            "job_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    job_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    output_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    adoption_role: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ADOPTED")
    asset_media_binding_id: Mapped[UUID | None] = mapped_column(PostgreSQLUUID(as_uuid=True))
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    acted_by: Mapped[str] = mapped_column(String(120), nullable=False)
    acted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TargetVideoBinding(Base):
    __tablename__ = "target_video_bindings"
    __table_args__ = (
        CheckConstraint(
            "target_type IN ('SHOT', 'STORYBOARD')",
            name="ck_target_video_bindings_target_type",
        ),
        CheckConstraint(
            "binding_role IN ('SHOT_VIDEO_CLIP', 'STORYBOARD_VIDEO_PREVIEW')",
            name="ck_target_video_bindings_role",
        ),
        UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_target_video_bindings_scope_id",
        ),
        UniqueConstraint(
            "adoption_id",
            name="uq_target_video_bindings_adoption",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_target_video_bindings_project_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "adoption_id"],
            [
                "media_candidate_adoptions.organization_id",
                "media_candidate_adoptions.project_id",
                "media_candidate_adoptions.id",
            ],
            name="fk_target_video_bindings_adoption_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_target_video_bindings_job_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "output_id"],
            [
                "media_generation_outputs.organization_id",
                "media_generation_outputs.project_id",
                "media_generation_outputs.id",
            ],
            name="fk_target_video_bindings_output_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_target_video_bindings_media_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_target_video_bindings_artifact_scope",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_target_video_bindings_artifact_version_scope",
            ondelete="RESTRICT",
        ),
        Index(
            "ix_target_video_bindings_project_target",
            "project_id",
            "target_type",
            "target_id",
            "is_active",
        ),
        Index(
            "uq_target_video_bindings_active_role",
            "project_id",
            "target_type",
            "target_id",
            "binding_role",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(
        PostgreSQLUUID(as_uuid=True), nullable=False, default=DEFAULT_ORGANIZATION_ID
    )
    project_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_type: Mapped[str] = mapped_column(String(30), nullable=False)
    target_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    target_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    binding_role: Mapped[str] = mapped_column(String(40), nullable=False)
    adoption_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    job_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    output_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    media_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    artifact_version_id: Mapped[UUID] = mapped_column(PostgreSQLUUID(as_uuid=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=True)
    bound_by: Mapped[str] = mapped_column(String(120), nullable=False)
    bound_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
