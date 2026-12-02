from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import canvas_generation
from app.application import workflows as workflow_service
from app.core.errors import ApiError
from app.domain import node_registry
from app.schemas.workflows import (
    NodeCategoryListRead,
    NodeDefinitionListRead,
    NodeDefinitionRead,
    ParameterValidationRead,
    ParameterValidationRequest,
    WorkflowCanvasRead,
    WorkflowCanvasSave,
    WorkflowCopy,
    WorkflowCreate,
    WorkflowGenerationReferenceSync,
    WorkflowGenerationReferenceSyncRead,
    WorkflowIssue,
    WorkflowListRead,
    WorkflowRead,
    WorkflowRestoreRead,
    WorkflowRestoreRequest,
    WorkflowSaveRead,
    WorkflowUpdate,
    WorkflowValidationRead,
    WorkflowVersionCreate,
    WorkflowVersionDetailRead,
    WorkflowVersionRead,
)

router = APIRouter(tags=["workflows"])


@router.get("/workflow-node-categories", response_model=NodeCategoryListRead)
async def list_node_categories() -> NodeCategoryListRead:
    items = node_registry.list_categories()
    return NodeCategoryListRead(items=items, total=len(items))


@router.get("/workflow-node-types", response_model=NodeDefinitionListRead)
async def list_node_types(
    category: str | None = None,
    search: Annotated[str | None, Query(max_length=80)] = None,
) -> NodeDefinitionListRead:
    items = node_registry.list_node_definitions(category_id=category, search=search)
    return NodeDefinitionListRead(items=items, total=len(items))


@router.get("/workflow-node-types/{node_type_id}", response_model=NodeDefinitionRead)
async def get_node_type(
    node_type_id: str,
    version: Annotated[int | None, Query(ge=1)] = None,
) -> NodeDefinitionRead:
    definition = node_registry.get_node_definition(node_type_id, version)
    if definition is None:
        raise ApiError(404, "NODE_TYPE_NOT_FOUND", "节点类型不存在或版本不受支持")
    return definition


@router.post(
    "/workflow-node-types/{node_type_id}/validate-parameters",
    response_model=ParameterValidationRead,
)
async def validate_node_parameters(
    node_type_id: str,
    payload: ParameterValidationRequest,
    version: Annotated[int | None, Query(ge=1)] = None,
) -> ParameterValidationRead:
    definition = node_registry.get_node_definition(node_type_id, version)
    if definition is None:
        raise ApiError(404, "NODE_TYPE_NOT_FOUND", "节点类型不存在或版本不受支持")
    issues = [
        WorkflowIssue(
            code="NODE_PARAMETER_INVALID",
            severity="error",
            message=message,
            path=path,
        )
        for path, message in node_registry.validate_parameters(definition, payload.parameters)
    ]
    return ParameterValidationRead(valid=not issues, issues=issues)


@router.get("/projects/{project_id}/workflows", response_model=WorkflowListRead)
async def list_workflows(project_id: UUID, session: SessionDep) -> WorkflowListRead:
    return await workflow_service.list_workflows(session, project_id)


@router.post(
    "/projects/{project_id}/workflows",
    response_model=WorkflowRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_workflow(
    project_id: UUID, payload: WorkflowCreate, session: SessionDep
) -> WorkflowRead:
    result = await workflow_service.create_workflow(session, project_id, payload)
    await session.commit()
    return result


@router.get("/workflows/{workflow_id}", response_model=WorkflowRead)
async def get_workflow(workflow_id: UUID, session: SessionDep) -> WorkflowRead:
    workflow = await workflow_service.get_workflow_or_404(session, workflow_id)
    return await workflow_service.workflow_dto(session, workflow)


@router.patch("/workflows/{workflow_id}", response_model=WorkflowRead)
async def update_workflow(
    workflow_id: UUID, payload: WorkflowUpdate, session: SessionDep
) -> WorkflowRead:
    result = await workflow_service.update_workflow(session, workflow_id, payload)
    await session.commit()
    return result


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_workflow(workflow_id: UUID, session: SessionDep) -> Response:
    await workflow_service.delete_workflow(session, workflow_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/workflows/{workflow_id}/copy", response_model=WorkflowRead)
async def copy_workflow(
    workflow_id: UUID, payload: WorkflowCopy, session: SessionDep
) -> WorkflowRead:
    result = await workflow_service.copy_workflow(session, workflow_id, payload)
    await session.commit()
    return result


@router.get("/workflows/{workflow_id}/canvas", response_model=WorkflowCanvasRead)
async def read_canvas(
    workflow_id: UUID,
    session: SessionDep,
    node_offset: Annotated[int, Query(ge=0)] = 0,
    node_limit: Annotated[int, Query(ge=1, le=500)] = 500,
    edge_offset: Annotated[int, Query(ge=0)] = 0,
    edge_limit: Annotated[int, Query(ge=1, le=1_000)] = 1_000,
) -> WorkflowCanvasRead:
    return await workflow_service.read_canvas(
        session,
        workflow_id,
        node_offset=node_offset,
        node_limit=node_limit,
        edge_offset=edge_offset,
        edge_limit=edge_limit,
    )


@router.put("/workflows/{workflow_id}/canvas", response_model=WorkflowSaveRead)
async def save_canvas(
    workflow_id: UUID,
    payload: WorkflowCanvasSave,
    session: SessionDep,
) -> WorkflowSaveRead:
    result = await workflow_service.save_canvas(session, workflow_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/workflows/{workflow_id}/generation-references/sync",
    response_model=WorkflowGenerationReferenceSyncRead,
)
async def sync_generation_references(
    project_id: UUID,
    workflow_id: UUID,
    payload: WorkflowGenerationReferenceSync,
    session: SessionDep,
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=120),
    ],
) -> WorkflowGenerationReferenceSyncRead:
    result = await canvas_generation.sync_generation_references(
        session,
        project_id,
        workflow_id,
        payload.source_node_id,
        payload.job_ids,
        idempotency_key=idempotency_key,
        base_revision=payload.base_revision,
    )
    await session.commit()
    return result


@router.get("/workflows/{workflow_id}/validate", response_model=WorkflowValidationRead)
async def validate_workflow(workflow_id: UUID, session: SessionDep) -> WorkflowValidationRead:
    return await workflow_service.validate_workflow(session, workflow_id)


@router.get("/workflows/{workflow_id}/versions", response_model=list[WorkflowVersionRead])
async def list_versions(workflow_id: UUID, session: SessionDep) -> list[WorkflowVersionRead]:
    return await workflow_service.list_versions(session, workflow_id)


@router.post(
    "/workflows/{workflow_id}/versions",
    response_model=WorkflowVersionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_version(
    workflow_id: UUID,
    payload: WorkflowVersionCreate,
    session: SessionDep,
) -> WorkflowVersionRead:
    result = await workflow_service.create_version(session, workflow_id, payload)
    await session.commit()
    return result


@router.get(
    "/workflows/{workflow_id}/versions/{version_no}",
    response_model=WorkflowVersionDetailRead,
)
async def get_version(
    workflow_id: UUID, version_no: int, session: SessionDep
) -> WorkflowVersionDetailRead:
    return await workflow_service.get_version(session, workflow_id, version_no)


@router.post(
    "/workflows/{workflow_id}/versions/{version_no}/restore",
    response_model=WorkflowRestoreRead,
)
async def restore_version(
    workflow_id: UUID,
    version_no: int,
    payload: WorkflowRestoreRequest,
    session: SessionDep,
) -> WorkflowRestoreRead:
    result = await workflow_service.restore_version(session, workflow_id, version_no, payload)
    await session.commit()
    return result
