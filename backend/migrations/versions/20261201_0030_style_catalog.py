"""Add versioned visual-style catalog and project style selection.

Revision ID: 20261201_0030
Revises: 20261201_0029
Create Date: 2026-12-01 10:00:00.000000
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any
from uuid import UUID, uuid5

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from migrations.style_catalog_seed import (
    GENRES,
    OUTPUT_SIZES,
    RIGHTS_NOTE,
    RIGHTS_STATUS,
    SOURCE_ROOT,
    STYLE_SEEDS,
)

revision: str = "20261201_0030"
down_revision: str | None = "20261201_0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_NAMESPACE = UUID("a1e69317-d8a2-4cf5-bf11-547c9ac67ed4")


def _stable_id(kind: str, value: str) -> UUID:
    return uuid5(UUID_NAMESPACE, f"{kind}:{value}")


def _digest(value: dict[str, Any]) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def upgrade() -> None:
    op.create_table(
        "style_catalog_styles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("style_key", sa.String(length=80), nullable=False),
        sa.Column("production_type", sa.String(length=30), nullable=False),
        sa.Column("current_version_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC')",
            name="ck_style_catalog_styles_production_type",
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE', 'ARCHIVED')",
            name="ck_style_catalog_styles_status",
        ),
        sa.CheckConstraint("display_order >= 0", name="ck_style_catalog_styles_order"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("style_key", name="uq_style_catalog_styles_key"),
    )
    op.create_index(
        "ix_style_catalog_styles_type_status",
        "style_catalog_styles",
        ["production_type", "status", "display_order"],
    )
    op.create_table(
        "style_catalog_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("style_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("one_line_description", sa.String(length=240), nullable=False),
        sa.Column("color_palette", sa.String(length=240), nullable=False),
        sa.Column("lighting", sa.String(length=240), nullable=False),
        sa.Column("materials", sa.String(length=240), nullable=False),
        sa.Column("character_proportion", sa.String(length=240), nullable=False),
        sa.Column("camera_language", sa.String(length=240), nullable=False),
        sa.Column("render_features", sa.String(length=320), nullable=False),
        sa.Column("recommendation_reason", sa.String(length=240), nullable=False),
        sa.Column("ai_recommended", sa.Boolean(), nullable=False),
        sa.Column("beginner_friendly", sa.Boolean(), nullable=False),
        sa.Column("popular", sa.Boolean(), nullable=False),
        sa.Column("sample_status", sa.String(length=30), nullable=False),
        sa.Column("sample_verification_note", sa.Text(), nullable=False),
        sa.Column("commercial_clearance_status", sa.String(length=30), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version_no >= 1", name="ck_style_catalog_versions_version_no"),
        sa.CheckConstraint(
            "sample_status IN ('DEVELOPMENT_SAMPLE', 'SAMPLE_PENDING')",
            name="ck_style_catalog_versions_sample_status",
        ),
        sa.CheckConstraint(
            "commercial_clearance_status IN ('PENDING_REVIEW', 'CLEARED', 'RESTRICTED')",
            name="ck_style_catalog_versions_clearance",
        ),
        sa.CheckConstraint(
            "content_digest ~ '^[0-9a-f]{64}$'",
            name="ck_style_catalog_versions_digest",
        ),
        sa.ForeignKeyConstraint(
            ["style_id"],
            ["style_catalog_styles.id"],
            name="fk_style_catalog_versions_style",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("style_id", "version_no", name="uq_style_catalog_versions_number"),
        sa.UniqueConstraint("style_id", "id", name="uq_style_catalog_versions_identity"),
    )
    op.create_index(
        "ix_style_catalog_versions_style",
        "style_catalog_versions",
        ["style_id", "version_no"],
    )
    op.create_foreign_key(
        "fk_style_catalog_styles_current_version",
        "style_catalog_styles",
        "style_catalog_versions",
        ["current_version_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_table(
        "style_catalog_media",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("style_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("media_role", sa.String(length=20), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("content_url", sa.String(length=500), nullable=False),
        sa.Column("preview_url", sa.String(length=500), nullable=False),
        sa.Column("alt_text", sa.String(length=240), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("source_reference", sa.String(length=500), nullable=False),
        sa.Column("source_sha256", sa.String(length=64), nullable=False),
        sa.Column("rights_status", sa.String(length=60), nullable=False),
        sa.Column("usage_note", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "media_role IN ('COVER', 'CHARACTER', 'SCENE', 'ATMOSPHERE')",
            name="ck_style_catalog_media_role",
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_style_catalog_media_ordinal"),
        sa.CheckConstraint("width > 0 AND height > 0", name="ck_style_catalog_media_dimensions"),
        sa.CheckConstraint("size_bytes > 0", name="ck_style_catalog_media_size"),
        sa.CheckConstraint(
            "sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_style_catalog_media_sha256",
        ),
        sa.CheckConstraint(
            "rights_status IN "
            "('USER_PROVIDED_PROTOTYPE_COMMERCIAL_CLEARANCE_PENDING', 'CLEARED', 'RESTRICTED')",
            name="ck_style_catalog_media_rights",
        ),
        sa.ForeignKeyConstraint(
            ["style_version_id"],
            ["style_catalog_versions.id"],
            name="fk_style_catalog_media_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "style_version_id",
            "media_role",
            "ordinal",
            name="uq_style_catalog_media_slot",
        ),
    )
    op.create_index(
        "ix_style_catalog_media_version",
        "style_catalog_media",
        ["style_version_id", "media_role", "ordinal"],
    )
    op.create_table(
        "style_catalog_genres",
        sa.Column("genre_key", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("genre_key"),
    )
    op.create_table(
        "style_catalog_version_genres",
        sa.Column("style_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("genre_key", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(
            ["genre_key"],
            ["style_catalog_genres.genre_key"],
            name="fk_style_catalog_version_genres_genre",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["style_version_id"],
            ["style_catalog_versions.id"],
            name="fk_style_catalog_version_genres_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("style_version_id", "genre_key"),
    )
    op.create_table(
        "style_catalog_version_tags",
        sa.Column("style_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("dimension", sa.String(length=30), nullable=False),
        sa.Column("tag_key", sa.String(length=80), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "dimension IN ('COLOR', 'LIGHTING', 'MATERIAL', 'PROPORTION', "
            "'CAMERA', 'RENDER', 'TONE')",
            name="ck_style_catalog_version_tags_dimension",
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_style_catalog_version_tags_ordinal"),
        sa.ForeignKeyConstraint(
            ["style_version_id"],
            ["style_catalog_versions.id"],
            name="fk_style_catalog_version_tags_version",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("style_version_id", "dimension", "tag_key"),
    )
    op.create_index(
        "ix_style_catalog_version_tags_version",
        "style_catalog_version_tags",
        ["style_version_id", "ordinal"],
    )
    op.create_table(
        "project_style_selections",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("style_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("style_version_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("production_type", sa.String(length=30), nullable=False),
        sa.Column("genre_key", sa.String(length=40), nullable=False),
        sa.Column("selected_by", sa.String(length=120), nullable=False),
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
            "production_type IN ('LIVE_ACTION', 'ANIME_2D', 'ANIME_3D', 'MOTION_COMIC')",
            name="ck_project_style_selections_type",
        ),
        sa.ForeignKeyConstraint(
            ["genre_key"],
            ["style_catalog_genres.genre_key"],
            name="fk_project_style_selections_genre",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_project_style_selections_project",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["style_id", "style_version_id"],
            ["style_catalog_versions.style_id", "style_catalog_versions.id"],
            name="fk_project_style_selections_style_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["style_version_id", "genre_key"],
            [
                "style_catalog_version_genres.style_version_id",
                "style_catalog_version_genres.genre_key",
            ],
            name="fk_project_style_selections_version_genre",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            name="uq_project_style_selections_project",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_project_style_selections_scope_id",
        ),
    )
    op.create_index(
        "ix_project_style_selections_style",
        "project_style_selections",
        ["style_id", "style_version_id"],
    )

    _seed_catalog()
    op.execute(
        """
        CREATE FUNCTION prevent_style_catalog_version_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'style catalog versions and child assets are immutable';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for table in (
        "style_catalog_versions",
        "style_catalog_media",
        "style_catalog_version_genres",
        "style_catalog_version_tags",
    ):
        op.execute(
            f"""
            CREATE TRIGGER {table}_immutable
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION prevent_style_catalog_version_mutation();
            """
        )


def _seed_catalog() -> None:
    genre_table = sa.table(
        "style_catalog_genres",
        sa.column("genre_key", sa.String()),
        sa.column("label", sa.String()),
        sa.column("display_order", sa.Integer()),
    )
    style_table = sa.table(
        "style_catalog_styles",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("style_key", sa.String()),
        sa.column("production_type", sa.String()),
        sa.column("current_version_id", postgresql.UUID(as_uuid=True)),
        sa.column("status", sa.String()),
        sa.column("display_order", sa.Integer()),
    )
    version_table = sa.table(
        "style_catalog_versions",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("style_id", postgresql.UUID(as_uuid=True)),
        sa.column("version_no", sa.Integer()),
        sa.column("name", sa.String()),
        sa.column("one_line_description", sa.String()),
        sa.column("color_palette", sa.String()),
        sa.column("lighting", sa.String()),
        sa.column("materials", sa.String()),
        sa.column("character_proportion", sa.String()),
        sa.column("camera_language", sa.String()),
        sa.column("render_features", sa.String()),
        sa.column("recommendation_reason", sa.String()),
        sa.column("ai_recommended", sa.Boolean()),
        sa.column("beginner_friendly", sa.Boolean()),
        sa.column("popular", sa.Boolean()),
        sa.column("sample_status", sa.String()),
        sa.column("sample_verification_note", sa.Text()),
        sa.column("commercial_clearance_status", sa.String()),
        sa.column("content_digest", sa.String()),
    )
    media_table = sa.table(
        "style_catalog_media",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("style_version_id", postgresql.UUID(as_uuid=True)),
        sa.column("media_role", sa.String()),
        sa.column("ordinal", sa.Integer()),
        sa.column("content_url", sa.String()),
        sa.column("preview_url", sa.String()),
        sa.column("alt_text", sa.String()),
        sa.column("width", sa.Integer()),
        sa.column("height", sa.Integer()),
        sa.column("size_bytes", sa.BigInteger()),
        sa.column("sha256", sa.String()),
        sa.column("source_reference", sa.String()),
        sa.column("source_sha256", sa.String()),
        sa.column("rights_status", sa.String()),
        sa.column("usage_note", sa.String()),
    )
    version_genre_table = sa.table(
        "style_catalog_version_genres",
        sa.column("style_version_id", postgresql.UUID(as_uuid=True)),
        sa.column("genre_key", sa.String()),
    )
    version_tag_table = sa.table(
        "style_catalog_version_tags",
        sa.column("style_version_id", postgresql.UUID(as_uuid=True)),
        sa.column("dimension", sa.String()),
        sa.column("tag_key", sa.String()),
        sa.column("label", sa.String()),
        sa.column("ordinal", sa.Integer()),
    )

    op.bulk_insert(
        genre_table,
        [
            {"genre_key": key, "label": label, "display_order": order}
            for key, label, order in GENRES
        ],
    )
    style_rows: list[dict[str, Any]] = []
    version_rows: list[dict[str, Any]] = []
    media_rows: list[dict[str, Any]] = []
    genre_rows: list[dict[str, Any]] = []
    tag_rows: list[dict[str, Any]] = []

    for display_order, style in enumerate(STYLE_SEEDS):
        style_id = _stable_id("style", style["key"])
        version_id = _stable_id("version", style["key"])
        style_rows.append(
            {
                "id": style_id,
                "style_key": style["key"],
                "production_type": style["production_type"],
                "current_version_id": None,
                "status": "ACTIVE",
                "display_order": display_order,
            }
        )
        digest_payload = {
            key: style.get(key)
            for key in (
                "key",
                "production_type",
                "name",
                "description",
                "color_palette",
                "lighting",
                "materials",
                "character_proportion",
                "camera_language",
                "render_features",
                "genres",
                "ai_recommended",
                "beginner_friendly",
                "popular",
                "recommendation_reason",
                "tags",
            )
        }
        sample_note = style.get(
            "sample_verification_note",
            "用户提供的开发期原型样例；制作类型已人工复核，商业授权状态待审查。",
        )
        version_rows.append(
            {
                "id": version_id,
                "style_id": style_id,
                "version_no": 1,
                "name": style["name"],
                "one_line_description": style["description"],
                "color_palette": style["color_palette"],
                "lighting": style["lighting"],
                "materials": style["materials"],
                "character_proportion": style["character_proportion"],
                "camera_language": style["camera_language"],
                "render_features": style["render_features"],
                "recommendation_reason": style["recommendation_reason"],
                "ai_recommended": style["ai_recommended"],
                "beginner_friendly": style["beginner_friendly"],
                "popular": style["popular"],
                "sample_status": "DEVELOPMENT_SAMPLE",
                "sample_verification_note": sample_note,
                "commercial_clearance_status": "PENDING_REVIEW",
                "content_digest": _digest(digest_payload),
            }
        )
        for genre_key in style["genres"]:
            genre_rows.append({"style_version_id": version_id, "genre_key": genre_key})
        for ordinal, (dimension, tag_key, label) in enumerate(style["tags"]):
            tag_rows.append(
                {
                    "style_version_id": version_id,
                    "dimension": dimension,
                    "tag_key": tag_key,
                    "label": label,
                    "ordinal": ordinal,
                }
            )
        source_path = f"{SOURCE_ROOT}\\{style['source_name']}"
        preview_url = f"/style-assets/{style['key']}/preview.jpg"
        sizes = OUTPUT_SIZES[style["key"]]
        media_specs = [
            ("COVER", "cover", 0, style["hashes"]["cover"], 960, 640, "完整封面样例"),
            (
                "CHARACTER",
                "reference-1",
                0,
                style["hashes"]["ref1"],
                480,
                480,
                "角色、造型与动作参考",
            ),
            (
                "SCENE",
                "reference-2",
                0,
                style["hashes"]["ref2"],
                480,
                480,
                "场景、空间与构图参考",
            ),
            (
                "ATMOSPHERE",
                "reference-3",
                0,
                style["hashes"]["ref3"],
                480,
                480,
                "氛围、光线与材质参考",
            ),
        ]
        for index, (role, filename, ordinal, sha256, width, height, note) in enumerate(media_specs):
            media_rows.append(
                {
                    "id": _stable_id("media", f"{style['key']}:{filename}"),
                    "style_version_id": version_id,
                    "media_role": role,
                    "ordinal": ordinal,
                    "content_url": f"/style-assets/{style['key']}/{filename}.jpg",
                    "preview_url": preview_url,
                    "alt_text": f"{style['name']}：{note}",
                    "width": width,
                    "height": height,
                    "size_bytes": sizes[index],
                    "sha256": sha256,
                    "source_reference": source_path,
                    "source_sha256": style["source_sha256"],
                    "rights_status": RIGHTS_STATUS,
                    "usage_note": RIGHTS_NOTE,
                }
            )

    op.bulk_insert(style_table, style_rows)
    op.bulk_insert(version_table, version_rows)
    for style in STYLE_SEEDS:
        op.execute(
            style_table.update()
            .where(style_table.c.style_key == style["key"])
            .values(current_version_id=_stable_id("version", style["key"]))
        )
    op.bulk_insert(media_table, media_rows)
    op.bulk_insert(version_genre_table, genre_rows)
    op.bulk_insert(version_tag_table, tag_rows)


def downgrade() -> None:
    bind = op.get_bind()
    selection_count = bind.execute(
        sa.text("SELECT count(*) FROM project_style_selections")
    ).scalar_one()
    if selection_count:
        raise RuntimeError(
            "STYLE_SELECTION_DATA_PRESENT: backup and explicitly remove project style "
            "selections before downgrading this catalog migration"
        )
    for table in (
        "style_catalog_version_tags",
        "style_catalog_version_genres",
        "style_catalog_media",
        "style_catalog_versions",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_immutable ON {table}")
    op.execute("DROP FUNCTION IF EXISTS prevent_style_catalog_version_mutation()")
    op.drop_index(
        "ix_project_style_selections_style",
        table_name="project_style_selections",
    )
    op.drop_table("project_style_selections")
    op.drop_index(
        "ix_style_catalog_version_tags_version",
        table_name="style_catalog_version_tags",
    )
    op.drop_table("style_catalog_version_tags")
    op.drop_table("style_catalog_version_genres")
    op.drop_table("style_catalog_genres")
    op.drop_index(
        "ix_style_catalog_media_version",
        table_name="style_catalog_media",
    )
    op.drop_table("style_catalog_media")
    op.drop_constraint(
        "fk_style_catalog_styles_current_version",
        "style_catalog_styles",
        type_="foreignkey",
    )
    op.drop_index(
        "ix_style_catalog_versions_style",
        table_name="style_catalog_versions",
    )
    op.drop_table("style_catalog_versions")
    op.drop_index(
        "ix_style_catalog_styles_type_status",
        table_name="style_catalog_styles",
    )
    op.drop_table("style_catalog_styles")
