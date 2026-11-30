"""Add image provider model registry and project model bindings.

Revision ID: 20261130_0026
Revises: 20261130_0025
Create Date: 2026-12-01 00:30:00.000000
"""

import json
from collections.abc import Sequence
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261130_0026"
down_revision: str | None = "20261130_0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _id(model_key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"ai-shortdrama:image-model:{model_key}"))


def _capabilities(
    *,
    references: bool = False,
    reference_max: int = 0,
    editing: bool = False,
    text_rendering: bool = False,
    transparent: bool = False,
    watermark_default: bool = True,
    sizes: list[tuple[str, int, int]],
    seed: bool = True,
    formats: list[str] | None = None,
    pricing_note: str,
) -> dict[str, object]:
    return {
        "media_type": "IMAGE",
        "input_modalities": ["TEXT", "IMAGE"] if references else ["TEXT"],
        "reference_images": references,
        "reference_images_max": reference_max,
        "supports_edit": editing,
        "supports_text_rendering": text_rendering,
        "supports_transparent_background": transparent,
        "seed_supported": seed,
        "image_count": 1,
        "output_formats": formats or ["png", "jpeg"],
        "watermark": {"default": watermark_default, "configurable": True},
        "pricing_note": pricing_note,
        "size_options": [
            {"label": label, "width": width, "height": height} for label, width, height in sizes
        ],
    }


ARK_SIZES = [
    ("方形 2K", 2048, 2048),
    ("横屏 16:9", 2816, 1584),
    ("竖屏 9:16", 1584, 2816),
]

MODELS = [
    {
        "id": _id("doubao-seedream-5-5-261028"),
        "provider_key": "ark",
        "model_key": "doubao-seedream-5.5",
        "provider_model_key": "doubao-seedream-5.5",
        "display_name": "Seedream 5.5 · Agent Plan",
        "enabled": True,
        "verification_status": "VERIFIED",
        "pricing_status": "UNPRICED",
        "verified_at": "2026-12-01T00:00:00+00:00",
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=10,
            editing=True,
            text_rendering=True,
            transparent=True,
            sizes=ARK_SIZES,
            pricing_note="官方按输出像素分档 0.13/0.23/0.52 元/张；Agent Plan 另按 AFP",
        ),
    },
    {
        "id": _id("doubao-seedream-5-0-pro-260628"),
        "provider_key": "ark",
        "model_key": "doubao-seedream-5.0-pro",
        "provider_model_key": "doubao-seedream-5.0-pro",
        "display_name": "Seedream 5.0 Pro · Agent Plan",
        "enabled": True,
        "verification_status": "VERIFIED",
        "pricing_status": "UNPRICED",
        "verified_at": "2026-12-01T00:00:00+00:00",
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=10,
            editing=True,
            transparent=True,
            sizes=ARK_SIZES,
            pricing_note="官方单图 ≤2.61M 0.30 元/张，>2.61M 0.60 元/张",
        ),
    },
    {
        "id": _id("doubao-seedream-5-0-flash-260915"),
        "provider_key": "ark",
        "model_key": "doubao-seedream-5.0-flash",
        "provider_model_key": "doubao-seedream-5.0-flash",
        "display_name": "Seedream 5.0 Flash · Agent Plan",
        "enabled": True,
        "verification_status": "VERIFIED",
        "pricing_status": "UNPRICED",
        "verified_at": "2026-11-30T15:55:00+00:00",
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=10,
            editing=True,
            sizes=[
                ("方形 2048", 2048, 2048),
                ("横屏 1280", 1280, 720),
                ("竖屏 720", 720, 1280),
                ("电影横屏 2048", 2048, 1024),
                ("电影竖屏 1024", 1024, 2048),
            ],
            pricing_note="官方 0.12 元/张；Agent Plan 按 AFP",
        ),
    },
    {
        "id": _id("gemini-nano-banana-2.1"),
        "provider_key": "google",
        "model_key": "gemini-nano-banana-2.1",
        "provider_model_key": "gemini-nano-banana-2.1",
        "display_name": "Nano Banana 2.1",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=14,
            editing=True,
            text_rendering=True,
            transparent=True,
            watermark_default=False,
            seed=False,
            sizes=[
                ("方形 1K", 1024, 1024),
                ("横屏 1K", 1376, 768),
                ("竖屏 1K", 768, 1376),
            ],
            pricing_note="官方示例约 $0.0336/1K，$0.0504/2K，$0.113/4K",
        ),
    },
    {
        "id": _id("gpt-image-2.6-flare"),
        "provider_key": "openai",
        "model_key": "gpt-image-2.6-flare",
        "provider_model_key": "gpt-image-2.6-flare",
        "display_name": "GPT Image 2.6 Flare",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "UNPRICED",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=16,
            editing=True,
            text_rendering=True,
            transparent=True,
            watermark_default=False,
            seed=False,
            sizes=[
                ("方形", 1024, 1024),
                ("横屏", 1536, 1024),
                ("竖屏", 1024, 1536),
            ],
            pricing_note="本次官方价格页 403，保持 UNPRICED",
        ),
    },
    {
        "id": _id("stable-image-ultra"),
        "provider_key": "stability",
        "model_key": "stable-image-ultra",
        "provider_model_key": "stable-image-ultra",
        "display_name": "Stable Image Ultra",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=1,
            editing=True,
            watermark_default=False,
            sizes=[
                ("方形 1MP", 1024, 1024),
                ("横屏 16:9", 1344, 768),
                ("竖屏 9:16", 768, 1344),
            ],
            pricing_note="官方 8 credits/张，1 credit=$0.01",
        ),
    },
    {
        "id": _id("qwen-image-2.0-pro"),
        "provider_key": "dashscope",
        "model_key": "qwen-image-2.0-pro",
        "provider_model_key": "qwen-image-2.0-pro",
        "display_name": "Qwen-Image 2.0 Pro",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=3,
            editing=True,
            text_rendering=True,
            watermark_default=False,
            sizes=[
                ("方形 2K", 2048, 2048),
                ("横屏 16:9", 2688, 1536),
                ("竖屏 9:16", 1536, 2688),
            ],
            formats=["png"],
            pricing_note="官方 0.50 元/张",
        ),
    },
    {
        "id": _id("wan2.6-t2i"),
        "provider_key": "dashscope",
        "model_key": "wan2.6-t2i",
        "provider_model_key": "wan2.6-t2i",
        "display_name": "通义万相 2.6 文生图",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            watermark_default=False,
            sizes=[
                ("方形", 1280, 1280),
                ("横屏", 1696, 960),
                ("竖屏", 960, 1696),
            ],
            formats=["png"],
            pricing_note="官方 0.20 元/张；接入时强制 n=1",
        ),
    },
    {
        "id": _id("flux-2-pro"),
        "provider_key": "bfl",
        "model_key": "flux-2-pro",
        "provider_model_key": "flux-2-pro",
        "display_name": "FLUX.2 Pro",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            references=True,
            reference_max=3,
            editing=True,
            text_rendering=True,
            watermark_default=False,
            sizes=[
                ("方形", 1024, 1024),
                ("横屏", 1440, 1024),
                ("竖屏", 1024, 1440),
            ],
            formats=["png", "jpeg", "webp"],
            pricing_note="官方 pay-as-you-go credits，本次不硬编码结算单价",
        ),
    },
    {
        "id": _id("hunyuan-text-to-image-lite"),
        "provider_key": "tencent",
        "model_key": "hunyuan-text-to-image-lite",
        "provider_model_key": "TextToImageLite",
        "display_name": "混元生图 · 极速版",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "verified_at": None,
        "capability_snapshot": _capabilities(
            watermark_default=True,
            sizes=[
                ("方形", 1024, 1024),
                ("横屏 16:9", 1280, 720),
                ("竖屏 9:16", 720, 1280),
            ],
            formats=["png", "jpeg"],
            pricing_note="官方后付费 0.099 元/张起",
        ),
    },
]


def upgrade() -> None:
    op.drop_constraint(
        "ck_media_generation_jobs_provider",
        "media_generation_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "ck_media_generation_jobs_provider_model",
        "media_generation_jobs",
        "length(provider_key) > 0 AND length(model_key) > 0",
    )

    op.create_table(
        "media_provider_models",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("provider_key", sa.String(length=40), nullable=False),
        sa.Column("model_key", sa.String(length=160), nullable=False),
        sa.Column("provider_model_key", sa.String(length=200), nullable=False),
        sa.Column("display_name", sa.String(length=200), nullable=False),
        sa.Column("media_type", sa.String(length=20), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("verification_status", sa.String(length=20), nullable=False),
        sa.Column(
            "capability_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("pricing_status", sa.String(length=20), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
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
            "length(provider_key) > 0",
            name="ck_media_provider_models_provider",
        ),
        sa.CheckConstraint("length(model_key) > 0", name="ck_media_provider_models_model"),
        sa.CheckConstraint("media_type = 'IMAGE'", name="ck_media_provider_models_media_type"),
        sa.CheckConstraint(
            "verification_status IN ('UNVERIFIED', 'VERIFIED', 'DEPRECATED')",
            name="ck_media_provider_models_verification",
        ),
        sa.CheckConstraint(
            "pricing_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL')",
            name="ck_media_provider_models_pricing",
        ),
        sa.CheckConstraint(
            "pg_column_size(capability_snapshot) <= 32768",
            name="ck_media_provider_models_capability_size",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("model_key", name="uq_media_provider_models_model_key"),
        sa.UniqueConstraint(
            "provider_key",
            "model_key",
            name="uq_media_provider_models_provider_model",
        ),
    )
    op.create_index(
        "ix_media_provider_models_provider_status",
        "media_provider_models",
        ["provider_key", "enabled", "verification_status"],
    )

    op.create_table(
        "media_project_image_models",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("organization_id", sa.UUID(), nullable=False),
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("provider_model_id", sa.UUID(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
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
            "NOT is_default OR enabled",
            name="ck_media_project_image_models_default_enabled",
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "project_id"],
            ["projects.organization_id", "projects.id"],
            name="fk_media_project_image_models_project_scope",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["provider_model_id"],
            ["media_provider_models.id"],
            name="fk_media_project_image_models_provider_model",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "organization_id",
            "project_id",
            "provider_model_id",
            name="uq_media_project_image_models_project_model",
        ),
    )
    op.create_index(
        "ix_media_project_image_models_project_enabled",
        "media_project_image_models",
        ["organization_id", "project_id", "enabled"],
    )
    op.create_index(
        "uq_media_project_image_models_default",
        "media_project_image_models",
        ["organization_id", "project_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )

    op.add_column(
        "media_generation_jobs",
        sa.Column("provider_model_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_media_generation_jobs_provider_model",
        "media_generation_jobs",
        "media_provider_models",
        ["provider_model_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    model_table = sa.table(
        "media_provider_models",
        sa.column("id", sa.UUID()),
        sa.column("provider_key", sa.String()),
        sa.column("model_key", sa.String()),
        sa.column("provider_model_key", sa.String()),
        sa.column("display_name", sa.String()),
        sa.column("media_type", sa.String()),
        sa.column("enabled", sa.Boolean()),
        sa.column("verification_status", sa.String()),
        sa.column("capability_snapshot", postgresql.JSONB()),
        sa.column("pricing_status", sa.String()),
        sa.column("verified_at", sa.DateTime(timezone=True)),
    )
    rows = []
    for item in MODELS:
        row = dict(item)
        row["id"] = item["id"]
        row["media_type"] = "IMAGE"
        row["capability_snapshot"] = json.loads(json.dumps(item["capability_snapshot"]))
        if isinstance(row["verified_at"], str):
            row["verified_at"] = datetime.fromisoformat(row["verified_at"])
        rows.append(row)
    op.bulk_insert(model_table, rows)

    default_model_id = _id("doubao-seedream-5-0-flash-260915")
    op.execute(
        sa.text(
            """
            INSERT INTO media_project_image_models
                (id, organization_id, project_id, provider_model_id, enabled, is_default)
            SELECT
                gen_random_uuid(),
                projects.organization_id,
                projects.id,
                model.id,
                true,
                model.model_key = :default_model_key
            FROM projects
            CROSS JOIN media_provider_models AS model
            WHERE projects.deleted_at IS NULL
              AND model.enabled
              AND model.verification_status = 'VERIFIED'
            ON CONFLICT (organization_id, project_id, provider_model_id) DO NOTHING
            """
        ).bindparams(default_model_key="doubao-seedream-5.0-flash")
    )
    # Keep the category-ID reference visible for migration auditing.
    assert default_model_id


def downgrade() -> None:
    op.drop_constraint(
        "fk_media_generation_jobs_provider_model",
        "media_generation_jobs",
        type_="foreignkey",
    )
    op.drop_column("media_generation_jobs", "provider_model_id")
    op.drop_index(
        "uq_media_project_image_models_default",
        table_name="media_project_image_models",
    )
    op.drop_index(
        "ix_media_project_image_models_project_enabled",
        table_name="media_project_image_models",
    )
    op.drop_table("media_project_image_models")
    op.drop_index(
        "ix_media_provider_models_provider_status",
        table_name="media_provider_models",
    )
    op.drop_table("media_provider_models")
    op.drop_constraint(
        "ck_media_generation_jobs_provider_model",
        "media_generation_jobs",
        type_="check",
    )
    op.create_check_constraint(
        "ck_media_generation_jobs_provider",
        "media_generation_jobs",
        "length(provider_key) > 0",
    )
