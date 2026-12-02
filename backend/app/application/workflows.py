import json
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404, utcnow
from app.core.errors import ApiError
from app.domain import node_registry
from app.infrastructure.asset_models import AssetVersion
from app.infrastructure.database_models import (
    Asset,
    AssetMediaLink,
    Episode,
    MediaAsset,
    ProductionTask,
    ProductionTaskEvent,
    Project,
    Script,
    Workflow,
    WorkflowEdge,
    WorkflowNode,
    WorkflowNodeConfig,
    WorkflowVersion,
)
from app.infrastructure.media_generation_models import (
    MediaCandidateAdoption,
    MediaGenerationJob,
    MediaGenerationOutput,
    TargetVideoBinding,
)
from app.infrastructure.production_storyboard_models import (
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardVersion,
)
from app.schemas.production import CanvasTaskProjectionRead
from app.schemas.workflows import (
    BusinessReferenceInput,
    BusinessReferenceRead,
    BusinessRefKind,
    CanvasBusinessProjectionRead,
    CanvasGenerationProjectionRead,
    CanvasGenerationSourceRead,
    NodeDataType,
    NodeDefinitionRead,
    Viewport,
    WorkflowCanvasRead,
    WorkflowCanvasSave,
    WorkflowCopy,
    WorkflowCreate,
    WorkflowEdgeRead,
    WorkflowEdgeWrite,
    WorkflowIssue,
    WorkflowListRead,
    WorkflowNodeConfigRead,
    WorkflowNodeConfigWrite,
    WorkflowNodeRead,
    WorkflowNodeWrite,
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

MAX_NODE_CONFIG_BYTES = 65_536
MAX_TEXT_CONTENT_CHARS = 32_768


@dataclass(frozen=True)
class ResolvedReference:
    label: str
    resolved: bool
    cross_project: bool = False


def _business_ref_from_row(node: WorkflowNode) -> BusinessReferenceInput | None:
    if node.ref_type is None or node.ref_id is None:
        return None
    return BusinessReferenceInput(kind=cast(BusinessRefKind, node.ref_type), id=node.ref_id)


def _save_request_digest(payload: WorkflowCanvasSave) -> str:
    semantic = payload.model_dump(mode="json", exclude={"idempotency_key"})
    semantic["nodes"] = sorted(semantic["nodes"], key=lambda item: str(item["id"]))
    semantic["node_configs"] = sorted(
        semantic["node_configs"], key=lambda item: str(item["node_id"])
    )
    semantic["edges"] = sorted(semantic["edges"], key=lambda item: str(item["id"]))
    canonical = json.dumps(
        semantic,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return sha256(canonical.encode("utf-8")).hexdigest()


def _node_write(node: WorkflowNode) -> WorkflowNodeWrite:
    return WorkflowNodeWrite(
        id=node.id,
        node_type_id=node.node_type_id,
        node_type_version=node.node_type_version,
        name=node.name,
        position={"x": node.position_x, "y": node.position_y},
        width=node.width,
        height=node.height,
        z_index=node.z_index,
        parent_node_id=node.parent_node_id,
        business_ref=_business_ref_from_row(node),
    )


def _config_write(config: WorkflowNodeConfig) -> WorkflowNodeConfigWrite:
    return WorkflowNodeConfigWrite(
        node_id=config.node_id,
        parameters=config.parameters,
        input_config=config.input_config,
        output_config=config.output_config,
        text_content=config.text_content,
        schema_version=config.schema_version,
    )


async def _workflow_counts(session: AsyncSession, workflow_id: UUID) -> tuple[int, int]:
    node_count = (
        await session.scalar(
            select(func.count())
            .select_from(WorkflowNode)
            .where(WorkflowNode.workflow_id == workflow_id, WorkflowNode.deleted_at.is_(None))
        )
        or 0
    )
    edge_count = (
        await session.scalar(
            select(func.count())
            .select_from(WorkflowEdge)
            .where(WorkflowEdge.workflow_id == workflow_id, WorkflowEdge.deleted_at.is_(None))
        )
        or 0
    )
    return int(node_count), int(edge_count)


async def workflow_dto(session: AsyncSession, workflow: Workflow) -> WorkflowRead:
    node_count, edge_count = await _workflow_counts(session, workflow.id)
    return WorkflowRead(
        id=workflow.id,
        project_id=workflow.project_id,
        name=workflow.name,
        description=workflow.description,
        schema_version=workflow.schema_version,
        viewport=Viewport.model_validate(workflow.viewport),
        revision=workflow.revision,
        last_save_client_sequence=workflow.last_save_client_sequence,
        node_count=node_count,
        edge_count=edge_count,
        created_at=workflow.created_at,
        updated_at=workflow.updated_at,
    )


async def get_workflow_or_404(
    session: AsyncSession, workflow_id: UUID, *, lock: bool = False
) -> Workflow:
    statement = select(Workflow).where(Workflow.id == workflow_id, Workflow.deleted_at.is_(None))
    if lock:
        statement = statement.with_for_update()
    workflow = await session.scalar(statement)
    if workflow is None:
        raise ApiError(404, "WORKFLOW_NOT_FOUND", "工作流不存在或无权访问")
    await get_project_or_404(session, workflow.project_id)
    return workflow


async def list_workflows(session: AsyncSession, project_id: UUID) -> WorkflowListRead:
    await get_project_or_404(session, project_id)
    workflows = list(
        (
            await session.scalars(
                select(Workflow)
                .where(Workflow.project_id == project_id, Workflow.deleted_at.is_(None))
                .order_by(Workflow.updated_at.desc())
            )
        ).all()
    )
    return WorkflowListRead(
        items=[await workflow_dto(session, workflow) for workflow in workflows],
        total=len(workflows),
    )


async def create_workflow(
    session: AsyncSession, project_id: UUID, payload: WorkflowCreate
) -> WorkflowRead:
    project = await get_project_or_404(session, project_id)
    workflow = Workflow(
        organization_id=project.organization_id,
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        schema_version=1,
        viewport={"x": 0, "y": 0, "zoom": 1},
        revision=1,
        last_save_client_sequence=0,
        current_version_no=0,
    )
    session.add(workflow)
    await session.flush()
    return await workflow_dto(session, workflow)


async def update_workflow(
    session: AsyncSession, workflow_id: UUID, payload: WorkflowUpdate
) -> WorkflowRead:
    workflow = await get_workflow_or_404(session, workflow_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(workflow, field, value)
    await session.flush()
    await session.refresh(workflow)
    return await workflow_dto(session, workflow)


async def delete_workflow(session: AsyncSession, workflow_id: UUID) -> None:
    workflow = await get_workflow_or_404(session, workflow_id)
    deleted_at = utcnow()
    for model in (WorkflowNodeConfig, WorkflowNode, WorkflowEdge):
        await session.execute(
            update(model)
            .where(model.workflow_id == workflow.id, model.deleted_at.is_(None))
            .values(deleted_at=deleted_at)
        )
    workflow.deleted_at = deleted_at
    await session.flush()


async def _resolve_references(
    session: AsyncSession,
    workflow: Workflow,
    nodes: list[WorkflowNodeWrite],
) -> dict[tuple[BusinessRefKind, UUID], ResolvedReference]:
    grouped: dict[BusinessRefKind, set[UUID]] = defaultdict(set)
    for node in nodes:
        if node.business_ref is not None:
            grouped[node.business_ref.kind].add(node.business_ref.id)

    resolved: dict[tuple[BusinessRefKind, UUID], ResolvedReference] = {}

    project_ids = grouped["project"]
    if project_ids:
        projects = list(
            (await session.scalars(select(Project).where(Project.id.in_(project_ids)))).all()
        )
        for project in projects:
            same_project = project.id == workflow.project_id
            good = project.deleted_at is None and same_project
            resolved[("project", project.id)] = ResolvedReference(
                label=(
                    project.name if good else "跨项目引用" if not same_project else "引用已失效"
                ),
                resolved=good,
                cross_project=not same_project,
            )

    script_ids = grouped["script"]
    if script_ids:
        scripts = list(
            (await session.scalars(select(Script).where(Script.id.in_(script_ids)))).all()
        )
        for script in scripts:
            same_project = script.project_id == workflow.project_id
            good = same_project and script.deleted_at is None
            resolved[("script", script.id)] = ResolvedReference(
                script.title,
                good,
                cross_project=not same_project,
            )

    episode_ids = grouped["episode"]
    if episode_ids:
        episodes = list(
            (await session.scalars(select(Episode).where(Episode.id.in_(episode_ids)))).all()
        )
        for episode in episodes:
            same_project = episode.project_id == workflow.project_id
            good = same_project and episode.deleted_at is None
            resolved[("episode", episode.id)] = ResolvedReference(
                f"EP{episode.episode_no:02d} {episode.title}",
                good,
                cross_project=not same_project,
            )

    asset_ids = grouped["character"] | grouped["scene"] | grouped["prop"]
    if asset_ids:
        assets = list((await session.scalars(select(Asset).where(Asset.id.in_(asset_ids)))).all())
        for asset in assets:
            if asset.asset_type in {"character", "scene", "prop"}:
                kind = cast(BusinessRefKind, asset.asset_type)
                same_project = asset.project_id == workflow.project_id
                good = same_project and asset.deleted_at is None
                resolved[(kind, asset.id)] = ResolvedReference(
                    asset.name,
                    good,
                    cross_project=not same_project,
                )

    media_ids = grouped["media"]
    if media_ids:
        media_rows = list(
            (await session.scalars(select(MediaAsset).where(MediaAsset.id.in_(media_ids)))).all()
        )
        for media in media_rows:
            same_project = media.project_id == workflow.project_id
            good = same_project and media.status == "active" and media.deleted_at is None
            resolved[("media", media.id)] = ResolvedReference(
                media.display_name,
                good,
                cross_project=not same_project,
            )

    shot_ids = grouped["shot"]
    if shot_ids:
        shots = list((await session.scalars(select(Shot).where(Shot.id.in_(shot_ids)))).all())
        for shot in shots:
            same_project = shot.project_id == workflow.project_id
            resolved[("shot", shot.id)] = ResolvedReference(
                shot.name,
                same_project,
                cross_project=not same_project,
            )

    storyboard_ids = grouped["storyboard"]
    if storyboard_ids:
        storyboards = list(
            (
                await session.scalars(select(Storyboard).where(Storyboard.id.in_(storyboard_ids)))
            ).all()
        )
        for storyboard in storyboards:
            same_project = storyboard.project_id == workflow.project_id
            resolved[("storyboard", storyboard.id)] = ResolvedReference(
                storyboard.name,
                same_project,
                cross_project=not same_project,
            )

    task_ids = grouped["task"]
    if task_ids:
        tasks = list(
            (
                await session.scalars(select(ProductionTask).where(ProductionTask.id.in_(task_ids)))
            ).all()
        )
        for task in tasks:
            same_project = task.project_id == workflow.project_id
            resolved[("task", task.id)] = ResolvedReference(
                task.title,
                same_project,
                cross_project=not same_project,
            )

    return resolved


_BUSINESS_TYPE_LABELS: dict[BusinessRefKind, str] = {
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

_BUSINESS_TARGET_TYPES: dict[BusinessRefKind, str] = {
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


async def _build_business_projections(
    session: AsyncSession,
    workflow: Workflow,
    nodes: list[WorkflowNode],
) -> dict[tuple[BusinessRefKind, UUID], CanvasBusinessProjectionRead]:
    grouped: dict[BusinessRefKind, set[UUID]] = defaultdict(set)
    for node in nodes:
        if node.ref_type is not None and node.ref_id is not None:
            grouped[cast(BusinessRefKind, node.ref_type)].add(node.ref_id)

    projections: dict[tuple[BusinessRefKind, UUID], CanvasBusinessProjectionRead] = {}
    project_id = workflow.project_id

    if grouped["project"]:
        projects = list(
            (
                await session.scalars(
                    select(Project).where(
                        Project.id.in_(grouped["project"]),
                        Project.id == project_id,
                        Project.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        for project in projects:
            projections[("project", project.id)] = CanvasBusinessProjectionRead(
                target_type="PROJECT",
                target_id=project.id,
                name=project.name,
                business_type_label="项目",
                status=project.status,
                output_count=0,
                route=f"/projects/{project_id}",
            )

    if grouped["script"]:
        scripts = list(
            (
                await session.scalars(
                    select(Script).where(
                        Script.id.in_(grouped["script"]),
                        Script.project_id == project_id,
                        Script.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        for script in scripts:
            projections[("script", script.id)] = CanvasBusinessProjectionRead(
                target_type="SCRIPT",
                target_id=script.id,
                name=script.title,
                business_type_label="剧本",
                version_label=f"r{script.current_revision}",
                status=script.status,
                output_count=0,
                route=f"/projects/{project_id}/scripts",
            )

    episode_ids_needed: set[UUID] = set(grouped["episode"])
    shots_rows: list[Shot] = []
    if grouped["shot"]:
        shots_rows = list(
            (
                await session.scalars(
                    select(Shot).where(
                        Shot.id.in_(grouped["shot"]),
                        Shot.project_id == project_id,
                    )
                )
            ).all()
        )
        episode_ids_needed.update(shot.episode_id for shot in shots_rows)

    storyboards_rows: list[Storyboard] = []
    if grouped["storyboard"]:
        storyboards_rows = list(
            (
                await session.scalars(
                    select(Storyboard).where(
                        Storyboard.id.in_(grouped["storyboard"]),
                        Storyboard.project_id == project_id,
                    )
                )
            ).all()
        )
        episode_ids_needed.update(sb.episode_id for sb in storyboards_rows)

    episodes_by_id: dict[UUID, Episode] = {}
    if episode_ids_needed:
        episodes = list(
            (
                await session.scalars(
                    select(Episode).where(
                        Episode.id.in_(episode_ids_needed),
                        Episode.project_id == project_id,
                        Episode.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        episodes_by_id = {ep.id: ep for ep in episodes}

    for ep_id in grouped["episode"]:
        ep = episodes_by_id.get(ep_id)
        if ep is not None:
            ep_label = f"EP{ep.episode_no:02d}"
            projections[("episode", ep.id)] = CanvasBusinessProjectionRead(
                target_type="EPISODE",
                target_id=ep.id,
                name=f"{ep_label} {ep.title}",
                business_type_label="分集",
                status=ep.status,
                output_count=0,
                route=f"/projects/{project_id}/episodes?episodeId={ep.id}",
                episode_id=ep.id,
                episode_label=ep_label,
            )

    asset_ids = grouped["character"] | grouped["scene"] | grouped["prop"]
    media_target_ids: set[UUID] = set(asset_ids) | grouped["shot"] | grouped["storyboard"]
    outputs_by_target: dict[tuple[str, UUID], list[tuple[UUID, str]]] = defaultdict(list)
    generation_by_media: dict[UUID, CanvasGenerationProjectionRead] = {}
    generation_scope = media_target_ids | grouped["media"]
    if generation_scope:
        generation_filters: list[Any] = []
        if media_target_ids:
            generation_filters.append(MediaGenerationJob.target_id.in_(media_target_ids))
        if grouped["media"]:
            generation_filters.append(MediaGenerationOutput.media_id.in_(grouped["media"]))
        job_output_rows = (
            await session.execute(
                select(
                    MediaGenerationJob,
                    MediaGenerationOutput,
                )
                .join(
                    MediaGenerationOutput,
                    MediaGenerationOutput.job_id == MediaGenerationJob.id,
                )
                .where(
                    MediaGenerationJob.project_id == project_id,
                    or_(*generation_filters),
                )
                .order_by(MediaGenerationOutput.created_at.desc())
            )
        ).all()
        output_ids = [output.id for _, output in job_output_rows]
        adoptions_by_output: dict[UUID, list[MediaCandidateAdoption]] = defaultdict(list)
        if output_ids:
            adoption_rows = list(
                (
                    await session.scalars(
                        select(MediaCandidateAdoption)
                        .where(
                            MediaCandidateAdoption.project_id == project_id,
                            MediaCandidateAdoption.output_id.in_(output_ids),
                        )
                        .order_by(MediaCandidateAdoption.acted_at.desc())
                    )
                ).all()
            )
            for adoption in adoption_rows:
                adoptions_by_output[adoption.output_id].append(adoption)
        for job, output in job_output_rows:
            outputs_by_target[(str(job.target_type), job.target_id)].append(
                (output.media_id, str(output.media_type))
            )
        for job, output in job_output_rows:
            adoptions = adoptions_by_output.get(output.id, [])
            adopted = next((item for item in adoptions if item.status == "ADOPTED"), None)
            rejected = next((item for item in adoptions if item.status == "REJECTED"), None)
            adoption = adopted or rejected
            job_snapshot = (
                job.capability_snapshot if isinstance(job.capability_snapshot, dict) else {}
            )
            generation_by_media[output.media_id] = CanvasGenerationProjectionRead(
                job_id=job.id,
                task_id=job.production_task_id,
                output_id=output.id,
                media_type=cast(Any, output.media_type),
                model_key=job.model_key,
                model_display_name=str(job_snapshot.get("display_name") or job.model_key),
                provider_key=job.provider_key,
                width=output.width,
                height=output.height,
                duration_seconds=(
                    round(output.duration_ms / 1000) if output.duration_ms is not None else None
                ),
                fps=output.fps,
                audio_enabled=output.audio_enabled,
                status=job.status,
                simulation_only=job.provider_key == "simulated_video",
                cost_status=str(
                    job_snapshot.get("cost_status")
                    or (
                        "SIMULATED_NO_CHARGE"
                        if job.provider_key == "simulated_video"
                        else "LEDGER_UNAVAILABLE"
                    )
                ),
                adoption_status=(
                    "ADOPTED"
                    if adopted is not None
                    else "REJECTED"
                    if rejected is not None
                    else "PENDING"
                ),
                adoption_role=(adoption.adoption_role if adoption is not None else None),
            )

    active_video_bindings: dict[tuple[str, UUID], UUID] = {}
    if grouped["shot"] | grouped["storyboard"]:
        binding_rows = (
            await session.execute(
                select(
                    TargetVideoBinding.target_type,
                    TargetVideoBinding.target_id,
                    TargetVideoBinding.media_id,
                ).where(
                    TargetVideoBinding.project_id == project_id,
                    TargetVideoBinding.target_id.in_(grouped["shot"] | grouped["storyboard"]),
                    TargetVideoBinding.is_active.is_(True),
                )
            )
        ).all()
        for t_type, t_id, m_id in binding_rows:
            active_video_bindings[(str(t_type), t_id)] = m_id

    if asset_ids:
        assets = list(
            (
                await session.scalars(
                    select(Asset).where(
                        Asset.id.in_(asset_ids),
                        Asset.project_id == project_id,
                        Asset.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        version_ids = [a.current_version_id for a in assets if a.current_version_id is not None]
        asset_versions_by_id: dict[UUID, AssetVersion] = {}
        if version_ids:
            versions = list(
                (
                    await session.scalars(
                        select(AssetVersion).where(AssetVersion.id.in_(version_ids))
                    )
                ).all()
            )
            asset_versions_by_id = {v.id: v for v in versions}
        media_links_by_asset: dict[UUID, list[tuple[UUID, str]]] = defaultdict(list)
        link_rows = (
            await session.execute(
                select(AssetMediaLink.asset_id, MediaAsset.id, MediaAsset.media_kind)
                .join(MediaAsset, MediaAsset.id == AssetMediaLink.media_id)
                .where(
                    AssetMediaLink.asset_id.in_(asset_ids),
                    MediaAsset.project_id == project_id,
                    MediaAsset.deleted_at.is_(None),
                )
            )
        ).all()
        for a_id, m_id, m_kind in link_rows:
            media_links_by_asset[a_id].append((m_id, str(m_kind)))

        for asset in assets:
            if asset.asset_type not in {"character", "scene", "prop"}:
                continue
            kind = cast(BusinessRefKind, asset.asset_type)
            ver = (
                asset_versions_by_id.get(asset.current_version_id)
                if asset.current_version_id is not None
                else None
            )
            linked_media = media_links_by_asset.get(asset.id, [])
            gen_outputs = outputs_by_target.get(("ASSET", asset.id), [])
            thumb_media_id = next(
                (m_id for m_id, m_kind in linked_media if m_kind == "image"),
                None,
            ) or next(
                (m_id for m_id, m_type in gen_outputs if m_type == "IMAGE"),
                None,
            )
            projections[(kind, asset.id)] = CanvasBusinessProjectionRead(
                target_type="ASSET",
                target_id=asset.id,
                name=asset.name,
                business_type_label=_BUSINESS_TYPE_LABELS[kind],
                version_label=f"v{ver.version_no}" if ver is not None else None,
                version_id=asset.current_version_id,
                status=asset.status,
                thumbnail_url=(
                    f"/api/v1/media/{thumb_media_id}/content"
                    if thumb_media_id is not None
                    else None
                ),
                output_count=len(
                    {m_id for m_id, _ in linked_media} | {m_id for m_id, _ in gen_outputs}
                ),
                route=f"/projects/{project_id}/assets/{asset.id}",
            )

    if shots_rows:
        shot_ver_ids = [
            s.current_version_id for s in shots_rows if s.current_version_id is not None
        ]
        shot_versions_by_id: dict[UUID, ShotVersion] = {}
        if shot_ver_ids:
            vers = list(
                (
                    await session.scalars(
                        select(ShotVersion).where(ShotVersion.id.in_(shot_ver_ids))
                    )
                ).all()
            )
            shot_versions_by_id = {v.id: v for v in vers}
        for shot in shots_rows:
            ver = (
                shot_versions_by_id.get(shot.current_version_id)
                if shot.current_version_id is not None
                else None
            )
            ep = episodes_by_id.get(shot.episode_id)
            ep_label = f"EP{ep.episode_no:02d}" if ep is not None else None
            gen_outputs = outputs_by_target.get(("SHOT", shot.id), [])
            thumb_media_id = next(
                (m_id for m_id, m_type in gen_outputs if m_type == "IMAGE"),
                None,
            )
            bound_video = active_video_bindings.get(("SHOT", shot.id))
            output_ids = {m_id for m_id, _ in gen_outputs}
            if bound_video is not None:
                output_ids.add(bound_video)
            projections[("shot", shot.id)] = CanvasBusinessProjectionRead(
                target_type="SHOT",
                target_id=shot.id,
                name=shot.name,
                business_type_label="镜头",
                version_label=f"v{ver.version_no}" if ver is not None else f"r{shot.revision}",
                version_id=shot.current_version_id,
                status=shot.status,
                thumbnail_url=(
                    f"/api/v1/media/{thumb_media_id}/content"
                    if thumb_media_id is not None
                    else None
                ),
                output_count=len(output_ids),
                route=f"/projects/{project_id}/storyboard",
                episode_id=shot.episode_id,
                episode_label=ep_label,
            )

    if storyboards_rows:
        sb_ver_ids = [
            sb.current_version_id for sb in storyboards_rows if sb.current_version_id is not None
        ]
        sb_versions_by_id: dict[UUID, StoryboardVersion] = {}
        if sb_ver_ids:
            vers = list(
                (
                    await session.scalars(
                        select(StoryboardVersion).where(StoryboardVersion.id.in_(sb_ver_ids))
                    )
                ).all()
            )
            sb_versions_by_id = {v.id: v for v in vers}
        for sb in storyboards_rows:
            ver = (
                sb_versions_by_id.get(sb.current_version_id)
                if sb.current_version_id is not None
                else None
            )
            ep = episodes_by_id.get(sb.episode_id)
            ep_label = f"EP{ep.episode_no:02d}" if ep is not None else None
            gen_outputs = outputs_by_target.get(("STORYBOARD", sb.id), [])
            thumb_media_id = next(
                (m_id for m_id, m_type in gen_outputs if m_type == "IMAGE"),
                None,
            )
            bound_video = active_video_bindings.get(("STORYBOARD", sb.id))
            output_ids = {m_id for m_id, _ in gen_outputs}
            if bound_video is not None:
                output_ids.add(bound_video)
            projections[("storyboard", sb.id)] = CanvasBusinessProjectionRead(
                target_type="STORYBOARD",
                target_id=sb.id,
                name=sb.name,
                business_type_label="分镜",
                version_label=f"v{ver.version_no}" if ver is not None else f"r{sb.revision}",
                version_id=sb.current_version_id,
                status=sb.status,
                thumbnail_url=(
                    f"/api/v1/media/{thumb_media_id}/content"
                    if thumb_media_id is not None
                    else None
                ),
                output_count=len(output_ids),
                route=f"/projects/{project_id}/storyboard",
                episode_id=sb.episode_id,
                episode_label=ep_label,
            )

    if grouped["media"]:
        media_rows = list(
            (
                await session.scalars(
                    select(MediaAsset).where(
                        MediaAsset.id.in_(grouped["media"]),
                        MediaAsset.project_id == project_id,
                        MediaAsset.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        for media in media_rows:
            projections[("media", media.id)] = CanvasBusinessProjectionRead(
                target_type="MEDIA",
                target_id=media.id,
                name=media.display_name,
                business_type_label="素材",
                status=media.status,
                thumbnail_url=(
                    f"/api/v1/media/{media.id}/content"
                    if media.media_kind in {"image", "video"}
                    else None
                ),
                output_count=1 if media.status == "active" else 0,
                route=f"/projects/{project_id}/media",
                generation=generation_by_media.get(media.id),
            )

    if grouped["task"]:
        tasks = list(
            (
                await session.scalars(
                    select(ProductionTask).where(
                        ProductionTask.id.in_(grouped["task"]),
                        ProductionTask.project_id == project_id,
                    )
                )
            ).all()
        )
        for task in tasks:
            projections[("task", task.id)] = CanvasBusinessProjectionRead(
                target_type="PRODUCTION_TASK",
                target_id=task.id,
                name=task.title,
                business_type_label="制作任务",
                status=task.status,
                output_count=0,
                route=f"/projects/{project_id}/tasks?taskId={task.id}",
            )

    return projections


async def _node_reads(
    session: AsyncSession,
    workflow: Workflow,
    nodes: list[WorkflowNode],
) -> list[WorkflowNodeRead]:
    writes = [_node_write(node) for node in nodes]
    references = await _resolve_references(session, workflow, writes)
    configs = list(
        (
            await session.scalars(
                select(WorkflowNodeConfig).where(
                    WorkflowNodeConfig.workflow_id == workflow.id,
                    WorkflowNodeConfig.node_id.in_([node.id for node in nodes]),
                    WorkflowNodeConfig.deleted_at.is_(None),
                )
            )
        ).all()
    )
    config_by_node = {config.node_id: config for config in configs}
    source_ids: set[UUID] = set()
    for config in configs:
        raw_source_id = config.output_config.get("generation_source_node_id")
        if isinstance(raw_source_id, str):
            try:
                source_ids.add(UUID(raw_source_id))
            except ValueError:
                continue
    source_nodes = list(
        (
            await session.scalars(
                select(WorkflowNode).where(
                    WorkflowNode.workflow_id == workflow.id,
                    WorkflowNode.id.in_(source_ids),
                    WorkflowNode.deleted_at.is_(None),
                )
            )
        ).all()
    )
    projection_nodes = {node.id: node for node in nodes}
    projection_nodes.update({node.id: node for node in source_nodes})
    projections = await _build_business_projections(
        session, workflow, list(projection_nodes.values())
    )
    result: list[WorkflowNodeRead] = []
    for node in nodes:
        reference = None
        business_projection = None
        generation_source = None
        task_projection = None
        if node.ref_type is not None and node.ref_id is not None:
            kind = cast(BusinessRefKind, node.ref_type)
            found = references.get((kind, node.ref_id))
            reference = BusinessReferenceRead(
                kind=kind,
                id=node.ref_id,
                resolved=found.resolved if found else False,
                label=found.label if found else "引用已失效",
            )
            if reference.resolved is False:
                reference = reference.model_copy(update={"label": "orphaned · 引用已失效"})
            else:
                business_projection = projections.get((kind, node.ref_id))
            if kind == "task":
                task = await session.scalar(
                    select(ProductionTask).where(
                        ProductionTask.id == node.ref_id,
                        ProductionTask.project_id == workflow.project_id,
                    )
                )
                if task is not None:
                    latest_event = await session.scalar(
                        select(ProductionTaskEvent)
                        .where(ProductionTaskEvent.task_id == task.id)
                        .order_by(ProductionTaskEvent.seq.desc())
                        .limit(1)
                    )
                    task_projection = CanvasTaskProjectionRead(
                        node_id=node.id,
                        task_id=task.id,
                        task_type=task.task_type,
                        title=task.title,
                        status=task.status,  # type: ignore[arg-type]
                        latest_event_seq=latest_event.seq if latest_event else None,
                        latest_event_type=(latest_event.event_type if latest_event else None),
                        updated_at=task.updated_at,
                        route=(f"/projects/{workflow.project_id}/tasks?taskId={task.id}"),
                    )
        config = config_by_node.get(node.id)
        if config is not None:
            raw_source_id = config.output_config.get("generation_source_node_id")
            if isinstance(raw_source_id, str):
                try:
                    source_id = UUID(raw_source_id)
                except ValueError:
                    source_id = None
                source_node = projection_nodes.get(source_id) if source_id else None
                if source_node is not None:
                    source_projection = (
                        projections.get(
                            (cast(BusinessRefKind, source_node.ref_type), source_node.ref_id)
                        )
                        if source_node.ref_type is not None and source_node.ref_id is not None
                        else None
                    )
                    version_label = (
                        source_projection.version_label if source_projection is not None else None
                    )
                    relation_label = (
                        f"来源：{source_node.name} {version_label}"
                        if version_label
                        else f"来源：{source_node.name}"
                    )
                    generation_source = CanvasGenerationSourceRead(
                        source_node_id=source_node.id,
                        source_node_name=source_node.name,
                        source_version_label=version_label,
                        relation_label=relation_label,
                    )
        result.append(
            WorkflowNodeRead(
                **_node_write(node).model_dump(exclude={"business_ref"}),
                workflow_id=workflow.id,
                business_ref=reference,
                business_projection=business_projection,
                generation_source=generation_source,
                task_projection=task_projection,
                execution_status="not_executable",
                revision=node.node_revision,
                created_at=node.created_at,
                updated_at=node.updated_at,
            )
        )
    return result


async def read_canvas(
    session: AsyncSession,
    workflow_id: UUID,
    *,
    node_offset: int = 0,
    node_limit: int = 500,
    edge_offset: int = 0,
    edge_limit: int = 1_000,
) -> WorkflowCanvasRead:
    workflow = await get_workflow_or_404(session, workflow_id)
    node_total = (
        await session.scalar(
            select(func.count())
            .select_from(WorkflowNode)
            .where(WorkflowNode.workflow_id == workflow.id, WorkflowNode.deleted_at.is_(None))
        )
        or 0
    )
    edge_total = (
        await session.scalar(
            select(func.count())
            .select_from(WorkflowEdge)
            .where(WorkflowEdge.workflow_id == workflow.id, WorkflowEdge.deleted_at.is_(None))
        )
        or 0
    )
    nodes = list(
        (
            await session.scalars(
                select(WorkflowNode)
                .where(
                    WorkflowNode.workflow_id == workflow.id,
                    WorkflowNode.deleted_at.is_(None),
                )
                .order_by(WorkflowNode.created_at, WorkflowNode.id)
                .offset(node_offset)
                .limit(node_limit)
            )
        ).all()
    )
    node_ids = [node.id for node in nodes]
    configs = (
        list(
            (
                await session.scalars(
                    select(WorkflowNodeConfig).where(
                        WorkflowNodeConfig.node_id.in_(node_ids),
                        WorkflowNodeConfig.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        if node_ids
        else []
    )
    edges = list(
        (
            await session.scalars(
                select(WorkflowEdge)
                .where(
                    WorkflowEdge.workflow_id == workflow.id,
                    WorkflowEdge.deleted_at.is_(None),
                )
                .order_by(WorkflowEdge.created_at, WorkflowEdge.id)
                .offset(edge_offset)
                .limit(edge_limit)
            )
        ).all()
    )
    return WorkflowCanvasRead(
        workflow=await workflow_dto(session, workflow),
        nodes=await _node_reads(session, workflow, nodes),
        node_configs=[
            WorkflowNodeConfigRead(
                **_config_write(config).model_dump(),
                workflow_id=workflow.id,
                config_revision=config.config_revision,
                created_at=config.created_at,
                updated_at=config.updated_at,
            )
            for config in configs
        ],
        edges=[
            WorkflowEdgeRead(
                id=edge.id,
                source_node_id=edge.source_node_id,
                source_port_id=edge.source_port_id,
                target_node_id=edge.target_node_id,
                target_port_id=edge.target_port_id,
                edge_type=cast(Any, edge.edge_type),
                workflow_id=edge.workflow_id,
                data_type=cast(NodeDataType, edge.data_type),
                created_at=edge.created_at,
            )
            for edge in edges
        ],
        node_offset=node_offset,
        node_total=int(node_total),
        edge_offset=edge_offset,
        edge_total=int(edge_total),
    )


def _config_size(config: WorkflowNodeConfigWrite) -> int:
    payload = {
        "parameters": config.parameters,
        "input_config": config.input_config,
        "output_config": config.output_config,
    }
    return len(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _issue(
    code: str,
    message: str,
    *,
    severity: str = "error",
    node_id: UUID | None = None,
    edge_id: UUID | None = None,
    path: str | None = None,
) -> WorkflowIssue:
    return WorkflowIssue(
        code=code,
        severity=cast(Any, severity),
        message=message,
        node_id=node_id,
        edge_id=edge_id,
        path=path,
    )


async def _validate_graph(
    session: AsyncSession,
    workflow: Workflow,
    nodes: list[WorkflowNodeWrite],
    configs: list[WorkflowNodeConfigWrite],
    edges: list[WorkflowEdgeWrite],
    *,
    allow_orphaned_references: bool = False,
) -> list[WorkflowIssue]:
    issues: list[WorkflowIssue] = []
    nodes_by_id = {node.id: node for node in nodes}
    configs_by_id = {config.node_id: config for config in configs}
    definitions: dict[UUID, NodeDefinitionRead] = {}

    for node in nodes:
        definition = node_registry.get_node_definition(node.node_type_id)
        if definition is None:
            issues.append(
                _issue(
                    "NODE_TYPE_NOT_REGISTERED",
                    f"节点类型 {node.node_type_id} 未注册",
                    node_id=node.id,
                )
            )
            continue
        if definition.version != node.node_type_version:
            issues.append(
                _issue(
                    "NODE_TYPE_VERSION_UNSUPPORTED",
                    f"节点类型 {node.node_type_id} 不支持版本 {node.node_type_version}",
                    node_id=node.id,
                )
            )
            continue
        definitions[node.id] = definition

        config = configs_by_id.get(node.id)
        if config is None:
            issues.append(_issue("NODE_CONFIG_MISSING", "节点缺少配置记录", node_id=node.id))
        else:
            if _config_size(config) > min(MAX_NODE_CONFIG_BYTES, definition.max_config_bytes):
                issues.append(
                    _issue(
                        "NODE_CONFIG_TOO_LARGE",
                        f"节点配置超过 {definition.max_config_bytes} 字节",
                        node_id=node.id,
                    )
                )
            for path, message in node_registry.validate_parameters(definition, config.parameters):
                issues.append(
                    _issue(
                        "NODE_PARAMETER_INVALID",
                        message,
                        node_id=node.id,
                        path=path,
                    )
                )
            if config.text_content and node.node_type_id != "data.text":
                issues.append(
                    _issue(
                        "NODE_TEXT_NOT_ALLOWED",
                        "只有文本节点可以保存节点自有文本",
                        node_id=node.id,
                    )
                )
            if len(config.text_content) > MAX_TEXT_CONTENT_CHARS:
                issues.append(
                    _issue("NODE_TEXT_TOO_LARGE", "文本节点内容超过长度限制", node_id=node.id)
                )

        if definition.reference_required:
            if node.business_ref is None:
                issues.append(
                    _issue(
                        "BUSINESS_REFERENCE_REQUIRED",
                        "业务节点必须选择现有业务对象",
                        node_id=node.id,
                    )
                )
            elif node.business_ref.kind != definition.business_ref_kind:
                issues.append(
                    _issue(
                        "BUSINESS_REFERENCE_KIND_INVALID",
                        "业务引用类型与节点类型不匹配",
                        node_id=node.id,
                    )
                )
        elif node.business_ref is not None:
            issues.append(
                _issue(
                    "BUSINESS_REFERENCE_NOT_ALLOWED",
                    "此节点类型不能保存业务引用",
                    node_id=node.id,
                )
            )

        if node.parent_node_id is not None:
            if node.parent_node_id == node.id or node.parent_node_id not in nodes_by_id:
                issues.append(
                    _issue("NODE_PARENT_INVALID", "父分组节点必须存在且不能是自身", node_id=node.id)
                )

    references = await _resolve_references(session, workflow, nodes)
    for node in nodes:
        if node.business_ref is None:
            continue
        found = references.get((node.business_ref.kind, node.business_ref.id))
        if found is not None and found.cross_project:
            issues.append(
                _issue(
                    "BUSINESS_REFERENCE_INVALID",
                    "业务对象不属于当前项目",
                    node_id=node.id,
                )
            )
        elif found is None or not found.resolved:
            if allow_orphaned_references:
                issues.append(
                    _issue(
                        "BUSINESS_REFERENCE_ORPHANED",
                        "同项目业务对象不存在或已删除，恢复后将显示为 orphaned",
                        severity="warning",
                        node_id=node.id,
                    )
                )
            else:
                issues.append(
                    _issue(
                        "BUSINESS_REFERENCE_INVALID",
                        "业务对象不存在或已删除",
                        node_id=node.id,
                    )
                )

    duplicate_ports: dict[tuple[UUID, str, UUID, str], list[UUID]] = defaultdict(list)
    connected_required: set[tuple[UUID, str]] = set()
    target_port_counts: dict[tuple[UUID, str], int] = defaultdict(int)
    target_port_edges: dict[tuple[UUID, str], list[UUID]] = defaultdict(list)
    for edge in edges:
        duplicate_ports[
            (
                edge.source_node_id,
                edge.source_port_id,
                edge.target_node_id,
                edge.target_port_id,
            )
        ].append(edge.id)
        if edge.source_node_id == edge.target_node_id:
            issues.append(_issue("SELF_CONNECTION", "节点不能连接到自身", edge_id=edge.id))
            continue
        source = nodes_by_id.get(edge.source_node_id)
        target = nodes_by_id.get(edge.target_node_id)
        if source is None or target is None:
            issues.append(_issue("EDGE_NODE_MISSING", "连接端点节点不存在", edge_id=edge.id))
            continue
        source_definition = definitions.get(source.id)
        target_definition = definitions.get(target.id)
        if source_definition is None or target_definition is None:
            continue
        source_ports = {port.id: port for port in source_definition.outputs}
        target_ports = {port.id: port for port in target_definition.inputs}
        source_port = source_ports.get(edge.source_port_id)
        target_port = target_ports.get(edge.target_port_id)
        if source_port is None:
            issues.append(_issue("EDGE_SOURCE_PORT_MISSING", "来源端口不存在", edge_id=edge.id))
            continue
        if target_port is None:
            issues.append(_issue("EDGE_TARGET_PORT_MISSING", "目标端口不存在", edge_id=edge.id))
            continue
        connected_required.add((edge.target_node_id, edge.target_port_id))
        target_port_counts[(edge.target_node_id, edge.target_port_id)] += 1
        target_port_edges[(edge.target_node_id, edge.target_port_id)].append(edge.id)
        if not node_registry.is_type_compatible(source_port.data_type, target_port.data_type):
            issues.append(
                _issue(
                    "EDGE_TYPE_INCOMPATIBLE",
                    f"{source_port.data_type} 不能连接到 {target_port.data_type}",
                    edge_id=edge.id,
                )
            )

    for _key, edge_ids in duplicate_ports.items():
        if len(edge_ids) > 1:
            for edge_id in edge_ids:
                issues.append(
                    _issue(
                        "EDGE_DUPLICATE",
                        "相同端口之间不能创建重复连接",
                        edge_id=edge_id,
                    )
                )

    for target_key, count in target_port_counts.items():
        node_id, port_id = target_key
        target_node = nodes_by_id.get(node_id)
        target_definition = definitions.get(node_id) if target_node else None
        if target_definition is None:
            continue
        port = next(item for item in target_definition.inputs if item.id == port_id)
        if count > 1 and not port.multiple:
            for edge_id in target_port_edges[target_key]:
                issues.append(
                    _issue(
                        "EDGE_TARGET_PORT_SINGLE",
                        f"目标端口“{port.name}”只允许一条连接",
                        edge_id=edge_id,
                    )
                )

    for node in nodes:
        definition = definitions.get(node.id)
        if definition is None:
            continue
        for port in definition.inputs:
            if port.required and (node.id, port.id) not in connected_required:
                issues.append(
                    _issue(
                        "REQUIRED_INPUT_UNCONNECTED",
                        f"必填端口“{port.name}”尚未连接",
                        severity="warning",
                        node_id=node.id,
                        path=port.id,
                    )
                )

    adjacency = {node.id: set() for node in nodes}
    for edge in edges:
        if edge.source_node_id in adjacency and edge.target_node_id in adjacency:
            adjacency[edge.source_node_id].add(edge.target_node_id)
    for component in _strongly_connected_components(adjacency):
        if len(component) <= 1:
            continue
        component_definitions = [definitions.get(node_id) for node_id in component]
        if any(definition is None for definition in component_definitions):
            continue
        if not all(
            node_registry.cycle_allowed(definition)
            for definition in component_definitions
            if definition is not None
        ):
            issues.append(
                _issue(
                    "CYCLE_NOT_ALLOWED",
                    "普通数据节点不能形成循环；循环仅允许未来显式控制节点",
                )
            )
        else:
            issues.append(
                _issue(
                    "CYCLE_ALLOW_FUTURE",
                    "已识别为未来控制节点循环，本阶段不会执行",
                    severity="warning",
                )
            )
    return issues


def _strongly_connected_components(adjacency: dict[UUID, set[UUID]]) -> list[set[UUID]]:
    reverse: dict[UUID, set[UUID]] = {vertex: set() for vertex in adjacency}
    for source, targets in adjacency.items():
        for target in targets:
            reverse.setdefault(target, set()).add(source)

    visited: set[UUID] = set()
    finish_order: list[UUID] = []
    for start in adjacency:
        if start in visited:
            continue
        stack: list[tuple[UUID, bool]] = [(start, False)]
        while stack:
            vertex, exiting = stack.pop()
            if exiting:
                finish_order.append(vertex)
                continue
            if vertex in visited:
                continue
            visited.add(vertex)
            stack.append((vertex, True))
            for neighbor in adjacency.get(vertex, set()):
                if neighbor not in visited:
                    stack.append((neighbor, False))

    assigned: set[UUID] = set()
    components: list[set[UUID]] = []
    for start in reversed(finish_order):
        if start in assigned:
            continue
        component: set[UUID] = set()
        stack = [start]
        assigned.add(start)
        while stack:
            vertex = stack.pop()
            component.add(vertex)
            for neighbor in reverse.get(vertex, set()):
                if neighbor not in assigned:
                    assigned.add(neighbor)
                    stack.append(neighbor)
        components.append(component)
    return components


def _hard_errors(issues: list[WorkflowIssue]) -> list[WorkflowIssue]:
    return [issue for issue in issues if issue.severity == "error"]


async def _replace_canvas(
    session: AsyncSession,
    workflow: Workflow,
    save: WorkflowCanvasSave,
    *,
    allow_orphaned_references: bool = False,
) -> list[WorkflowIssue]:
    issues = await _validate_graph(
        session,
        workflow,
        save.nodes,
        save.node_configs,
        save.edges,
        allow_orphaned_references=allow_orphaned_references,
    )
    errors = _hard_errors(issues)
    if errors:
        raise ApiError(
            422,
            "WORKFLOW_INVALID",
            "工作流结构或参数校验失败",
            {"issues": [issue.model_dump(mode="json") for issue in issues]},
        )

    deleted_at = utcnow()
    incoming_node_ids = {node.id for node in save.nodes}
    incoming_edge_ids = {edge.id for edge in save.edges}
    configs_by_id = {config.node_id: config for config in save.node_configs}

    existing_nodes = list(
        (
            await session.scalars(
                select(WorkflowNode).where(WorkflowNode.workflow_id == workflow.id)
            )
        ).all()
    )
    existing_node_map = {node.id: node for node in existing_nodes}
    for existing in existing_nodes:
        if existing.id not in incoming_node_ids:
            existing.deleted_at = deleted_at

    for incoming in save.nodes:
        row = existing_node_map.get(incoming.id)
        if row is None:
            row = WorkflowNode(
                id=incoming.id,
                organization_id=workflow.organization_id,
                project_id=workflow.project_id,
                workflow_id=workflow.id,
                node_type_id=incoming.node_type_id,
                node_type_version=incoming.node_type_version,
                name=incoming.name,
                position_x=incoming.position.x,
                position_y=incoming.position.y,
                width=incoming.width,
                height=incoming.height,
                z_index=incoming.z_index,
                parent_node_id=None,
                ref_type=(
                    incoming.business_ref.kind if incoming.business_ref is not None else None
                ),
                ref_id=incoming.business_ref.id if incoming.business_ref is not None else None,
                node_revision=1,
            )
            session.add(row)
            existing_node_map[incoming.id] = row
        else:
            changed = any(
                (
                    row.node_type_id != incoming.node_type_id,
                    row.node_type_version != incoming.node_type_version,
                    row.name != incoming.name,
                    row.position_x != incoming.position.x,
                    row.position_y != incoming.position.y,
                    row.width != incoming.width,
                    row.height != incoming.height,
                    row.z_index != incoming.z_index,
                    row.ref_type
                    != (incoming.business_ref.kind if incoming.business_ref is not None else None),
                    row.ref_id
                    != (incoming.business_ref.id if incoming.business_ref is not None else None),
                    row.deleted_at is not None,
                )
            )
            row.node_type_id = incoming.node_type_id
            row.node_type_version = incoming.node_type_version
            row.name = incoming.name
            row.position_x = incoming.position.x
            row.position_y = incoming.position.y
            row.width = incoming.width
            row.height = incoming.height
            row.z_index = incoming.z_index
            row.ref_type = incoming.business_ref.kind if incoming.business_ref is not None else None
            row.ref_id = incoming.business_ref.id if incoming.business_ref is not None else None
            row.deleted_at = None
            if changed:
                row.node_revision += 1

    await session.flush()
    for incoming in save.nodes:
        existing_node_map[incoming.id].parent_node_id = incoming.parent_node_id

    existing_configs = list(
        (
            await session.scalars(
                select(WorkflowNodeConfig).where(WorkflowNodeConfig.workflow_id == workflow.id)
            )
        ).all()
    )
    existing_config_map = {config.node_id: config for config in existing_configs}
    for existing in existing_configs:
        if existing.node_id not in incoming_node_ids:
            existing.deleted_at = deleted_at
    for node_id, incoming in configs_by_id.items():
        config = existing_config_map.get(node_id)
        if config is None:
            config = WorkflowNodeConfig(
                node_id=node_id,
                organization_id=workflow.organization_id,
                project_id=workflow.project_id,
                workflow_id=workflow.id,
                parameters=incoming.parameters,
                input_config=incoming.input_config,
                output_config=incoming.output_config,
                text_content=incoming.text_content,
                schema_version=incoming.schema_version,
                config_revision=1,
            )
            session.add(config)
        else:
            changed = any(
                (
                    config.parameters != incoming.parameters,
                    config.input_config != incoming.input_config,
                    config.output_config != incoming.output_config,
                    config.text_content != incoming.text_content,
                    config.schema_version != incoming.schema_version,
                    config.deleted_at is not None,
                )
            )
            config.parameters = incoming.parameters
            config.input_config = incoming.input_config
            config.output_config = incoming.output_config
            config.text_content = incoming.text_content
            config.schema_version = incoming.schema_version
            config.deleted_at = None
            if changed:
                config.config_revision += 1

    existing_edges = list(
        (
            await session.scalars(
                select(WorkflowEdge).where(WorkflowEdge.workflow_id == workflow.id)
            )
        ).all()
    )
    existing_edge_map = {edge.id: edge for edge in existing_edges}
    for existing in existing_edges:
        if existing.id not in incoming_edge_ids:
            existing.deleted_at = deleted_at

    definitions = {
        node.id: node_registry.get_node_definition(node.node_type_id) for node in save.nodes
    }
    for incoming in save.edges:
        source_definition = definitions.get(incoming.source_node_id)
        if source_definition is None:
            continue
        source_port = next(
            port for port in source_definition.outputs if port.id == incoming.source_port_id
        )
        row = existing_edge_map.get(incoming.id)
        if row is None:
            row = WorkflowEdge(
                id=incoming.id,
                organization_id=workflow.organization_id,
                project_id=workflow.project_id,
                workflow_id=workflow.id,
                source_node_id=incoming.source_node_id,
                source_port_id=incoming.source_port_id,
                target_node_id=incoming.target_node_id,
                target_port_id=incoming.target_port_id,
                edge_type=incoming.edge_type,
                data_type=source_port.data_type,
            )
            session.add(row)
        else:
            row.source_node_id = incoming.source_node_id
            row.source_port_id = incoming.source_port_id
            row.target_node_id = incoming.target_node_id
            row.target_port_id = incoming.target_port_id
            row.edge_type = incoming.edge_type
            row.data_type = source_port.data_type
            row.deleted_at = None

    workflow.viewport = save.viewport.model_dump()
    workflow.revision += 1
    workflow.last_save_client_sequence = save.client_sequence
    workflow.last_save_idempotency_key = save.idempotency_key
    workflow.last_save_request_digest = _save_request_digest(save)
    await session.flush()
    return issues


async def save_canvas(
    session: AsyncSession, workflow_id: UUID, payload: WorkflowCanvasSave
) -> WorkflowSaveRead:
    workflow = await get_workflow_or_404(session, workflow_id, lock=True)
    request_digest = _save_request_digest(payload)
    if payload.idempotency_key == workflow.last_save_idempotency_key:
        if request_digest != workflow.last_save_request_digest:
            raise ApiError(
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "相同幂等键提交了不同保存内容，已拒绝",
                {
                    "idempotency_key": payload.idempotency_key,
                    "stored_digest": workflow.last_save_request_digest,
                    "request_digest": request_digest,
                },
            )
        node_count, edge_count = await _workflow_counts(session, workflow.id)
        return WorkflowSaveRead(
            workflow_id=workflow.id,
            revision=workflow.revision,
            client_sequence=workflow.last_save_client_sequence,
            node_count=node_count,
            edge_count=edge_count,
            saved_at=utcnow(),
        )
    if payload.client_sequence <= workflow.last_save_client_sequence:
        raise ApiError(
            409,
            "STALE_CLIENT_SEQUENCE",
            "检测到较早的保存请求，已拒绝覆盖较新编辑",
            {
                "client_sequence": payload.client_sequence,
                "server_sequence": workflow.last_save_client_sequence,
            },
        )
    if payload.base_revision != workflow.revision:
        raise ApiError(
            409,
            "WORKFLOW_REVISION_CONFLICT",
            "工作流已被其他操作更新，请重新加载",
            {
                "base_revision": payload.base_revision,
                "current_revision": workflow.revision,
            },
        )
    await _replace_canvas(session, workflow, payload)
    await session.flush()
    node_count, edge_count = await _workflow_counts(session, workflow.id)
    return WorkflowSaveRead(
        workflow_id=workflow.id,
        revision=workflow.revision,
        client_sequence=workflow.last_save_client_sequence,
        node_count=node_count,
        edge_count=edge_count,
        saved_at=utcnow(),
    )


async def validate_workflow(session: AsyncSession, workflow_id: UUID) -> WorkflowValidationRead:
    workflow = await get_workflow_or_404(session, workflow_id)
    canvas = await read_canvas(
        session,
        workflow.id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    nodes = [
        WorkflowNodeWrite(
            **node.model_dump(
                exclude={
                    "workflow_id",
                    "business_ref",
                    "execution_status",
                    "revision",
                    "created_at",
                    "updated_at",
                }
            ),
            business_ref=(
                BusinessReferenceInput(kind=node.business_ref.kind, id=node.business_ref.id)
                if node.business_ref is not None
                else None
            ),
        )
        for node in canvas.nodes
    ]
    configs = [
        WorkflowNodeConfigWrite(
            **config.model_dump(
                exclude={"workflow_id", "config_revision", "created_at", "updated_at"}
            )
        )
        for config in canvas.node_configs
    ]
    edges = [
        WorkflowEdgeWrite(**edge.model_dump(exclude={"workflow_id", "data_type", "created_at"}))
        for edge in canvas.edges
    ]
    issues = await _validate_graph(session, workflow, nodes, configs, edges)
    return WorkflowValidationRead(
        valid=not _hard_errors(issues),
        revision=workflow.revision,
        issues=issues,
    )


async def _snapshot(session: AsyncSession, workflow: Workflow) -> dict[str, Any]:
    canvas = await read_canvas(
        session,
        workflow.id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    return {
        "schema_version": workflow.schema_version,
        "name": workflow.name,
        "description": workflow.description,
        "viewport": canvas.workflow.viewport.model_dump(),
        "revision": workflow.revision,
        "nodes": [node.model_dump(mode="json") for node in canvas.nodes],
        "node_configs": [config.model_dump(mode="json") for config in canvas.node_configs],
        "edges": [edge.model_dump(mode="json") for edge in canvas.edges],
    }


async def create_version(
    session: AsyncSession, workflow_id: UUID, payload: WorkflowVersionCreate
) -> WorkflowVersionRead:
    workflow = await get_workflow_or_404(session, workflow_id, lock=True)
    snapshot = await _snapshot(session, workflow)
    next_version = workflow.current_version_no + 1
    workflow.current_version_no = next_version
    version = WorkflowVersion(
        organization_id=workflow.organization_id,
        project_id=workflow.project_id,
        workflow_id=workflow.id,
        version_no=next_version,
        summary=payload.summary,
        base_revision=workflow.revision,
        snapshot=snapshot,
    )
    session.add(version)
    await session.flush()
    return WorkflowVersionRead.model_validate(version)


async def list_versions(session: AsyncSession, workflow_id: UUID) -> list[WorkflowVersionRead]:
    workflow = await get_workflow_or_404(session, workflow_id)
    versions = list(
        (
            await session.scalars(
                select(WorkflowVersion)
                .where(WorkflowVersion.workflow_id == workflow.id)
                .order_by(WorkflowVersion.version_no.desc())
            )
        ).all()
    )
    return [WorkflowVersionRead.model_validate(version) for version in versions]


async def get_version(
    session: AsyncSession, workflow_id: UUID, version_no: int
) -> WorkflowVersionDetailRead:
    await get_workflow_or_404(session, workflow_id)
    version = await session.scalar(
        select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == workflow_id,
            WorkflowVersion.version_no == version_no,
        )
    )
    if version is None:
        raise ApiError(404, "WORKFLOW_VERSION_NOT_FOUND", "工作流版本不存在")
    return WorkflowVersionDetailRead.model_validate(version)


async def restore_version(
    session: AsyncSession,
    workflow_id: UUID,
    version_no: int,
    payload: WorkflowRestoreRequest,
) -> WorkflowRestoreRead:
    workflow = await get_workflow_or_404(session, workflow_id, lock=True)
    if payload.base_revision != workflow.revision:
        raise ApiError(
            409,
            "WORKFLOW_REVISION_CONFLICT",
            "工作流已被其他操作更新，请重新加载后再恢复",
            {
                "base_revision": payload.base_revision,
                "current_revision": workflow.revision,
            },
        )
    version = await session.scalar(
        select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == workflow.id,
            WorkflowVersion.version_no == version_no,
        )
    )
    if version is None:
        raise ApiError(404, "WORKFLOW_VERSION_NOT_FOUND", "工作流版本不存在")
    snapshot = version.snapshot
    restore_save = WorkflowCanvasSave(
        base_revision=workflow.revision,
        client_sequence=workflow.last_save_client_sequence + 1,
        idempotency_key=f"restore-{uuid4()}",
        viewport=Viewport.model_validate(snapshot.get("viewport", {})),
        nodes=[WorkflowNodeWrite.model_validate(item) for item in snapshot.get("nodes", [])],
        node_configs=[
            WorkflowNodeConfigWrite.model_validate(item)
            for item in snapshot.get("node_configs", [])
        ],
        edges=[WorkflowEdgeWrite.model_validate(item) for item in snapshot.get("edges", [])],
    )
    await _replace_canvas(
        session,
        workflow,
        restore_save,
        allow_orphaned_references=True,
    )
    new_version_no = workflow.current_version_no + 1
    workflow.current_version_no = new_version_no
    new_snapshot = await _snapshot(session, workflow)
    session.add(
        WorkflowVersion(
            organization_id=workflow.organization_id,
            project_id=workflow.project_id,
            workflow_id=workflow.id,
            version_no=new_version_no,
            summary=f"恢复自第 {version_no} 版",
            base_revision=workflow.revision,
            restored_from_version=version_no,
            restore_reason=payload.reason,
            snapshot=new_snapshot,
        )
    )
    await session.flush()
    await session.refresh(workflow)
    return WorkflowRestoreRead(
        workflow=await workflow_dto(session, workflow),
        restored_version=version_no,
        new_version_no=new_version_no,
    )


async def copy_workflow(
    session: AsyncSession, workflow_id: UUID, payload: WorkflowCopy
) -> WorkflowRead:
    source = await get_workflow_or_404(session, workflow_id)
    canvas = await read_canvas(
        session,
        source.id,
        node_offset=0,
        node_limit=5_000,
        edge_offset=0,
        edge_limit=10_000,
    )
    copied = Workflow(
        organization_id=source.organization_id,
        project_id=source.project_id,
        name=payload.name or f"{source.name} · 副本",
        description=source.description,
        schema_version=source.schema_version,
        viewport=canvas.workflow.viewport.model_dump(),
        revision=1,
        last_save_client_sequence=0,
        current_version_no=0,
    )
    session.add(copied)
    await session.flush()
    id_map = {node.id: uuid4() for node in canvas.nodes}
    for node in canvas.nodes:
        config = next(item for item in canvas.node_configs if item.node_id == node.id)
        new_id = id_map[node.id]
        session.add(
            WorkflowNode(
                id=new_id,
                organization_id=copied.organization_id,
                project_id=copied.project_id,
                workflow_id=copied.id,
                node_type_id=node.node_type_id,
                node_type_version=node.node_type_version,
                name=node.name,
                position_x=node.position.x,
                position_y=node.position.y,
                width=node.width,
                height=node.height,
                z_index=node.z_index,
                parent_node_id=id_map.get(node.parent_node_id) if node.parent_node_id else None,
                ref_type=node.business_ref.kind if node.business_ref else None,
                ref_id=node.business_ref.id if node.business_ref else None,
                node_revision=1,
            )
        )
        session.add(
            WorkflowNodeConfig(
                node_id=new_id,
                organization_id=copied.organization_id,
                project_id=copied.project_id,
                workflow_id=copied.id,
                parameters=config.parameters,
                input_config=config.input_config,
                output_config=config.output_config,
                text_content=config.text_content,
                schema_version=config.schema_version,
                config_revision=1,
            )
        )
    await session.flush()
    for edge in canvas.edges:
        session.add(
            WorkflowEdge(
                id=uuid4(),
                organization_id=copied.organization_id,
                project_id=copied.project_id,
                workflow_id=copied.id,
                source_node_id=id_map[edge.source_node_id],
                source_port_id=edge.source_port_id,
                target_node_id=id_map[edge.target_node_id],
                target_port_id=edge.target_port_id,
                edge_type=edge.edge_type,
                data_type=edge.data_type,
            )
        )
    await session.flush()
    return await workflow_dto(session, copied)
