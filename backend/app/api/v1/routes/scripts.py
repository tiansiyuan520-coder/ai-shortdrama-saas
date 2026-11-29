from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import scripts
from app.schemas.studio import (
    ScriptCreate,
    ScriptListRead,
    ScriptRead,
    ScriptRevisionRead,
    ScriptSave,
    ScriptUpdate,
)

router = APIRouter(tags=["scripts"])


@router.get("/projects/{project_id}/scripts", response_model=ScriptListRead)
async def list_scripts(project_id: UUID, session: SessionDep) -> ScriptListRead:
    items, total = await scripts.list_scripts(session, project_id)
    return ScriptListRead(items=items, total=total)


@router.post(
    "/projects/{project_id}/scripts",
    response_model=ScriptRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_script(project_id: UUID, payload: ScriptCreate, session: SessionDep) -> ScriptRead:
    result = await scripts.create_script(session, project_id, payload)
    await session.commit()
    return result


@router.get("/scripts/{script_id}", response_model=ScriptRead)
async def get_script(script_id: UUID, session: SessionDep) -> ScriptRead:
    script = await scripts.get_script_or_404(session, script_id)
    return scripts.script_dto(script)


@router.patch("/scripts/{script_id}", response_model=ScriptRead)
async def update_script(script_id: UUID, payload: ScriptUpdate, session: SessionDep) -> ScriptRead:
    result = await scripts.update_script(session, script_id, payload)
    await session.commit()
    return result


@router.post("/scripts/{script_id}/save", response_model=ScriptRead)
async def save_script(script_id: UUID, payload: ScriptSave, session: SessionDep) -> ScriptRead:
    result = await scripts.save_script_content(session, script_id, payload)
    await session.commit()
    return result


@router.get("/scripts/{script_id}/revisions", response_model=list[ScriptRevisionRead])
async def list_revisions(script_id: UUID, session: SessionDep) -> list[ScriptRevisionRead]:
    return await scripts.list_script_revisions(session, script_id)


@router.delete("/scripts/{script_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_script(script_id: UUID, session: SessionDep) -> Response:
    await scripts.delete_script(session, script_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
