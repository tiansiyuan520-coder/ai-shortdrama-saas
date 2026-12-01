from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.authorization import (
    actor_from_session,
    add_project_owner,
    ensure_organization_owner,
)
from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.application.production_profiles import ensure_profile
from app.application.style_catalog import assign_for_new_project
from app.core.config import Settings
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    DEFAULT_ORGANIZATION_ID,
    Asset,
    Episode,
    MediaAsset,
    Project,
    ProjectProductionProfile,
    Script,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    WorkflowNodeConfig,
)
from app.schemas.studio import (
    ProjectCreate,
    ProjectRead,
    ProjectRecyclePurgeRead,
    ProjectUpdate,
)


def project_dto(project: Project, profile: ProjectProductionProfile | None = None) -> ProjectRead:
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
            "deleted_at",
        )
    }
    data["content_mode"] = project.project_type
    data["production_type"] = profile.production_type if profile else "UNSPECIFIED"
    data["capability_status"] = profile.capability_status if profile else "UNAVAILABLE"
    return ProjectRead.model_validate(data)


async def list_projects(
    session: AsyncSession, *, limit: int = 100, offset: int = 0
) -> tuple[list[ProjectRead], int]:
    from app.infrastructure.completeness_models import (
        OrganizationMembership,
        ProjectMembership,
    )

    actor = actor_from_session(session)
    query = (
        select(Project)
        .join(
            ProjectMembership,
            (ProjectMembership.project_id == Project.id)
            & (ProjectMembership.organization_id == Project.organization_id),
        )
        .join(
            OrganizationMembership,
            (OrganizationMembership.organization_id == Project.organization_id)
            & (OrganizationMembership.user_ref == actor.user_ref),
        )
        .where(
            Project.deleted_at.is_(None),
            ProjectMembership.user_ref == actor.user_ref,
            ProjectMembership.status == "ACTIVE",
            OrganizationMembership.status == "ACTIVE",
        )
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
    profiles = {
        row.project_id: row
        for row in (
            await session.scalars(
                select(ProjectProductionProfile).where(
                    ProjectProductionProfile.project_id.in_([item.id for item in projects])
                )
            )
        ).all()
    }
    return [project_dto(project, profiles.get(project.id)) for project in projects], total


async def list_deleted_projects(
    session: AsyncSession, *, limit: int = 100, offset: int = 0
) -> tuple[list[ProjectRead], int]:
    from app.infrastructure.completeness_models import (
        OrganizationMembership,
        ProjectMembership,
    )

    actor = actor_from_session(session)
    query = (
        select(Project)
        .join(
            ProjectMembership,
            (ProjectMembership.project_id == Project.id)
            & (ProjectMembership.organization_id == Project.organization_id),
        )
        .join(
            OrganizationMembership,
            (OrganizationMembership.organization_id == Project.organization_id)
            & (OrganizationMembership.user_ref == actor.user_ref),
        )
        .where(
            Project.deleted_at.is_not(None),
            Project.recycle_purged_at.is_(None),
            ProjectMembership.user_ref == actor.user_ref,
            ProjectMembership.status == "ACTIVE",
            OrganizationMembership.status == "ACTIVE",
        )
    )
    total = (
        await session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    )
    projects = list(
        (
            await session.scalars(
                query.order_by(Project.deleted_at.desc()).limit(limit).offset(offset)
            )
        ).all()
    )
    profiles = {
        row.project_id: row
        for row in (
            await session.scalars(
                select(ProjectProductionProfile).where(
                    ProjectProductionProfile.project_id.in_([item.id for item in projects])
                )
            )
        ).all()
    }
    return [project_dto(project, profiles.get(project.id)) for project in projects], total


async def create_project(session: AsyncSession, payload: ProjectCreate) -> ProjectRead:
    if payload.cover_media_id is not None:
        raise ApiError(
            400,
            "PROJECT_COVER_REQUIRES_MEDIA",
            "请先创建项目并上传素材，再选择封面",
        )
    actor = actor_from_session(session)
    await ensure_organization_owner(
        session,
        organization_id=DEFAULT_ORGANIZATION_ID,
        user_ref=actor.user_ref,
    )
    changes = payload.model_dump(
        exclude={"content_mode", "production_type", "style_id", "genre_key"}
    )
    changes["project_type"] = payload.resolved_content_mode()
    project = Project(organization_id=DEFAULT_ORGANIZATION_ID, **changes)
    session.add(project)
    await session.flush()
    profile = await ensure_profile(session, project, payload.production_type or "UNSPECIFIED")
    if payload.style_id is not None and payload.genre_key is not None:
        await assign_for_new_project(
            session,
            project=project,
            profile=profile,
            style_id=payload.style_id,
            genre_key=payload.genre_key,
        )
    await add_project_owner(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        user_ref=actor.user_ref,
    )
    await session.flush()
    from app.application.image_models import ensure_project_image_models

    settings = session.info.get("settings")
    if not isinstance(settings, Settings):
        raise ApiError(500, "SETTINGS_CONTEXT_MISSING", "项目创建缺少设置上下文")
    await ensure_project_image_models(
        session,
        project,
        settings,
    )
    if payload.style_id is not None:
        await session.refresh(project)
        await session.refresh(profile)
    return project_dto(project, profile)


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
    profile = await ensure_profile(session, project)
    return project_dto(project, profile)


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
    await session.flush()


async def restore_project(session: AsyncSession, project_id: UUID) -> ProjectRead:
    from app.infrastructure.completeness_models import (
        OrganizationMembership,
        ProjectMembership,
    )

    actor = actor_from_session(session)
    project = await session.scalar(
        select(Project)
        .join(
            ProjectMembership,
            (ProjectMembership.project_id == Project.id)
            & (ProjectMembership.organization_id == Project.organization_id),
        )
        .join(
            OrganizationMembership,
            (OrganizationMembership.organization_id == Project.organization_id)
            & (OrganizationMembership.user_ref == actor.user_ref),
        )
        .where(
            Project.id == project_id,
            Project.deleted_at.is_not(None),
            Project.recycle_purged_at.is_(None),
            ProjectMembership.user_ref == actor.user_ref,
            ProjectMembership.status == "ACTIVE",
            OrganizationMembership.status == "ACTIVE",
        )
    )
    if project is None:
        raise ApiError(404, "PROJECT_NOT_FOUND", "回收箱中没有这个项目")
    deleted_at = project.deleted_at
    if deleted_at is None:
        return project_dto(project)

    for model in (Script, Episode, Asset):
        await session.execute(
            update(model)
            .where(model.project_id == project_id, model.deleted_at == deleted_at)
            .values(deleted_at=None)
        )
    for model in (WorkflowNodeConfig, WorkflowNode, WorkflowEdge, Workflow):
        await session.execute(
            update(model)
            .where(model.project_id == project_id, model.deleted_at == deleted_at)
            .values(deleted_at=None)
        )
    await session.execute(
        update(MediaAsset)
        .where(MediaAsset.project_id == project_id, MediaAsset.deleted_at == deleted_at)
        .values(deleted_at=None, status="active")
    )
    project.deleted_at = None
    await session.flush()
    profile = await ensure_profile(session, project)
    await session.refresh(project)
    await session.refresh(profile)
    return project_dto(project, profile)


async def purge_deleted_projects(
    session: AsyncSession, project_ids: list[UUID]
) -> ProjectRecyclePurgeRead:
    from app.infrastructure.completeness_models import (
        OrganizationMembership,
        ProjectMembership,
    )

    actor = actor_from_session(session)
    requested_ids = set(project_ids)
    projects = list(
        (
            await session.scalars(
                select(Project)
                .join(
                    ProjectMembership,
                    (ProjectMembership.project_id == Project.id)
                    & (ProjectMembership.organization_id == Project.organization_id),
                )
                .join(
                    OrganizationMembership,
                    (OrganizationMembership.organization_id == Project.organization_id)
                    & (OrganizationMembership.user_ref == actor.user_ref),
                )
                .where(
                    Project.id.in_(requested_ids),
                    Project.deleted_at.is_not(None),
                    Project.recycle_purged_at.is_(None),
                    ProjectMembership.user_ref == actor.user_ref,
                    ProjectMembership.status == "ACTIVE",
                    OrganizationMembership.status == "ACTIVE",
                )
            )
        ).all()
    )
    if len(projects) != len(requested_ids):
        raise ApiError(404, "RECYCLE_PROJECT_NOT_FOUND", "回收箱中没有指定的全部项目")
    purged_at = utcnow()
    for project in projects:
        project.recycle_purged_at = purged_at
    await session.flush()
    return ProjectRecyclePurgeRead(purged_count=len(projects))
