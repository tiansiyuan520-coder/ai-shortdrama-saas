from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.core.config import Settings
from app.core.errors import ApiError
from app.infrastructure.database_models import Project
from app.infrastructure.media_generation_models import MediaProviderModel, ProjectImageModel
from app.schemas.media_generation import (
    VideoCapabilitiesRead,
    VideoModelListRead,
    VideoModelRead,
    VideoProviderSummaryRead,
)

SIMULATED_PROVIDER_KEY = "simulated_video"
SIMULATED_MODEL_KEY = "simulated-video-v1"
SIMULATED_ENDPOINT_URL = "local://simulated-video/no-network"

REAL_VIDEO_PROVIDERS = frozenset({"ark", "kling", "dashscope", "vidu", "minimax", "pixverse"})


def _provider_available(settings: Settings, model: MediaProviderModel) -> tuple[bool, str | None]:
    if model.media_type != "VIDEO":
        return False, "不是视频模型"
    if model.provider_key == SIMULATED_PROVIDER_KEY:
        if settings.environment == "production":
            return False, "APP_ENV=production 无条件禁用模拟视频"
        if not settings.simulated_video_enabled:
            return False, "ENABLE_DEV_SIMULATED_VIDEO 未启用"
        if model.verification_status not in {"SIMULATED_ONLY", "VERIFIED"}:
            return False, "模拟模型尚未验证"
        if not model.enabled:
            return False, "模拟模型注册项已禁用"
        return True, None
    if model.provider_key in REAL_VIDEO_PROVIDERS:
        return False, "真实视频 Provider 尚未实现、授权或验证；本阶段禁止网络调用"
    return False, "未知视频 Provider"


def video_model_read(
    model: MediaProviderModel,
    binding: ProjectImageModel | None,
    settings: Settings,
) -> VideoModelRead:
    available, reason = _provider_available(settings, model)
    simulation_only = model.provider_key == SIMULATED_PROVIDER_KEY
    provider_configured = settings.provider_configured(model.provider_key) or (
        simulation_only and settings.simulated_video_enabled
    )
    return VideoModelRead(
        id=model.id,
        provider_key=model.provider_key,
        model_key=model.model_key,
        provider_model_key=model.provider_model_key,
        endpoint_url=SIMULATED_ENDPOINT_URL if simulation_only else "",
        display_name=model.display_name,
        verification_status=model.verification_status,
        capability_snapshot=model.capability_snapshot,
        pricing_status=model.pricing_status,
        enabled=model.enabled,
        project_enabled=bool(binding and binding.enabled),
        provider_configured=provider_configured,
        default=bool(binding and binding.is_default),
        available=available,
        simulation_only=simulation_only,
        unavailable_reason=reason,
    )


async def ensure_project_video_models(
    session: AsyncSession,
    project: Project,
    settings: Settings,
) -> None:
    model = await session.scalar(
        select(MediaProviderModel).where(
            MediaProviderModel.provider_key == SIMULATED_PROVIDER_KEY,
            MediaProviderModel.model_key == SIMULATED_MODEL_KEY,
        )
    )
    if model is None or not settings.simulated_video_enabled:
        return
    binding = await session.scalar(
        select(ProjectImageModel).where(
            ProjectImageModel.organization_id == project.organization_id,
            ProjectImageModel.project_id == project.id,
            ProjectImageModel.provider_model_id == model.id,
        )
    )
    if binding is None:
        binding = ProjectImageModel(
            id=uuid4(),
            organization_id=project.organization_id,
            project_id=project.id,
            provider_model_id=model.id,
            media_type="VIDEO",
            enabled=True,
            is_default=True,
        )
        session.add(binding)
    elif settings.simulated_video_enabled:
        binding.media_type = "VIDEO"
        binding.enabled = True
        binding.is_default = True
    await session.flush()


async def list_project_video_models(
    session: AsyncSession,
    project: Project,
    settings: Settings,
) -> VideoModelListRead:
    await ensure_project_video_models(session, project, settings)
    models = list(
        (
            await session.scalars(
                select(MediaProviderModel)
                .where(MediaProviderModel.media_type == "VIDEO")
                .order_by(
                    (MediaProviderModel.provider_key == SIMULATED_PROVIDER_KEY).desc(),
                    MediaProviderModel.provider_key,
                    MediaProviderModel.model_key,
                )
            )
        ).all()
    )
    if not settings.simulated_video_enabled:
        models = [model for model in models if model.provider_key != SIMULATED_PROVIDER_KEY]
    bindings = {
        row.provider_model_id: row
        for row in (
            await session.scalars(
                select(ProjectImageModel).where(
                    ProjectImageModel.organization_id == project.organization_id,
                    ProjectImageModel.project_id == project.id,
                    ProjectImageModel.media_type == "VIDEO",
                )
            )
        ).all()
    }
    items = [video_model_read(model, bindings.get(model.id), settings) for model in models]
    default_item = next((item for item in items if item.default and item.available), None)
    return VideoModelListRead(
        items=items,
        total=len(items),
        default_model_id=default_item.id if default_item else None,
    )


async def video_capabilities(
    session: AsyncSession,
    project_id: UUID,
    settings: Settings,
) -> VideoCapabilitiesRead:
    project = await get_project_or_404(session, project_id)
    await ensure_project_video_models(
        session,
        project,
        settings,
    )
    real_models = list(
        (
            await session.scalars(
                select(MediaProviderModel)
                .where(
                    MediaProviderModel.media_type == "VIDEO",
                    MediaProviderModel.provider_key != SIMULATED_PROVIDER_KEY,
                )
                .order_by(MediaProviderModel.provider_key, MediaProviderModel.model_key)
            )
        ).all()
    )
    providers_by_key = {row.provider_key: row for row in real_models}
    summaries = [
        VideoProviderSummaryRead(
            provider_key=provider_key,
            enabled=False,
            verification_status=(
                providers_by_key[provider_key].verification_status
                if provider_key in providers_by_key
                else "UNREGISTERED"
            ),
            external_network_required=True,
            unavailable_reason="真实视频 Provider 未配置、未实现或未验证；本阶段禁止网络调用",
        )
        for provider_key in sorted(REAL_VIDEO_PROVIDERS)
    ]
    return VideoCapabilitiesRead(
        simulation_enabled=settings.simulated_video_enabled,
        environment=settings.environment,
        production_blocked=settings.environment == "production",
        simulated_provider_key=SIMULATED_PROVIDER_KEY,
        simulated_model_key=SIMULATED_MODEL_KEY,
        simulated_endpoint_url=SIMULATED_ENDPOINT_URL,
        simulation_verification_status="SIMULATED_ONLY",
        simulation_pricing_status="SIMULATED_NO_CHARGE",
        external_video_provider_calls_allowed=False,
        supported_parameters=[
            "generation_mode",
            "width",
            "height",
            "duration_seconds",
            "fps",
            "audio_enabled",
            "video_count",
            "seed",
            "first_frame_media_id",
            "last_frame_media_id",
            "output_format",
        ],
        real_video_providers=summaries,
    )


async def resolve_project_video_model(
    session: AsyncSession,
    project: Project,
    settings: Settings,
    model_id: UUID | None,
) -> tuple[MediaProviderModel, ProjectImageModel]:
    if settings.environment == "production":
        raise ApiError(
            403,
            "SIMULATED_VIDEO_PRODUCTION_BLOCKED",
            "APP_ENV=production 无条件拒绝模拟视频",
        )
    if not settings.simulated_video_enabled:
        raise ApiError(
            503,
            "MEDIA_SIMULATED_VIDEO_DISABLED",
            "ENABLE_DEV_SIMULATED_VIDEO 未启用；未创建任何视频任务",
        )
    await ensure_project_video_models(session, project, settings)
    statement = (
        select(MediaProviderModel, ProjectImageModel)
        .join(
            ProjectImageModel,
            ProjectImageModel.provider_model_id == MediaProviderModel.id,
        )
        .where(
            ProjectImageModel.organization_id == project.organization_id,
            ProjectImageModel.project_id == project.id,
            ProjectImageModel.media_type == "VIDEO",
            ProjectImageModel.enabled.is_(True),
            MediaProviderModel.enabled.is_(True),
            MediaProviderModel.media_type == "VIDEO",
        )
    )
    if model_id is not None:
        statement = statement.where(MediaProviderModel.id == model_id)
    else:
        statement = statement.where(ProjectImageModel.is_default.is_(True))
    row = (await session.execute(statement)).first()
    if row is None:
        raise ApiError(
            409,
            "MEDIA_MODEL_NOT_AVAILABLE",
            "视频模型未知、未验证、已禁用或不属于当前项目",
        )
    available, reason = _provider_available(settings, row[0])
    if not available:
        raise ApiError(409, "MEDIA_MODEL_NOT_AVAILABLE", reason or "模型不可用")
    return row[0], row[1]


def validate_video_request(
    model: MediaProviderModel,
    *,
    generation_mode: str,
    width: int,
    height: int,
    duration_seconds: int,
    fps: int,
    audio_enabled: bool,
    video_count: int,
    seed: int | None,
    output_format: str,
) -> dict[str, object]:
    capabilities = model.capability_snapshot
    modes = capabilities.get("generation_modes", [])
    if generation_mode not in modes:
        raise ApiError(422, "MEDIA_VIDEO_MODE_UNSUPPORTED", "所选模型不支持该视频生成模式")
    sizes = capabilities.get("size_options", [])
    if not isinstance(sizes, list):
        raise ApiError(503, "MEDIA_MODEL_CAPABILITY_INVALID", "模型能力快照缺少视频尺寸")
    selected_size = next(
        (
            item
            for item in sizes
            if isinstance(item, dict)
            and int(item.get("width", 0)) == width
            and int(item.get("height", 0)) == height
        ),
        None,
    )
    if selected_size is None:
        raise ApiError(422, "MEDIA_VIDEO_SIZE_UNSUPPORTED", "所选视频尺寸不在能力快照中")
    if duration_seconds not in capabilities.get("duration_options_seconds", []):
        raise ApiError(422, "MEDIA_VIDEO_DURATION_UNSUPPORTED", "所选时长不在能力快照中")
    if fps not in capabilities.get("fps_options", []):
        raise ApiError(422, "MEDIA_VIDEO_FPS_UNSUPPORTED", "所选 FPS 不在能力快照中")
    if audio_enabled not in capabilities.get("audio_options", []):
        raise ApiError(422, "MEDIA_VIDEO_AUDIO_UNSUPPORTED", "所选模型不支持该音频选项")
    if video_count not in capabilities.get("video_count_options", []):
        raise ApiError(422, "MEDIA_VIDEO_COUNT_UNSUPPORTED", "所选数量不在能力快照中")
    if seed is not None and not capabilities.get("seed_supported", False):
        raise ApiError(422, "MEDIA_VIDEO_SEED_UNSUPPORTED", "所选模型不支持 seed")
    if output_format not in capabilities.get("output_formats", []):
        raise ApiError(422, "MEDIA_VIDEO_FORMAT_UNSUPPORTED", "所选视频格式不在能力快照中")
    return {
        "selected_size": selected_size,
        "generation_mode": generation_mode,
        "duration_seconds": duration_seconds,
        "fps": fps,
        "audio_enabled": audio_enabled,
        "video_count": video_count,
        "output_format": output_format,
    }
