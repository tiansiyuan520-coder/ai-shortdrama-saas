"""Extend media_candidate_adoptions for video roles and add target_video_bindings for Batch 4C.

Revision ID: 20261201_0034
Revises: 20261201_0033
Create Date: 2026-12-01 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0034"
down_revision: str | None = "20261201_0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_ROLES = (
    "'CHARACTER_CONCEPT', 'CHARACTER_TURNAROUND', 'CHARACTER_EXPRESSION', "
    "'CHARACTER_COSTUME', 'SCENE_REFERENCE', 'PROP_REFERENCE', "
    "'STORYBOARD_STILL', 'SHOT_FIRST_FRAME', 'SHOT_LAST_FRAME'"
)
_NEW_ROLES = _OLD_ROLES + ", 'SHOT_VIDEO_CLIP', 'STORYBOARD_VIDEO_PREVIEW'"


def upgrade() -> None:
    op.drop_constraint(
        "ck_media_candidate_adoptions_role",
        "media_candidate_adoptions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_media_candidate_adoptions_role",
        "media_candidate_adoptions",
        f"adoption_role IN ({_NEW_ROLES})",
    )

    op.create_table(
        "target_video_bindings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("binding_role", sa.String(length=40), nullable=False),
        sa.Column("adoption_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("output_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("artifact_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("artifact_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("bound_by", sa.String(length=120), nullable=False),
        sa.Column(
            "bound_at",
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
            "target_type IN ('SHOT', 'STORYBOARD')",
            name="ck_target_video_bindings_target_type",
        ),
        sa.CheckConstraint(
            "binding_role IN ('SHOT_VIDEO_CLIP', 'STORYBOARD_VIDEO_PREVIEW')",
            name="ck_target_video_bindings_role",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_target_video_bindings_scope_id",
        ),
        sa.UniqueConstraint(
            "adoption_id",
            name="uq_target_video_bindings_adoption",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_target_video_bindings_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "adoption_id"],
            [
                "media_candidate_adoptions.organization_id",
                "media_candidate_adoptions.project_id",
                "media_candidate_adoptions.id",
            ],
            name="fk_target_video_bindings_adoption_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "job_id"],
            [
                "media_generation_jobs.organization_id",
                "media_generation_jobs.project_id",
                "media_generation_jobs.id",
            ],
            name="fk_target_video_bindings_job_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "output_id"],
            [
                "media_generation_outputs.organization_id",
                "media_generation_outputs.project_id",
                "media_generation_outputs.id",
            ],
            name="fk_target_video_bindings_output_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            ["media_assets.organization_id", "media_assets.project_id", "media_assets.id"],
            name="fk_target_video_bindings_media_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_id"],
            [
                "production_artifacts.organization_id",
                "production_artifacts.project_id",
                "production_artifacts.id",
            ],
            name="fk_target_video_bindings_artifact_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "artifact_version_id"],
            [
                "production_artifact_versions.organization_id",
                "production_artifact_versions.project_id",
                "production_artifact_versions.id",
            ],
            name="fk_target_video_bindings_artifact_version_scope",
            ondelete="RESTRICT",
        ),
    )
    op.create_index(
        "ix_target_video_bindings_project_target",
        "target_video_bindings",
        ["project_id", "target_type", "target_id", "is_active"],
    )
    op.create_index(
        "uq_target_video_bindings_active_role",
        "target_video_bindings",
        ["project_id", "target_type", "target_id", "binding_role"],
        unique=True,
        postgresql_where=sa.text("is_active"),
    )


def downgrade() -> None:
    op.drop_index("uq_target_video_bindings_active_role", table_name="target_video_bindings")
    op.drop_index("ix_target_video_bindings_project_target", table_name="target_video_bindings")
    op.drop_table("target_video_bindings")
    op.execute(
        "DELETE FROM media_candidate_adoptions "
        "WHERE adoption_role IN ('SHOT_VIDEO_CLIP', 'STORYBOARD_VIDEO_PREVIEW')"
    )
    op.drop_constraint(
        "ck_media_candidate_adoptions_role",
        "media_candidate_adoptions",
        type_="check",
    )
    op.create_check_constraint(
        "ck_media_candidate_adoptions_role",
        "media_candidate_adoptions",
        f"adoption_role IN ({_OLD_ROLES})",
    )
