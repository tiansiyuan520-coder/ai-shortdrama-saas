from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.authorization import authorize_project
from app.core.errors import ApiError
from app.infrastructure.database_models import MediaAsset, Project


def utcnow() -> datetime:
    return datetime.now(UTC)


async def get_project_or_404(session: AsyncSession, project_id: UUID) -> Project:
    project = await session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.deleted_at.is_(None),
        )
    )
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "项目不存在或无权访问")
    await authorize_project(session, project.id)
    return project


def ensure_project_scope(resource_project_id: UUID, project_id: UUID) -> None:
    if resource_project_id != project_id:
        raise ApiError(404, "PROJECT_NOT_FOUND", "项目不存在或无权访问")


async def get_media_or_404(
    session: AsyncSession, media_id: UUID, project_id: UUID | None = None
) -> MediaAsset:
    statement = select(MediaAsset).where(
        MediaAsset.id == media_id,
        MediaAsset.status == "active",
        MediaAsset.deleted_at.is_(None),
    )
    if project_id is not None:
        statement = statement.where(MediaAsset.project_id == project_id)
    media = await session.scalar(statement)
    if media is None:
        raise ApiError(404, "MEDIA_NOT_FOUND", "素材不存在或无权访问")
    if project_id is None:
        await authorize_project(session, media.project_id)
    return media
