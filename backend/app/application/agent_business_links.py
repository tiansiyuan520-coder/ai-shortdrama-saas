from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.agent_tools import ToolBusinessLink
from app.application.common import get_project_or_404
from app.application.version_governance import resolve_version_target
from app.core.errors import ApiError
from app.infrastructure.asset_models import AssetVersion
from app.infrastructure.database_models import (
    AgentDefinitionVersion,
    AgentInvocationBusinessLink,
    AgentRun,
    AgentRunContextSnapshot,
    AgentSession,
    AgentSessionContext,
    Asset,
    Episode,
    MediaAsset,
    ProductionTask,
    Project,
    Script,
    Workflow,
    WorkflowNode,
)
from app.infrastructure.production_governance_models import ProductionArtifact, Prompt
from app.infrastructure.production_storyboard_models import (
    Scene,
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardVersion,
)
from app.schemas.agent import (
    AgentBusinessLinkRead,
    AgentContextRead,
    AgentContextSelection,
    AgentRunCanvasContextInput,
    AgentRunContextSnapshotRead,
)

SESSION_CONTEXT_TYPES = frozenset(
    {
        "SCRIPT",
        "EPISODE",
        "SCENE",
        "SHOT",
        "STORYBOARD",
        "ASSET",
        "PROMPT",
        "ARTIFACT",
        "PRODUCTION_TASK",
        "MEDIA",
        "CANVAS",
        "CANVAS_NODE",
    }
)

BUSINESS_LINK_TYPES = SESSION_CONTEXT_TYPES | frozenset(
    {
        "VERSION_LOCK",
        "REVIEW_DECISION",
        "MOTION_PANEL",
        "MOTION_SEQUENCE",
        "ANIME_DESIGN",
        "ANIME_MODEL_SHEET",
        "ANIME_STYLE_BIBLE",
        "CANVAS",
        "CANVAS_NODE",
        "STORY_BIBLE_VERSION",
        "CHARACTER_BIBLE_VERSION",
        "CHARACTER_RELATIONSHIP_VERSION",
        "EPISODE_OUTLINE_VERSION",
        "SCRIPT_PARSE_DRAFT",
        "CONTINUITY_SCAN_DRAFT",
        "STRUCTURED_SCRIPT_VERSION",
        "CONTINUITY_ISSUE",
    }
)

VERSION_TARGET_FOR_CONTEXT = {
    "ASSET": "ASSET_VERSION",
    "SCENE": "SCENE_VERSION",
    "SHOT": "SHOT_VERSION",
    "STORYBOARD": "STORYBOARD_VERSION",
    "PROMPT": "PROMPT_VERSION",
    "ARTIFACT": "PRODUCTION_ARTIFACT_VERSION",
}


@dataclass(frozen=True)
class ResolvedContext:
    target_type: str
    target_id: UUID
    target_version_id: UUID | None
    role: str
    ordinal: int
    label: str
    route: str


async def _resolve_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
) -> tuple[str, str]:
    await get_project_or_404(session, project_id)
    if target_type == "SCRIPT":
        row = await session.scalar(
            select(Script).where(
                Script.id == target_id,
                Script.project_id == project_id,
                Script.deleted_at.is_(None),
            )
        )
        if row is None:
            raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "剧本上下文不存在")
        return row.title, f"/projects/{project_id}/scripts"
    if target_type == "EPISODE":
        row = await session.scalar(
            select(Episode).where(
                Episode.id == target_id,
                Episode.project_id == project_id,
                Episode.deleted_at.is_(None),
            )
        )
        if row is None:
            raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "分集上下文不存在")
        return (
            f"EP{row.episode_no:02d} {row.title}",
            f"/projects/{project_id}/episodes?episodeId={row.id}",
        )
    if target_type == "ASSET":
        row = await session.scalar(
            select(Asset).where(
                Asset.id == target_id,
                Asset.project_id == project_id,
                Asset.deleted_at.is_(None),
            )
        )
        if row is None:
            raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "资产上下文不存在")
        return row.name, f"/projects/{project_id}/assets/{row.id}"
    if target_type == "MEDIA":
        row = await session.scalar(
            select(MediaAsset).where(
                MediaAsset.id == target_id,
                MediaAsset.project_id == project_id,
                MediaAsset.status == "active",
                MediaAsset.deleted_at.is_(None),
            )
        )
        if row is None:
            raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "项目素材上下文不存在")
        return row.display_name, f"/projects/{project_id}/media"
    if target_type == "CANVAS":
        workflow = await session.scalar(
            select(Workflow).where(
                Workflow.id == target_id,
                Workflow.project_id == project_id,
                Workflow.deleted_at.is_(None),
            )
        )
        if workflow is None:
            raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "画布上下文不存在或不属于当前项目")
        return workflow.name, f"/projects/{project_id}/workflows/{workflow.id}"
    if target_type == "CANVAS_NODE":
        node = await session.scalar(
            select(WorkflowNode)
            .join(Workflow, Workflow.id == WorkflowNode.workflow_id)
            .where(
                WorkflowNode.id == target_id,
                WorkflowNode.project_id == project_id,
                WorkflowNode.deleted_at.is_(None),
                Workflow.project_id == project_id,
                Workflow.deleted_at.is_(None),
            )
        )
        if node is None:
            raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "画布节点上下文不存在或不属于当前项目")
        await _verify_canvas_node_business_ref(session, project_id, node)
        return (
            node.name,
            f"/projects/{project_id}/workflows/{node.workflow_id}?focusNodeId={node.id}",
        )
    model: Any
    if target_type == "SCENE":
        model = Scene
    elif target_type == "SHOT":
        model = Shot
    elif target_type == "STORYBOARD":
        model = Storyboard
    elif target_type == "PROMPT":
        model = Prompt
    elif target_type == "ARTIFACT":
        model = ProductionArtifact
    elif target_type == "PRODUCTION_TASK":
        model = ProductionTask
    else:
        raise ApiError(400, "AGENT_CONTEXT_TYPE_INVALID", "不支持的创作上下文类型")
    row = await session.scalar(
        select(model).where(
            model.id == target_id,
            model.project_id == project_id,
        )
    )
    if row is None:
        raise ApiError(404, "AGENT_CONTEXT_NOT_FOUND", "创作上下文不存在或无权访问")
    if target_type in {"SCENE", "SHOT", "STORYBOARD"}:
        route = f"/projects/{project_id}/storyboard"
        return row.name, route
    if target_type == "PROMPT":
        return row.name, f"/projects/{project_id}/production-review"
    if target_type == "ARTIFACT":
        return row.name, f"/projects/{project_id}/production-review"
    return row.title, f"/projects/{project_id}/tasks?taskId={row.id}"


async def resolve_context_selection(
    session: AsyncSession,
    project_id: UUID,
    selection: AgentContextSelection,
    *,
    ordinal: int,
) -> ResolvedContext:
    target_type = selection.target_type.upper()
    if target_type not in SESSION_CONTEXT_TYPES:
        raise ApiError(400, "AGENT_CONTEXT_TYPE_INVALID", "不支持的创作上下文类型")
    label, route = await _resolve_target(session, project_id, target_type, selection.target_id)
    version_type = VERSION_TARGET_FOR_CONTEXT.get(target_type)
    version_id = selection.target_version_id
    if version_id is not None:
        if version_type is None:
            raise ApiError(
                400,
                "AGENT_CONTEXT_VERSION_INVALID",
                "该上下文类型不接受版本 ID",
            )
        _, stable_id, _, _ = await resolve_version_target(
            session, project_id, version_type, version_id
        )
        if stable_id != selection.target_id:
            raise ApiError(
                400,
                "AGENT_CONTEXT_VERSION_MISMATCH",
                "上下文版本不属于指定稳定对象",
            )
    elif version_type is not None:
        model: Any = {
            "ASSET": Asset,
            "SCENE": Scene,
            "SHOT": Shot,
            "STORYBOARD": Storyboard,
            "PROMPT": Prompt,
            "ARTIFACT": ProductionArtifact,
        }[target_type]
        row = await session.get(model, selection.target_id)
        version_id = row.current_version_id if row is not None else None
    return ResolvedContext(
        target_type=target_type,
        target_id=selection.target_id,
        target_version_id=version_id,
        role=selection.role,
        ordinal=ordinal,
        label=label[:240],
        route=route[:500],
    )


async def persist_session_contexts(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    session_id: UUID,
    selections: list[AgentContextSelection],
) -> list[AgentSessionContext]:
    rows: list[AgentSessionContext] = []
    seen: set[tuple[str, UUID, str]] = set()
    for ordinal, selection in enumerate(selections):
        resolved = await resolve_context_selection(session, project_id, selection, ordinal=ordinal)
        key = (resolved.target_type, resolved.target_id, resolved.role)
        if key in seen:
            raise ApiError(422, "AGENT_CONTEXT_DUPLICATE", "创作上下文标签不能重复")
        seen.add(key)
        row = AgentSessionContext(
            organization_id=organization_id,
            project_id=project_id,
            session_id=session_id,
            target_type=resolved.target_type,
            target_id=resolved.target_id,
            target_version_id=resolved.target_version_id,
            role=resolved.role,
            ordinal=resolved.ordinal,
            label=resolved.label,
            route=resolved.route,
        )
        session.add(row)
        rows.append(row)
    await session.flush()
    return rows


async def list_session_contexts(
    session: AsyncSession,
    session_id: UUID,
) -> list[AgentContextRead]:
    rows = list(
        (
            await session.scalars(
                select(AgentSessionContext)
                .where(AgentSessionContext.session_id == session_id)
                .order_by(AgentSessionContext.ordinal)
            )
        ).all()
    )
    return [
        AgentContextRead(
            target_type=row.target_type,
            target_id=row.target_id,
            target_version_id=row.target_version_id,
            role=row.role,
            ordinal=row.ordinal,
            label=row.label,
            route=row.route,
        )
        for row in rows
    ]


async def persist_business_links(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    run_id: UUID,
    invocation_id: UUID,
    links: tuple[ToolBusinessLink, ...],
) -> list[AgentInvocationBusinessLink]:
    rows: list[AgentInvocationBusinessLink] = []
    for link in links:
        if link.target_type not in BUSINESS_LINK_TYPES:
            continue
        if link.action not in {"CREATED", "UPDATED", "REFERENCED"}:
            continue
        existing = await session.scalar(
            select(AgentInvocationBusinessLink.id).where(
                AgentInvocationBusinessLink.invocation_id == invocation_id,
                AgentInvocationBusinessLink.target_type == link.target_type,
                AgentInvocationBusinessLink.target_id == link.target_id,
                AgentInvocationBusinessLink.target_version_id == link.target_version_id,
                AgentInvocationBusinessLink.action == link.action,
            )
        )
        if existing is not None:
            continue
        row = AgentInvocationBusinessLink(
            organization_id=organization_id,
            project_id=project_id,
            run_id=run_id,
            invocation_id=invocation_id,
            target_type=link.target_type,
            target_id=link.target_id,
            target_version_id=link.target_version_id,
            action=link.action,
            label=link.label,
            route=link.route,
        )
        session.add(row)
        rows.append(row)
    await session.flush()
    return rows


async def list_run_business_links(
    session: AsyncSession,
    run_id: UUID,
    project_id: UUID,
) -> list[AgentBusinessLinkRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(AgentInvocationBusinessLink)
                .where(
                    AgentInvocationBusinessLink.run_id == run_id,
                    AgentInvocationBusinessLink.project_id == project_id,
                )
                .order_by(AgentInvocationBusinessLink.created_at, AgentInvocationBusinessLink.id)
            )
        ).all()
    )
    return [AgentBusinessLinkRead.model_validate(row) for row in rows]


_REF_KIND_TO_CONTEXT_TYPE: dict[str, str] = {
    "project": "PROJECT",
    "script": "SCRIPT",
    "episode": "EPISODE",
    "character": "ASSET",
    "scene": "ASSET",
    "prop": "ASSET",
    "shot": "SHOT",
    "storyboard": "STORYBOARD",
    "media": "MEDIA",
    "task": "PRODUCTION_TASK",
}

_REF_KIND_TO_BUSINESS_LABEL: dict[str, str] = {
    "project": "项目",
    "script": "剧本",
    "episode": "分集",
    "character": "角色",
    "scene": "场景",
    "prop": "道具",
    "shot": "镜头",
    "storyboard": "分镜",
    "media": "素材",
    "task": "制作任务",
}


async def _verify_canvas_node_business_ref(
    session: AsyncSession,
    project_id: UUID,
    node: WorkflowNode,
) -> dict[str, Any]:
    """Verify a canvas node's business reference belongs to project_id and return ref metadata."""
    ref_summary: dict[str, Any] = {
        "node_id": str(node.id),
        "workflow_id": str(node.workflow_id),
        "node_type_id": node.node_type_id,
        "name": node.name,
        "node_revision": node.node_revision,
        "ref_kind": node.ref_type,
        "ref_id": str(node.ref_id) if node.ref_id else None,
        "target_type": _REF_KIND_TO_CONTEXT_TYPE.get(node.ref_type or "", None),
        "business_type_label": _REF_KIND_TO_BUSINESS_LABEL.get(node.ref_type or "", None),
        "target_version_id": None,
        "version_label": None,
        "business_status": None,
    }
    if node.ref_type is None or node.ref_id is None:
        return ref_summary
    kind = node.ref_type
    ref_id = node.ref_id
    if kind == "project":
        proj = await session.scalar(
            select(Project).where(
                Project.id == ref_id,
                Project.id == project_id,
                Project.deleted_at.is_(None),
            )
        )
        if proj is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的项目不属于当前项目")
        ref_summary["business_status"] = proj.status
        return ref_summary
    if kind == "script":
        script = await session.scalar(
            select(Script).where(
                Script.id == ref_id,
                Script.project_id == project_id,
                Script.deleted_at.is_(None),
            )
        )
        if script is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的剧本不属于当前项目")
        ref_summary["version_label"] = f"r{script.current_revision}"
        ref_summary["business_status"] = script.status
        return ref_summary
    if kind == "episode":
        ep = await session.scalar(
            select(Episode).where(
                Episode.id == ref_id,
                Episode.project_id == project_id,
                Episode.deleted_at.is_(None),
            )
        )
        if ep is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的分集不属于当前项目")
        ref_summary["version_label"] = f"EP{ep.episode_no:02d}"
        ref_summary["business_status"] = ep.status
        return ref_summary
    if kind in {"character", "scene", "prop"}:
        asset = await session.scalar(
            select(Asset).where(
                Asset.id == ref_id,
                Asset.project_id == project_id,
                Asset.deleted_at.is_(None),
            )
        )
        if asset is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的资产不属于当前项目")
        ref_summary["business_status"] = asset.status
        if asset.current_version_id is not None:
            ver = await session.get(AssetVersion, asset.current_version_id)
            ref_summary["target_version_id"] = str(asset.current_version_id)
            if ver is not None:
                ref_summary["version_label"] = f"v{ver.version_no}"
        return ref_summary
    if kind == "shot":
        shot = await session.scalar(
            select(Shot).where(Shot.id == ref_id, Shot.project_id == project_id)
        )
        if shot is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的镜头不属于当前项目")
        ref_summary["business_status"] = shot.status
        if shot.current_version_id is not None:
            ver = await session.get(ShotVersion, shot.current_version_id)
            ref_summary["target_version_id"] = str(shot.current_version_id)
            ref_summary["version_label"] = (
                f"v{ver.version_no}" if ver is not None else f"r{shot.revision}"
            )
        else:
            ref_summary["version_label"] = f"r{shot.revision}"
        return ref_summary
    if kind == "storyboard":
        sb = await session.scalar(
            select(Storyboard).where(
                Storyboard.id == ref_id,
                Storyboard.project_id == project_id,
            )
        )
        if sb is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的分镜不属于当前项目")
        ref_summary["business_status"] = sb.status
        if sb.current_version_id is not None:
            ver = await session.get(StoryboardVersion, sb.current_version_id)
            ref_summary["target_version_id"] = str(sb.current_version_id)
            ref_summary["version_label"] = (
                f"v{ver.version_no}" if ver is not None else f"r{sb.revision}"
            )
        else:
            ref_summary["version_label"] = f"r{sb.revision}"
        return ref_summary
    if kind == "media":
        media = await session.scalar(
            select(MediaAsset).where(
                MediaAsset.id == ref_id,
                MediaAsset.project_id == project_id,
                MediaAsset.deleted_at.is_(None),
            )
        )
        if media is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的素材不属于当前项目")
        ref_summary["business_status"] = media.status
        return ref_summary
    if kind == "task":
        task = await session.scalar(
            select(ProductionTask).where(
                ProductionTask.id == ref_id,
                ProductionTask.project_id == project_id,
            )
        )
        if task is None:
            raise ApiError(403, "CANVAS_NODE_REF_SCOPE_DENIED", "节点引用的任务不属于当前项目")
        ref_summary["business_status"] = task.status
        return ref_summary
    return ref_summary


async def persist_run_context_snapshot(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    session_id: UUID,
    run_id: UUID,
    canvas_context: AgentRunCanvasContextInput,
) -> AgentRunContextSnapshotRead:
    project = await get_project_or_404(session, project_id)
    workflow: Workflow | None = None
    if canvas_context.workflow_id is not None:
        workflow = await session.scalar(
            select(Workflow).where(
                Workflow.id == canvas_context.workflow_id,
                Workflow.project_id == project_id,
                Workflow.deleted_at.is_(None),
            )
        )
        if workflow is None:
            raise ApiError(
                404,
                "CANVAS_CONTEXT_NOT_FOUND",
                "指定画布不存在或不属于当前项目",
            )
    episode: Episode | None = None
    if canvas_context.episode_id is not None:
        episode = await session.scalar(
            select(Episode).where(
                Episode.id == canvas_context.episode_id,
                Episode.project_id == project_id,
                Episode.deleted_at.is_(None),
            )
        )
        if episode is None:
            raise ApiError(
                404,
                "EPISODE_CONTEXT_NOT_FOUND",
                "指定分集不存在或不属于当前项目",
            )

    selected_node_ids_str: list[str] = []
    selected_node_refs: list[dict[str, Any]] = []
    seen_nodes: set[UUID] = set()
    if canvas_context.selected_node_ids:
        if workflow is None:
            raise ApiError(
                400,
                "CANVAS_CONTEXT_WORKFLOW_REQUIRED",
                "传入选中画布节点时必须同时指定所属画布 ID",
            )
        for node_id in canvas_context.selected_node_ids:
            if node_id in seen_nodes:
                continue
            seen_nodes.add(node_id)
            node = await session.scalar(
                select(WorkflowNode).where(
                    WorkflowNode.id == node_id,
                    WorkflowNode.deleted_at.is_(None),
                )
            )
            if node is None or node.project_id != project_id:
                raise ApiError(
                    404,
                    "CANVAS_NODE_CONTEXT_NOT_FOUND",
                    "选中画布节点不存在或不属于当前项目",
                )
            if node.workflow_id != workflow.id:
                raise ApiError(
                    400,
                    "CANVAS_NODE_WORKFLOW_MISMATCH",
                    "选中画布节点不属于当前指定画布",
                )
            ref_meta = await _verify_canvas_node_business_ref(session, project_id, node)
            selected_node_ids_str.append(str(node.id))
            selected_node_refs.append(ref_meta)

    explicit_resolved: list[dict[str, Any]] = []
    for ordinal, selection in enumerate(canvas_context.explicit_contexts):
        resolved = await resolve_context_selection(session, project_id, selection, ordinal=ordinal)
        reference_canvas: Workflow | None = None
        if resolved.target_type == "CANVAS":
            reference_canvas = await session.get(Workflow, resolved.target_id)
        elif resolved.target_type == "CANVAS_NODE":
            reference_node = await session.get(WorkflowNode, resolved.target_id)
            if reference_node is not None:
                reference_canvas = await session.get(Workflow, reference_node.workflow_id)
        explicit_resolved.append(
            {
                "target_type": resolved.target_type,
                "target_id": str(resolved.target_id),
                "target_version_id": (
                    str(resolved.target_version_id) if resolved.target_version_id else None
                ),
                "role": resolved.role,
                "ordinal": resolved.ordinal,
                "label": resolved.label,
                "route": resolved.route,
                "details": (
                    {
                        "canvas_id": str(reference_canvas.id),
                        "canvas_name": reference_canvas.name,
                        "is_current_canvas": (
                            workflow is not None and reference_canvas.id == workflow.id
                        ),
                    }
                    if reference_canvas is not None
                    else {}
                ),
            }
        )

    effective_revision = (
        canvas_context.canvas_revision
        if canvas_context.canvas_revision is not None
        else (workflow.revision if workflow is not None else None)
    )
    run = await session.get(AgentRun, run_id)
    agent_session = await session.get(AgentSession, session_id)
    if run is None or agent_session is None:
        raise ApiError(500, "AGENT_RUN_CONTEXT_INVALID", "Agent Run 或 Session 上下文不存在")
    definition_version = await session.get(AgentDefinitionVersion, run.definition_version_id)
    if definition_version is None:
        raise ApiError(500, "AGENT_DEFINITION_UNAVAILABLE", "Agent Definition 未正确初始化")
    selected_skill_ids = [
        str(skill_id)
        for skill_id in run.plan.get("selected_skill_ids", [])
        if isinstance(skill_id, str)
    ]
    other_canvas_references = [
        item
        for item in explicit_resolved
        if item.get("details", {}).get("canvas_id") and not item["details"].get("is_current_canvas")
    ]
    other_canvas_map = {
        item["details"]["canvas_id"]: {
            "id": item["details"]["canvas_id"],
            "name": item["details"]["canvas_name"],
        }
        for item in other_canvas_references
    }
    project_media = [item for item in explicit_resolved if item["target_type"] == "MEDIA"]
    context_manifest = {
        "schema_version": 1,
        "project": {
            "id": str(project.id),
            "name": project.name,
            "project_type": project.project_type,
            "status": project.status,
        },
        "episode": (
            {
                "id": str(episode.id),
                "label": f"EP{episode.episode_no:02d} {episode.title}",
                "status": episode.status,
            }
            if episode is not None
            else None
        ),
        "canvas": (
            {
                "id": str(workflow.id),
                "name": workflow.name,
                "revision": effective_revision,
            }
            if workflow is not None
            else None
        ),
        "selected_nodes": selected_node_refs,
        "other_canvases": list(other_canvas_map.values()),
        "other_canvas_references": other_canvas_references,
        "project_media": project_media,
        "profile": {
            "slug": run.profile_slug,
            "version": definition_version.version,
            "definition_version_id": str(definition_version.id),
        },
        "model_policy": dict(run.model_policy),
        "selected_skill_ids": selected_skill_ids,
        "skill_allowlist": list(agent_session.skill_allowlist),
        "tool_scope_snapshot": list(run.tool_scope_snapshot),
    }
    row = AgentRunContextSnapshot(
        organization_id=organization_id,
        project_id=project_id,
        session_id=session_id,
        run_id=run_id,
        workspace_type=canvas_context.workspace_type,
        episode_id=canvas_context.episode_id,
        workflow_id=workflow.id if workflow is not None else None,
        canvas_revision=effective_revision,
        selected_node_ids=selected_node_ids_str,
        selected_node_refs=selected_node_refs,
        explicit_contexts=explicit_resolved,
        context_manifest=context_manifest,
    )
    session.add(row)
    await session.flush()
    return AgentRunContextSnapshotRead.model_validate(row)


async def get_run_context_snapshot(
    session: AsyncSession,
    run_id: UUID,
    project_id: UUID,
) -> AgentRunContextSnapshotRead | None:
    row = await session.scalar(
        select(AgentRunContextSnapshot).where(
            AgentRunContextSnapshot.run_id == run_id,
            AgentRunContextSnapshot.project_id == project_id,
        )
    )
    if row is None:
        return None
    return AgentRunContextSnapshotRead.model_validate(row)
