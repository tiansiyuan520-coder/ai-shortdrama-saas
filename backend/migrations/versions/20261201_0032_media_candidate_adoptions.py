"""Add media_candidate_adoptions table for Batch 4B candidate image adoption and rejection.

Revision ID: 20261201_0032
Revises: 20261201_0031
Create Date: 2026-12-01 18:10:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0032"
down_revision: str | None = "20261201_0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_candidate_adoptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("output_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("artifact_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("artifact_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("adoption_role", sa.String(length=40), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'ADOPTED'"), nullable=False
        ),
        sa.Column("asset_media_binding_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("request_digest", sa.String(length=64), nullable=False),
        sa.Column("note", sa.String(length=500), server_default=sa.text("''"), nullable=False),
        sa.Column("acted_by", sa.String(length=120), nullable=False),
        sa.Column(
            "acted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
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
            "target_type IN ('ASSET', 'SCENE', 'SHOT', 'STORYBOARD')",
            name="ck_media_candidate_adoptions_target_type",
        ),
        sa.CheckConstraint(
            "adoption_role IN ("
            "'CHARACTER_CONCEPT', 'CHARACTER_TURNAROUND', 'CHARACTER_EXPRESSION', "
            "'CHARACTER_COSTUME', 'SCENE_REFERENCE', 'PROP_REFERENCE', "
            "'STORYBOARD_STILL', 'SHOT_FIRST_FRAME', 'SHOT_LAST_FRAME')",
            name="ck_media_candidate_adoptions_role",
        ),
        sa.CheckConstraint(
            "status IN ('ADOPTED', 'REJECTED')",
            name="ck_media_candidate_adoptions_status",
        ),
        sa.CheckConstraint(
            "request_digest ~ '^[0-9a-f]{64}$'",
            name="ck_media_candidate_adoptions_digest",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_media_candidate_adoptions_scope_id",
        ),
        sa.UniqueConstraint(
            "project_id",
            "idempotency_key",
            name="uq_media_candidate_adoptions_project_idempotency",
        ),
        sa.UniqueConstraint(
            "project_id",
            "output_id",
            "adoption_role",
            name="uq_media_candidate_adoptions_output_role",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_media_candidate_adoptions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_media_candidate_adoptions_job_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "output_id"],
            [
                "media_generation_outputs.organization_id",
                "media_generation_outputs.project_id",
                "media_generation_outputs.id",
            ],
            name="fk_media_candidate_adoptions_output_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_media_candidate_adoptions_media_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_media_candidate_adoptions_artifact_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_media_candidate_adoptions_artifact_version_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_media_candidate_adoptions_project_target",
        "media_candidate_adoptions",
        ["project_id", "target_type", "target_id", "status"],
    )
    op.create_index(
        "ix_media_candidate_adoptions_project_job",
        "media_candidate_adoptions",
        ["project_id", "job_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_media_candidate_adoptions_project_job",
        table_name="media_candidate_adoptions",
    )
    op.drop_index(
        "ix_media_candidate_adoptions_project_target", table_name="media_candidate_adoptions"
    )
    op.drop_table("media_candidate_adoptions")
