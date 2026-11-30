from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    ProductionTask,
    ProductionTaskEvent,
    Workflow,
    WorkflowNode,
)
from app.schemas.production import (
    CanvasTaskProjectionListRead,
    CanvasTaskProjectionRead,
)


async def project_workflow_tasks(
    session: AsyncSession,
    workflow_id: UUID,
    project_id: UUID,
) -> CanvasTaskProjectionListRead:
    await get_project_or_404(session, project_id)
    workflow = await session.scalar(
        select(Workflow).where(
            Workflow.id == workflow_id,
            Workflow.project_id == project_id,
            Workflow.deleted_at.is_(None),
        )
    )
    if workflow is None:
        raise ApiError(404, "WORKFLOW_NOT_FOUND", "工作流不存在或无权访问")
    nodes = list(
        (
            await session.scalars(
                select(WorkflowNode)
                .where(
                    WorkflowNode.workflow_id == workflow.id,
                    WorkflowNode.project_id == project_id,
                    WorkflowNode.ref_type == "task",
                    WorkflowNode.ref_id.is_not(None),
                    WorkflowNode.deleted_at.is_(None),
                )
                .order_by(WorkflowNode.created_at, WorkflowNode.id)
            )
        ).all()
    )
    items: list[CanvasTaskProjectionRead] = []
    for node in nodes:
        task = await session.scalar(
            select(ProductionTask).where(
                ProductionTask.id == node.ref_id,
                ProductionTask.project_id == project_id,
            )
        )
        if task is None:
            continue
        latest_event = await session.scalar(
            select(ProductionTaskEvent)
            .where(ProductionTaskEvent.task_id == task.id)
            .order_by(ProductionTaskEvent.seq.desc())
            .limit(1)
        )
        items.append(
            CanvasTaskProjectionRead(
                node_id=node.id,
                task_id=task.id,
                task_type=task.task_type,
                title=task.title,
                status=task.status,  # type: ignore[arg-type]
                latest_event_seq=latest_event.seq if latest_event else None,
                latest_event_type=latest_event.event_type if latest_event else None,
                updated_at=task.updated_at,
                route=f"/projects/{project_id}/tasks?taskId={task.id}",
            )
        )
    return CanvasTaskProjectionListRead(items=items, total=len(items))
