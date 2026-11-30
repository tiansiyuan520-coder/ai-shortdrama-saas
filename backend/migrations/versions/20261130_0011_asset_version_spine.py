"""Create the immutable asset version spine and backfill existing assets.

Revision ID: 20261130_0011
Revises: 20261130_0010
Create Date: 2026-11-30
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0011"
down_revision: str | None = "20261130_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_TYPE = postgresql.UUID(as_uuid=True)


def _digest(value: object) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _jsonable(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _asset_digests(
    *,
    asset_id: UUID,
    asset_type: str,
    display_name: str,
    summary: str,
    description: str,
    alias_summary: str,
    status: str,
    detail: Mapping[str, object],
) -> tuple[str, str]:
    content = _digest(
        _jsonable(
            {
                "display_name": display_name,
                "summary": summary,
                "description": description,
                "alias_summary": alias_summary,
                "status": status,
                "detail": detail,
            }
        )
    )
    basis = _digest(
        _jsonable(
            {
                "source_type": "asset",
                "source_id": str(asset_id),
                "asset_type": asset_type,
            }
        )
    )
    return content, basis


def _version_detail(
    connection: sa.Connection,
    asset_type: str,
    asset_id: UUID,
) -> dict[str, object]:
    if asset_type == "character":
        row = (
            connection.execute(
                sa.text(
                    "SELECT gender, age_description, personality, appearance, background, role "
                    "FROM asset_character_details WHERE asset_id = :asset_id"
                ),
                {"asset_id": asset_id},
            )
            .mappings()
            .first()
        )
        return (
            dict(row)
            if row
            else {
                "gender": "",
                "age_description": "",
                "personality": "",
                "appearance": "",
                "background": "",
                "role": "",
            }
        )
    if asset_type == "scene":
        row = (
            connection.execute(
                sa.text(
                    "SELECT scene_type, location, time_atmosphere, lighting_atmosphere, "
                    "style_description FROM asset_scene_details WHERE asset_id = :asset_id"
                ),
                {"asset_id": asset_id},
            )
            .mappings()
            .first()
        )
        return (
            dict(row)
            if row
            else {
                "scene_type": "",
                "location": "",
                "time_atmosphere": "",
                "lighting_atmosphere": "",
                "style_description": "",
            }
        )
    row = (
        connection.execute(
            sa.text(
                "SELECT prop_type, appearance, usage_status "
                "FROM asset_prop_details WHERE asset_id = :asset_id"
            ),
            {"asset_id": asset_id},
        )
        .mappings()
        .first()
    )
    return (
        dict(row)
        if row
        else {
            "prop_type": "",
            "appearance": "",
            "usage_status": "",
        }
    )


def _insert_version_detail(
    connection: sa.Connection,
    *,
    organization_id: UUID,
    project_id: UUID,
    asset_version_id: UUID,
    asset_type: str,
    detail: Mapping[str, object],
) -> None:
    params = {
        "organization_id": organization_id,
        "project_id": project_id,
        "asset_version_id": asset_version_id,
        **detail,
    }
    if asset_type == "character":
        connection.execute(
            sa.text(
                "INSERT INTO character_asset_version_details "
                "(organization_id, project_id, asset_version_id, gender, age_description, "
                "personality, appearance, background, role) VALUES "
                "(:organization_id, :project_id, :asset_version_id, :gender, :age_description, "
                ":personality, :appearance, :background, :role)"
            ),
            params,
        )
    elif asset_type == "scene":
        connection.execute(
            sa.text(
                "INSERT INTO scene_asset_version_details "
                "(organization_id, project_id, asset_version_id, scene_type, location, "
                "time_atmosphere, lighting_atmosphere, style_description) VALUES "
                "(:organization_id, :project_id, :asset_version_id, :scene_type, :location, "
                ":time_atmosphere, :lighting_atmosphere, :style_description)"
            ),
            params,
        )
    else:
        connection.execute(
            sa.text(
                "INSERT INTO prop_asset_version_details "
                "(organization_id, project_id, asset_version_id, prop_type, appearance, "
                "usage_status) VALUES "
                "(:organization_id, :project_id, :asset_version_id, :prop_type, :appearance, "
                ":usage_status)"
            ),
            params,
        )


def _backfill_assets(connection: sa.Connection) -> None:
    assets = connection.execute(
        sa.text(
            "SELECT id, organization_id, project_id, asset_type, name, aliases, summary, "
            "description, status, current_version_id "
            "FROM assets WHERE deleted_at IS NULL ORDER BY created_at, id"
        )
    ).mappings()
    for asset in assets:
        if asset["current_version_id"] is not None:
            continue
        asset_id = asset["id"]
        organization_id = asset["organization_id"]
        project_id = asset["project_id"]
        asset_type = asset["asset_type"]
        detail = _version_detail(connection, asset_type, asset_id)
        content, basis = _asset_digests(
            asset_id=asset_id,
            asset_type=asset_type,
            display_name=asset["name"],
            summary=asset["summary"],
            description=asset["description"],
            alias_summary=asset["aliases"],
            status=asset["status"],
            detail=detail,
        )
        existing = connection.execute(
            sa.text("SELECT id FROM asset_versions WHERE asset_id = :asset_id AND version_no = 1"),
            {"asset_id": asset_id},
        ).scalar_one_or_none()
        version_id = existing or uuid4()
        if existing is None:
            connection.execute(
                sa.text(
                    "INSERT INTO asset_versions "
                    "(id, organization_id, project_id, asset_id, version_no, display_name, "
                    "summary, description, alias_summary, status, content_digest, basis_digest, "
                    "created_by) VALUES "
                    "(:id, :organization_id, :project_id, :asset_id, 1, :display_name, :summary, "
                    ":description, :alias_summary, :status, :content_digest, :basis_digest, "
                    ":created_by)"
                ),
                {
                    "id": version_id,
                    "organization_id": organization_id,
                    "project_id": project_id,
                    "asset_id": asset_id,
                    "display_name": asset["name"],
                    "summary": asset["summary"],
                    "description": asset["description"],
                    "alias_summary": asset["aliases"],
                    "status": asset["status"],
                    "content_digest": content,
                    "basis_digest": basis,
                    "created_by": "legacy-asset-backfill-v1",
                },
            )
            _insert_version_detail(
                connection,
                organization_id=organization_id,
                project_id=project_id,
                asset_version_id=version_id,
                asset_type=asset_type,
                detail=detail,
            )
        connection.execute(
            sa.text(
                "UPDATE assets SET current_version_id = :version_id, revision = 1 "
                "WHERE id = :asset_id AND current_version_id IS NULL"
            ),
            {"version_id": version_id, "asset_id": asset_id},
        )

        media_rows = connection.execute(
            sa.text(
                "SELECT l.media_id, l.role, l.created_at "
                "FROM asset_media_links l "
                "JOIN media_assets m ON m.id = l.media_id "
                "WHERE l.asset_id = :asset_id AND m.status = 'active' "
                "AND m.deleted_at IS NULL ORDER BY l.created_at, l.id"
            ),
            {"asset_id": asset_id},
        ).mappings()
        for ordinal, link in enumerate(media_rows):
            normalized_role = (link["role"] or "").strip().upper() or "REFERENCE"
            duplicate = connection.execute(
                sa.text(
                    "SELECT id FROM asset_media_bindings "
                    "WHERE asset_version_id = :version_id AND media_id = :media_id "
                    "AND role = :role"
                ),
                {
                    "version_id": version_id,
                    "media_id": link["media_id"],
                    "role": normalized_role,
                },
            ).scalar_one_or_none()
            if duplicate is None:
                connection.execute(
                    sa.text(
                        "INSERT INTO asset_media_bindings "
                        "(id, organization_id, project_id, asset_version_id, "
                        "asset_variant_version_id, media_id, role, ordinal) VALUES "
                        "(:id, :organization_id, :project_id, :asset_version_id, NULL, "
                        ":media_id, :role, :ordinal)"
                    ),
                    {
                        "id": uuid4(),
                        "organization_id": organization_id,
                        "project_id": project_id,
                        "asset_version_id": version_id,
                        "media_id": link["media_id"],
                        "role": normalized_role,
                        "ordinal": ordinal,
                    },
                )


def upgrade() -> None:
    op.add_column("assets", sa.Column("current_version_id", UUID_TYPE, nullable=True))
    op.add_column(
        "assets",
        sa.Column("revision", sa.Integer(), server_default="1", nullable=False),
    )
    op.create_unique_constraint(
        "uq_media_assets_scope_id",
        "media_assets",
        ["organization_id", "project_id", "id"],
    )

    op.create_table(
        "asset_versions",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_id", UUID_TYPE, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("alias_summary", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("basis_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("version_no >= 1", name="ck_asset_versions_number"),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_asset_versions_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id", "version_no", name="uq_asset_versions_asset_number"),
        sa.UniqueConstraint("asset_id", "id", name="uq_asset_versions_asset_id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_asset_versions_scope_id",
        ),
    )
    op.create_index(
        "ix_asset_versions_asset_number",
        "asset_versions",
        ["asset_id", "version_no"],
    )
    op.create_foreign_key(
        "fk_assets_current_version",
        "assets",
        "asset_versions",
        ["id", "current_version_id"],
        ["asset_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "character_asset_version_details",
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_version_id", UUID_TYPE, nullable=False),
        sa.Column("gender", sa.String(length=60), nullable=False),
        sa.Column("age_description", sa.String(length=120), nullable=False),
        sa.Column("personality", sa.Text(), nullable=False),
        sa.Column("appearance", sa.Text(), nullable=False),
        sa.Column("background", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(
            ["asset_version_id"],
            ["asset_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_character_asset_version_details_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("asset_version_id"),
    )
    op.create_table(
        "scene_asset_version_details",
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_version_id", UUID_TYPE, nullable=False),
        sa.Column("scene_type", sa.String(length=80), nullable=False),
        sa.Column("location", sa.String(length=160), nullable=False),
        sa.Column("time_atmosphere", sa.String(length=160), nullable=False),
        sa.Column("lighting_atmosphere", sa.Text(), nullable=False),
        sa.Column("style_description", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["asset_version_id"],
            ["asset_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_scene_asset_version_details_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("asset_version_id"),
    )
    op.create_table(
        "prop_asset_version_details",
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_version_id", UUID_TYPE, nullable=False),
        sa.Column("prop_type", sa.String(length=80), nullable=False),
        sa.Column("appearance", sa.Text(), nullable=False),
        sa.Column("usage_status", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(
            ["asset_version_id"],
            ["asset_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_prop_asset_version_details_version_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("asset_version_id"),
    )

    op.create_table(
        "asset_aliases",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_id", UUID_TYPE, nullable=False),
        sa.Column("alias", sa.String(length=240), nullable=False),
        sa.Column("normalized_alias", sa.String(length=240), nullable=False),
        sa.Column("locale", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("length(normalized_alias) >= 1", name="ck_asset_aliases_normalized"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_aliases_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_aliases_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "asset_id",
            "normalized_alias",
            "locale",
            name="uq_asset_aliases_asset_normalized_locale",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_asset_aliases_scope_id",
        ),
    )
    op.create_index("ix_asset_aliases_asset", "asset_aliases", ["asset_id", "locale"])

    op.create_table(
        "asset_variants",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_id", UUID_TYPE, nullable=False),
        sa.Column("variant_type", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_version_id", UUID_TYPE, nullable=True),
        sa.Column("revision", sa.Integer(), nullable=False),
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
            "variant_type IN ('COSTUME', 'AGE', 'INJURY', 'WEATHER', 'STATE', "
            "'PRODUCT_CONFIGURATION')",
            name="ck_asset_variants_type",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'ACTIVE', 'ARCHIVED')",
            name="ck_asset_variants_status",
        ),
        sa.CheckConstraint("revision >= 1", name="ck_asset_variants_revision"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_variants_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_variants_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_asset_variants_scope_id",
        ),
    )
    op.create_index(
        "ix_asset_variants_asset",
        "asset_variants",
        ["asset_id", "variant_type"],
    )

    op.create_table(
        "asset_variant_versions",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("variant_id", UUID_TYPE, nullable=False),
        sa.Column("asset_id", UUID_TYPE, nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("attributes", postgresql.JSONB(), nullable=False),
        sa.Column("attributes_schema_version", sa.Integer(), nullable=False),
        sa.Column("content_digest", sa.String(length=64), nullable=False),
        sa.Column("basis_digest", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("version_no >= 1", name="ck_asset_variant_versions_number"),
        sa.CheckConstraint(
            "attributes_schema_version >= 1",
            name="ck_asset_variant_versions_schema",
        ),
        sa.CheckConstraint(
            "pg_column_size(attributes) <= 16384",
            name="ck_asset_variant_versions_attributes_size",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["variant_id"], ["asset_variants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_variant_versions_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "variant_id"],
            [
                "asset_variants.organization_id",
                "asset_variants.project_id",
                "asset_variants.id",
            ],
            name="fk_asset_variant_versions_variant_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_id"],
            ["assets.organization_id", "assets.project_id", "assets.id"],
            name="fk_asset_variant_versions_asset_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "variant_id",
            "version_no",
            name="uq_asset_variant_versions_variant_number",
        ),
        sa.UniqueConstraint("variant_id", "id", name="uq_asset_variant_versions_variant_id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "id",
            name="uq_asset_variant_versions_scope_id",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "asset_id",
            "id",
            name="uq_asset_variant_versions_scope_asset_id",
        ),
    )
    op.create_foreign_key(
        "fk_asset_variants_current_version",
        "asset_variants",
        "asset_variant_versions",
        ["id", "current_version_id"],
        ["variant_id", "id"],
        ondelete="RESTRICT",
        deferrable=True,
        initially="DEFERRED",
    )

    op.create_table(
        "asset_media_bindings",
        sa.Column("id", UUID_TYPE, nullable=False),
        sa.Column("organization_id", UUID_TYPE, nullable=False),
        sa.Column("project_id", UUID_TYPE, nullable=False),
        sa.Column("asset_version_id", UUID_TYPE, nullable=True),
        sa.Column("asset_variant_version_id", UUID_TYPE, nullable=True),
        sa.Column("media_id", UUID_TYPE, nullable=False),
        sa.Column("role", sa.String(length=80), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(asset_version_id IS NOT NULL)::integer + "
            "(asset_variant_version_id IS NOT NULL)::integer = 1",
            name="ck_asset_media_bindings_exactly_one_version",
        ),
        sa.CheckConstraint("ordinal >= 0", name="ck_asset_media_bindings_ordinal"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["asset_version_id"], ["asset_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["asset_variant_version_id"],
            ["asset_variant_versions.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_asset_media_bindings_project_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_version_id"],
            [
                "asset_versions.organization_id",
                "asset_versions.project_id",
                "asset_versions.id",
            ],
            name="fk_asset_media_bindings_asset_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "asset_variant_version_id"],
            [
                "asset_variant_versions.organization_id",
                "asset_variant_versions.project_id",
                "asset_variant_versions.id",
            ],
            name="fk_asset_media_bindings_variant_version_scope",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id", "media_id"],
            [
                "media_assets.organization_id",
                "media_assets.project_id",
                "media_assets.id",
            ],
            name="fk_asset_media_bindings_media_scope",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_asset_media_bindings_version_media_role",
        "asset_media_bindings",
        ["asset_version_id", "media_id", "role"],
        unique=True,
        postgresql_where=sa.text("asset_version_id IS NOT NULL"),
    )
    op.create_index(
        "uq_asset_media_bindings_variant_media_role",
        "asset_media_bindings",
        ["asset_variant_version_id", "media_id", "role"],
        unique=True,
        postgresql_where=sa.text("asset_variant_version_id IS NOT NULL"),
    )
    op.create_index("ix_asset_media_bindings_media", "asset_media_bindings", ["media_id"])

    _backfill_assets(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_asset_media_bindings_media", table_name="asset_media_bindings")
    op.drop_index(
        "uq_asset_media_bindings_variant_media_role",
        table_name="asset_media_bindings",
    )
    op.drop_index(
        "uq_asset_media_bindings_version_media_role",
        table_name="asset_media_bindings",
    )
    op.drop_table("asset_media_bindings")

    op.drop_constraint(
        "fk_asset_variants_current_version",
        "asset_variants",
        type_="foreignkey",
    )
    op.drop_table("asset_variant_versions")
    op.drop_index("ix_asset_variants_asset", table_name="asset_variants")
    op.drop_table("asset_variants")

    op.drop_index("ix_asset_aliases_asset", table_name="asset_aliases")
    op.drop_table("asset_aliases")
    op.drop_table("prop_asset_version_details")
    op.drop_table("scene_asset_version_details")
    op.drop_table("character_asset_version_details")

    op.drop_constraint("fk_assets_current_version", "assets", type_="foreignkey")
    op.drop_index("ix_asset_versions_asset_number", table_name="asset_versions")
    op.drop_table("asset_versions")
    op.drop_constraint("uq_media_assets_scope_id", "media_assets", type_="unique")

    op.drop_column("assets", "revision")
    op.drop_column("assets", "current_version_id")
