from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ApiError
from app.infrastructure.database_models import Project
from app.infrastructure.image_provider_registry import image_provider_endpoint
from app.infrastructure.media_generation_models import MediaProviderModel, ProjectImageModel
from app.schemas.media_generation import (
    ContextImageModelRead,
    ImageModelListRead,
    ImageModelRead,
)


def image_model_read(
    model: MediaProviderModel,
    binding: ProjectImageModel,
    settings: Settings,
) -> ImageModelRead:
    return ImageModelRead(
        id=model.id,
        provider_key=model.provider_key,
        model_key=model.model_key,
        provider_model_key=model.provider_model_key,
        endpoint_url=image_provider_endpoint(settings, model.provider_key),
        display_name=model.display_name,
        verification_status=model.verification_status,
        capability_snapshot=model.capability_snapshot,
        pricing_status=model.pricing_status,
        default=binding.is_default,
        provider_configured=settings.provider_configured(model.provider_key),
    )


async def ensure_project_image_models(
    session: AsyncSession,
    project: Project,
    settings: Settings,
) -> None:
    available = list(
        (
            await session.scalars(
                select(MediaProviderModel)
                .where(
                    MediaProviderModel.enabled.is_(True),
                    MediaProviderModel.verification_status == "VERIFIED",
                )
                .order_by(MediaProviderModel.provider_key, MediaProviderModel.model_key)
            )
        ).all()
    )
    if not available:
        return
    existing = {
        row.provider_model_id: row
        for row in (
            await session.scalars(
                select(ProjectImageModel).where(ProjectImageModel.project_id == project.id)
            )
        ).all()
    }
    for model in available:
        if model.id not in existing:
            binding = ProjectImageModel(
                id=uuid4(),
                organization_id=project.organization_id,
                project_id=project.id,
                provider_model_id=model.id,
                enabled=True,
                is_default=False,
            )
            session.add(binding)
            existing[model.id] = binding
    if any(row.is_default for row in existing.values()):
        return
    default_key = settings.media_default_image_model_key.strip()
    selected = next((model for model in available if model.model_key == default_key), available[0])
    existing[selected.id].is_default = True
    await session.flush()


async def list_project_image_models(
    session: AsyncSession,
    project: Project,
    settings: Settings,
) -> ImageModelListRead:
    await ensure_project_image_models(session, project, settings)
    rows = list(
        (
            await session.execute(
                select(MediaProviderModel, ProjectImageModel)
                .join(
                    ProjectImageModel,
                    ProjectImageModel.provider_model_id == MediaProviderModel.id,
                )
                .where(
                    ProjectImageModel.organization_id == project.organization_id,
                    ProjectImageModel.project_id == project.id,
                    ProjectImageModel.enabled.is_(True),
                    MediaProviderModel.enabled.is_(True),
                    MediaProviderModel.verification_status == "VERIFIED",
                    MediaProviderModel.media_type == "IMAGE",
                )
                .order_by(
                    ProjectImageModel.is_default.desc(),
                    MediaProviderModel.provider_key,
                    MediaProviderModel.model_key,
                )
            )
        ).all()
    )
    items = [
        image_model_read(model, binding, settings)
        for model, binding in rows
        if settings.provider_configured(model.provider_key)
        and image_provider_endpoint(settings, model.provider_key)
    ]
    default_item = next((item for item in items if item.default), None)
    return ImageModelListRead(
        items=items,
        total=len(items),
        default_model_id=default_item.id if default_item else None,
    )


async def resolve_project_image_model(
    session: AsyncSession,
    project: Project,
    settings: Settings,
    model_id: UUID | None,
) -> tuple[MediaProviderModel, ProjectImageModel]:
    await ensure_project_image_models(session, project, settings)
    statement = (
        select(MediaProviderModel, ProjectImageModel)
        .join(
            ProjectImageModel,
            ProjectImageModel.provider_model_id == MediaProviderModel.id,
        )
        .where(
            ProjectImageModel.organization_id == project.organization_id,
            ProjectImageModel.project_id == project.id,
            ProjectImageModel.enabled.is_(True),
            MediaProviderModel.enabled.is_(True),
            MediaProviderModel.verification_status == "VERIFIED",
            MediaProviderModel.media_type == "IMAGE",
        )
    )
    if model_id is not None:
        statement = statement.where(MediaProviderModel.id == model_id)
    else:
        statement = statement.where(ProjectImageModel.is_default.is_(True))
    row = (await session.execute(statement)).first()
    if row is None:
        code = (
            "MEDIA_MODEL_NOT_AVAILABLE" if model_id is not None else "MEDIA_DEFAULT_MODEL_MISSING"
        )
        message = (
            "图片模型未注册、未验证、已禁用或不属于当前项目"
            if model_id is not None
            else "项目没有已验证的默认图片模型"
        )
        raise ApiError(409, code, message)
    return row[0], row[1]


def validate_model_request(
    model: MediaProviderModel,
    *,
    width: int,
    height: int,
    output_format: str,
) -> dict[str, object]:
    capabilities = model.capability_snapshot
    formats = capabilities.get("output_formats", [])
    if output_format not in formats:
        raise ApiError(
            422,
            "MEDIA_MODEL_OUTPUT_FORMAT_UNSUPPORTED",
            "所选模型不支持该输出格式",
        )
    options = capabilities.get("size_options", [])
    if not isinstance(options, list):
        raise ApiError(503, "MEDIA_MODEL_CAPABILITY_INVALID", "模型能力快照缺少有效尺寸")
    selected = next(
        (
            item
            for item in options
            if isinstance(item, dict)
            and int(item.get("width", 0)) == width
            and int(item.get("height", 0)) == height
        ),
        None,
    )
    if selected is None:
        raise ApiError(
            422,
            "MEDIA_MODEL_SIZE_UNSUPPORTED",
            "所选尺寸不在当前模型能力快照中",
        )
    return {
        "capability_snapshot": capabilities,
        "selected_size": selected,
        "output_format": output_format,
    }


def evaluate_image_model_availability(
    model: MediaProviderModel,
    binding: ProjectImageModel | None,
    settings: Settings,
) -> tuple[bool, str | None]:
    if model.media_type != "IMAGE":
        return False, "不是图片模型，不允许用于图片生成"
    if not model.enabled:
        return False, "模型在服务端注册表中已禁用"
    if model.verification_status != "VERIFIED":
        return False, f"模型尚未通过验证（当前状态：{model.verification_status}）"
    if binding is None or not binding.enabled:
        return False, "当前项目未启用该图片模型"
    if not settings.provider_configured(model.provider_key):
        return False, "服务端未配置该模型所属 Provider 凭据"
    if not image_provider_endpoint(settings, model.provider_key):
        return False, "服务端未配置该模型所属 Provider 接口地址"
    return True, None


async def list_project_image_model_catalog(
    session: AsyncSession,
    project: Project,
    settings: Settings,
) -> tuple[list[ContextImageModelRead], UUID | None]:
    await ensure_project_image_models(session, project, settings)
    models = list(
        (
            await session.scalars(
                select(MediaProviderModel)
                .where(MediaProviderModel.media_type == "IMAGE")
                .order_by(MediaProviderModel.provider_key, MediaProviderModel.model_key)
            )
        ).all()
    )
    bindings = {
        row.provider_model_id: row
        for row in (
            await session.scalars(
                select(ProjectImageModel).where(
                    ProjectImageModel.organization_id == project.organization_id,
                    ProjectImageModel.project_id == project.id,
                    ProjectImageModel.media_type == "IMAGE",
                )
            )
        ).all()
    }
    items: list[ContextImageModelRead] = []
    for model in models:
        binding = bindings.get(model.id)
        available, reason = evaluate_image_model_availability(model, binding, settings)
        is_default = bool(available and binding and binding.is_default)
        items.append(
            ContextImageModelRead(
                id=model.id,
                provider_key=model.provider_key,
                model_key=model.model_key,
                display_name=model.display_name,
                verification_status=model.verification_status,
                capability_snapshot=model.capability_snapshot,
                pricing_status=model.pricing_status,
                enabled=model.enabled,
                project_enabled=bool(binding and binding.enabled),
                provider_configured=settings.provider_configured(model.provider_key),
                default=is_default,
                available=available,
                unavailable_reason=reason,
            )
        )
    items.sort(
        key=lambda item: (
            not item.default,
            not item.available,
            item.provider_key,
            item.model_key,
        )
    )
    default_item = next((item for item in items if item.default and item.available), None)
    if default_item is None:
        default_item = next((item for item in items if item.available and item.enabled), None)
    return items, (default_item.id if default_item else None)
