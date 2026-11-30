"""Create the story, source, character and episode outline content spine.

Revision ID: 20261130_0009
Revises: 20261130_0008
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0009"
down_revision: str | None = "20261130_0008"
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
    op.create_unique_constraint(
        "uq_scripts_scope_id",
        "scripts",
        ["organization_id", "project_id", "id"],
    )
    op.create_unique_constraint(
        "uq_episodes_scope_id",
        "episodes",
        ["organization_id", "project_id", "id"],
    )
    op.create_unique_constraint(
        "uq_assets_scope_id",
        "assets",
        ["organization_id", "project_id", "id"],
    )

    op.create_table(
        "source_documents",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("source_kind", sa.String(length=20), nullable=False),
        sa.Column("display_language", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_version_id", UUID, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "source_kind IN ('IDEA', 'PLAIN_TEXT', 'MARKDOWN')",
            name="ck_source_documents_kind",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_source_documents_status",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_source_documents_revision"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_source_documents_project_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_source_documents_scope_id",
        ),
    )
    op.create_index(
        "ix_source_documents_project_updated",
        "source_documents",
        ["organization_id", "project_id", "updated_at"],
    )

    op.create_table(
        "source_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("source_document_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("source_kind", sa.String(length=20), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("encoding", sa.String(length=20), nullable=False),
        sa.Column("normalizer_version", sa.String(length=40), nullable=False),
        sa.Column("parser_version", sa.String(length=40), nullable=False),
        sa.Column("text_content", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("parse_outcome", sa.String(length=20), nullable=False),
        sa.Column("warning_summary", sa.Text(), nullable=False),
        sa.Column("error_summary", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_kind IN ('IDEA', 'PLAIN_TEXT', 'MARKDOWN')",
            name="ck_source_versions_kind",
        ),
        sa.CheckConstraint(
            "parse_outcome IN ('PARSED', 'EMPTY', 'FAILED')",
            name="ck_source_versions_parse_outcome",
        ),
        sa.CheckConstraint(
            "octet_length(text_content) <= 10485760",
            name="ck_source_versions_text_size",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["source_document_id"],
            ["source_documents.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_source_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_document_id"],
            [
                "source_documents.organization_id",
                "source_documents.project_id",
                "source_documents.id",
            ],
            name="fk_source_versions_document_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_document_id",
            "version_no",
            name="uq_source_versions_document_number",
        ),
        sa.UniqueConstraint("source_document_id", "id", name="uq_source_versions_document_id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_source_versions_scope_id",
        ),
    )
    op.create_index(
        "ix_source_versions_document_number",
        "source_versions",
        ["source_document_id", "version_no"],
    )
    op.create_foreign_key(
        "fk_source_documents_current_version",
        "source_documents",
        "source_versions",
        ["id", "current_version_id"],
        ["source_document_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "source_anchors",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("source_version_id", UUID, nullable=False),
        sa.Column("paragraph_index", sa.Integer(), nullable=False),
        sa.Column("paragraph_path", sa.String(length=80), nullable=False),
        sa.Column("start_codepoint", sa.Integer(), nullable=False),
        sa.Column("end_codepoint", sa.Integer(), nullable=False),
        sa.Column("snippet", sa.Text(), nullable=False),
        sa.Column("anchor_digest", sa.String(length=64), nullable=False),
        sa.Column("prefix_hash", sa.String(length=64), nullable=False),
        sa.Column("suffix_hash", sa.String(length=64), nullable=False),
        sa.Column("validation_status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("paragraph_index >= 0", name="ck_source_anchors_index"),
        sa.CheckConstraint(
            "start_codepoint >= 0 AND end_codepoint > start_codepoint",
            name="ck_source_anchors_range",
        ),
        sa.CheckConstraint(
            "validation_status IN ('VALID', 'INVALID')",
            name="ck_source_anchors_status",
        ),
        sa.CheckConstraint(
            "octet_length(snippet) <= 4000",
            name="ck_source_anchors_snippet_size",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["source_version_id"],
            ["source_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_source_anchors_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_source_anchors_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_version_id",
            "paragraph_index",
            name="uq_source_anchors_version_paragraph",
        ),
    )
    op.create_index(
        "ix_source_anchors_version_range",
        "source_anchors",
        ["source_version_id", "start_codepoint", "end_codepoint"],
    )

    op.create_table(
        "story_bibles",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("current_version_id", UUID, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("revision >= 1", name="ck_story_bibles_revision"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_story_bibles_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_story_bibles_project_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", name="uq_story_bibles_project"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_story_bibles_scope_id",
        ),
    )

    op.create_table(
        "story_bible_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("story_bible_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("premise", sa.Text(), nullable=False),
        sa.Column("theme", sa.Text(), nullable=False),
        sa.Column("logline", sa.Text(), nullable=False),
        sa.Column("worldview", sa.Text(), nullable=False),
        sa.Column("core_conflict", sa.Text(), nullable=False),
        sa.Column("narrative_voice", sa.Text(), nullable=False),
        sa.Column("tone", sa.Text(), nullable=False),
        sa.Column("visual_premise", sa.Text(), nullable=False),
        sa.Column("source_version_id", UUID, nullable=True),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("basis_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["story_bible_id"], ["story_bibles.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_story_bible_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "story_bible_id"],
            ["story_bibles.organization_id", "story_bibles.project_id", "story_bibles.id"],
            name="fk_story_bible_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_story_bible_versions_source_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "story_bible_id",
            "version_no",
            name="uq_story_bible_versions_number",
        ),
        sa.UniqueConstraint("story_bible_id", "id", name="uq_story_bible_versions_parent_id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_story_bible_versions_scope_id",
        ),
    )
    op.create_foreign_key(
        "fk_story_bibles_current_version",
        "story_bibles",
        "story_bible_versions",
        ["id", "current_version_id"],
        ["story_bible_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "story_rule_items",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("story_bible_version_id", UUID, nullable=False),
        sa.Column("rule_type", sa.String(length=20), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "rule_type IN ('WORLD', 'NARRATIVE', 'TONE', 'CONTINUITY', 'LEGAL')",
            name="ck_story_rule_items_type",
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_story_rule_items_ordinal"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["story_bible_version_id"],
            ["story_bible_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_story_rule_items_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "story_bible_version_id"],
            [
                "story_bible_versions.organization_id",
                "story_bible_versions.project_id",
                "story_bible_versions.id",
            ],
            name="fk_story_rule_items_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "story_bible_version_id",
            "ordinal",
            name="uq_story_rule_items_version_ordinal",
        ),
    )

    op.create_table(
        "character_bibles",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("asset_id", UUID, nullable=False),
        sa.Column("current_version_id", UUID, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("revision >= 1", name="ck_character_bibles_revision"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_bibles_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_bibles_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_bibles_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "asset_id",
            name="uq_character_bibles_project_asset",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_bibles_scope_id",
        ),
    )

    op.create_table(
        "character_bible_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("character_bible_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("role_function", sa.Text(), nullable=False),
        sa.Column("public_identity", sa.Text(), nullable=False),
        sa.Column("private_identity", sa.Text(), nullable=False),
        sa.Column("age_context", sa.Text(), nullable=False),
        sa.Column("goal", sa.Text(), nullable=False),
        sa.Column("motivation", sa.Text(), nullable=False),
        sa.Column("flaw", sa.Text(), nullable=False),
        sa.Column("growth_arc", sa.Text(), nullable=False),
        sa.Column("key_experience", sa.Text(), nullable=False),
        sa.Column("secret", sa.Text(), nullable=False),
        sa.Column("knowledge_rule", sa.Text(), nullable=False),
        sa.Column("restriction_rule", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("basis_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["character_bible_id"],
            ["character_bibles.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_bible_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_bible_id"],
            [
                "character_bibles.organization_id",
                "character_bibles.project_id",
                "character_bibles.id",
            ],
            name="fk_character_bible_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "character_bible_id",
            "version_no",
            name="uq_character_bible_versions_number",
        ),
        sa.UniqueConstraint(
            "character_bible_id",
            "id",
            name="uq_character_bible_versions_parent_id",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_bible_versions_scope_id",
        ),
    )
    op.create_foreign_key(
        "fk_character_bibles_current_version",
        "character_bibles",
        "character_bible_versions",
        ["id", "current_version_id"],
        ["character_bible_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "character_relationships",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("from_character_asset_id", UUID, nullable=False),
        sa.Column("to_character_asset_id", UUID, nullable=False),
        sa.Column("relation_key", sa.String(length=80), nullable=False),
        sa.Column("direction_type", sa.String(length=20), nullable=False),
        sa.Column("current_version_id", UUID, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "direction_type IN ('DIRECTED', 'BIDIRECTIONAL')",
            name="ck_character_relationships_direction",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_character_relationships_status",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_character_relationships_revision"),
        sa.CheckConstraint(
            "from_character_asset_id <> to_character_asset_id",
            name="ck_character_relationships_no_self",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["from_character_asset_id"],
            ["assets.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["to_character_asset_id"],
            ["assets.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_relationships_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "from_character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_relationships_from_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "to_character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_character_relationships_to_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id",
            "relation_key",
            name="uq_character_relationships_project_key",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_relationships_scope_id",
        ),
    )

    op.create_table(
        "character_relationship_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("character_relationship_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("relation_type", sa.String(length=120), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("public_summary", sa.Text(), nullable=False),
        sa.Column("private_truth", sa.Text(), nullable=False),
        sa.Column("intensity", sa.Integer(), nullable=False),
        sa.Column("start_event_ref", sa.Text(), nullable=False),
        sa.Column("end_event_ref", sa.Text(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "intensity >= 0 AND intensity <= 100",
            name="ck_character_relationship_versions_intensity",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["character_relationship_id"],
            ["character_relationships.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_character_relationship_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_relationship_id"],
            [
                "character_relationships.organization_id",
                "character_relationships.project_id",
                "character_relationships.id",
            ],
            name="fk_character_relationship_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "character_relationship_id",
            "version_no",
            name="uq_character_relationship_versions_number",
        ),
        sa.UniqueConstraint(
            "character_relationship_id",
            "id",
            name="uq_character_relationship_versions_parent_id",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_character_relationship_versions_scope_id",
        ),
    )
    op.create_foreign_key(
        "fk_character_relationships_current_version",
        "character_relationships",
        "character_relationship_versions",
        ["id", "current_version_id"],
        ["character_relationship_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "episode_outlines",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_id", UUID, nullable=False),
        sa.Column("current_version_id", UUID, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("revision >= 1", name="ck_episode_outlines_revision"),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_episode_outlines_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["episode_id"], ["episodes.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outlines_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_id"],
            ["episodes.organization_id", "episodes.project_id", "episodes.id"],
            name="fk_episode_outlines_episode_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_id", name="uq_episode_outlines_episode"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_episode_outlines_scope_id",
        ),
    )

    op.create_table(
        "episode_outline_versions",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_outline_id", UUID, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("hook", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("core_event", sa.Text(), nullable=False),
        sa.Column("conflict", sa.Text(), nullable=False),
        sa.Column("climax", sa.Text(), nullable=False),
        sa.Column("ending_hook", sa.Text(), nullable=False),
        sa.Column("target_duration_seconds", sa.Integer(), nullable=True),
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
            "target_duration_seconds IS NULL OR target_duration_seconds > 0",
            name="ck_episode_outline_versions_duration",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["episode_outline_id"],
            ["episode_outlines.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outline_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_outline_id"],
            [
                "episode_outlines.organization_id",
                "episode_outlines.project_id",
                "episode_outlines.id",
            ],
            name="fk_episode_outline_versions_parent_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "episode_outline_id",
            "version_no",
            name="uq_episode_outline_versions_number",
        ),
        sa.UniqueConstraint(
            "episode_outline_id",
            "id",
            name="uq_episode_outline_versions_parent_id",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_episode_outline_versions_scope_id",
        ),
    )
    op.create_foreign_key(
        "fk_episode_outlines_current_version",
        "episode_outlines",
        "episode_outline_versions",
        ["id", "current_version_id"],
        ["episode_outline_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "episode_outline_characters",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_outline_version_id", UUID, nullable=False),
        sa.Column("character_asset_id", UUID, nullable=False),
        sa.Column("role_in_episode", sa.String(length=120), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_episode_outline_characters_ordinal"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["episode_outline_version_id"],
            ["episode_outline_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["character_asset_id"],
            ["assets.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outline_characters_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_outline_version_id"],
            [
                "episode_outline_versions.organization_id",
                "episode_outline_versions.project_id",
                "episode_outline_versions.id",
            ],
            name="fk_episode_outline_characters_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "character_asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_episode_outline_characters_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "episode_outline_version_id",
            "character_asset_id",
            name="uq_episode_outline_characters_asset",
        ),
        sa.UniqueConstraint(
            "episode_outline_version_id",
            "ordinal",
            name="uq_episode_outline_characters_ordinal",
        ),
    )

    op.create_table(
        "episode_outline_sources",
        sa.Column("id", UUID, nullable=False),
        sa.Column("organization_id", UUID, nullable=False),
        sa.Column("project_id", UUID, nullable=False),
        sa.Column("episode_outline_version_id", UUID, nullable=False),
        sa.Column("source_version_id", UUID, nullable=False),
        sa.Column("start_codepoint", sa.Integer(), nullable=False),
        sa.Column("end_codepoint", sa.Integer(), nullable=False),
        sa.Column("anchor_digest", sa.String(length=64), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_episode_outline_sources_ordinal"),
        sa.CheckConstraint(
            "start_codepoint >= 0 AND end_codepoint > start_codepoint",
            name="ck_episode_outline_sources_range",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["episode_outline_version_id"],
            ["episode_outline_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_version_id"],
            ["source_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_episode_outline_sources_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "episode_outline_version_id"],
            [
                "episode_outline_versions.organization_id",
                "episode_outline_versions.project_id",
                "episode_outline_versions.id",
            ],
            name="fk_episode_outline_sources_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "source_version_id"],
            [
                "source_versions.organization_id",
                "source_versions.project_id",
                "source_versions.id",
            ],
            name="fk_episode_outline_sources_source_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "episode_outline_version_id",
            "ordinal",
            name="uq_episode_outline_sources_ordinal",
        ),
    )


def downgrade() -> None:
    op.drop_table("episode_outline_sources")
    op.drop_table("episode_outline_characters")
    op.drop_constraint(
        "fk_episode_outlines_current_version",
        "episode_outlines",
        type_="foreignkey",
    )
    op.drop_table("episode_outline_versions")
    op.drop_table("episode_outlines")

    op.drop_constraint(
        "fk_character_relationships_current_version",
        "character_relationships",
        type_="foreignkey",
    )
    op.drop_table("character_relationship_versions")
    op.drop_table("character_relationships")

    op.drop_constraint(
        "fk_character_bibles_current_version",
        "character_bibles",
        type_="foreignkey",
    )
    op.drop_table("character_bible_versions")
    op.drop_table("character_bibles")

    op.drop_table("story_rule_items")
    op.drop_constraint(
        "fk_story_bibles_current_version",
        "story_bibles",
        type_="foreignkey",
    )
    op.drop_table("story_bible_versions")
    op.drop_table("story_bibles")

    op.drop_table("source_anchors")
    op.drop_constraint(
        "fk_source_documents_current_version",
        "source_documents",
        type_="foreignkey",
    )
    op.drop_index("ix_source_versions_document_number", table_name="source_versions")
    op.drop_table("source_versions")
    op.drop_index("ix_source_documents_project_updated", table_name="source_documents")
    op.drop_table("source_documents")

    op.drop_constraint("uq_assets_scope_id", "assets", type_="unique")
    op.drop_constraint("uq_episodes_scope_id", "episodes", type_="unique")
    op.drop_constraint("uq_scripts_scope_id", "scripts", type_="unique")
