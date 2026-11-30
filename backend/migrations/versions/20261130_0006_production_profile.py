"""Create project production profiles and backfill existing projects.

Revision ID: 20261130_0006
Revises: 20261130_0005
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0006"
down_revision: str | None = "20261130_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB(astext_type=sa.Text())


def upgrade() -> None:
    op.create_table(
        "project_production_profiles",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("production_type", sa.String(length=30), nullable=False),
        sa.Column("generation_route", sa.String(length=30), nullable=False),
        sa.Column("capability_status", sa.String(length=30), nullable=False),
        sa.Column("target_platform", sa.String(length=120), nullable=False),
        sa.Column("aspect_ratio", sa.String(length=20), nullable=False),
        sa.Column("default_language", sa.String(length=20), nullable=False),
        sa.Column("delivery_config", JSONB, nullable=False),
        sa.Column("production_spec_version", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "production_type IN "
            "('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC', 'UNSPECIFIED')",
            name="ck_project_production_profiles_type",
        ),
        sa.CheckConstraint(
            "generation_route IN ('UNSPECIFIED', 'STORYBOARD', 'REFERENCE_VIDEO')",
            name="ck_project_production_profiles_route",
        ),
        sa.CheckConstraint(
            "capability_status IN ('READY', 'SCHEMA_ONLY', 'UNAVAILABLE')",
            name="ck_project_production_profiles_capability",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'BLOCKED', 'ARCHIVED')",
            name="ck_project_production_profiles_status",
        ),
        sa.CheckConstraint(
            "production_type <> 'ANIME_3D' OR capability_status IN ('SCHEMA_ONLY', 'UNAVAILABLE')",
            name="ck_project_production_profiles_anime_3d_capability",
        ),
        sa.CheckConstraint(
            "production_type <> 'UNSPECIFIED' OR capability_status = 'UNAVAILABLE'",
            name="ck_project_production_profiles_unspecified_capability",
        ),
        sa.CheckConstraint(
            "production_type <> 'MOTION_COMIC' OR "
            "generation_route IN ('UNSPECIFIED', 'STORYBOARD')",
            name="ck_project_production_profiles_motion_comic_route",
        ),
        sa.CheckConstraint(
            "production_spec_version >= 1 AND revision >= 1",
            name="ck_project_production_profiles_versions",
        ),
        sa.CheckConstraint(
            "pg_column_size(delivery_config) <= 16384",
            name="ck_project_production_profiles_delivery_size",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_project_production_profiles_project",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", name="uq_project_production_profiles_project"),
    )
    op.create_index(
        "ix_project_production_profiles_scope",
        "project_production_profiles",
        ["organization_id", "project_id"],
    )
    op.execute(
        sa.text(
            """
            INSERT INTO project_production_profiles (
                id,
                organization_id,
                project_id,
                production_type,
                generation_route,
                capability_status,
                target_platform,
                aspect_ratio,
                default_language,
                delivery_config,
                production_spec_version,
                revision,
                status
            )
            SELECT
                gen_random_uuid(),
                projects.organization_id,
                projects.id,
                'UNSPECIFIED',
                'UNSPECIFIED',
                'UNAVAILABLE',
                '',
                '9:16',
                'zh-CN',
                '{"schema_version": 1}'::jsonb,
                1,
                1,
                'DRAFT'
            FROM projects
            WHERE projects.deleted_at IS NULL
            ON CONFLICT (project_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.drop_index(
        "ix_project_production_profiles_scope",
        table_name="project_production_profiles",
    )
    op.drop_table("project_production_profiles")
