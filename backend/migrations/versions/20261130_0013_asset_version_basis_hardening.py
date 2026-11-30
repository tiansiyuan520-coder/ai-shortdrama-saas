"""Harden asset/variant version digests and Variant source integrity.

Revision ID: 20261130_0013
Revises: 20261130_0012
Create Date: 2026-11-30
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0013"
down_revision: str | None = "20261130_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_TYPE = postgresql.UUID(as_uuid=True)


def _jsonable(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _digest(value: object) -> str:
    payload = json.dumps(
        _jsonable(value),
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _media_snapshot(connection: sa.Connection, *, version_id: UUID, variant: bool) -> list[dict]:
    column = "asset_variant_version_id" if variant else "asset_version_id"
    rows = connection.execute(
        sa.text(
            "SELECT b.media_id, b.role, b.ordinal, m.sha256 "
            "FROM asset_media_bindings b "
            "JOIN media_assets m ON m.id = b.media_id "
            f"WHERE b.{column} = :version_id "
            "ORDER BY b.ordinal, b.media_id, b.role"
        ),
        {"version_id": version_id},
    ).mappings()
    return [
        {
            "media_id": str(row["media_id"]),
            "role": row["role"],
            "ordinal": row["ordinal"],
            "sha256": row["sha256"],
        }
        for row in rows
    ]


def _detail(connection: sa.Connection, *, asset_type: str, version_id: UUID) -> dict:
    if asset_type == "character":
        row = (
            connection.execute(
                sa.text(
                    "SELECT gender, age_description, personality, appearance, background, role "
                    "FROM character_asset_version_details WHERE asset_version_id = :version_id"
                ),
                {"version_id": version_id},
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
                    "style_description FROM scene_asset_version_details "
                    "WHERE asset_version_id = :version_id"
                ),
                {"version_id": version_id},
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
                "FROM prop_asset_version_details WHERE asset_version_id = :version_id"
            ),
            {"version_id": version_id},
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


def _backfill_and_recompute(connection: sa.Connection) -> None:
    variant_versions = connection.execute(
        sa.text(
            "SELECT id, organization_id, project_id, asset_id, variant_id "
            "FROM asset_variant_versions ORDER BY created_at, id"
        )
    ).mappings()
    source_by_variant_version: dict[UUID, UUID] = {}
    for row in variant_versions:
        current = (
            connection.execute(
                sa.text("SELECT current_version_id, deleted_at FROM assets WHERE id = :asset_id"),
                {"asset_id": row["asset_id"]},
            )
            .mappings()
            .first()
        )
        if current is None or current["current_version_id"] is None:
            raise RuntimeError(
                "Cannot backfill asset_variant_versions.source_asset_version_id: "
                f"asset {row['asset_id']} has no current AssetVersion"
            )
        source_by_variant_version[row["id"]] = current["current_version_id"]
        connection.execute(
            sa.text(
                "UPDATE asset_variant_versions SET source_asset_version_id = :source_id "
                "WHERE id = :version_id"
            ),
            {
                "source_id": current["current_version_id"],
                "version_id": row["id"],
            },
        )

    asset_versions = connection.execute(
        sa.text(
            "SELECT v.id, v.asset_id, a.asset_type, v.display_name, v.summary, "
            "v.description, v.alias_summary, v.status "
            "FROM asset_versions v JOIN assets a ON a.id = v.asset_id "
            "ORDER BY v.created_at, v.id"
        )
    ).mappings()
    asset_digests: dict[UUID, str] = {}
    for row in asset_versions:
        content = _digest(
            {
                "display_name": row["display_name"],
                "summary": row["summary"],
                "description": row["description"],
                "alias_summary": row["alias_summary"],
                "status": row["status"],
                "detail": _detail(
                    connection,
                    asset_type=row["asset_type"],
                    version_id=row["id"],
                ),
                "media": _media_snapshot(
                    connection,
                    version_id=row["id"],
                    variant=False,
                ),
            }
        )
        asset_digests[row["id"]] = content
        connection.execute(
            sa.text("UPDATE asset_versions SET content_digest = :digest WHERE id = :version_id"),
            {"digest": content, "version_id": row["id"]},
        )

    variants = connection.execute(
        sa.text(
            "SELECT vv.id, vv.asset_id, vv.variant_id, vv.display_name, vv.description, "
            "vv.attributes, vv.attributes_schema_version, vv.source_asset_version_id, "
            "v.variant_type "
            "FROM asset_variant_versions vv "
            "JOIN asset_variants v ON v.id = vv.variant_id "
            "ORDER BY vv.created_at, vv.id"
        )
    ).mappings()
    for row in variants:
        source_id = row["source_asset_version_id"]
        source_digest = asset_digests[source_id]
        content = _digest(
            {
                "asset_id": str(row["asset_id"]),
                "variant_type": row["variant_type"],
                "display_name": row["display_name"],
                "description": row["description"],
                "attributes": row["attributes"],
                "attributes_schema_version": row["attributes_schema_version"],
                "source_asset_version_id": str(source_id),
                "source_asset_version_content_digest": source_digest,
                "media": _media_snapshot(
                    connection,
                    version_id=row["id"],
                    variant=True,
                ),
            }
        )
        basis = _digest(
            {
                "asset_id": str(row["asset_id"]),
                "variant_id": str(row["variant_id"]),
                "variant_type": row["variant_type"],
                "source_asset_version_id": str(source_id),
                "source_asset_version_content_digest": source_digest,
            }
        )
        connection.execute(
            sa.text(
                "UPDATE asset_variant_versions "
                "SET content_digest = :content, basis_digest = :basis "
                "WHERE id = :version_id"
            ),
            {
                "content": content,
                "basis": basis,
                "version_id": row["id"],
            },
        )


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_asset_versions_scope_asset_id",
        "asset_versions",
        ["organization_id", "project_id", "asset_id", "id"],
    )
    op.add_column(
        "asset_variant_versions",
        sa.Column("source_asset_version_id", UUID_TYPE, nullable=True),
    )
    op.create_foreign_key(
        "fk_asset_variant_versions_source_asset_version_scope",
        "asset_variant_versions",
        "asset_versions",
        ["organization_id", "project_id", "asset_id", "source_asset_version_id"],
        ["organization_id", "project_id", "asset_id", "id"],
        ondelete="RESTRICT",
    )
    _backfill_and_recompute(op.get_bind())
    op.alter_column(
        "asset_variant_versions",
        "source_asset_version_id",
        existing_type=UUID_TYPE,
        nullable=False,
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_asset_variant_versions_source_asset_version_scope",
        "asset_variant_versions",
        type_="foreignkey",
    )
    op.drop_column("asset_variant_versions", "source_asset_version_id")
    op.drop_constraint(
        "uq_asset_versions_scope_asset_id",
        "asset_versions",
        type_="unique",
    )
