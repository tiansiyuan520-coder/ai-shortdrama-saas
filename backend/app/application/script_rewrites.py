from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404, utcnow
from app.application.completeness import structured_script_impact
from app.application.story_content_common import require_current_mutation
from app.application.structured_scripts import (
    create_structured_script_version,
    structured_version_read,
)
from app.application.version_governance import enforce_current_unlocked
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.completeness_models import StructuredScriptRewriteDraft
from app.infrastructure.database_models import Asset
from app.infrastructure.story_models import (
    ScriptBlock,
    ScriptLine,
    ScriptScene,
    StructuredScript,
    StructuredScriptVersion,
)
from app.schemas.completeness import (
    ScriptImpactSummary,
    StructuredScriptRewriteConfirmRequest,
    StructuredScriptRewriteDraftRead,
    StructuredScriptRewriteOutput,
    StructuredScriptRewritePatchRead,
    StructuredScriptRewriteRequest,
)
from app.schemas.structured_script import (
    ScriptBlockInput,
    ScriptLineInput,
    ScriptSceneInput,
    StructuredScriptVersionCreate,
)


@dataclass(frozen=True)
class RewriteContext:
    project_id: UUID
    organization_id: UUID
    episode_id: UUID
    source: StructuredScriptVersion
    stable: StructuredScript
    target_type: str
    target_scene_id: UUID
    allowed_lines: dict[UUID, ScriptLine]
    model_payload: dict[str, object]
    source_digest: str
    request_digest: str


@dataclass(frozen=True)
class RewriteModelResult:
    output: BaseModel
    model_name: str
    input_tokens: int
    output_tokens: int
    duration_ms: int


def rewrite_draft_read(row: StructuredScriptRewriteDraft) -> StructuredScriptRewriteDraftRead:
    return StructuredScriptRewriteDraftRead(
        id=row.id,
        project_id=row.project_id,
        episode_id=row.episode_id,
        source_structured_script_version_id=row.source_structured_script_version_id,
        target_type=row.target_type,
        target_id=row.target_id,
        instruction=row.instruction,
        status=row.status,
        summary=row.summary,
        scene_heading=row.scene_heading,
        patches=[StructuredScriptRewritePatchRead.model_validate(item) for item in row.patches],
        impact=ScriptImpactSummary.model_validate(row.impact_summary),
        source_digest=row.source_digest,
        request_digest=row.request_digest,
        model_name=row.model_name,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        duration_ms=row.duration_ms,
        confirmed_version_id=row.confirmed_version_id,
        created_at=row.created_at,
        confirmed_at=row.confirmed_at,
    )


async def _lock_idempotency(
    session: AsyncSession,
    project_id: UUID,
    idempotency_key: str,
) -> None:
    lock_key = f"script-rewrite:{project_id}:{idempotency_key}"
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(lock_key))))


async def prepare_structured_script_rewrite(
    session: AsyncSession,
    project_id: UUID,
    payload: StructuredScriptRewriteRequest,
    *,
    idempotency_key: str,
) -> tuple[StructuredScriptRewriteDraftRead | None, RewriteContext | None]:
    await _lock_idempotency(session, project_id, idempotency_key)
    request_digest = content_digest(payload.model_dump(mode="json"))
    existing = await session.scalar(
        select(StructuredScriptRewriteDraft).where(
            StructuredScriptRewriteDraft.project_id == project_id,
            StructuredScriptRewriteDraft.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_digest != request_digest:
            raise ApiError(
                409,
                "IDEMPOTENCY_KEY_REUSED",
                "同一幂等键不能提交不同的局部重写请求",
            )
        return rewrite_draft_read(existing), None

    project = await get_project_or_404(session, project_id)
    source = await session.scalar(
        select(StructuredScriptVersion).where(
            StructuredScriptVersion.id == payload.source_version_id,
            StructuredScriptVersion.project_id == project_id,
        )
    )
    if source is None:
        raise ApiError(
            404,
            "STRUCTURED_SCRIPT_VERSION_NOT_FOUND",
            "源结构化剧本版本不存在或无权访问",
        )
    if source.format_tier != "STRUCTURED":
        raise ApiError(
            422,
            "REWRITE_STRUCTURED_SOURCE_REQUIRED",
            "局部重写只支持 STRUCTURED 剧本版本",
        )
    stable = await session.scalar(
        select(StructuredScript)
        .where(
            StructuredScript.id == source.structured_script_id,
            StructuredScript.project_id == project_id,
            StructuredScript.episode_id == source.episode_id,
        )
        .with_for_update()
    )
    if stable is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_NOT_FOUND", "结构化剧本不存在")
    if stable.current_version_id != source.id:
        raise ApiError(
            409,
            "REWRITE_SOURCE_NOT_CURRENT",
            "只能基于当前结构化剧本版本生成局部重写草稿",
            {
                "current_version_id": (
                    str(stable.current_version_id) if stable.current_version_id else None
                )
            },
        )
    await enforce_current_unlocked(
        session,
        project_id,
        "STRUCTURED_SCRIPT_VERSION",
        source.id,
    )

    target_scene_id, allowed_lines = await _target_lines(
        session,
        project_id,
        source.id,
        payload.target_type,
        payload.target_id,
    )
    source_read = await structured_version_read(session, source)
    affected_scenes = [
        scene
        for scene in source_read.scenes
        if scene.id == target_scene_id
        or any(line.id in allowed_lines for block in scene.blocks for line in block.lines)
    ]
    speakers = {
        asset.id: asset.name
        for asset in (
            await session.scalars(
                select(Asset).where(
                    Asset.project_id == project_id,
                    Asset.deleted_at.is_(None),
                    Asset.asset_type == "character",
                )
            )
        ).all()
    }
    model_payload = {
        "instruction": payload.instruction,
        "target": {
            "target_type": payload.target_type,
            "target_id": str(payload.target_id),
            "scene_id": str(target_scene_id),
        },
        "source_version": {
            "id": str(source.id),
            "version_no": source.version_no,
            "content_digest": source.content_digest,
        },
        "affected_scenes": [
            {
                "scene_id": str(scene.id),
                "heading": scene.heading,
                "location_text": scene.location_text,
                "time_text": scene.time_text,
                "blocks": [
                    {
                        "block_id": str(block.id),
                        "block_type": block.block_type,
                        "text": block.text,
                    }
                    for block in scene.blocks
                ],
            }
            for scene in affected_scenes
        ],
        "allowed_lines": [
            {
                "target_line_id": str(line.id),
                "text": line.text,
                "line_type": line.line_type,
                "speaker_asset_id": (str(line.speaker_asset_id) if line.speaker_asset_id else None),
                "speaker_name": speakers.get(line.speaker_asset_id, ""),
            }
            for line in allowed_lines.values()
        ],
    }
    return None, RewriteContext(
        project_id=project.id,
        organization_id=project.organization_id,
        episode_id=source.episode_id,
        source=source,
        stable=stable,
        target_type=payload.target_type,
        target_scene_id=target_scene_id,
        allowed_lines=allowed_lines,
        model_payload=model_payload,
        source_digest=source.content_digest,
        request_digest=request_digest,
    )


async def _target_lines(
    session: AsyncSession,
    project_id: UUID,
    source_version_id: UUID,
    target_type: str,
    target_id: UUID,
) -> tuple[UUID, dict[UUID, ScriptLine]]:
    scenes = list(
        (
            await session.scalars(
                select(ScriptScene).where(
                    ScriptScene.project_id == project_id,
                    ScriptScene.structured_script_version_id == source_version_id,
                )
            )
        ).all()
    )
    scene_by_id = {scene.id: scene for scene in scenes}
    blocks = list(
        (
            await session.scalars(
                select(ScriptBlock).where(
                    ScriptBlock.project_id == project_id,
                    ScriptBlock.structured_script_version_id == source_version_id,
                )
            )
        ).all()
    )
    block_by_id = {block.id: block for block in blocks}
    all_lines = list(
        (
            await session.scalars(
                select(ScriptLine).where(
                    ScriptLine.project_id == project_id,
                    ScriptLine.structured_script_version_id == source_version_id,
                )
            )
        ).all()
    )

    if target_type == "SCENE":
        scene = scene_by_id.get(target_id)
        if scene is None:
            raise ApiError(422, "REWRITE_TARGET_INVALID", "目标 Scene 不属于源剧本版本")
        scene_block_ids = {block.id for block in blocks if block.script_scene_id == scene.id}
        lines = [line for line in all_lines if line.script_block_id in scene_block_ids]
        return scene.id, {line.id: line for line in lines}

    if target_type == "CHARACTER":
        asset = await session.scalar(
            select(Asset).where(
                Asset.id == target_id,
                Asset.project_id == project_id,
                Asset.deleted_at.is_(None),
                Asset.asset_type == "character",
            )
        )
        if asset is None:
            raise ApiError(422, "REWRITE_TARGET_INVALID", "目标角色不属于当前项目")
        lines = [line for line in all_lines if line.speaker_asset_id == target_id]
        if not lines:
            raise ApiError(422, "REWRITE_TARGET_EMPTY", "目标角色在源版本中没有可重写台词")
        scene_ids = {block_by_id[line.script_block_id].script_scene_id for line in lines}
        if len(scene_ids) != 1:
            raise ApiError(
                422,
                "REWRITE_TARGET_SCOPE_TOO_BROAD",
                "角色跨多个场景，请按 Scene 或具体对白选择重写范围",
            )
        return next(iter(scene_ids)), {line.id: line for line in lines}

    line = next((row for row in all_lines if row.id == target_id), None)
    if line is None or line.line_type not in {"DIALOGUE", "VOICE_OVER"}:
        raise ApiError(422, "REWRITE_TARGET_INVALID", "目标对白不属于源剧本版本")
    block = block_by_id.get(line.script_block_id)
    if block is None:
        raise ApiError(422, "REWRITE_TARGET_INVALID", "目标对白缺少有效 Block")
    return block.script_scene_id, {line.id: line}


def _validate_output(
    context: RewriteContext,
    output: StructuredScriptRewriteOutput,
) -> dict[str, object]:
    patch_ids = [item.target_line_id for item in output.patches]
    if len(patch_ids) != len(set(patch_ids)):
        raise ApiError(422, "REWRITE_OUTPUT_INVALID", "模型补丁包含重复 Line")
    unknown = [line_id for line_id in patch_ids if line_id not in context.allowed_lines]
    if unknown:
        raise ApiError(
            422,
            "REWRITE_TARGET_OUT_OF_SCOPE",
            "模型返回了目标范围之外的 Line",
            {"target_line_ids": [str(line_id) for line_id in unknown]},
        )
    if output.scene_heading is not None and context.target_type != "SCENE":
        raise ApiError(
            422,
            "REWRITE_OUTPUT_INVALID",
            "只有 Scene 重写可以修改场景标题",
        )
    if output.scene_heading is not None and not output.scene_heading.strip():
        raise ApiError(422, "REWRITE_OUTPUT_INVALID", "场景标题不能为空")
    patches = [
        {
            "target_line_id": str(item.target_line_id),
            "original_text": context.allowed_lines[item.target_line_id].text,
            "proposed_text": item.text,
        }
        for item in output.patches
    ]
    return {
        "summary": output.summary,
        "scene_heading": output.scene_heading,
        "patches": patches,
    }


async def create_structured_script_rewrite_draft(
    session: AsyncSession,
    context: RewriteContext,
    payload: StructuredScriptRewriteRequest,
    output: StructuredScriptRewriteOutput,
    *,
    idempotency_key: str,
    actor_ref: str,
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    duration_ms: int,
) -> StructuredScriptRewriteDraftRead:
    normalized = _validate_output(context, output)
    existing = await session.scalar(
        select(StructuredScriptRewriteDraft).where(
            StructuredScriptRewriteDraft.project_id == context.project_id,
            StructuredScriptRewriteDraft.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_digest != context.request_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能提交不同重写")
        return rewrite_draft_read(existing)
    impact = await structured_script_impact(
        session,
        context.project_id,
        context.source.id,
    )
    row = StructuredScriptRewriteDraft(
        organization_id=context.organization_id,
        project_id=context.project_id,
        episode_id=context.episode_id,
        source_structured_script_version_id=context.source.id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        instruction=payload.instruction,
        status="DRAFT",
        summary=str(normalized["summary"]),
        scene_heading=(
            str(normalized["scene_heading"]) if normalized["scene_heading"] is not None else None
        ),
        patches=normalized["patches"],  # type: ignore[arg-type]
        impact_summary=impact.model_dump(mode="json"),
        source_digest=context.source_digest,
        request_digest=context.request_digest,
        idempotency_key=idempotency_key,
        model_name=model_name[:120],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        duration_ms=duration_ms,
        created_by=actor_ref[:120],
    )
    session.add(row)
    await session.flush()
    return rewrite_draft_read(row)


async def generate_structured_script_rewrite_draft(
    session: AsyncSession,
    project_id: UUID,
    payload: StructuredScriptRewriteRequest,
    *,
    idempotency_key: str,
    actor_ref: str,
    model_call: Callable[[dict[str, object]], Awaitable[RewriteModelResult]],
) -> StructuredScriptRewriteDraftRead:
    existing, context = await prepare_structured_script_rewrite(
        session,
        project_id,
        payload,
        idempotency_key=idempotency_key,
    )
    if existing is not None:
        return existing
    if context is None:
        raise ApiError(500, "REWRITE_CONTEXT_MISSING", "局部重写上下文缺失")
    result = await model_call(context.model_payload)
    output = result.output
    if not isinstance(output, StructuredScriptRewriteOutput):
        raise ApiError(502, "MODEL_OUTPUT_INVALID", "模型未返回局部重写草稿")
    return await create_structured_script_rewrite_draft(
        session,
        context,
        payload,
        output,
        idempotency_key=idempotency_key,
        actor_ref=actor_ref,
        model_name=str(result.model_name),
        input_tokens=int(result.input_tokens),
        output_tokens=int(result.output_tokens),
        duration_ms=int(result.duration_ms),
    )


async def list_structured_script_rewrite_drafts(
    session: AsyncSession,
    project_id: UUID,
    *,
    episode_id: UUID | None = None,
) -> list[StructuredScriptRewriteDraftRead]:
    await get_project_or_404(session, project_id)
    statement = select(StructuredScriptRewriteDraft).where(
        StructuredScriptRewriteDraft.project_id == project_id
    )
    if episode_id is not None:
        statement = statement.where(StructuredScriptRewriteDraft.episode_id == episode_id)
    rows = list(
        (
            await session.scalars(
                statement.order_by(StructuredScriptRewriteDraft.created_at.desc())
            )
        ).all()
    )
    return [rewrite_draft_read(row) for row in rows]


async def confirm_structured_script_rewrite_draft(
    session: AsyncSession,
    draft_id: UUID,
    project_id: UUID,
    payload: StructuredScriptRewriteConfirmRequest,
    *,
    actor_ref: str,
):
    await get_project_or_404(session, project_id)
    draft = await session.scalar(
        select(StructuredScriptRewriteDraft)
        .where(
            StructuredScriptRewriteDraft.id == draft_id,
            StructuredScriptRewriteDraft.project_id == project_id,
        )
        .with_for_update()
    )
    if draft is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_REWRITE_DRAFT_NOT_FOUND", "局部重写草稿不存在")
    if draft.status != "DRAFT":
        raise ApiError(
            409,
            "STRUCTURED_SCRIPT_REWRITE_DRAFT_NOT_EDITABLE",
            "局部重写草稿已处理",
        )
    source = await session.scalar(
        select(StructuredScriptVersion).where(
            StructuredScriptVersion.id == draft.source_structured_script_version_id,
            StructuredScriptVersion.project_id == project_id,
            StructuredScriptVersion.episode_id == draft.episode_id,
        )
    )
    if source is None:
        raise ApiError(
            404,
            "STRUCTURED_SCRIPT_VERSION_NOT_FOUND",
            "草稿对应的源剧本版本不存在",
        )
    stable = await session.scalar(
        select(StructuredScript)
        .where(
            StructuredScript.id == source.structured_script_id,
            StructuredScript.project_id == project_id,
            StructuredScript.episode_id == source.episode_id,
        )
        .with_for_update()
    )
    if stable is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_NOT_FOUND", "结构化剧本不存在")
    require_current_mutation(
        stable,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    if stable.current_version_id != source.id or draft.source_digest != source.content_digest:
        raise ApiError(
            409,
            "REWRITE_SOURCE_STALE",
            "源剧本版本已变化，请重新生成局部重写草稿",
        )
    await enforce_current_unlocked(
        session,
        project_id,
        "STRUCTURED_SCRIPT_VERSION",
        source.id,
    )

    target_scene_id, allowed_lines = await _target_lines(
        session,
        project_id,
        source.id,
        draft.target_type,
        draft.target_id,
    )
    for item in draft.patches:
        line = allowed_lines.get(UUID(str(item.get("target_line_id", ""))))
        if line is None:
            raise ApiError(
                422,
                "REWRITE_TARGET_STALE",
                "草稿中的目标 Line 已不属于源版本",
            )
        if line.text != item.get("original_text"):
            raise ApiError(
                409,
                "REWRITE_PATCH_STALE",
                "草稿补丁的原文已变化，请重新生成",
            )
    if draft.target_type != "SCENE" and draft.scene_heading is not None:
        raise ApiError(422, "REWRITE_OUTPUT_INVALID", "当前目标类型不能修改 Scene 标题")

    source_read = await structured_version_read(session, source)
    patches = {
        UUID(str(item["target_line_id"])): str(item["proposed_text"]) for item in draft.patches
    }
    scenes = []
    for scene in source_read.scenes:
        heading = (
            draft.scene_heading
            if scene.id == target_scene_id and draft.scene_heading is not None
            else scene.heading
        )
        blocks = [
            ScriptBlockInput(
                block_key=block.block_key,
                block_order=block.block_order,
                block_type=block.block_type,
                text=block.text,
                source_version_id=block.source_version_id,
                start_codepoint=block.source_start_codepoint,
                end_codepoint=block.source_end_codepoint,
                anchor_digest=block.source_anchor_digest,
                lines=[
                    ScriptLineInput(
                        line_key=line.line_key,
                        line_order=line.line_order,
                        line_type=line.line_type,
                        speaker_asset_id=line.speaker_asset_id,
                        text=patches.get(line.id, line.text),
                        estimated_duration_ms=line.estimated_duration_ms,
                        source_version_id=line.source_version_id,
                        start_codepoint=line.source_start_codepoint,
                        end_codepoint=line.source_end_codepoint,
                        anchor_digest=line.source_anchor_digest,
                    )
                    for line in block.lines
                ],
            )
            for block in scene.blocks
        ]
        scenes.append(
            ScriptSceneInput(
                scene_key=scene.scene_key,
                scene_order=scene.scene_order,
                heading=heading,
                location_text=scene.location_text,
                interior_exterior=scene.interior_exterior,
                time_text=scene.time_text,
                source_version_id=scene.source_version_id,
                start_codepoint=scene.source_start_codepoint,
                end_codepoint=scene.source_end_codepoint,
                anchor_digest=scene.source_anchor_digest,
                blocks=blocks,
            )
        )
    version = await create_structured_script_version(
        session,
        source.episode_id,
        project_id,
        StructuredScriptVersionCreate(
            format_tier=source.format_tier,
            legacy_script_id=source.legacy_script_id,
            legacy_script_revision_no=source.legacy_script_revision_no,
            source_version_id=source.source_version_id,
            outline_version_id=source.outline_version_id,
            schema_version=source.schema_version,
            scenes=scenes,
            make_current=True,
            base_revision=payload.base_revision,
            expected_current_version_id=payload.expected_current_version_id,
        ),
        actor_ref=actor_ref,
    )
    draft.status = "CONFIRMED"
    draft.confirmed_version_id = version.id
    draft.confirmed_at = utcnow()
    await session.flush()
    return version
