"""Create CharacterState and CharacterOutfit continuity objects.

Revision ID: 20261130_0012
Revises: 20261130_0011
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0012"
down_revision: str | None = "20261130_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_TYPE = postgresql.UUID(as_uuid=True)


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
        "character_states",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("character_asset_id", UUID_TYPE, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_version_id", UUID_TYPE, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_states_status",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_character_states_revision"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["character_asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_states_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_states_character_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "character_asset_id",
            "name",
            name="uq_character_states_character_name",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_states_scope_id",
        ),
    )
    op.create_table(
        "character_state_versions",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("state_id", UUID_TYPE, nullable=False),
        sa.Column("character_asset_id", UUID_TYPE, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("age_description", sa.String(length=120), nullable=False),
        sa.Column("injury_state", sa.Text(), nullable=False),
        sa.Column("emotion_state", sa.Text(), nullable=False),
        sa.Column("knowledge_state", sa.Text(), nullable=False),
        sa.Column("physical_state", sa.Text(), nullable=False),
        sa.Column("valid_from_episode_id", UUID_TYPE, nullable=True),
        sa.Column("valid_to_episode_id", UUID_TYPE, nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("version_no >= 1", name="ck_character_state_versions_number"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["state_id"], ["character_states.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["character_asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_state_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "state_id"],
            [
                "character_states.organization_id",
                "character_states.project_id",
                "character_states.id",
            ],
            name="fk_character_state_versions_state_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_state_versions_character_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "valid_from_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_character_state_versions_from_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "valid_to_episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_character_state_versions_to_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_id", "version_no", name="uq_character_state_versions_number"),
        sa.UniqueConstraint("state_id", "id", name="uq_character_state_versions_state_id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_character_state_versions_scope_character_id",
        ),
    )
    op.create_foreign_key(
        "fk_character_states_current_version",
        "character_states",
        "character_state_versions",
        ["id", "current_version_id"],
        ["state_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "character_outfits",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("character_asset_id", UUID_TYPE, nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_version_id", UUID_TYPE, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_outfits_status",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_character_outfits_revision"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["character_asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_outfits_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_outfits_character_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "character_asset_id",
            "name",
            name="uq_character_outfits_character_name",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_outfits_scope_id",
        ),
    )
    op.create_table(
        "character_outfit_versions",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("outfit_id", UUID_TYPE, nullable=False),
        sa.Column("character_asset_id", UUID_TYPE, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("asset_variant_version_id", UUID_TYPE, nullable=True),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("version_no >= 1", name="ck_character_outfit_versions_number"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["outfit_id"], ["character_outfits.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["character_asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_outfit_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "outfit_id"],
            [
                "character_outfits.organization_id",
                "character_outfits.project_id",
                "character_outfits.id",
            ],
            name="fk_character_outfit_versions_outfit_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_outfit_versions_character_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "asset_variant_version_id",
            ],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.asset_id",
                "asset_variant_versions.id",
            ],
            name="fk_character_outfit_versions_variant_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "outfit_id",
            "version_no",
            name="uq_character_outfit_versions_number",
        ),
        sa.UniqueConstraint("outfit_id", "id", name="uq_character_outfit_versions_outfit_id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "character_asset_id",
            "id",
            name="uq_character_outfit_versions_scope_character_id",
        ),
    )
    op.create_foreign_key(
        "fk_character_outfits_current_version",
        "character_outfits",
        "character_outfit_versions",
        ["id", "current_version_id"],
        ["outfit_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "character_state_outfit_links",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("character_asset_id", UUID_TYPE, nullable=False),
        sa.Column("character_state_version_id", UUID_TYPE, nullable=False),
        sa.Column("character_outfit_version_id", UUID_TYPE, nullable=False),
        sa.Column("role", sa.String(length=80), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_character_state_outfit_links_ordinal"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["character_state_version_id"],
            ["character_state_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["character_outfit_version_id"],
            ["character_outfit_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_state_outfit_links_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_state_version_id",
            ],
            [
                "character_state_versions.organization_id",
                "character_state_versions.project_id",
                "character_state_versions.character_asset_id",
                "character_state_versions.id",
            ],
            name="fk_character_state_outfit_links_state_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            [
                "organization_id",
                "project_id",
                "character_asset_id",
                "character_outfit_version_id",
            ],
            [
                "character_outfit_versions.organization_id",
                "character_outfit_versions.project_id",
                "character_outfit_versions.character_asset_id",
                "character_outfit_versions.id",
            ],
            name="fk_character_state_outfit_links_outfit_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "character_state_version_id",
            "character_outfit_version_id",
            "role",
            name="uq_character_state_outfit_links_edge",
        ),
    )


def downgrade() -> None:
    op.drop_table("character_state_outfit_links")
    op.drop_constraint(
        "fk_character_outfits_current_version",
        "character_outfits",
        type_="foreignkey",
    )
    op.drop_table("character_outfit_versions")
    op.drop_table("character_outfits")
    op.drop_constraint(
        "fk_character_states_current_version",
        "character_states",
        type_="foreignkey",
    )
    op.drop_table("character_state_versions")
    op.drop_table("character_states")
