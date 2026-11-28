from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import projects
from app.schemas.studio import (
    ProjectCreate,
    ProjectListRead,
    ProjectRead,
    ProjectUpdate,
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


@router.get("/{project_id}", response_model=ProjectRead)
async def get_project(project_id: UUID, session: SessionDep) -> ProjectRead:
    project = await projects.get_project_or_404(session, project_id)
    return projects.project_dto(project)


@router.patch("/{project_id}", response_model=ProjectRead)
async def update_project(
    project_id: UUID, payload: ProjectUpdate, session: SessionDep
) -> ProjectRead:
    result = await projects.update_project(session, project_id, payload)
    await session.commit()
    return result


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(project_id: UUID, session: SessionDep) -> Response:
    await projects.delete_project(session, project_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
