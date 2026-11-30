from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.application.production_profiles import ensure_profile
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    Asset,
    Episode,
    MediaAsset,
    Project,
    Script,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    WorkflowNodeConfig,
)
from app.schemas.studio import ProjectCreate, ProjectRead, ProjectUpdate


def project_dto(project: Project) -> ProjectRead:
    data = {
        field: getattr(project, field)
        for field in (
            "id",
            "name",
            "description",
            "cover_media_id",
            "project_type",
            "genre",
            "style",
            "target_audience",
            "planned_episode_count",
            "episode_duration_seconds",
            "status",
            "created_at",
            "updated_at",
        )
    }
    data["content_mode"] = project.project_type
    return ProjectRead.model_validate(data)


async def list_projects(
    session: AsyncSession, *, limit: int = 100, offset: int = 0
) -> tuple[list[ProjectRead], int]:
    query = select(Project).where(
        Project.organization_id == DEFAULT_ORGANIZATION_ID,
        Project.deleted_at.is_(None),
    )
    total = (
        await session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    )
    projects = list(
        (
            await session.scalars(
                query.order_by(Project.updated_at.desc()).limit(limit).offset(offset)
            )
        ).all()
    )
    return [project_dto(project) for project in projects], total


async def create_project(session: AsyncSession, payload: ProjectCreate) -> ProjectRead:
    if payload.cover_media_id is not None:
        raise ApiError(
            400,
            "PROJECT_COVER_REQUIRES_MEDIA",
            "请先创建项目并上传素材，再选择封面",
        )
    changes = payload.model_dump(exclude={"content_mode"})
    changes["project_type"] = payload.resolved_content_mode()
    project = Project(organization_id=DEFAULT_ORGANIZATION_ID, **changes)
    session.add(project)
    await session.flush()
    await ensure_profile(session, project)
    return project_dto(project)


async def update_project(
    session: AsyncSession, project_id: UUID, payload: ProjectUpdate
) -> ProjectRead:
    project = await get_project_or_404(session, project_id)
    changes = payload.model_dump(exclude_unset=True)
    content_mode = changes.pop("content_mode", None)
    legacy_project_type = changes.get("project_type")
    if (
        content_mode is not None
        and legacy_project_type is not None
        and content_mode != legacy_project_type
    ):
        raise ApiError(422, "CONTENT_MODE_CONFLICT", "content_mode 与 project_type 不一致")
    if content_mode is not None:
        changes["project_type"] = content_mode
    if changes.get("cover_media_id") is not None:
        media = await get_media_or_404(session, changes["cover_media_id"], project_id)
        changes["cover_media_id"] = media.id
    for field, value in changes.items():
        setattr(project, field, value)
    await session.flush()
    await session.refresh(project)
    return project_dto(project)


async def delete_project(session: AsyncSession, project_id: UUID) -> None:
    project = await get_project_or_404(session, project_id)
    deleted_at = utcnow()
    for model in (Script, Episode, Asset):
        await session.execute(
            update(model)
            .where(model.project_id == project_id, model.deleted_at.is_(None))
            .values(deleted_at=deleted_at)
        )
    for model in (WorkflowNodeConfig, WorkflowNode, WorkflowEdge, Workflow):
        await session.execute(
            update(model)
            .where(model.project_id == project_id, model.deleted_at.is_(None))
            .values(deleted_at=deleted_at)
        )
    await session.execute(
        update(MediaAsset)
        .where(MediaAsset.project_id == project_id, MediaAsset.deleted_at.is_(None))
        .values(deleted_at=deleted_at, status="deleted")
    )
    project.deleted_at = deleted_at
    project.status = "archived"
    await session.flush()
