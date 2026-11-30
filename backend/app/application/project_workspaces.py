from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.authorization import actor_from_session, authorize_project
from app.application.common import get_project_or_404
from app.core.errors import ApiError
from app.infrastructure.database_models import Asset, Episode, Project, Script, Workflow
from app.infrastructure.production_storyboard_models import (
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardPanel,
)
from app.infrastructure.workspace_models import ProjectWorkspaceState
from app.schemas.studio import ProjectWorkspaceStateRead, ProjectWorkspaceStateUpdate

DEFAULT_WORKSPACE_MODE = "STANDARD_WORKBENCH"


def workspace_state_dto(
    project_id: UUID,
    state: ProjectWorkspaceState | None,
) -> ProjectWorkspaceStateRead:
    if state is None:
        return ProjectWorkspaceStateRead(
            project_id=project_id,
            workspace_mode=DEFAULT_WORKSPACE_MODE,
            current_script_id=None,
            current_episode_id=None,
            current_asset_id=None,
            current_storyboard_id=None,
            current_shot_id=None,
            current_workflow_id=None,
            updated_at=None,
        )
    return ProjectWorkspaceStateRead.model_validate(
        {
            "project_id": state.project_id,
            "workspace_mode": state.workspace_mode,
            "current_script_id": state.current_script_id,
            "current_episode_id": state.current_episode_id,
            "current_asset_id": state.current_asset_id,
            "current_storyboard_id": state.current_storyboard_id,
            "current_shot_id": state.current_shot_id,
            "current_workflow_id": state.current_workflow_id,
            "updated_at": state.updated_at,
        }
    )


async def get_workspace_state(session: AsyncSession, project_id: UUID) -> ProjectWorkspaceStateRead:
    project = await get_project_or_404(session, project_id)
    actor = actor_from_session(session)
    state = await session.scalar(
        select(ProjectWorkspaceState).where(
            ProjectWorkspaceState.organization_id == project.organization_id,
            ProjectWorkspaceState.project_id == project.id,
            ProjectWorkspaceState.user_ref == actor.user_ref,
        )
    )
    return workspace_state_dto(project.id, state)


async def _scope_row(
    session: AsyncSession,
    model: type,
    project: Project,
    object_id: UUID,
) -> object:
    statement = select(model).where(
        model.organization_id == project.organization_id,
        model.project_id == project.id,
        model.id == object_id,
    )
    if hasattr(model, "deleted_at"):
        statement = statement.where(model.deleted_at.is_(None))
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(
            409,
            "WORKSPACE_REFERENCE_SCOPE_CONFLICT",
            "当前对象不属于该项目或已不可用",
        )
    return row


async def _validate_context(
    session: AsyncSession,
    project: Project,
    state: ProjectWorkspaceState,
) -> None:
    episode = None
    script = None
    storyboard = None
    shot = None
    if state.current_episode_id is not None:
        episode = await _scope_row(session, Episode, project, state.current_episode_id)
    if state.current_script_id is not None:
        script = await _scope_row(session, Script, project, state.current_script_id)
    if state.current_asset_id is not None:
        await _scope_row(session, Asset, project, state.current_asset_id)
    if state.current_storyboard_id is not None:
        storyboard = await _scope_row(session, Storyboard, project, state.current_storyboard_id)
    if state.current_shot_id is not None:
        shot = await _scope_row(session, Shot, project, state.current_shot_id)
    if state.current_workflow_id is not None:
        await _scope_row(session, Workflow, project, state.current_workflow_id)

    if episode is not None and script is not None and episode.script_id != script.id:
        raise ApiError(
            409,
            "WORKSPACE_CONTEXT_CONFLICT",
            "当前剧本与当前分集不属于同一业务链",
        )
    if storyboard is not None and episode is not None and storyboard.episode_id != episode.id:
        raise ApiError(
            409,
            "WORKSPACE_CONTEXT_CONFLICT",
            "当前分镜与当前分集不属于同一业务链",
        )
    if shot is not None and episode is not None and shot.episode_id != episode.id:
        raise ApiError(
            409,
            "WORKSPACE_CONTEXT_CONFLICT",
            "当前镜头与当前分集不属于同一业务链",
        )
    if storyboard is not None and shot is not None:
        if storyboard.episode_id != shot.episode_id or storyboard.current_version_id is None:
            raise ApiError(
                409,
                "WORKSPACE_CONTEXT_CONFLICT",
                "当前镜头与当前分镜不属于同一业务链",
            )
        shot_version_ids = select(ShotVersion.id).where(
            ShotVersion.organization_id == project.organization_id,
            ShotVersion.project_id == project.id,
            ShotVersion.episode_id == shot.episode_id,
            ShotVersion.shot_id == shot.id,
        )
        linked = await session.scalar(
            select(StoryboardPanel.id)
            .where(
                StoryboardPanel.organization_id == project.organization_id,
                StoryboardPanel.project_id == project.id,
                StoryboardPanel.episode_id == storyboard.episode_id,
                StoryboardPanel.storyboard_id == storyboard.id,
                StoryboardPanel.storyboard_version_id == storyboard.current_version_id,
                StoryboardPanel.shot_version_id.in_(shot_version_ids),
            )
            .limit(1)
        )
        if linked is None:
            raise ApiError(
                409,
                "WORKSPACE_CONTEXT_CONFLICT",
                "当前镜头不属于当前分镜的版本链路",
            )


async def update_workspace_state(
    session: AsyncSession,
    project_id: UUID,
    payload: ProjectWorkspaceStateUpdate,
) -> ProjectWorkspaceStateRead:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project.id, minimum_role="EDITOR")
    changes = payload.model_dump(exclude_unset=True)
    if "workspace_mode" in changes and changes["workspace_mode"] is None:
        raise ApiError(422, "WORKSPACE_MODE_REQUIRED", "创作工作空间不能为空")
    actor = actor_from_session(session)
    candidate_values = {
        "workspace_mode": DEFAULT_WORKSPACE_MODE,
        "current_script_id": None,
        "current_episode_id": None,
        "current_asset_id": None,
        "current_storyboard_id": None,
        "current_shot_id": None,
        "current_workflow_id": None,
        **changes,
    }
    candidate = ProjectWorkspaceState(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project.id,
        user_ref=actor.user_ref,
        **candidate_values,
    )
    with session.no_autoflush:
        await _validate_context(session, project, candidate)

    inserted_id = await session.scalar(
        pg_insert(ProjectWorkspaceState)
        .values(
            id=candidate.id,
            organization_id=project.organization_id,
            project_id=project.id,
            user_ref=actor.user_ref,
            **candidate_values,
        )
        .on_conflict_do_nothing(
            index_elements=[
                ProjectWorkspaceState.organization_id,
                ProjectWorkspaceState.project_id,
                ProjectWorkspaceState.user_ref,
            ]
        )
        .returning(ProjectWorkspaceState.id)
    )
    state = await session.scalar(
        select(ProjectWorkspaceState)
        .where(
            ProjectWorkspaceState.organization_id == project.organization_id,
            ProjectWorkspaceState.project_id == project.id,
            ProjectWorkspaceState.user_ref == actor.user_ref,
        )
        .with_for_update()
    )
    if state is None:
        raise ApiError(409, "WORKSPACE_STATE_WRITE_CONFLICT", "创作位置写入发生冲突")
    if inserted_id is None:
        for field, value in changes.items():
            setattr(state, field, value)
        with session.no_autoflush:
            await _validate_context(session, project, state)
    await session.flush()
    await session.refresh(state)
    return workspace_state_dto(project.id, state)
