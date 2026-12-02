from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
from typing import TYPE_CHECKING, Any, Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.application import workflows as workflow_service
from app.domain import node_registry
from app.infrastructure.database_models import (
    AgentRunContextSnapshot,
    Asset,
    AssetMediaLink,
    MediaAsset,
    ProductionTask,
    Workflow,
    WorkflowNode,
)
from app.infrastructure.media_generation_models import (
    MediaGenerationJob,
    MediaGenerationOutput,
    TargetVideoBinding,
)
from app.infrastructure.production_governance_models import (
    ProductionArtifact,
    ProductionArtifactVersion,
)
from app.infrastructure.production_storyboard_models import (
    Scene,
    SceneVersion,
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardVersion,
)
from app.schemas.workflows import (
    BusinessReferenceInput,
    BusinessRefKind,
    Position,
    Viewport,
    WorkflowCanvasSave,
    WorkflowEdgeWrite,
    WorkflowNodeConfigWrite,
    WorkflowNodeRead,
    WorkflowNodeWrite,
)

if TYPE_CHECKING:
    from app.application.agent_tools import RegisteredTool, ToolContext
    from app.core.config import Settings

MAX_CANVAS_LIST_LIMIT = 50
MAX_CANVAS_EDGES_LIMIT = 100
MAX_NODE_OUTPUT_LIMIT = 50
MAX_OUTPUTS_SCAN = 200
MAX_OUTPUT_SUMMARY = 1_200
MAX_BUSINESS_DETAIL = 2_000


class CanvasGetStateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID | None = None


class CanvasListNodesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    offset: int = Field(default=0, ge=0, le=50_000)
    limit: int = Field(default=20, ge=1, le=MAX_CANVAS_LIST_LIMIT)
    node_type_id: str | None = Field(default=None, min_length=1, max_length=120)
    selected_only: bool = False


class CanvasGetNodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    node_id: UUID


class CanvasGetEdgesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    node_id: UUID | None = None
    offset: int = Field(default=0, ge=0, le=50_000)
    limit: int = Field(default=50, ge=1, le=MAX_CANVAS_EDGES_LIMIT)


class CanvasGetNodeOutputsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    node_id: UUID
    offset: int = Field(default=0, ge=0, le=50_000)
    limit: int = Field(default=20, ge=1, le=MAX_NODE_OUTPUT_LIMIT)


class CanvasCreateReferenceNodeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    ref_kind: BusinessRefKind
    ref_id: UUID
    name: str = Field(min_length=1, max_length=160)
    base_revision: int | None = Field(default=None, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=80)
    position_x: float | None = Field(default=None, ge=-1_000_000, le=1_000_000)
    position_y: float | None = Field(default=None, ge=-1_000_000, le=1_000_000)


class CanvasNodeMoveItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node_id: UUID
    position_x: float = Field(ge=-1_000_000, le=1_000_000)
    position_y: float = Field(ge=-1_000_000, le=1_000_000)


class CanvasMoveNodesInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    base_revision: int = Field(ge=1)
    moves: list[CanvasNodeMoveItem] = Field(min_length=1, max_length=100)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=80)


class CanvasArrangeInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    base_revision: int = Field(ge=1)
    direction: Literal["horizontal", "vertical"] = "horizontal"
    node_ids: list[UUID] | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=80)


def _summarize_node(node: WorkflowNodeRead) -> dict[str, Any]:
    proj = node.business_projection
    return {
        "id": str(node.id),
        "node_type_id": node.node_type_id,
        "name": node.name,
        "position": {"x": node.position.x, "y": node.position.y},
        "width": node.width,
        "height": node.height,
        "business_ref": (
            {
                "kind": node.business_ref.kind,
                "id": str(node.business_ref.id),
                "label": node.business_ref.label,
                "resolved": node.business_ref.resolved,
            }
            if node.business_ref
            else None
        ),
        "business_projection": (
            {
                "target_type": proj.target_type,
                "target_id": str(proj.target_id),
                "name": proj.name,
                "business_type_label": proj.business_type_label,
                "version_label": proj.version_label,
                "version_id": str(proj.version_id) if proj.version_id else None,
                "status": proj.status,
                "thumbnail_url": proj.thumbnail_url,
                "output_count": proj.output_count,
                "episode_label": proj.episode_label,
                "route": proj.route,
            }
            if proj
            else None
        ),
    }


def _bounded_text(value: str | None, limit: int = MAX_BUSINESS_DETAIL) -> str:
    return (value or "")[:limit]


async def _node_business_detail(
    ctx: ToolContext,
    node: WorkflowNodeRead,
) -> dict[str, Any] | None:
    if node.business_ref is None:
        return None
    kind = node.business_ref.kind
    target_id = node.business_ref.id
    if kind == "shot":
        shot = await ctx.session.scalar(
            select(Shot).where(Shot.id == target_id, Shot.project_id == ctx.project_id)
        )
        if shot is None:
            return None
        version = (
            await ctx.session.get(ShotVersion, shot.current_version_id)
            if shot.current_version_id
            else None
        )
        return {
            "kind": "SHOT",
            "id": str(shot.id),
            "name": shot.name,
            "status": shot.status,
            "current_version_id": str(shot.current_version_id) if shot.current_version_id else None,
            "version_no": version.version_no if version is not None else None,
            "shot_size": _bounded_text(version.shot_size if version else None, 200),
            "angle": _bounded_text(version.angle if version else None, 200),
            "movement": _bounded_text(version.movement if version else None),
            "duration_ms": version.duration_ms if version is not None else None,
            "visual_action": _bounded_text(version.visual_action if version else None),
            "dialogue_summary": _bounded_text(version.dialogue_summary if version else None),
            "sound_design": _bounded_text(version.sound_design if version else None),
            "transition": _bounded_text(version.transition if version else None),
            "production_notes": _bounded_text(version.production_notes if version else None),
            "action_source_note": _bounded_text(version.action_source_note if version else None),
        }
    if kind == "storyboard":
        storyboard = await ctx.session.scalar(
            select(Storyboard).where(
                Storyboard.id == target_id,
                Storyboard.project_id == ctx.project_id,
            )
        )
        if storyboard is None:
            return None
        version = (
            await ctx.session.get(StoryboardVersion, storyboard.current_version_id)
            if storyboard.current_version_id
            else None
        )
        return {
            "kind": "STORYBOARD",
            "id": str(storyboard.id),
            "name": storyboard.name,
            "status": storyboard.status,
            "current_version_id": (
                str(storyboard.current_version_id) if storyboard.current_version_id else None
            ),
            "version_no": version.version_no if version is not None else None,
            "title": _bounded_text(version.title if version else None, 240),
            "summary": _bounded_text(version.summary if version else None),
            "aspect_ratio": _bounded_text(version.aspect_ratio if version else None, 30),
            "layout_template": _bounded_text(version.layout_template if version else None, 120),
            "range_start_ms": version.range_start_ms if version is not None else None,
            "range_end_ms": version.range_end_ms if version is not None else None,
        }
    if kind == "scene":
        scene = await ctx.session.scalar(
            select(Scene).where(Scene.id == target_id, Scene.project_id == ctx.project_id)
        )
        if scene is None:
            return None
        version = (
            await ctx.session.get(SceneVersion, scene.current_version_id)
            if scene.current_version_id
            else None
        )
        return {
            "kind": "SCENE",
            "id": str(scene.id),
            "name": scene.name,
            "status": scene.status,
            "current_version_id": str(scene.current_version_id)
            if scene.current_version_id
            else None,
            "version_no": version.version_no if version is not None else None,
            "title": _bounded_text(version.title if version else None, 240),
            "summary": _bounded_text(version.summary if version else None),
            "location_text": _bounded_text(version.location_text if version else None, 500),
            "time_text": _bounded_text(version.time_text if version else None, 240),
        }
    if kind in {"character", "prop"}:
        asset = await ctx.session.scalar(
            select(Asset).where(
                Asset.id == target_id,
                Asset.project_id == ctx.project_id,
                Asset.deleted_at.is_(None),
            )
        )
        if asset is None:
            return None
        return {
            "kind": asset.asset_type.upper(),
            "id": str(asset.id),
            "name": asset.name,
            "status": asset.status,
            "current_version_id": (
                str(asset.current_version_id) if asset.current_version_id else None
            ),
            "summary": _bounded_text(asset.summary),
            "description": _bounded_text(asset.description),
            "role": _bounded_text(asset.role, 200),
            "appearance": _bounded_text(asset.appearance),
        }
    if kind == "media":
        media = await ctx.session.scalar(
            select(MediaAsset).where(
                MediaAsset.id == target_id,
                MediaAsset.project_id == ctx.project_id,
                MediaAsset.deleted_at.is_(None),
            )
        )
        if media is None:
            return None
        return {
            "kind": "MEDIA",
            "id": str(media.id),
            "name": media.display_name,
            "status": media.status,
            "media_kind": media.media_kind,
            "mime_type": media.mime_type,
            "size_bytes": media.size_bytes,
            "sha256": media.sha256,
            "description": _bounded_text(media.description),
        }
    if kind == "task":
        task = await ctx.session.scalar(
            select(ProductionTask).where(
                ProductionTask.id == target_id,
                ProductionTask.project_id == ctx.project_id,
            )
        )
        if task is None:
            return None
        return {
            "kind": "PRODUCTION_TASK",
            "id": str(task.id),
            "title": task.title,
            "task_type": task.task_type,
            "status": task.status,
        }
    return None


async def _require_scoped_workflow(ctx: ToolContext, workflow_id: UUID) -> Workflow:
    from app.application.agent_tools import ToolExecutionError

    workflow = await workflow_service.get_workflow_or_404(ctx.session, workflow_id)
    if workflow.organization_id != ctx.organization_id or workflow.project_id != ctx.project_id:
        raise ToolExecutionError("TOOL_PROJECT_SCOPE_DENIED", "画布不属于当前项目")
    return workflow


def _build_save_lists(
    canvas: Any,
) -> tuple[list[WorkflowNodeWrite], list[WorkflowNodeConfigWrite], list[WorkflowEdgeWrite]]:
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


def _effective_idempotency_key(
    ctx: ToolContext,
    explicit_key: str | None,
    prefix: str,
    fallback_seed: str,
) -> str:
    if explicit_key:
        return explicit_key[:80]
    if ctx.idempotency_key:
        raw = f"{prefix}-{ctx.idempotency_key}"
        return raw[:80]
    digest = sha256(f"{prefix}:{ctx.run_id}:{fallback_seed}".encode()).hexdigest()[:40]
    return f"{prefix}-{digest}"[:80]


async def _canvas_get_state(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = CanvasGetStateInput.model_validate(raw)
    snapshot = await ctx.session.scalar(
        select(AgentRunContextSnapshot).where(
            AgentRunContextSnapshot.run_id == ctx.run_id,
            AgentRunContextSnapshot.project_id == ctx.project_id,
        )
    )
    workflow_id = payload.workflow_id
    if workflow_id is None and snapshot is not None and snapshot.workflow_id is not None:
        workflow_id = snapshot.workflow_id
    if workflow_id is None:
        listing = await workflow_service.list_workflows(ctx.session, ctx.project_id)
        if not listing.items:
            return {
                "workflow": None,
                "selected_node_ids": [],
                "node_total": 0,
                "edge_total": 0,
            }
        workflow_id = listing.items[0].id
    await _require_scoped_workflow(ctx, workflow_id)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        workflow_id,
        node_offset=0,
        node_limit=20,
        edge_offset=0,
        edge_limit=0,
    )
    selected_ids = (
        list(snapshot.selected_node_ids)
        if snapshot is not None and snapshot.workflow_id == workflow_id
        else []
    )
    return {
        "workflow": {
            "id": str(canvas.workflow.id),
            "name": canvas.workflow.name,
            "revision": canvas.workflow.revision,
            "viewport": canvas.workflow.viewport.model_dump(mode="json"),
            "node_total": canvas.node_total,
            "edge_total": canvas.edge_total,
        },
        "selected_node_ids": selected_ids,
        "preview_nodes": [_summarize_node(node) for node in canvas.nodes],
        "has_more_nodes": canvas.node_total > len(canvas.nodes),
    }


async def _canvas_list_nodes(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = CanvasListNodesInput.model_validate(raw)
    await _require_scoped_workflow(ctx, payload.workflow_id)
    selected_filter: set[str] | None = None
    if payload.selected_only:
        snapshot = await ctx.session.scalar(
            select(AgentRunContextSnapshot).where(
                AgentRunContextSnapshot.run_id == ctx.run_id,
                AgentRunContextSnapshot.project_id == ctx.project_id,
            )
        )
        if snapshot is not None and snapshot.workflow_id == payload.workflow_id:
            selected_filter = set(snapshot.selected_node_ids)
        else:
            selected_filter = set()
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0 if (payload.node_type_id or payload.selected_only) else payload.offset,
        node_limit=500 if (payload.node_type_id or payload.selected_only) else payload.limit,
        edge_offset=0,
        edge_limit=0,
    )
    nodes = list(canvas.nodes)
    if payload.node_type_id:
        nodes = [item for item in nodes if item.node_type_id == payload.node_type_id]
    if selected_filter is not None:
        nodes = [item for item in nodes if str(item.id) in selected_filter]
    if payload.node_type_id or payload.selected_only:
        total = len(nodes)
        page = nodes[payload.offset : payload.offset + payload.limit]
    else:
        total = canvas.node_total
        page = nodes
    return {
        "workflow_id": str(canvas.workflow.id),
        "workflow_revision": canvas.workflow.revision,
        "total": total,
        "offset": payload.offset,
        "limit": payload.limit,
        "has_more": (payload.offset + len(page)) < total,
        "items": [_summarize_node(item) for item in page],
    }


async def _canvas_get_node(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasGetNodeInput.model_validate(raw)
    await _require_scoped_workflow(ctx, payload.workflow_id)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    node = next((item for item in canvas.nodes if item.id == payload.node_id), None)
    if node is None:
        raise ToolExecutionError("CANVAS_NODE_NOT_FOUND", "指定节点不属于当前画布或不存在")
    incoming = [
        {
            "id": str(edge.id),
            "source_node_id": str(edge.source_node_id),
            "source_port_id": edge.source_port_id,
            "target_port_id": edge.target_port_id,
            "edge_type": edge.edge_type,
        }
        for edge in canvas.edges
        if edge.target_node_id == payload.node_id
    ][:50]
    outgoing = [
        {
            "id": str(edge.id),
            "target_node_id": str(edge.target_node_id),
            "source_port_id": edge.source_port_id,
            "target_port_id": edge.target_port_id,
            "edge_type": edge.edge_type,
        }
        for edge in canvas.edges
        if edge.source_node_id == payload.node_id
    ][:50]
    return {
        "workflow_id": str(canvas.workflow.id),
        "workflow_revision": canvas.workflow.revision,
        "node": _summarize_node(node),
        "business_detail": await _node_business_detail(ctx, node),
        "incoming_edges": incoming,
        "outgoing_edges": outgoing,
    }


async def _canvas_get_edges(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = CanvasGetEdgesInput.model_validate(raw)
    await _require_scoped_workflow(ctx, payload.workflow_id)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=0,
        edge_offset=0 if payload.node_id else payload.offset,
        edge_limit=10_000 if payload.node_id else payload.limit,
    )
    edges = list(canvas.edges)
    if payload.node_id is not None:
        edges = [
            edge
            for edge in edges
            if edge.source_node_id == payload.node_id or edge.target_node_id == payload.node_id
        ]
        total = len(edges)
        page = edges[payload.offset : payload.offset + payload.limit]
    else:
        total = canvas.edge_total
        page = edges
    return {
        "workflow_id": str(canvas.workflow.id),
        "workflow_revision": canvas.workflow.revision,
        "total": total,
        "offset": payload.offset,
        "limit": payload.limit,
        "has_more": (payload.offset + len(page)) < total,
        "items": [
            {
                "id": str(edge.id),
                "source_node_id": str(edge.source_node_id),
                "source_port_id": edge.source_port_id,
                "target_node_id": str(edge.target_node_id),
                "target_port_id": edge.target_port_id,
                "edge_type": edge.edge_type,
                "data_type": edge.data_type,
            }
            for edge in page
        ],
    }


def _media_output_item(
    media: MediaAsset,
    *,
    source: str,
    version_label: str | None = None,
    version_id: UUID | None = None,
) -> dict[str, Any]:
    return {
        "output_type": "MEDIA",
        "id": str(media.id),
        "name": media.display_name,
        "media_kind": media.media_kind,
        "mime_type": media.mime_type,
        "size_bytes": media.size_bytes,
        "sha256": media.sha256,
        "version_label": version_label,
        "version_id": str(version_id) if version_id else None,
        "summary": media.description[:MAX_OUTPUT_SUMMARY],
        "content_route": f"/api/v1/media/{media.id}/content",
        "source": source,
        "created_at": media.created_at.isoformat(),
    }


async def _media_rows_for_target(
    ctx: ToolContext,
    target_type: str | None,
    target_id: UUID | None,
) -> list[dict[str, Any]]:
    if target_type is None or target_id is None:
        return []
    items: list[dict[str, Any]] = []

    if target_type == "MEDIA":
        media = await ctx.session.scalar(
            select(MediaAsset).where(
                MediaAsset.id == target_id,
                MediaAsset.project_id == ctx.project_id,
                MediaAsset.status == "active",
                MediaAsset.deleted_at.is_(None),
            )
        )
        return [_media_output_item(media, source="MEDIA_REFERENCE")] if media else []

    if target_type == "ASSET":
        linked_rows = (
            await ctx.session.execute(
                select(AssetMediaLink.role, MediaAsset)
                .join(MediaAsset, MediaAsset.id == AssetMediaLink.media_id)
                .where(
                    AssetMediaLink.asset_id == target_id,
                    AssetMediaLink.project_id == ctx.project_id,
                    MediaAsset.project_id == ctx.project_id,
                    MediaAsset.status == "active",
                    MediaAsset.deleted_at.is_(None),
                )
                .order_by(MediaAsset.created_at.desc())
                .limit(MAX_OUTPUTS_SCAN)
            )
        ).all()
        for role, media in linked_rows:
            items.append(_media_output_item(media, source=f"ASSET_MEDIA:{role}"))

    if target_type in {"ASSET", "SHOT", "STORYBOARD", "PRODUCTION_TASK"}:
        job_filters = [
            MediaGenerationJob.project_id == ctx.project_id,
            MediaGenerationOutput.project_id == ctx.project_id,
            MediaAsset.project_id == ctx.project_id,
            MediaAsset.status == "active",
            MediaAsset.deleted_at.is_(None),
        ]
        if target_type == "PRODUCTION_TASK":
            job_filters.append(MediaGenerationJob.production_task_id == target_id)
        else:
            job_filters.extend(
                [
                    MediaGenerationJob.target_type == target_type,
                    MediaGenerationJob.target_id == target_id,
                ]
            )
        output_rows = (
            await ctx.session.execute(
                select(MediaGenerationJob, MediaGenerationOutput, MediaAsset)
                .join(MediaGenerationOutput, MediaGenerationOutput.job_id == MediaGenerationJob.id)
                .join(MediaAsset, MediaAsset.id == MediaGenerationOutput.media_id)
                .where(*job_filters)
                .order_by(MediaGenerationOutput.created_at.desc())
                .limit(MAX_OUTPUTS_SCAN)
            )
        ).all()
        for job, output, media in output_rows:
            item = _media_output_item(
                media,
                source=f"GENERATION_OUTPUT:{output.media_type}",
                version_label=f"v{job.revision}",
                version_id=job.id,
            )
            item.update(
                {
                    "width": output.width,
                    "height": output.height,
                    "duration_ms": output.duration_ms,
                    "fps": output.fps,
                    "audio_enabled": output.audio_enabled,
                }
            )
            items.append(item)

    if target_type in {"SHOT", "STORYBOARD"}:
        binding_rows = (
            await ctx.session.execute(
                select(TargetVideoBinding, MediaAsset)
                .join(MediaAsset, MediaAsset.id == TargetVideoBinding.media_id)
                .where(
                    TargetVideoBinding.project_id == ctx.project_id,
                    TargetVideoBinding.target_type == target_type,
                    TargetVideoBinding.target_id == target_id,
                    TargetVideoBinding.is_active.is_(True),
                    MediaAsset.project_id == ctx.project_id,
                    MediaAsset.status == "active",
                    MediaAsset.deleted_at.is_(None),
                )
                .order_by(TargetVideoBinding.bound_at.desc())
                .limit(MAX_OUTPUTS_SCAN)
            )
        ).all()
        for binding, media in binding_rows:
            items.append(
                _media_output_item(
                    media,
                    source=f"ADOPTED_BINDING:{binding.binding_role}",
                    version_label="已采用视频",
                    version_id=binding.target_version_id,
                )
            )
    return items


async def _artifact_outputs_for_target(
    ctx: ToolContext,
    target_type: str | None,
    target_id: UUID | None,
) -> list[dict[str, Any]]:
    if target_type is None or target_id is None:
        return []
    rows = (
        await ctx.session.execute(
            select(ProductionArtifact, ProductionArtifactVersion)
            .join(
                ProductionArtifactVersion,
                ProductionArtifactVersion.id == ProductionArtifact.current_version_id,
            )
            .where(
                ProductionArtifact.project_id == ctx.project_id,
                ProductionArtifact.target_type == target_type,
                ProductionArtifact.target_id == target_id,
                ProductionArtifact.status != "ARCHIVED",
            )
            .order_by(ProductionArtifact.updated_at.desc())
            .limit(MAX_OUTPUTS_SCAN)
        )
    ).all()
    return [
        {
            "output_type": "ARTIFACT",
            "id": str(version.id),
            "name": artifact.name,
            "artifact_type": artifact.artifact_type,
            "currency_status": artifact.currency_status,
            "status": artifact.status,
            "version_label": f"v{version.version_no}",
            "version_id": str(version.id),
            "summary": version.summary[:MAX_OUTPUT_SUMMARY],
            "content_route": f"/projects/{ctx.project_id}/production-review",
            "source": "ARTIFACT_CURRENT_VERSION",
            "created_at": version.created_at.isoformat(),
        }
        for artifact, version in rows
    ]


async def _canvas_get_node_outputs(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasGetNodeOutputsInput.model_validate(raw)
    await _require_scoped_workflow(ctx, payload.workflow_id)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=0,
    )
    node = next((item for item in canvas.nodes if item.id == payload.node_id), None)
    if node is None:
        raise ToolExecutionError("CANVAS_NODE_NOT_FOUND", "指定节点不属于当前画布或不存在")

    from app.application.agent_business_links import _verify_canvas_node_business_ref

    raw_node = await ctx.session.get(WorkflowNode, payload.node_id)
    if raw_node is None or raw_node.deleted_at is not None:
        raise ToolExecutionError("CANVAS_NODE_NOT_FOUND", "指定节点不属于当前画布或不存在")
    ref_meta = await _verify_canvas_node_business_ref(ctx.session, ctx.project_id, raw_node)
    target_type = ref_meta.get("target_type")
    target_id = raw_node.ref_id
    media_items = await _media_rows_for_target(ctx, target_type, target_id)
    artifact_items = await _artifact_outputs_for_target(ctx, target_type, target_id)

    # Text nodes expose a bounded fragment; the full body stays in canvas config.
    if node.node_type_id == "data.text":
        config = next(
            (item for item in canvas.node_configs if item.node_id == node.id),
            None,
        )
        text = config.text_content if config is not None else ""
        media_items.append(
            {
                "output_type": "TEXT_FRAGMENT",
                "id": str(node.id),
                "name": node.name,
                "version_label": f"r{node.revision}",
                "version_id": None,
                "summary": text[:MAX_OUTPUT_SUMMARY],
                "content_route": (
                    f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}"
                    f"?focusNodeId={node.id}"
                ),
                "source": "NODE_TEXT",
                "created_at": node.updated_at.isoformat(),
            }
        )

    # One media can be both a generation output and an adopted video; prefer the adopted record.
    deduped: dict[tuple[str, str], dict[str, Any]] = {}
    for item in [*media_items, *artifact_items]:
        key = (str(item["output_type"]), str(item["id"]))
        previous = deduped.get(key)
        if previous is None or str(item["source"]).startswith("ADOPTED_BINDING:"):
            deduped[key] = item
    all_items = sorted(
        deduped.values(),
        key=lambda item: (str(item.get("created_at") or ""), str(item["id"])),
        reverse=True,
    )
    page = all_items[payload.offset : payload.offset + payload.limit]
    return {
        "workflow_id": str(canvas.workflow.id),
        "workflow_revision": canvas.workflow.revision,
        "node": _summarize_node(node),
        "total": len(all_items),
        "offset": payload.offset,
        "limit": payload.limit,
        "has_more": (payload.offset + len(page)) < len(all_items),
        "items": page,
        "output_policy": {
            "read_only": True,
            "max_fragment_chars": MAX_OUTPUT_SUMMARY,
            "content_route_only": True,
            "full_business_body_omitted": True,
        },
    }


async def _canvas_create_reference_node(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasCreateReferenceNodeInput.model_validate(raw)
    workflow = await _require_scoped_workflow(ctx, payload.workflow_id)
    node_type_id = f"business.{payload.ref_kind}"
    definition = node_registry.get_node_definition(node_type_id)
    if definition is None:
        raise ToolExecutionError("TOOL_NODE_TYPE_INVALID", "业务引用节点类型不存在")

    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    idem_key = _effective_idempotency_key(
        ctx,
        payload.idempotency_key,
        "agent-node",
        f"{payload.workflow_id}:{payload.ref_kind}:{payload.ref_id}:{payload.name}",
    )
    deterministic_node_id = (
        uuid5(NAMESPACE_URL, f"canvas-ref:{payload.workflow_id}:{idem_key}")
        if (payload.idempotency_key or ctx.idempotency_key)
        else uuid4()
    )
    # Idempotent replay if deterministic node already exists on this canvas
    existing_node = next((item for item in canvas.nodes if item.id == deterministic_node_id), None)
    if existing_node is not None:
        return {
            "workflow_id": str(workflow.id),
            "workflow_revision": workflow.revision,
            "node_id": str(existing_node.id),
            "locate_node_id": str(existing_node.id),
            "idempotent_replay": True,
            "_business_links": [
                {
                    "target_type": "CANVAS_NODE",
                    "target_id": str(existing_node.id),
                    "action": "CREATED",
                    "label": existing_node.name,
                    "route": (
                        f"/projects/{ctx.project_id}/workflows/{workflow.id}"
                        f"?focusNodeId={existing_node.id}"
                    ),
                }
            ],
        }

    existing_reference = next(
        (
            item
            for item in canvas.nodes
            if item.business_ref is not None
            and item.business_ref.kind == payload.ref_kind
            and item.business_ref.id == payload.ref_id
        ),
        None,
    )
    if existing_reference is not None:
        return {
            "workflow_id": str(workflow.id),
            "workflow_revision": workflow.revision,
            "node_id": str(existing_reference.id),
            "locate_node_id": str(existing_reference.id),
            "ref_kind": payload.ref_kind,
            "ref_id": str(payload.ref_id),
            "name": existing_reference.name,
            "idempotent_replay": True,
            "existing_business_reference": True,
            "_business_links": [
                {
                    "target_type": "CANVAS_NODE",
                    "target_id": str(existing_reference.id),
                    "action": "REFERENCED",
                    "label": existing_reference.name,
                    "route": (
                        f"/projects/{ctx.project_id}/workflows/{workflow.id}"
                        f"?focusNodeId={existing_reference.id}"
                    ),
                }
            ],
        }

    base_revision = (
        payload.base_revision if payload.base_revision is not None else canvas.workflow.revision
    )
    if base_revision != canvas.workflow.revision:
        raise ToolExecutionError(
            "WORKFLOW_REVISION_CONFLICT",
            f"画布版本已更新（当前 r{canvas.workflow.revision}，请求基线 r{base_revision}），"
            "请刷新画布后重试。",
        )

    position_x = payload.position_x
    position_y = payload.position_y
    if position_x is None:
        position_x = max((item.position.x + item.width for item in canvas.nodes), default=40) + 80
    if position_y is None:
        position_y = 80

    nodes, configs, edges = _build_save_lists(canvas)
    nodes.append(
        WorkflowNodeWrite(
            id=deterministic_node_id,
            node_type_id=node_type_id,
            node_type_version=definition.version,
            name=payload.name,
            position=Position(x=position_x, y=position_y),
            business_ref=BusinessReferenceInput(kind=payload.ref_kind, id=payload.ref_id),
        )
    )
    configs.append(
        WorkflowNodeConfigWrite(
            node_id=deterministic_node_id,
            parameters=definition.default_parameters,
            schema_version=1,
        )
    )
    saved = await workflow_service.save_canvas(
        ctx.session,
        payload.workflow_id,
        WorkflowCanvasSave(
            base_revision=base_revision,
            client_sequence=canvas.workflow.last_save_client_sequence + 1,
            idempotency_key=idem_key,
            viewport=Viewport.model_validate(canvas.workflow.viewport),
            nodes=nodes,
            node_configs=configs,
            edges=edges,
        ),
    )
    return {
        "workflow_id": str(saved.workflow_id),
        "workflow_revision": saved.revision,
        "node_id": str(deterministic_node_id),
        "locate_node_id": str(deterministic_node_id),
        "ref_kind": payload.ref_kind,
        "ref_id": str(payload.ref_id),
        "name": payload.name,
        "idempotent_replay": False,
        "existing_business_reference": False,
        "_business_links": [
            {
                "target_type": "CANVAS_NODE",
                "target_id": str(deterministic_node_id),
                "action": "CREATED",
                "label": payload.name,
                "route": (
                    f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}"
                    f"?focusNodeId={deterministic_node_id}"
                ),
            }
        ],
    }


async def _canvas_move_nodes(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasMoveNodesInput.model_validate(raw)
    await _require_scoped_workflow(ctx, payload.workflow_id)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    nodes, configs, edges = _build_save_lists(canvas)
    move_map = {item.node_id: item for item in payload.moves}
    existing_ids = {item.id for item in nodes}
    missing = [str(node_id) for node_id in move_map if node_id not in existing_ids]
    if missing:
        raise ToolExecutionError(
            "CANVAS_NODE_NOT_FOUND",
            f"以下节点不属于当前画布：{', '.join(missing[:5])}",
        )
    updated_nodes: list[WorkflowNodeWrite] = []
    for node in nodes:
        move = move_map.get(node.id)
        if move is not None:
            updated_nodes.append(
                node.model_copy(update={"position": Position(x=move.position_x, y=move.position_y)})
            )
        else:
            updated_nodes.append(node)

    idem_key = _effective_idempotency_key(
        ctx,
        payload.idempotency_key,
        "agent-move",
        f"{payload.workflow_id}:{payload.base_revision}:{len(payload.moves)}",
    )
    saved = await workflow_service.save_canvas(
        ctx.session,
        payload.workflow_id,
        WorkflowCanvasSave(
            base_revision=payload.base_revision,
            client_sequence=canvas.workflow.last_save_client_sequence + 1,
            idempotency_key=idem_key,
            viewport=Viewport.model_validate(canvas.workflow.viewport),
            nodes=updated_nodes,
            node_configs=configs,
            edges=edges,
        ),
    )
    first_node_id = payload.moves[0].node_id
    return {
        "workflow_id": str(saved.workflow_id),
        "workflow_revision": saved.revision,
        "moved_node_ids": [str(item.node_id) for item in payload.moves],
        "locate_node_id": str(first_node_id),
        "_business_links": [
            {
                "target_type": "CANVAS",
                "target_id": str(saved.workflow_id),
                "action": "UPDATED",
                "label": f"{canvas.workflow.name} · 移动 {len(payload.moves)} 个节点",
                "route": (
                    f"/projects/{ctx.project_id}/workflows/{saved.workflow_id}"
                    f"?focusNodeId={first_node_id}"
                ),
            }
        ],
    }


async def _canvas_arrange_canvas(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasArrangeInput.model_validate(raw)
    await _require_scoped_workflow(ctx, payload.workflow_id)
    canvas = await workflow_service.read_canvas(
        ctx.session,
        payload.workflow_id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    nodes, configs, edges = _build_save_lists(canvas)
    target_ids = set(payload.node_ids) if payload.node_ids else {item.id for item in nodes}
    existing_ids = {item.id for item in nodes}
    if payload.node_ids:
        missing = [str(nid) for nid in target_ids if nid not in existing_ids]
        if missing:
            raise ToolExecutionError(
                "CANVAS_NODE_NOT_FOUND",
                f"以下节点不属于当前画布：{', '.join(missing[:5])}",
            )

    # Topological layering for target nodes
    indegree: dict[UUID, int] = {nid: 0 for nid in target_ids}
    outgoing: dict[UUID, list[UUID]] = defaultdict(list)
    for edge in edges:
        if edge.source_node_id in target_ids and edge.target_node_id in target_ids:
            outgoing[edge.source_node_id].append(edge.target_node_id)
            indegree[edge.target_node_id] += 1

    layers: dict[int, list[UUID]] = defaultdict(list)
    level: dict[UUID, int] = {}
    queue = [nid for nid, deg in indegree.items() if deg == 0]
    queue.sort(key=str)
    for nid in queue:
        level[nid] = 0
    idx = 0
    while idx < len(queue):
        cur = queue[idx]
        idx += 1
        for nxt in outgoing.get(cur, []):
            level[nxt] = max(level.get(nxt, 0), level[cur] + 1)
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    for nid in sorted(target_ids, key=str):
        layers[level.get(nid, 0)].append(nid)

    new_positions: dict[UUID, tuple[float, float]] = {}
    col_gap = 340.0
    row_gap = 210.0
    for layer_idx in sorted(layers):
        layer_nodes = layers[layer_idx]
        for row_idx, nid in enumerate(layer_nodes):
            if payload.direction == "horizontal":
                new_positions[nid] = (80.0 + layer_idx * col_gap, 80.0 + row_idx * row_gap)
            else:
                new_positions[nid] = (80.0 + row_idx * col_gap, 80.0 + layer_idx * row_gap)

    updated_nodes = [
        node.model_copy(
            update={"position": Position(x=new_positions[node.id][0], y=new_positions[node.id][1])}
        )
        if node.id in new_positions
        else node
        for node in nodes
    ]
    idem_key = _effective_idempotency_key(
        ctx,
        payload.idempotency_key,
        "agent-arrange",
        f"{payload.workflow_id}:{payload.base_revision}:{payload.direction}",
    )
    saved = await workflow_service.save_canvas(
        ctx.session,
        payload.workflow_id,
        WorkflowCanvasSave(
            base_revision=payload.base_revision,
            client_sequence=canvas.workflow.last_save_client_sequence + 1,
            idempotency_key=idem_key,
            viewport=Viewport.model_validate(canvas.workflow.viewport),
            nodes=updated_nodes,
            node_configs=configs,
            edges=edges,
        ),
    )
    return {
        "workflow_id": str(saved.workflow_id),
        "workflow_revision": saved.revision,
        "arranged_count": len(new_positions),
        "direction": payload.direction,
        "_business_links": [
            {
                "target_type": "CANVAS",
                "target_id": str(saved.workflow_id),
                "action": "UPDATED",
                "label": f"{canvas.workflow.name} · 自动整理 {len(new_positions)} 个节点",
                "route": f"/projects/{ctx.project_id}/workflows/{saved.workflow_id}",
            }
        ],
    }


def register_canvas_tools(tools: dict[str, RegisteredTool], settings: Settings) -> None:
    from app.application.agent_tools import RegisteredTool, _manifest

    _ = settings
    tools.update(
        {
            "canvas.get_state": RegisteredTool(
                _manifest(
                    "canvas.get_state",
                    "读取画布状态摘要",
                    "读取当前画布名称、修订版本、节点与连线计数及当前选区摘要。",
                    "read",
                    CanvasGetStateInput,
                    required_scopes=["workflow:read"],
                ),
                CanvasGetStateInput,
                _canvas_get_state,
            ),
            "canvas.list_nodes": RegisteredTool(
                _manifest(
                    "canvas.list_nodes",
                    "分页列出画布节点",
                    "分页列出当前画布节点及只读业务投影摘要，避免全量拉取大图。",
                    "read",
                    CanvasListNodesInput,
                    required_scopes=["workflow:read"],
                ),
                CanvasListNodesInput,
                _canvas_list_nodes,
            ),
            "canvas.get_node": RegisteredTool(
                _manifest(
                    "canvas.get_node",
                    "读取画布单个节点",
                    "读取指定画布节点的只读业务投影、版本状态和局部连线。",
                    "read",
                    CanvasGetNodeInput,
                    required_scopes=["workflow:read"],
                ),
                CanvasGetNodeInput,
                _canvas_get_node,
            ),
            "canvas.get_edges": RegisteredTool(
                _manifest(
                    "canvas.get_edges",
                    "分页列出画布连线",
                    "分页读取当前画布连线，支持按单个节点过滤局部关系。",
                    "read",
                    CanvasGetEdgesInput,
                    required_scopes=["workflow:read"],
                ),
                CanvasGetEdgesInput,
                _canvas_get_edges,
            ),
            "canvas.get_node_outputs": RegisteredTool(
                _manifest(
                    "canvas.get_node_outputs",
                    "读取画布节点业务输出",
                    "只读分页读取节点关联的媒体、产物和受控文本片段，不返回完整业务正文。",
                    "read",
                    CanvasGetNodeOutputsInput,
                    required_scopes=["workflow:read"],
                ),
                CanvasGetNodeOutputsInput,
                _canvas_get_node_outputs,
            ),
            "canvas.create_reference_node": RegisteredTool(
                _manifest(
                    "canvas.create_reference_node",
                    "创建画布引用节点",
                    "经 Workflow Use Case 在当前画布创建真实业务引用节点（需审批与版本校验）。",
                    "write",
                    CanvasCreateReferenceNodeInput,
                    required_scopes=["workflow:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                CanvasCreateReferenceNodeInput,
                _canvas_create_reference_node,
            ),
            "canvas.move_nodes": RegisteredTool(
                _manifest(
                    "canvas.move_nodes",
                    "移动画布节点",
                    "经 Workflow Use Case 移动画布节点位置，校验 base_revision 与项目边界。",
                    "write",
                    CanvasMoveNodesInput,
                    required_scopes=["workflow:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                CanvasMoveNodesInput,
                _canvas_move_nodes,
            ),
            "canvas.arrange_canvas": RegisteredTool(
                _manifest(
                    "canvas.arrange_canvas",
                    "自动整理画布布局",
                    "经 Workflow Use Case 按拓扑层级整理画布节点布局，校验 base_revision。",
                    "write",
                    CanvasArrangeInput,
                    required_scopes=["workflow:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                CanvasArrangeInput,
                _canvas_arrange_canvas,
            ),
        }
    )
