from __future__ import annotations

from hashlib import sha256
from typing import Any, cast
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import workflows as workflow_service
from app.application.authorization import authorize_project
from app.core.errors import ApiError
from app.infrastructure.media_generation_models import (
    MediaGenerationJob,
    MediaGenerationOutput,
)
from app.schemas.workflows import (
    BusinessReferenceInput,
    WorkflowCanvasSave,
    WorkflowEdgeWrite,
    WorkflowGenerationReferenceRead,
    WorkflowGenerationReferenceSyncRead,
    WorkflowNodeConfigWrite,
    WorkflowNodeWrite,
)

GENERATION_TARGET_TYPES = frozenset({"ASSET", "SCENE", "SHOT", "STORYBOARD"})
GENERATION_REF_KINDS = frozenset({"character", "scene", "prop", "shot", "storyboard"})


def _save_lists(
    canvas: Any,
) -> tuple[
    list[WorkflowNodeWrite],
    list[WorkflowNodeConfigWrite],
    list[Any],
]:
    nodes = [
        WorkflowNodeWrite(
            id=item.id,
            node_type_id=item.node_type_id,
            node_type_version=item.node_type_version,
            name=item.name,
            position=item.position,
            width=item.width,
            height=item.height,
            z_index=item.z_index,
            parent_node_id=item.parent_node_id,
            business_ref=(
                BusinessReferenceInput(kind=item.business_ref.kind, id=item.business_ref.id)
                if item.business_ref
                else None
            ),
        )
        for item in canvas.nodes
    ]
    configs = [
        WorkflowNodeConfigWrite(
            node_id=item.node_id,
            parameters=item.parameters,
            input_config=item.input_config,
            output_config=item.output_config,
            text_content=item.text_content,
            schema_version=item.schema_version,
        )
        for item in canvas.node_configs
    ]
    edges = [
        WorkflowEdgeWrite(
            id=item.id,
            source_node_id=item.source_node_id,
            source_port_id=item.source_port_id,
            target_node_id=item.target_node_id,
            target_port_id=item.target_port_id,
            edge_type=item.edge_type,
        )
        for item in canvas.edges
    ]
    return nodes, configs, edges


def _deterministic_node_id(workflow_id: UUID, source_node_id: UUID, key: str) -> UUID:
    return uuid5(
        NAMESPACE_URL,
        f"canvas-generation:{workflow_id}:{source_node_id}:{key}",
    )


async def resolve_generation_source(
    session: AsyncSession,
    project_id: UUID,
    workflow_id: UUID,
    source_node_id: UUID,
) -> dict[str, Any]:
    canvas = await workflow_service.read_canvas(
        session,
        workflow_id,
        node_offset=0,
        node_limit=500,
        edge_offset=0,
        edge_limit=0,
    )
    if canvas.workflow.project_id != project_id:
        raise ApiError(404, "GENERATION_SOURCE_SCOPE_DENIED", "画布不存在或不属于当前项目")
    source = next((item for item in canvas.nodes if item.id == source_node_id), None)
    if source is None or source.business_ref is None or source.business_projection is None:
        raise ApiError(409, "GENERATION_SOURCE_UNAVAILABLE", "源节点不存在或业务引用已失效")
    projection = source.business_projection
    if projection.target_type not in GENERATION_TARGET_TYPES:
        raise ApiError(409, "GENERATION_TARGET_UNSUPPORTED", "当前节点不是可生成的业务对象")
    if source.business_ref.kind not in GENERATION_REF_KINDS:
        raise ApiError(409, "GENERATION_SOURCE_UNAVAILABLE", "源节点业务引用类型不可生成")
    if projection.version_id is None:
        raise ApiError(
            409,
            "GENERATION_SOURCE_VERSION_MISSING",
            "源对象缺少可用 current version，已阻止生成",
        )
    return {
        "canvas": canvas,
        "source": source,
        "projection": projection,
        "target_type": projection.target_type,
        "target_id": projection.target_id,
        "target_version_id": projection.version_id,
        "ref_kind": source.business_ref.kind,
    }


async def sync_generation_references(
    session: AsyncSession,
    project_id: UUID,
    workflow_id: UUID,
    source_node_id: UUID,
    job_ids: list[UUID],
    *,
    idempotency_key: str,
    base_revision: int | None = None,
) -> WorkflowGenerationReferenceSyncRead:
    await authorize_project(session, project_id, minimum_role="EDITOR")
    resolved = await resolve_generation_source(
        session,
        project_id,
        workflow_id,
        source_node_id,
    )
    canvas = resolved["canvas"]
    source = resolved["source"]
    projection = resolved["projection"]
    if base_revision is not None and base_revision != canvas.workflow.revision:
        raise ApiError(
            409,
            "WORKFLOW_REVISION_CONFLICT",
            "画布版本已更新，请刷新后重试生成引用同步",
            {
                "current_revision": canvas.workflow.revision,
                "base_revision": base_revision,
            },
        )

    requested_job_ids = list(dict.fromkeys(job_ids))
    jobs = list(
        (
            await session.scalars(
                select(MediaGenerationJob)
                .where(
                    MediaGenerationJob.project_id == project_id,
                    MediaGenerationJob.id.in_(requested_job_ids),
                )
                .order_by(MediaGenerationJob.created_at.desc())
            )
        ).all()
    )
    if len(jobs) != len(requested_job_ids):
        raise ApiError(
            404,
            "GENERATION_JOB_SCOPE_DENIED",
            "生成任务不存在、不属于当前项目或与源节点不匹配",
        )
    for job in jobs:
        if job.target_type != projection.target_type or job.target_id != projection.target_id:
            raise ApiError(
                409,
                "GENERATION_JOB_TARGET_MISMATCH",
                "生成任务与画布源节点不在同一业务目标上",
            )

    outputs = list(
        (
            await session.scalars(
                select(MediaGenerationOutput)
                .where(
                    MediaGenerationOutput.project_id == project_id,
                    MediaGenerationOutput.job_id.in_([job.id for job in jobs]),
                )
                .order_by(MediaGenerationOutput.created_at.desc())
            )
        ).all()
    )
    outputs_by_job: dict[UUID, list[MediaGenerationOutput]] = {}
    for output in outputs:
        outputs_by_job.setdefault(output.job_id, []).append(output)

    nodes, configs, edges = _save_lists(canvas)
    existing_node_ids = {node.id for node in nodes}
    existing_configs = {config.node_id: config for config in configs}
    items: list[WorkflowGenerationReferenceRead] = []
    added_nodes: list[WorkflowNodeWrite] = []
    added_configs: list[WorkflowNodeConfigWrite] = []

    def add_node(
        *,
        node_id: UUID,
        node_type_id: str,
        name: str,
        business_ref: BusinessReferenceInput,
        job: MediaGenerationJob,
        output: MediaGenerationOutput | None,
        ref_kind: str,
        ordinal: int,
    ) -> bool:
        media_id = output.media_id if output is not None else None
        item = WorkflowGenerationReferenceRead(
            node_id=node_id,
            reference_kind=cast(Any, ref_kind),
            job_id=job.id,
            task_id=job.production_task_id,
            output_id=output.id if output is not None else None,
            media_id=media_id,
            name=name[:160],
        )
        items.append(item)
        if node_id in existing_node_ids:
            return False
        node = WorkflowNodeWrite(
            id=node_id,
            node_type_id=node_type_id,
            node_type_version=1,
            name=name[:160],
            position={
                "x": source.position.x + source.width + 76,
                "y": source.position.y + ordinal * 188,
            },
            width=260,
            height=176 if ref_kind == "media" else 140,
            z_index=max((item.z_index for item in nodes), default=0) + ordinal + 1,
            parent_node_id=None,
            business_ref=business_ref,
        )
        config = WorkflowNodeConfigWrite(
            node_id=node_id,
            parameters={},
            input_config={},
            output_config={
                "generation_source_node_id": str(source_node_id),
                "generation_job_id": str(job.id),
                "generation_task_id": str(job.production_task_id),
                "generation_output_id": str(output.id) if output is not None else None,
                "generation_target_type": job.target_type,
                "generation_target_id": str(job.target_id),
                "generation_target_version_id": str(job.target_version_id),
            },
            schema_version=1,
        )
        nodes.append(node)
        configs.append(config)
        existing_node_ids.add(node_id)
        existing_configs[node_id] = config
        added_nodes.append(node)
        added_configs.append(config)
        return True

    ordinal = len(
        [
            config
            for config in canvas.node_configs
            if config.output_config.get("generation_source_node_id") == str(source_node_id)
        ]
    )
    for job in jobs:
        task_node_id = _deterministic_node_id(workflow_id, source_node_id, f"task:{job.id}")
        task_name = f"{'图片' if job.media_type == 'IMAGE' else '视频'}任务 · {source.name}"
        task_added = add_node(
            node_id=task_node_id,
            node_type_id="business.task",
            name=task_name,
            business_ref=BusinessReferenceInput(kind="task", id=job.production_task_id),
            job=job,
            output=None,
            ref_kind="task",
            ordinal=ordinal,
        )
        if task_added:
            ordinal += 1
        for index, output in enumerate(outputs_by_job.get(job.id, [])):
            candidate_node_id = _deterministic_node_id(
                workflow_id,
                source_node_id,
                f"output:{output.id}",
            )
            candidate_name = f"{source.name} · {output.media_type.title()} 候选 {index + 1}"
            added = add_node(
                node_id=candidate_node_id,
                node_type_id="business.media",
                name=candidate_name,
                business_ref=BusinessReferenceInput(kind="media", id=output.media_id),
                job=job,
                output=output,
                ref_kind="media",
                ordinal=ordinal,
            )
            if added:
                ordinal += 1

    if not added_nodes:
        return WorkflowGenerationReferenceSyncRead(
            workflow_id=workflow_id,
            workflow_revision=canvas.workflow.revision,
            changed=False,
            idempotent_replay=True,
            items=items,
        )

    digest = sha256(
        f"{workflow_id}:{source_node_id}:{','.join(str(job.id) for job in jobs)}".encode()
    ).hexdigest()[:36]
    save = WorkflowCanvasSave(
        base_revision=canvas.workflow.revision,
        client_sequence=canvas.workflow.last_save_client_sequence + 1,
        idempotency_key=(
            f"generation-refs-{digest}"
            if not idempotency_key
            else f"generation-refs-{sha256(idempotency_key.encode()).hexdigest()[:36]}"
        )[:80],
        viewport=canvas.workflow.viewport,
        nodes=nodes,
        node_configs=configs,
        edges=edges,
    )
    saved = await workflow_service.save_canvas(session, workflow_id, save)
    return WorkflowGenerationReferenceSyncRead(
        workflow_id=saved.workflow_id,
        workflow_revision=saved.revision,
        changed=True,
        idempotent_replay=False,
        items=items,
    )
