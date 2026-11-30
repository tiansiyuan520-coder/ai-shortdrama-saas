"""Add the image generation job spine and Ark provider facts.

Revision ID: 20261130_0024
Revises: 20261130_0023
Create Date: 2026-11-30 22:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0024"
down_revision: str | None = "20261130_0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_generation_jobs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("production_task_id", sa.UUID(), nullable=False),
        sa.Column("prompt_id", sa.UUID(), nullable=False),
        sa.Column("prompt_version_id", sa.UUID(), nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", sa.UUID(), nullable=False),
        sa.Column("target_version_id", sa.UUID(), nullable=False),
        sa.Column("provider_key", sa.String(length=40), nullable=False),
        sa.Column("model_key", sa.String(length=160), nullable=False),
        sa.Column("endpoint_url", sa.String(length=500), nullable=False),
        sa.Column(
            "capability_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("requested_size", sa.String(length=40), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=True),
        sa.Column("image_count", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("provider_request_id", sa.String(length=200), nullable=True),
        sa.Column("provider_result_url", sa.String(length=2048), nullable=True),
        sa.Column("error_class", sa.String(length=80), nullable=True),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("requested_by", sa.String(length=120), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('QUEUED', 'SUBMITTING', 'SUBMITTED', 'DOWNLOADING', "
            "'COMMITTING', 'SUCCEEDED', 'FAILED', 'DOWNLOAD_FAILED', 'CANCELLED')",
            name="ck_media_generation_jobs_status",
        ),
        sa.CheckConstraint(
            "target_type IN ('ASSET', 'SCENE', 'SHOT', 'STORYBOARD')",
            name="ck_media_generation_jobs_target_type",
        ),
        sa.CheckConstraint(
            "provider_key = 'ark'",
            name="ck_media_generation_jobs_provider",
        ),
        sa.CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_media_generation_jobs_request_digest",
        ),
        sa.CheckConstraint(
            "width >= 1 AND height >= 1 AND image_count = 1",
            name="ck_media_generation_jobs_dimensions_count",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_media_generation_jobs_revision"),
        sa.CheckConstraint(
            "pg_column_size(capability_snapshot) <= 16384",
            name="ck_media_generation_jobs_capability_size",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_media_generation_jobs_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "production_task_id"],
            [
                "production_tasks.organization_id",
                "production_tasks.project_id",
                "production_tasks.id",
            ],
            name="fk_media_generation_jobs_task_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "prompt_version_id"],
            [
                "prompt_versions.organization_id",
                "prompt_versions.project_id",
                "prompt_versions.id",
            ],
            name="fk_media_generation_jobs_prompt_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_media_generation_jobs_project_idempotency",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_jobs_scope_id",
        ),
        sa.UniqueConstraint(
            "production_task_id",
            name="uq_media_generation_jobs_production_task",
        ),
    )
    op.create_index(
        "ix_media_generation_jobs_scope_created",
        "media_generation_jobs",
        ["organization_id", "project_id", "created_at"],
    )
    op.create_index(
        "ix_media_generation_jobs_scope_status",
        "media_generation_jobs",
        ["organization_id", "project_id", "status"],
    )

    op.create_table(
        "media_generation_attempts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("production_task_attempt_id", sa.UUID(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("provider_request_id", sa.String(length=200), nullable=True),
        sa.Column("provider_result_url", sa.String(length=2048), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_class", sa.String(length=80), nullable=True),
        sa.Column("error_code", sa.String(length=120), nullable=True),
        sa.Column("error_summary", sa.String(length=500), nullable=True),
        sa.Column("submission_possible", sa.Boolean(), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("response_digest", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("downloaded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('SUBMITTING', 'SUBMITTED', 'DOWNLOADING', 'COMMITTING', "
            "'SUCCEEDED', 'FAILED', 'ABANDONED')",
            name="ck_media_generation_attempts_status",
        ),
        sa.CheckConstraint("attempt_no >= 1", name="ck_media_generation_attempts_no"),
        sa.CheckConstraint(
            "http_status IS NULL OR (http_status >= 100 AND http_status <= 599)",
            name="ck_media_generation_attempts_http_status",
        ),
        sa.CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0",
            name="ck_media_generation_attempts_duration",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_generation_attempts_job_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "job_id",
            "attempt_no",
            name="uq_media_generation_attempts_job_number",
        ),
        sa.UniqueConstraint(
            "production_task_attempt_id",
            name="uq_media_generation_attempts_production_attempt",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_attempts_scope_id",
        ),
    )
    op.create_index(
        "ix_media_generation_attempts_job_created",
        "media_generation_attempts",
        ["job_id", "created_at"],
    )

    op.create_table(
        "media_generation_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("attempt_id", sa.UUID(), nullable=True),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("actor_ref", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("seq >= 1", name="ck_media_generation_events_seq"),
        sa.CheckConstraint(
            "pg_column_size(payload) <= 16384",
            name="ck_media_generation_events_payload_size",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_generation_events_job_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "job_id",
            "seq",
            name="uq_media_generation_events_job_seq",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_events_scope_id",
        ),
    )
    op.create_index(
        "ix_media_generation_events_job_seq",
        "media_generation_events",
        ["job_id", "seq"],
    )

    op.create_table(
        "media_generation_outputs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("attempt_id", sa.UUID(), nullable=False),
        sa.Column("media_id", sa.UUID(), nullable=False),
        sa.Column("artifact_id", sa.UUID(), nullable=False),
        sa.Column("artifact_version_id", sa.UUID(), nullable=False),
        sa.Column("output_index", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(length=80), nullable=False),
        sa.Column("output_format", sa.String(length=20), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("background", sa.String(length=30), nullable=True),
        sa.Column("provider_url", sa.String(length=2048), nullable=False),
        sa.Column("download_final_url", sa.String(length=2048), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("output_index >= 0", name="ck_media_generation_outputs_index"),
        sa.CheckConstraint("size_bytes >= 1", name="ck_media_generation_outputs_size"),
        sa.CheckConstraint(
            "width >= 1 AND height >= 1",
            name="ck_media_generation_outputs_dimensions",
        ),
        sa.CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_media_generation_outputs_sha256",
        ),
        sa.CheckConstraint(
            "mime_type IN ('image/png', 'image/jpeg', 'image/webp')",
            name="ck_media_generation_outputs_mime",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_generation_outputs_job_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "media_generation_attempts.organization_id",
                "media_generation_attempts.project_id",
                "media_generation_attempts.id",
            ],
            name="fk_media_generation_outputs_attempt_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_media_generation_outputs_media_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_media_generation_outputs_artifact_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_media_generation_outputs_artifact_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "job_id",
            "output_index",
            name="uq_media_generation_outputs_job_index",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_generation_outputs_scope_id",
        ),
    )

    op.create_table(
        "media_provider_usage",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("job_id", sa.UUID(), nullable=False),
        sa.Column("attempt_id", sa.UUID(), nullable=False),
        sa.Column("output_id", sa.UUID(), nullable=True),
        sa.Column("provider_key", sa.String(length=40), nullable=False),
        sa.Column("model_key", sa.String(length=160), nullable=False),
        sa.Column("generated_images", sa.Integer(), nullable=False),
        sa.Column("input_images", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("total_tokens", sa.BigInteger(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("execution_ms", sa.Integer(), nullable=False),
        sa.Column("cost_status", sa.String(length=20), nullable=False),
        sa.Column("currency", sa.String(length=12), nullable=True),
        sa.Column("provider_cost_minor", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "generated_images >= 0 AND input_images >= 0 AND input_tokens >= 0 "
            "AND output_tokens >= 0 AND total_tokens >= 0",
            name="ck_media_provider_usage_quantities",
        ),
        sa.CheckConstraint("execution_ms >= 0", name="ck_media_provider_usage_execution"),
        sa.CheckConstraint(
            "cost_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL')",
            name="ck_media_provider_usage_cost_status",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_provider_usage_job_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "attempt_id"],
            [
                "media_generation_attempts.organization_id",
                "media_generation_attempts.project_id",
                "media_generation_attempts.id",
            ],
            name="fk_media_provider_usage_attempt_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "output_id"],
            [
                "media_generation_outputs.organization_id",
                "media_generation_outputs.project_id",
                "media_generation_outputs.id",
            ],
            name="fk_media_provider_usage_output_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_provider_usage_scope_id",
        ),
        sa.UniqueConstraint("attempt_id", name="uq_media_provider_usage_attempt"),
    )

    op.execute(
        """
        CREATE FUNCTION prevent_media_generation_append_only_change()
        RETURNS trigger AS $$
        BEGIN
          IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'media generation append-only row cannot be deleted';
          END IF;
          RAISE EXCEPTION 'media generation append-only row cannot be updated';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_media_generation_events_append_only
        BEFORE UPDATE OR DELETE ON media_generation_events
        FOR EACH ROW EXECUTE FUNCTION prevent_media_generation_append_only_change();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_media_generation_outputs_append_only
        BEFORE UPDATE OR DELETE ON media_generation_outputs
        FOR EACH ROW EXECUTE FUNCTION prevent_media_generation_append_only_change();
        """
    )
    op.execute(
        """
        CREATE FUNCTION prevent_media_provider_usage_change()
        RETURNS trigger AS $$
        BEGIN
          IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.output_id IS NOT NULL) THEN
            RAISE EXCEPTION 'media provider usage row is append-only after finalization';
          END IF;
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_media_provider_usage_finalized_append_only
        BEFORE UPDATE OR DELETE ON media_provider_usage
        FOR EACH ROW EXECUTE FUNCTION prevent_media_provider_usage_change();
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_media_provider_usage_finalized_append_only "
        "ON media_provider_usage"
    )
    op.execute("DROP FUNCTION IF EXISTS prevent_media_provider_usage_change()")
    op.execute(
        "DROP TRIGGER IF EXISTS trg_media_generation_outputs_append_only "
        "ON media_generation_outputs"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_media_generation_events_append_only ON media_generation_events"
    )
    op.execute("DROP FUNCTION IF EXISTS prevent_media_generation_append_only_change()")
    op.drop_table("media_provider_usage")
    op.drop_table("media_generation_outputs")
    op.drop_index(
        "ix_media_generation_events_job_seq",
        table_name="media_generation_events",
    )
    op.drop_table("media_generation_events")
    op.drop_index(
        "ix_media_generation_attempts_job_created",
        table_name="media_generation_attempts",
    )
    op.drop_table("media_generation_attempts")
    op.drop_index(
        "ix_media_generation_jobs_scope_status",
        table_name="media_generation_jobs",
    )
    op.drop_index(
        "ix_media_generation_jobs_scope_created",
        table_name="media_generation_jobs",
    )
    op.drop_table("media_generation_jobs")
