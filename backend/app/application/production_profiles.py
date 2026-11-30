from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.core.errors import ApiError
from app.infrastructure.database_models import Project, ProjectProductionProfile
from app.schemas.production import ProductionProfileRead, ProductionProfileUpdate


def default_profile(
    project: Project, production_type: str = "UNSPECIFIED"
) -> ProjectProductionProfile:
    is_3d = production_type == "ANIME_3D"
    is_unspecified = production_type == "UNSPECIFIED"
    return ProjectProductionProfile(
        organization_id=project.organization_id,
        project_id=project.id,
        production_type=production_type,
        generation_route="UNSPECIFIED" if is_unspecified else "STORYBOARD",
        capability_status=(
            "UNAVAILABLE" if is_unspecified else "SCHEMA_ONLY" if is_3d else "READY"
        ),
        target_platform="",
        aspect_ratio="9:16",
        default_language="zh-CN",
        delivery_config={"schema_version": 1},
        production_spec_version=1,
        revision=1,
        status="DRAFT",
    )


async def ensure_profile(
    session: AsyncSession,
    project: Project,
    production_type: str = "UNSPECIFIED",
) -> ProjectProductionProfile:
    profile = await session.scalar(
        select(ProjectProductionProfile).where(
            ProjectProductionProfile.project_id == project.id,
            ProjectProductionProfile.organization_id == project.organization_id,
        )
    )
    if profile is None:
        profile = default_profile(project, production_type)
        session.add(profile)
        await session.flush()
    return profile


async def get_profile(session: AsyncSession, project_id: UUID) -> ProjectProductionProfile:
    project = await get_project_or_404(session, project_id)
    return await ensure_profile(session, project)


def _validate_profile_combination(profile: ProjectProductionProfile) -> None:
    if profile.production_type == "ANIME_3D" and profile.capability_status not in {
        "SCHEMA_ONLY",
        "UNAVAILABLE",
    }:
        raise ApiError(
            422,
            "PRODUCTION_CAPABILITY_INVALID",
            "ANIME_3D 当前仅允许 SCHEMA_ONLY 或 UNAVAILABLE",
        )
    if profile.production_type == "UNSPECIFIED" and profile.capability_status != "UNAVAILABLE":
        raise ApiError(
            422,
            "PRODUCTION_CAPABILITY_INVALID",
            "UNSPECIFIED 制作类型必须为 UNAVAILABLE",
        )
    if profile.production_type == "MOTION_COMIC" and profile.generation_route not in {
        "UNSPECIFIED",
        "STORYBOARD",
    }:
        raise ApiError(
            422,
            "PRODUCTION_ROUTE_INVALID",
            "MOTION_COMIC 当前只支持 UNSPECIFIED 或 STORYBOARD 路线",
        )


async def update_profile(
    session: AsyncSession,
    project_id: UUID,
    payload: ProductionProfileUpdate,
) -> ProjectProductionProfile:
    project = await get_project_or_404(session, project_id)
    await ensure_profile(session, project)
    profile = await session.scalar(
        select(ProjectProductionProfile)
        .where(ProjectProductionProfile.project_id == project.id)
        .with_for_update()
    )
    if profile is None:
        raise ApiError(404, "PRODUCTION_PROFILE_NOT_FOUND", "项目制作配置不存在")
    if profile.revision != payload.base_revision:
        raise ApiError(
            409,
            "REVISION_CONFLICT",
            "项目制作配置已被更新，请重新加载",
            {"current_revision": profile.revision},
        )

    changes = payload.model_dump(exclude_unset=True, exclude={"base_revision"})
    if not changes:
        return profile
    target_type = changes.get("production_type")
    if (
        target_type is not None
        and profile.production_type != "UNSPECIFIED"
        and target_type != profile.production_type
    ):
        raise ApiError(
            409,
            "CONTROLLED_CONVERSION_REQUIRED",
            "已有制作类型必须通过预览和受控转换接口变更",
        )
    for field, value in changes.items():
        setattr(profile, field, value.value if hasattr(value, "value") else value)
    _validate_profile_combination(profile)
    profile.revision += 1
    await session.flush()
    await session.refresh(profile)
    return profile


def profile_dto(profile: ProjectProductionProfile) -> ProductionProfileRead:
    return ProductionProfileRead.model_validate(profile)
