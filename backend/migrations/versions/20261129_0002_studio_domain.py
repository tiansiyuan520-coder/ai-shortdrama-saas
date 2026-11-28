"""Create the short-drama studio business domain.

Revision ID: 20261129_0002
Revises: 20261128_0001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261129_0002"
down_revision: str | None = "20261128_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("cover_media_id", UUID, nullable=True),
        sa.Column("project_type", sa.String(length=40), nullable=False),
        sa.Column("genre", sa.String(length=120), nullable=False),
        sa.Column("style", sa.String(length=160), nullable=False),
        sa.Column("target_audience", sa.String(length=120), nullable=False),
        sa.Column("planned_episode_count", sa.Integer(), nullable=False),
        sa.Column("episode_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('planning', 'in_production', 'completed', 'archived')",
            name="ck_projects_status",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_projects_org_status", "projects", ["organization_id", "status"], unique=False
    )

    op.create_table(
        "scripts",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("current_revision", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'writing', 'review', 'final', 'archived')",
            name="ck_scripts_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_scripts_project", "scripts", ["organization_id", "project_id"], unique=False
    )

    op.create_table(
        "script_revisions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("script_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("note", sa.String(length=240), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("script_id", "version_no", name="uq_script_revisions_version"),
    )
    op.create_index(
        "ix_script_revisions_script",
        "script_revisions",
        ["script_id", "version_no"],
        unique=False,
    )

    op.create_table(
        "episodes",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("script_id", UUID, nullable=False),
        sa.Column("episode_no", sa.Integer(), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'ready', 'review', 'final', 'archived')",
            name="ck_episodes_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["script_id"], ["scripts.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_episodes_project_order",
        "episodes",
        ["organization_id", "project_id", "order_index"],
        unique=False,
    )
    op.create_index(
        "ix_episodes_script_order", "episodes", ["script_id", "order_index"], unique=False
    )

    op.create_table(
        "media_assets",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=240), nullable=False),
        sa.Column("media_kind", sa.String(length=20), nullable=False),
        sa.Column("mime_type", sa.String(length=160), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "media_kind IN ('image', 'video', 'audio', 'document', 'other')",
            name="ck_media_assets_kind",
        ),
        sa.CheckConstraint("status IN ('active', 'deleted')", name="ck_media_assets_status"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index(
        "ix_media_assets_project_kind",
        "media_assets",
        ["organization_id", "project_id", "media_kind"],
        unique=False,
    )
    op.create_foreign_key(
        "fk_projects_cover_media",
        "projects",
        "media_assets",
        ["cover_media_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "assets",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("asset_type", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("aliases", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("asset_type IN ('character', 'scene', 'prop')", name="ck_assets_type"),
        sa.CheckConstraint("status IN ('draft', 'active', 'archived')", name="ck_assets_status"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_assets_project_type",
        "assets",
        ["organization_id", "project_id", "asset_type"],
        unique=False,
    )

    op.create_table(
        "asset_character_details",
        sa.Column("asset_id", UUID, nullable=False),
        sa.Column("gender", sa.String(length=60), nullable=False),
        sa.Column("age_description", sa.String(length=120), nullable=False),
        sa.Column("personality", sa.Text(), nullable=False),
        sa.Column("appearance", sa.Text(), nullable=False),
        sa.Column("background", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("asset_id"),
    )
    op.create_table(
        "asset_scene_details",
        sa.Column("asset_id", UUID, nullable=False),
        sa.Column("scene_type", sa.String(length=80), nullable=False),
        sa.Column("location", sa.String(length=160), nullable=False),
        sa.Column("time_atmosphere", sa.String(length=160), nullable=False),
        sa.Column("lighting_atmosphere", sa.Text(), nullable=False),
        sa.Column("style_description", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("asset_id"),
    )
    op.create_table(
        "asset_prop_details",
        sa.Column("asset_id", UUID, nullable=False),
        sa.Column("prop_type", sa.String(length=80), nullable=False),
        sa.Column("appearance", sa.Text(), nullable=False),
        sa.Column("usage_status", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("asset_id"),
    )

    op.create_table(
        "episode_asset_links",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_id", UUID, nullable=False),
        sa.Column("asset_id", UUID, nullable=False),
        sa.Column("role", sa.String(length=80), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["episode_id"], ["episodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_id", "asset_id", name="uq_episode_asset_link"),
    )
    op.create_index("ix_episode_asset_links_asset", "episode_asset_links", ["asset_id"])

    op.create_table(
        "asset_media_links",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("asset_id", UUID, nullable=False),
        sa.Column("media_id", UUID, nullable=False),
        sa.Column("role", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "media_id", "role", name="uq_asset_media_link"),
    )
    op.create_index("ix_asset_media_links_media", "asset_media_links", ["media_id"])

    op.create_table(
        "episode_media_links",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_id", UUID, nullable=False),
        sa.Column("media_id", UUID, nullable=False),
        sa.Column("role", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.ForeignKeyConstraint(["episode_id"], ["episodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_id", "media_id", "role", name="uq_episode_media_link"),
    )
    op.create_index("ix_episode_media_links_media", "episode_media_links", ["media_id"])


def downgrade() -> None:
    op.drop_index("ix_episode_media_links_media", table_name="episode_media_links")
    op.drop_table("episode_media_links")
    op.drop_index("ix_asset_media_links_media", table_name="asset_media_links")
    op.drop_table("asset_media_links")
    op.drop_index("ix_episode_asset_links_asset", table_name="episode_asset_links")
    op.drop_table("episode_asset_links")
    op.drop_table("asset_prop_details")
    op.drop_table("asset_scene_details")
    op.drop_table("asset_character_details")
    op.drop_index("ix_assets_project_type", table_name="assets")
    op.drop_table("assets")
    op.execute("ALTER TABLE projects DROP CONSTRAINT IF EXISTS fk_projects_cover_media")
    op.drop_index("ix_media_assets_project_kind", table_name="media_assets")
    op.drop_table("media_assets")
    op.drop_index("ix_episodes_script_order", table_name="episodes")
    op.drop_index("ix_episodes_project_order", table_name="episodes")
    op.drop_table("episodes")
    op.drop_index("ix_script_revisions_script", table_name="script_revisions")
    op.drop_table("script_revisions")
    op.drop_index("ix_scripts_project", table_name="scripts")
    op.drop_table("scripts")
    op.drop_index("ix_projects_org_status", table_name="projects")
    op.drop_table("projects")
