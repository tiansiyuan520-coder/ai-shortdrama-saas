"""Create the immutable structured script spine.

Revision ID: 20261130_0010
Revises: 20261130_0009
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0010"
down_revision: str | None = "20261130_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = postgresql.UUID(as_uuid=True)


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    op.create_table(
        "structured_scripts",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_id", UUID, nullable=False),
        sa.Column("legacy_script_id", UUID, nullable=True),
        sa.Column("current_version_id", UUID, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("revision >= 1", name="ck_structured_scripts_revision"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_structured_scripts_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episodes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["legacy_script_id"], ["scripts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_structured_scripts_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_structured_scripts_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "legacy_script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_structured_scripts_legacy_script_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_id", name="uq_structured_scripts_episode"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_structured_scripts_scope_id",
        ),
    )

    op.create_table(
        "structured_script_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("structured_script_id", UUID, nullable=False),
        sa.Column("episode_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("legacy_script_id", UUID, nullable=True),
        sa.Column("legacy_script_revision_no", sa.Integer(), nullable=True),
        sa.Column("format_tier", sa.String(length=20), nullable=False),
        sa.Column("source_version_id", UUID, nullable=True),
        sa.Column("outline_version_id", UUID, nullable=True),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("basis_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "format_tier IN ('PLAIN_TEXT', 'STRUCTURED')",
            name="ck_structured_script_versions_tier",
        ),
        sa.CheckConstraint("schema_version >= 1", name="ck_structured_script_versions_schema"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["structured_script_id"],
            ["structured_scripts.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["episode_id"], ["episodes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_structured_script_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_id"],
            [
                "structured_scripts.organization_id",
                "structured_scripts.project_id",
                "structured_scripts.id",
            ],
            name="fk_structured_script_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_structured_script_versions_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "legacy_script_id"],
            ["scripts.organization_id", "scripts.project_id", "scripts.id"],
            name="fk_structured_script_versions_legacy_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_structured_script_versions_source_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "outline_version_id"],
            [
                "episode_outline_versions.organization_id",
                "episode_outline_versions.project_id",
                "episode_outline_versions.id",
            ],
            name="fk_structured_script_versions_outline_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "structured_script_id",
            "version_no",
            name="uq_structured_script_versions_number",
        ),
        sa.UniqueConstraint(
            "structured_script_id",
            "id",
            name="uq_structured_script_versions_parent_id",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_structured_script_versions_scope_id",
        ),
    )
    op.create_foreign_key(
        "fk_structured_scripts_current_version",
        "structured_scripts",
        "structured_script_versions",
        ["id", "current_version_id"],
        ["structured_script_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "script_scenes",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("structured_script_version_id", UUID, nullable=False),
        sa.Column("scene_key", UUID, nullable=False),
        sa.Column("scene_order", sa.Integer(), nullable=False),
        sa.Column("heading", sa.String(length=240), nullable=False),
        sa.Column("location_text", sa.String(length=240), nullable=False),
        sa.Column("interior_exterior", sa.String(length=20), nullable=False),
        sa.Column("time_text", sa.String(length=120), nullable=False),
        sa.Column("source_version_id", UUID, nullable=True),
        sa.Column("source_start_codepoint", sa.Integer(), nullable=True),
        sa.Column("source_end_codepoint", sa.Integer(), nullable=True),
        sa.Column("source_anchor_digest", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("scene_order >= 0", name="ck_script_scenes_order"),
        sa.CheckConstraint(
            "source_start_codepoint IS NULL OR source_end_codepoint > source_start_codepoint",
            name="ck_script_scenes_source_range",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["structured_script_version_id"],
            ["structured_script_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_scenes_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_script_scenes_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_script_scenes_source_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "scene_order",
            name="uq_script_scenes_version_order",
        ),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "scene_key",
            name="uq_script_scenes_version_key",
        ),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "id",
            name="uq_script_scenes_version_id",
        ),
    )

    op.create_table(
        "script_blocks",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("structured_script_version_id", UUID, nullable=False),
        sa.Column("script_scene_id", UUID, nullable=False),
        sa.Column("block_key", UUID, nullable=False),
        sa.Column("block_order", sa.Integer(), nullable=False),
        sa.Column("block_type", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source_version_id", UUID, nullable=True),
        sa.Column("source_start_codepoint", sa.Integer(), nullable=True),
        sa.Column("source_end_codepoint", sa.Integer(), nullable=True),
        sa.Column("source_anchor_digest", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "block_type IN ('ACTION', 'DIALOGUE', 'NARRATION', 'VOICE_OVER', "
            "'TRANSITION', 'SFX', 'NOTE')",
            name="ck_script_blocks_type",
        ),
        sa.CheckConstraint("block_order >= 0", name="ck_script_blocks_order"),
        sa.CheckConstraint(
            "source_start_codepoint IS NULL OR source_end_codepoint > source_start_codepoint",
            name="ck_script_blocks_source_range",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["structured_script_version_id"],
            ["structured_script_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["script_scene_id"],
            ["script_scenes.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_blocks_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_script_blocks_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["structured_script_version_id", "script_scene_id"],
            ["script_scenes.structured_script_version_id", "script_scenes.id"],
            name="fk_script_blocks_scene_parent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_script_blocks_source_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "script_scene_id",
            "block_order",
            name="uq_script_blocks_scene_order",
        ),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "block_key",
            name="uq_script_blocks_version_key",
        ),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "id",
            name="uq_script_blocks_version_id",
        ),
    )

    op.create_table(
        "script_lines",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("structured_script_version_id", UUID, nullable=False),
        sa.Column("script_block_id", UUID, nullable=False),
        sa.Column("line_key", UUID, nullable=False),
        sa.Column("line_order", sa.Integer(), nullable=False),
        sa.Column("line_type", sa.String(length=20), nullable=False),
        sa.Column("speaker_asset_id", UUID, nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("estimated_duration_ms", sa.Integer(), nullable=True),
        sa.Column("source_version_id", UUID, nullable=True),
        sa.Column("source_start_codepoint", sa.Integer(), nullable=True),
        sa.Column("source_end_codepoint", sa.Integer(), nullable=True),
        sa.Column("source_anchor_digest", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "line_type IN ('DIALOGUE', 'ACTION', 'NARRATION', 'VOICE_OVER', 'OTHER')",
            name="ck_script_lines_type",
        ),
        sa.CheckConstraint("line_order >= 0", name="ck_script_lines_order"),
        sa.CheckConstraint(
            "estimated_duration_ms IS NULL OR estimated_duration_ms >= 0",
            name="ck_script_lines_duration",
        ),
        sa.CheckConstraint(
            "source_start_codepoint IS NULL OR source_end_codepoint > source_start_codepoint",
            name="ck_script_lines_source_range",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["structured_script_version_id"],
            ["structured_script_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["script_block_id"],
            ["script_blocks.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["speaker_asset_id"],
            ["assets.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_script_lines_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "structured_script_version_id"],
            [
                "structured_script_versions.organization_id",
                "structured_script_versions.project_id",
                "structured_script_versions.id",
            ],
            name="fk_script_lines_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["structured_script_version_id", "script_block_id"],
            ["script_blocks.structured_script_version_id", "script_blocks.id"],
            name="fk_script_lines_block_parent",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "speaker_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_script_lines_speaker_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_script_lines_source_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "script_block_id",
            "line_order",
            name="uq_script_lines_block_order",
        ),
        sa.UniqueConstraint(
            "structured_script_version_id",
            "line_key",
            name="uq_script_lines_version_key",
        ),
    )


def downgrade() -> None:
    op.drop_table("script_lines")
    op.drop_table("script_blocks")
    op.drop_table("script_scenes")
    op.drop_constraint(
        "fk_structured_scripts_current_version",
        "structured_scripts",
        type_="foreignkey",
    )
    op.drop_table("structured_script_versions")
    op.drop_table("structured_scripts")
