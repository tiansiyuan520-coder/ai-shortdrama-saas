"""Extend the unified media spine with video simulation metadata.

Revision ID: 20261201_0028
Revises: 20261130_0027
Create Date: 2026-12-01 03:10:00.000000
"""

import json
from collections.abc import Sequence
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261201_0028"
down_revision: str | None = "20261130_0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _model_id(model_key: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"ai-shortdrama:video-model:{model_key}"))


def _common_capabilities(
    *,
    modes: list[str],
    sizes: list[tuple[str, int, int]],
    durations: list[int],
    fps: list[int],
    audio: list[bool],
    counts: list[int],
    seed: bool,
    pricing_note: str,
) -> dict[str, object]:
    return {
        "media_type": "VIDEO",
        "generation_modes": modes,
        "input_modalities": ["TEXT", "IMAGE"],
        "size_options": [
            {"label": label, "width": width, "height": height} for label, width, height in sizes
        ],
        "duration_options_seconds": durations,
        "fps_options": fps,
        "audio_options": audio,
        "video_count_options": counts,
        "seed_supported": seed,
        "output_formats": ["mp4", "webm"],
        "reference_images": True,
        "supports_first_last_frames": "FIRST_LAST_FRAME" in modes,
        "pricing_note": pricing_note,
        "real_provider": True,
        "external_network_required": True,
        "capability_verified": False,
    }


SIMULATED_CAPABILITIES = {
    "media_type": "VIDEO",
    "generation_modes": ["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
    "input_modalities": ["TEXT", "IMAGE"],
    "size_options": [{"label": "原生 16:9", "width": 960, "height": 540}],
    "duration_options_seconds": [5],
    "fps_options": [30],
    "audio_options": [True],
    "video_count_options": [1],
    "seed_supported": False,
    "output_formats": ["mp4"],
    "reference_images": True,
    "supports_first_last_frames": True,
    "pricing_note": "本地固定 fixture，仅模拟，不产生 Provider 费用",
    "real_provider": False,
    "simulation_only": True,
    "external_network_required": False,
    "capability_verified": False,
    "fixture": {
        "name": "MDN CC0 flower sample",
        "source_url": "https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4",
        "license": "CC0",
        "sha256": "0cd83d944a6ca7822b4a8306cecc60a36e859b041f6702c6a1ad9ead78924451",
        "usage": "DEVELOPMENT/TEST_ONLY",
    },
}

VIDEO_MODELS = [
    {
        "id": _model_id("simulated-video-v1"),
        "provider_key": "simulated_video",
        "model_key": "simulated-video-v1",
        "provider_model_key": "local-fixture-v1",
        "display_name": "本地模拟视频 · 非真实 Provider",
        "media_type": "VIDEO",
        "enabled": True,
        "verification_status": "SIMULATED_ONLY",
        "capability_snapshot": SIMULATED_CAPABILITIES,
        "pricing_status": "SIMULATED_NO_CHARGE",
        "verified_at": None,
    },
    {
        "id": _model_id("seedance-2.5"),
        "provider_key": "ark",
        "model_key": "seedance-2.5",
        "provider_model_key": "doubao-seedance-2.5",
        "display_name": "Seedance 2.5",
        "media_type": "VIDEO",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "capability_snapshot": _common_capabilities(
            modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
            sizes=[("横屏 720p", 1280, 720), ("竖屏 720p", 720, 1280), ("横屏 1080p", 1920, 1080)],
            durations=[4, 5, 8, 10, 12],
            fps=[24, 30],
            audio=[True, False],
            counts=[1],
            seed=True,
            pricing_note="官方文档已核验；账户权限、实际价格和 E2E 均未验证",
        ),
        "verified_at": None,
    },
    {
        "id": _model_id("kling-video"),
        "provider_key": "kling",
        "model_key": "kling-video",
        "provider_model_key": "kling-video-candidate",
        "display_name": "可灵视频",
        "media_type": "VIDEO",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "capability_snapshot": _common_capabilities(
            modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
            sizes=[("横屏 720p", 1280, 720), ("竖屏 720p", 720, 1280)],
            durations=[5, 10],
            fps=[24, 30],
            audio=[True, False],
            counts=[1],
            seed=True,
            pricing_note="官方开发者页已核验；模型 ID、权限、价格和 E2E 未验证",
        ),
        "verified_at": None,
    },
    {
        "id": _model_id("wan2.6-video"),
        "provider_key": "dashscope",
        "model_key": "wan2.6-video",
        "provider_model_key": "wan2.6-t2v",
        "display_name": "通义万相 2.6 视频",
        "media_type": "VIDEO",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "capability_snapshot": _common_capabilities(
            modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO"],
            sizes=[("横屏 720p", 1280, 720), ("竖屏 720p", 720, 1280)],
            durations=[5, 10],
            fps=[24, 30],
            audio=[True, False],
            counts=[1],
            seed=True,
            pricing_note="官方模型工作室文档已核验；实际地域、价格和 E2E 未验证",
        ),
        "verified_at": None,
    },
    {
        "id": _model_id("vidu-video"),
        "provider_key": "vidu",
        "model_key": "vidu-video",
        "provider_model_key": "vidu-video-candidate",
        "display_name": "Vidu 视频",
        "media_type": "VIDEO",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "capability_snapshot": _common_capabilities(
            modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
            sizes=[("横屏 720p", 1280, 720), ("竖屏 720p", 720, 1280)],
            durations=[4, 8],
            fps=[24, 30],
            audio=[False],
            counts=[1],
            seed=True,
            pricing_note="官方 API 文档已核验；账户权限、价格和 E2E 未验证",
        ),
        "verified_at": None,
    },
    {
        "id": _model_id("minimax-hailuo-video"),
        "provider_key": "minimax",
        "model_key": "minimax-hailuo-video",
        "provider_model_key": "MiniMax-Hailuo-candidate",
        "display_name": "MiniMax / Hailuo 视频",
        "media_type": "VIDEO",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "capability_snapshot": _common_capabilities(
            modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO"],
            sizes=[("横屏 720p", 1280, 720), ("竖屏 720p", 720, 1280)],
            durations=[6, 10],
            fps=[24, 25],
            audio=[False, True],
            counts=[1],
            seed=True,
            pricing_note="官方开放平台已核验；模型 ID、权限、价格和 E2E 未验证",
        ),
        "verified_at": None,
    },
    {
        "id": _model_id("pixverse-video"),
        "provider_key": "pixverse",
        "model_key": "pixverse-video",
        "provider_model_key": "pixverse-video-candidate",
        "display_name": "PixVerse 视频",
        "media_type": "VIDEO",
        "enabled": False,
        "verification_status": "UNVERIFIED",
        "pricing_status": "PROVISIONAL",
        "capability_snapshot": _common_capabilities(
            modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO"],
            sizes=[("横屏 720p", 1280, 720), ("竖屏 720p", 720, 1280)],
            durations=[5, 8],
            fps=[24, 30],
            audio=[False, True],
            counts=[1],
            seed=True,
            pricing_note="官方开发者平台已核验；模型 ID、权限、价格和 E2E 未验证",
        ),
        "verified_at": None,
    },
]


def upgrade() -> None:
    op.drop_constraint(
        "ck_media_generation_jobs_status",
        "media_generation_jobs",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_generation_jobs_dimensions_count",
        "media_generation_jobs",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_generation_attempts_status",
        "media_generation_attempts",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_generation_outputs_mime",
        "media_generation_outputs",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_provider_usage_quantities",
        "media_provider_usage",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_provider_usage_cost_status",
        "media_provider_usage",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_provider_models_media_type",
        "media_provider_models",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_provider_models_verification",
        "media_provider_models",
        type_="check",
    )
    op.drop_constraint(
        "ck_media_provider_models_pricing",
        "media_provider_models",
        type_="check",
    )
    op.drop_index(
        "uq_media_project_image_models_default",
        table_name="media_project_image_models",
    )

    op.add_column(
        "media_generation_jobs",
        sa.Column(
            "media_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'IMAGE'"),
        ),
    )
    op.add_column(
        "media_generation_jobs",
        sa.Column("generation_mode", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "media_generation_jobs",
        sa.Column("video_count", sa.Integer(), nullable=True),
    )
    op.add_column(
        "media_generation_jobs",
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
    )
    op.add_column("media_generation_jobs", sa.Column("fps", sa.Integer(), nullable=True))
    op.add_column(
        "media_generation_jobs",
        sa.Column("audio_enabled", sa.Boolean(), nullable=True),
    )
    op.add_column(
        "media_generation_jobs",
        sa.Column("first_frame_media_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "media_generation_jobs",
        sa.Column("last_frame_media_id", sa.UUID(), nullable=True),
    )
    op.alter_column(
        "media_generation_jobs",
        "media_type",
        server_default=None,
        existing_type=sa.String(length=20),
        existing_nullable=False,
    )

    op.add_column(
        "media_generation_outputs",
        sa.Column(
            "media_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'IMAGE'"),
        ),
    )
    op.add_column(
        "media_generation_outputs",
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )
    op.add_column("media_generation_outputs", sa.Column("fps", sa.Integer(), nullable=True))
    op.add_column(
        "media_generation_outputs",
        sa.Column("audio_enabled", sa.Boolean(), nullable=True),
    )
    op.alter_column(
        "media_generation_outputs",
        "media_type",
        server_default=None,
        existing_type=sa.String(length=20),
        existing_nullable=False,
    )

    op.add_column(
        "media_provider_usage",
        sa.Column(
            "media_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'IMAGE'"),
        ),
    )
    op.add_column(
        "media_provider_usage",
        sa.Column(
            "generated_videos",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column("media_provider_usage", sa.Column("duration_ms", sa.Integer(), nullable=True))
    op.add_column("media_provider_usage", sa.Column("fps", sa.Integer(), nullable=True))
    op.add_column(
        "media_provider_usage",
        sa.Column("audio_enabled", sa.Boolean(), nullable=True),
    )
    op.alter_column(
        "media_provider_usage",
        "media_type",
        server_default=None,
        existing_type=sa.String(length=20),
        existing_nullable=False,
    )
    op.alter_column(
        "media_provider_usage",
        "generated_videos",
        server_default=None,
        existing_type=sa.Integer(),
        existing_nullable=False,
    )

    op.add_column(
        "media_project_image_models",
        sa.Column(
            "media_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'IMAGE'"),
        ),
    )
    op.alter_column(
        "media_project_image_models",
        "media_type",
        server_default=None,
        existing_type=sa.String(length=20),
        existing_nullable=False,
    )

    op.create_check_constraint(
        "ck_media_generation_jobs_status",
        "media_generation_jobs",
        "status IN ('QUEUED', 'SUBMITTING', 'SUBMITTED', 'DOWNLOADING', "
        "'COMMITTING', 'SIMULATING', 'SUCCEEDED', 'SIMULATED_SUCCEEDED', "
        "'FAILED', 'DOWNLOAD_FAILED', 'TIMED_OUT', 'CANCELLED')",
    )
    op.create_check_constraint(
        "ck_media_generation_jobs_media_type",
        "media_generation_jobs",
        "media_type IN ('IMAGE', 'VIDEO')",
    )
    op.create_check_constraint(
        "ck_media_generation_jobs_dimensions_count",
        "media_generation_jobs",
        "width >= 1 AND height >= 1 AND "
        "((media_type = 'IMAGE' AND image_count = 1 AND video_count IS NULL) OR "
        "(media_type = 'VIDEO' AND image_count = 0 AND video_count BETWEEN 1 AND 4))",
    )
    op.create_check_constraint(
        "ck_media_generation_jobs_video_parameters",
        "media_generation_jobs",
        "(media_type = 'IMAGE' AND generation_mode IS NULL "
        "AND duration_seconds IS NULL AND fps IS NULL "
        "AND audio_enabled IS NULL AND video_count IS NULL "
        "AND first_frame_media_id IS NULL AND last_frame_media_id IS NULL) OR "
        "(media_type = 'VIDEO' AND generation_mode IN "
        "('TEXT_TO_VIDEO', 'IMAGE_TO_VIDEO', 'FIRST_LAST_FRAME') "
        "AND duration_seconds BETWEEN 1 AND 30 AND fps BETWEEN 12 AND 60 "
        "AND audio_enabled IS NOT NULL AND video_count BETWEEN 1 AND 4)",
    )
    op.create_check_constraint(
        "ck_media_generation_attempts_status",
        "media_generation_attempts",
        "status IN ('SUBMITTING', 'SUBMITTED', 'DOWNLOADING', 'COMMITTING', "
        "'SIMULATING', 'SUCCEEDED', 'SIMULATED_SUCCEEDED', "
        "'FAILED', 'TIMED_OUT', 'ABANDONED')",
    )
    op.create_check_constraint(
        "ck_media_generation_outputs_mime",
        "media_generation_outputs",
        "mime_type IN ('image/png', 'image/jpeg', 'image/webp', 'video/mp4', 'video/webm')",
    )
    op.create_check_constraint(
        "ck_media_generation_outputs_media_type",
        "media_generation_outputs",
        "media_type IN ('IMAGE', 'VIDEO')",
    )
    op.create_check_constraint(
        "ck_media_provider_usage_quantities",
        "media_provider_usage",
        "generated_images >= 0 AND generated_videos >= 0 AND input_images >= 0 "
        "AND input_tokens >= 0 AND output_tokens >= 0 AND total_tokens >= 0",
    )
    op.create_check_constraint(
        "ck_media_provider_usage_media_type",
        "media_provider_usage",
        "media_type IN ('IMAGE', 'VIDEO')",
    )
    op.create_check_constraint(
        "ck_media_provider_usage_cost_status",
        "media_provider_usage",
        "cost_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL', 'SIMULATED_NO_CHARGE')",
    )
    op.create_check_constraint(
        "ck_media_provider_models_media_type",
        "media_provider_models",
        "media_type IN ('IMAGE', 'VIDEO')",
    )
    op.create_check_constraint(
        "ck_media_provider_models_verification",
        "media_provider_models",
        "verification_status IN ('UNVERIFIED', 'VERIFIED', 'SIMULATED_ONLY', 'DEPRECATED')",
    )
    op.create_check_constraint(
        "ck_media_provider_models_pricing",
        "media_provider_models",
        "pricing_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL', 'SIMULATED_NO_CHARGE')",
    )
    op.create_check_constraint(
        "ck_media_project_image_models_media_type",
        "media_project_image_models",
        "media_type IN ('IMAGE', 'VIDEO')",
    )
    op.create_index(
        "uq_media_project_image_models_default",
        "media_project_image_models",
        ["organization_id", "project_id", "media_type"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )

    op.create_foreign_key(
        "fk_media_generation_jobs_first_frame_media_scope",
        "media_generation_jobs",
        "media_assets",
        ["organization_id", "project_id", "first_frame_media_id"],
        ["organization_id", "project_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_media_generation_jobs_last_frame_media_scope",
        "media_generation_jobs",
        "media_assets",
        ["organization_id", "project_id", "last_frame_media_id"],
        ["organization_id", "project_id", "id"],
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
    for item in VIDEO_MODELS:
        row = dict(item)
        row["capability_snapshot"] = json.loads(json.dumps(item["capability_snapshot"]))
        if isinstance(row["verified_at"], str):
            row["verified_at"] = datetime.fromisoformat(row["verified_at"])
        rows.append(row)
    op.bulk_insert(model_table, rows)

    simulated_id = _model_id("simulated-video-v1")
    op.execute(
        sa.text(
            """
            INSERT INTO media_project_image_models
                (id, organization_id, project_id, provider_model_id, media_type,
                 enabled, is_default)
            SELECT
                gen_random_uuid(), projects.organization_id, projects.id,
                CAST(:provider_model_id AS uuid), 'VIDEO', true, true
            FROM projects
            WHERE projects.deleted_at IS NULL
            ON CONFLICT (organization_id, project_id, provider_model_id) DO NOTHING
            """
        ).bindparams(provider_model_id=simulated_id)
    )


def downgrade() -> None:
    video_job_count = op.get_bind().scalar(
        sa.text("SELECT count(*) FROM media_generation_jobs WHERE media_type = 'VIDEO'")
    )
    if video_job_count:
        raise RuntimeError(
            "VIDEO_GENERATION_DATA_PRESENT: downgrade would remove video Job evidence; "
            "back up and explicitly clear the development/test video rows first"
        )
    op.execute(
        sa.text(
            """
            DELETE FROM media_project_image_models
            WHERE media_type = 'VIDEO'
            """
        )
    )
    op.execute(
        sa.text(
            """
            DELETE FROM media_provider_models
            WHERE media_type = 'VIDEO'
            """
        )
    )
    op.drop_constraint(
        "fk_media_generation_jobs_last_frame_media_scope",
        "media_generation_jobs",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_media_generation_jobs_first_frame_media_scope",
        "media_generation_jobs",
        type_="foreignkey",
    )
    op.drop_index(
        "uq_media_project_image_models_default",
        table_name="media_project_image_models",
    )

    for constraint, table in [
        ("ck_media_generation_jobs_status", "media_generation_jobs"),
        ("ck_media_generation_jobs_media_type", "media_generation_jobs"),
        ("ck_media_generation_jobs_dimensions_count", "media_generation_jobs"),
        ("ck_media_generation_jobs_video_parameters", "media_generation_jobs"),
        ("ck_media_generation_attempts_status", "media_generation_attempts"),
        ("ck_media_generation_outputs_mime", "media_generation_outputs"),
        ("ck_media_generation_outputs_media_type", "media_generation_outputs"),
        ("ck_media_provider_usage_quantities", "media_provider_usage"),
        ("ck_media_provider_usage_media_type", "media_provider_usage"),
        ("ck_media_provider_usage_cost_status", "media_provider_usage"),
        ("ck_media_provider_models_media_type", "media_provider_models"),
        ("ck_media_provider_models_verification", "media_provider_models"),
        ("ck_media_provider_models_pricing", "media_provider_models"),
        ("ck_media_project_image_models_media_type", "media_project_image_models"),
    ]:
        op.drop_constraint(constraint, table, type_="check")

    op.drop_column("media_generation_jobs", "last_frame_media_id")
    op.drop_column("media_generation_jobs", "first_frame_media_id")
    op.drop_column("media_generation_jobs", "audio_enabled")
    op.drop_column("media_generation_jobs", "fps")
    op.drop_column("media_generation_jobs", "duration_seconds")
    op.drop_column("media_generation_jobs", "video_count")
    op.drop_column("media_generation_jobs", "generation_mode")
    op.drop_column("media_generation_jobs", "media_type")

    op.drop_column("media_generation_outputs", "audio_enabled")
    op.drop_column("media_generation_outputs", "fps")
    op.drop_column("media_generation_outputs", "duration_ms")
    op.drop_column("media_generation_outputs", "media_type")

    op.drop_column("media_provider_usage", "audio_enabled")
    op.drop_column("media_provider_usage", "fps")
    op.drop_column("media_provider_usage", "duration_ms")
    op.drop_column("media_provider_usage", "generated_videos")
    op.drop_column("media_provider_usage", "media_type")

    op.drop_column("media_project_image_models", "media_type")

    op.create_check_constraint(
        "ck_media_generation_jobs_status",
        "media_generation_jobs",
        "status IN ('QUEUED', 'SUBMITTING', 'SUBMITTED', 'DOWNLOADING', "
        "'COMMITTING', 'SUCCEEDED', 'FAILED', 'DOWNLOAD_FAILED', 'CANCELLED')",
    )
    op.create_check_constraint(
        "ck_media_generation_jobs_dimensions_count",
        "media_generation_jobs",
        "width >= 1 AND height >= 1 AND image_count = 1",
    )
    op.create_check_constraint(
        "ck_media_generation_attempts_status",
        "media_generation_attempts",
        "status IN ('SUBMITTING', 'SUBMITTED', 'DOWNLOADING', 'COMMITTING', "
        "'SUCCEEDED', 'FAILED', 'ABANDONED')",
    )
    op.create_check_constraint(
        "ck_media_generation_outputs_mime",
        "media_generation_outputs",
        "mime_type IN ('image/png', 'image/jpeg', 'image/webp')",
    )
    op.create_check_constraint(
        "ck_media_provider_usage_quantities",
        "media_provider_usage",
        "generated_images >= 0 AND input_images >= 0 AND input_tokens >= 0 "
        "AND output_tokens >= 0 AND total_tokens >= 0",
    )
    op.create_check_constraint(
        "ck_media_provider_usage_cost_status",
        "media_provider_usage",
        "cost_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL')",
    )
    op.create_check_constraint(
        "ck_media_provider_models_media_type",
        "media_provider_models",
        "media_type = 'IMAGE'",
    )
    op.create_check_constraint(
        "ck_media_provider_models_verification",
        "media_provider_models",
        "verification_status IN ('UNVERIFIED', 'VERIFIED', 'DEPRECATED')",
    )
    op.create_check_constraint(
        "ck_media_provider_models_pricing",
        "media_provider_models",
        "pricing_status IN ('UNPRICED', 'PROVISIONAL', 'FINAL')",
    )
    op.create_index(
        "uq_media_project_image_models_default",
        "media_project_image_models",
        ["organization_id", "project_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )
