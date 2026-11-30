import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.v1.dependencies import SessionDep
from app.application import (
    production_profiles,
    production_task_projection,
    production_tasks,
)
from app.domain.production import ProductionTaskStatus, TaskDependencyType
from app.schemas.production import (
    CanvasTaskProjectionListRead,
    ProductionProfileRead,
    ProductionProfileUpdate,
    ProductionTaskAttemptRead,
    ProductionTaskBlockerRead,
    ProductionTaskCheckpointRead,
    ProductionTaskCreate,
    ProductionTaskDependencyRead,
    ProductionTaskEventRead,
    ProductionTaskListRead,
    ProductionTaskRead,
    TaskBlockerReleaseRequest,
    TaskDependencyCreate,
    TaskRequeueRequest,
    TaskRetryRequest,
)

router = APIRouter(tags=["production"])


@router.get(
    "/projects/{project_id}/production-profile",
    response_model=ProductionProfileRead,
)
async def get_production_profile(project_id: UUID, session: SessionDep) -> ProductionProfileRead:
    profile = await production_profiles.get_profile(session, project_id)
    await session.commit()
    return production_profiles.profile_dto(profile)


@router.patch(
    "/projects/{project_id}/production-profile",
    response_model=ProductionProfileRead,
)
async def update_production_profile(
    project_id: UUID,
    payload: ProductionProfileUpdate,
    session: SessionDep,
) -> ProductionProfileRead:
    profile = await production_profiles.update_profile(session, project_id, payload)
    await session.commit()
    return production_profiles.profile_dto(profile)


@router.post(
    "/projects/{project_id}/production-tasks",
    response_model=ProductionTaskRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_production_task(
    project_id: UUID,
    payload: ProductionTaskCreate,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ProductionTaskRead:
    task, _ = await production_tasks.create_task(
        session,
        project_id,
        payload,
        idempotency_key=idempotency_key,
        default_max_attempts=request.app.state.settings.production_worker_max_attempts,
        default_timeout_seconds=request.app.state.settings.production_task_timeout_seconds,
    )
    await session.commit()
    return ProductionTaskRead.model_validate(task)


@router.get(
    "/projects/{project_id}/production-tasks",
    response_model=ProductionTaskListRead,
)
async def list_production_tasks(
    project_id: UUID,
    session: SessionDep,
    task_status: Annotated[ProductionTaskStatus | None, Query(alias="status")] = None,
    task_type: str | None = None,
    target_type: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ProductionTaskListRead:
    tasks, total = await production_tasks.list_tasks(
        session,
        project_id,
        status=task_status.value if task_status else None,
        task_type=task_type,
        target_type=target_type,
        limit=limit,
        offset=offset,
    )
    return ProductionTaskListRead(
        items=[ProductionTaskRead.model_validate(task) for task in tasks],
        total=total,
    )


@router.get("/production-tasks/{task_id}", response_model=ProductionTaskRead)
async def get_production_task(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ProductionTaskRead:
    task = await production_tasks.get_task_or_404(session, task_id, project_id=project_id)
    return ProductionTaskRead.model_validate(task)


@router.post(
    "/production-tasks/{task_id}/cancel",
    response_model=ProductionTaskRead,
)
async def cancel_production_task(
    task_id: UUID, project_id: UUID, session: SessionDep
) -> ProductionTaskRead:
    task = await production_tasks.cancel_task(session, task_id, project_id=project_id)
    await session.commit()
    await session.refresh(task)
    return ProductionTaskRead.model_validate(task)


@router.post(
    "/production-tasks/{task_id}/retry",
    response_model=ProductionTaskRead,
)
async def retry_production_task(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
    payload: TaskRetryRequest | None = None,
) -> ProductionTaskRead:
    task = await production_tasks.retry_task(
        session,
        task_id,
        project_id=project_id,
        deadline_at=payload.deadline_at if payload is not None else None,
    )
    await session.commit()
    await session.refresh(task)
    return ProductionTaskRead.model_validate(task)


@router.get(
    "/production-tasks/{task_id}/events",
    response_model=list[ProductionTaskEventRead],
)
async def list_production_task_events(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
    after_seq: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[ProductionTaskEventRead]:
    events = await production_tasks.list_task_events(
        session,
        task_id,
        project_id=project_id,
        after_seq=after_seq,
        limit=limit,
    )
    return [ProductionTaskEventRead.model_validate(event) for event in events]


@router.get(
    "/production-tasks/{task_id}/attempts",
    response_model=list[ProductionTaskAttemptRead],
)
async def list_production_task_attempts(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ProductionTaskAttemptRead]:
    rows = await production_tasks.list_task_attempts(session, task_id, project_id)
    return [ProductionTaskAttemptRead.model_validate(row) for row in rows]


@router.get(
    "/production-tasks/{task_id}/dependencies",
    response_model=list[ProductionTaskDependencyRead],
)
async def list_production_task_dependencies(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ProductionTaskDependencyRead]:
    rows = await production_tasks.list_task_dependencies(session, task_id, project_id)
    return [ProductionTaskDependencyRead.model_validate(row) for row in rows]


@router.post(
    "/production-tasks/{task_id}/dependencies",
    response_model=ProductionTaskDependencyRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_production_task_dependency(
    task_id: UUID,
    project_id: UUID,
    payload: TaskDependencyCreate,
    session: SessionDep,
) -> ProductionTaskDependencyRead:
    row = await production_tasks.add_task_dependency(
        session,
        project_id=project_id,
        task_id=task_id,
        depends_on_task_id=payload.depends_on_task_id,
        dependency_type=TaskDependencyType(payload.dependency_type),
        required=payload.required,
    )
    await session.commit()
    return ProductionTaskDependencyRead.model_validate(row)


@router.get(
    "/production-tasks/{task_id}/blockers",
    response_model=list[ProductionTaskBlockerRead],
)
async def list_production_task_blockers(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ProductionTaskBlockerRead]:
    rows = await production_tasks.list_task_blockers(session, task_id, project_id)
    return [ProductionTaskBlockerRead.model_validate(row) for row in rows]


@router.get(
    "/production-tasks/{task_id}/checkpoints",
    response_model=list[ProductionTaskCheckpointRead],
)
async def list_production_task_checkpoints(
    task_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[ProductionTaskCheckpointRead]:
    rows = await production_tasks.list_task_checkpoints(session, task_id, project_id)
    return [ProductionTaskCheckpointRead.model_validate(row) for row in rows]


@router.post(
    "/production-tasks/{task_id}/requeue",
    response_model=ProductionTaskRead,
)
async def requeue_production_task(
    task_id: UUID,
    project_id: UUID,
    payload: TaskRequeueRequest,
    session: SessionDep,
) -> ProductionTaskRead:
    task = await production_tasks.requeue_blocked_task(
        session,
        task_id=task_id,
        project_id=project_id,
        actor_ref=payload.actor_ref,
        reason=payload.reason,
    )
    await session.commit()
    return ProductionTaskRead.model_validate(task)


@router.post(
    "/production-task-blockers/{blocker_id}/release",
    response_model=ProductionTaskBlockerRead,
)
async def release_production_task_blocker(
    blocker_id: UUID,
    project_id: UUID,
    payload: TaskBlockerReleaseRequest,
    session: SessionDep,
) -> ProductionTaskBlockerRead:
    blocker = await production_tasks.release_task_blocker(
        session,
        blocker_id=blocker_id,
        project_id=project_id,
        actor_ref=payload.actor_ref,
        reason=payload.reason,
    )
    await session.commit()
    return ProductionTaskBlockerRead.model_validate(blocker)


@router.get(
    "/workflows/{workflow_id}/production-task-projection",
    response_model=CanvasTaskProjectionListRead,
)
async def production_task_canvas_projection(
    workflow_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> CanvasTaskProjectionListRead:
    return await production_task_projection.project_workflow_tasks(session, workflow_id, project_id)


@router.get("/production-tasks/{task_id}/events/stream")
async def stream_production_task_events(
    task_id: UUID,
    project_id: UUID,
    request: Request,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    after_seq: Annotated[int, Query(ge=0)] = 0,
) -> StreamingResponse:
    try:
        initial_seq = int(last_event_id) if last_event_id is not None else after_seq
    except ValueError:
        initial_seq = after_seq

    async def event_stream() -> AsyncIterator[str]:
        seq = initial_seq
        terminal_seen = False
        while True:
            if await request.is_disconnected():
                break
            async with request.app.state.database.session_factory() as db_session:
                task = await production_tasks.get_task_or_404(
                    db_session, task_id, project_id=project_id
                )
                events = await production_tasks.list_task_events(
                    db_session,
                    task_id,
                    project_id=project_id,
                    after_seq=seq,
                )
                terminal = task.status in {"SUCCEEDED", "FAILED", "CANCELLED"}
            for event in events:
                seq = event.seq
                payload = ProductionTaskEventRead.model_validate(event).model_dump(mode="json")
                yield (
                    f"id: {event.seq}\n"
                    f"event: {event.event_type}\n"
                    f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                )
            if terminal and not events:
                terminal_seen = True
            if terminal_seen:
                break
            await asyncio.sleep(1)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
