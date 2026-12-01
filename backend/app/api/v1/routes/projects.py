from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import completeness, project_workspaces, projects, style_catalog
from app.application.production_profiles import ensure_profile
from app.schemas.completeness import (
    ProjectMembershipCreate,
    ProjectMembershipRead,
    ProjectTypeConversionPreview,
    ProjectTypeConversionRead,
    ProjectTypeConversionRequest,
)
from app.schemas.studio import (
    ProjectCreate,
    ProjectListRead,
    ProjectRead,
    ProjectRecyclePurgeRead,
    ProjectRecyclePurgeRequest,
    ProjectUpdate,
    ProjectWorkspaceStateRead,
    ProjectWorkspaceStateUpdate,
)
from app.schemas.style_catalog import (
    ProjectStyleSelectionRead,
    ProjectStyleSelectionWrite,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=ProjectListRead)
async def list_projects(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProjectListRead:
    items, total = await projects.list_projects(session, limit=limit, offset=offset)
    return ProjectListRead(items=items, total=total)


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(payload: ProjectCreate, session: SessionDep) -> ProjectRead:
    result = await projects.create_project(session, payload)
    await session.commit()
    return result


@router.get("/recycle-bin", response_model=ProjectListRead)
async def list_deleted_projects(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProjectListRead:
    items, total = await projects.list_deleted_projects(session, limit=limit, offset=offset)
    return ProjectListRead(items=items, total=total)


@router.post("/recycle-bin/purge", response_model=ProjectRecyclePurgeRead)
async def purge_recycle_bin(
    payload: ProjectRecyclePurgeRequest, session: SessionDep
) -> ProjectRecyclePurgeRead:
    result = await projects.purge_deleted_projects(session, payload.project_ids)
    await session.commit()
    return result


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(project_id: UUID, session: SessionDep) -> ProjectRead:
    project = await projects.get_project_or_404(session, project_id)
    profile = await ensure_profile(session, project)
    return projects.project_dto(project, profile)


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: UUID, payload: ProjectUpdate, session: SessionDep
) -> ProjectRead:
    result = await projects.update_project(session, project_id, payload)
    await session.commit()
    return result


@router.get("/{project_id}/workspace-state", response_model=ProjectWorkspaceStateRead)
async def get_project_workspace_state(
    project_id: UUID, session: SessionDep
) -> ProjectWorkspaceStateRead:
    return await project_workspaces.get_workspace_state(session, project_id)


@router.patch("/{project_id}/workspace-state", response_model=ProjectWorkspaceStateRead)
async def update_project_workspace_state(
    project_id: UUID,
    payload: ProjectWorkspaceStateUpdate,
    session: SessionDep,
) -> ProjectWorkspaceStateRead:
    result = await project_workspaces.update_workspace_state(session, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/{project_id}/style-selection",
    response_model=ProjectStyleSelectionRead | None,
)
async def get_project_style_selection(
    project_id: UUID, session: SessionDep
) -> ProjectStyleSelectionRead | None:
    return await style_catalog.get_project_style_selection(session, project_id)


@router.put(
    "/{project_id}/style-selection",
    response_model=ProjectStyleSelectionRead,
)
async def update_project_style_selection(
    project_id: UUID,
    payload: ProjectStyleSelectionWrite,
    session: SessionDep,
) -> ProjectStyleSelectionRead:
    result = await style_catalog.update_project_style_selection(session, project_id, payload)
    await session.commit()
    return result


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: UUID, session: SessionDep) -> Response:
    await projects.delete_project(session, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/restore", response_model=ProjectRead)
async def restore_project(project_id: UUID, session: SessionDep) -> ProjectRead:
    result = await projects.restore_project(session, project_id)
    await session.commit()
    return result


@router.get(
    "/{project_id}/production-type-conversion-preview",
    response_model=ProjectTypeConversionPreview,
)
async def preview_production_type_conversion(
    project_id: UUID,
    target_type: str,
    session: SessionDep,
) -> ProjectTypeConversionPreview:
    return await completeness.preview_conversion(session, project_id, target_type)


@router.post(
    "/{project_id}/production-type-conversion",
    response_model=ProjectTypeConversionRead,
)
async def apply_production_type_conversion(
    project_id: UUID,
    payload: ProjectTypeConversionRequest,
    session: SessionDep,
) -> ProjectTypeConversionRead:
    result = await completeness.apply_conversion(session, project_id, payload)
    await session.commit()
    return result


@router.get("/{project_id}/memberships", response_model=list[ProjectMembershipRead])
async def list_project_memberships(
    project_id: UUID, session: SessionDep
) -> list[ProjectMembershipRead]:
    return await completeness.list_memberships(session, project_id)


@router.post(
    "/{project_id}/memberships",
    response_model=ProjectMembershipRead,
    status_code=status.HTTP_201_CREATED,
)
async def add_project_membership(
    project_id: UUID, payload: ProjectMembershipCreate, session: SessionDep
) -> ProjectMembershipRead:
    result = await completeness.add_membership(session, project_id, payload)
    await session.commit()
    return result
