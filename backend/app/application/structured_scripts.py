from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.story_content_common import (
    activate_version,
    digest_payload,
    get_character_asset_or_404,
    get_episode_or_404,
    get_project_for_content,
    get_source_version_or_404,
    require_current_mutation,
    validate_source_anchor_binding,
)
from app.application.version_governance import enforce_current_unlocked, propagate_stale
from app.core.errors import ApiError
from app.domain.script_structure import (
    SCRIPT_BLOCK_TYPES,
    SCRIPT_LINE_TYPES,
    ScriptFormatTier,
)
from app.infrastructure.database_models import (
    EpisodeOutline,
    EpisodeOutlineVersion,
    Script,
    ScriptBlock,
    ScriptLine,
    ScriptRevision,
    ScriptScene,
    StructuredScript,
    StructuredScriptVersion,
)
from app.schemas.story_content import VersionActivation
from app.schemas.structured_script import (
    ScriptBlockRead,
    ScriptLineRead,
    ScriptSceneRead,
    ScriptSourceBinding,
    StructuredScriptVersionCreate,
    StructuredScriptVersionRead,
)


async def get_or_create_structured_script(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> StructuredScript:
    episode = await get_episode_or_404(session, episode_id, project_id)
    statement = select(StructuredScript).where(
        StructuredScript.episode_id == episode.id,
        StructuredScript.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    script = await session.scalar(statement)
    if script is None:
        script = StructuredScript(
            organization_id=episode.organization_id,
            project_id=episode.project_id,
            episode_id=episode.id,
            legacy_script_id=episode.script_id,
            revision=1,
            status="DRAFT",
        )
        session.add(script)
        await session.flush()
    return script


async def _structure_rows(
    session: AsyncSession,
    version_id: UUID,
) -> tuple[list[ScriptScene], list[ScriptBlock], list[ScriptLine]]:
    scenes = list(
        (
            await session.scalars(
                select(ScriptScene)
                .where(ScriptScene.structured_script_version_id == version_id)
                .order_by(ScriptScene.scene_order)
            )
        ).all()
    )
    blocks = list(
        (
            await session.scalars(
                select(ScriptBlock)
                .where(ScriptBlock.structured_script_version_id == version_id)
                .order_by(ScriptBlock.block_order)
            )
        ).all()
    )
    lines = list(
        (
            await session.scalars(
                select(ScriptLine)
                .where(ScriptLine.structured_script_version_id == version_id)
                .order_by(ScriptLine.line_order)
            )
        ).all()
    )
    return scenes, blocks, lines


async def structured_version_read(
    session: AsyncSession,
    version: StructuredScriptVersion,
) -> StructuredScriptVersionRead:
    scenes, blocks, lines = await _structure_rows(session, version.id)
    lines_by_block: dict[UUID, list[ScriptLine]] = {}
    for line in lines:
        lines_by_block.setdefault(line.script_block_id, []).append(line)
    blocks_by_scene: dict[UUID, list[ScriptBlock]] = {}
    for block in blocks:
        blocks_by_scene.setdefault(block.script_scene_id, []).append(block)
    scene_reads = [
        ScriptSceneRead(
            **{
                field: getattr(scene, field)
                for field in (
                    "id",
                    "scene_key",
                    "scene_order",
                    "heading",
                    "location_text",
                    "interior_exterior",
                    "time_text",
                    "source_version_id",
                    "source_start_codepoint",
                    "source_end_codepoint",
                    "source_anchor_digest",
                )
            },
            blocks=[
                ScriptBlockRead(
                    **{
                        field: getattr(block, field)
                        for field in (
                            "id",
                            "block_key",
                            "block_order",
                            "block_type",
                            "text",
                            "source_version_id",
                            "source_start_codepoint",
                            "source_end_codepoint",
                            "source_anchor_digest",
                        )
                    },
                    lines=[
                        ScriptLineRead.model_validate(line)
                        for line in lines_by_block.get(block.id, [])
                    ],
                )
                for block in blocks_by_scene.get(scene.id, [])
            ],
        )
        for scene in scenes
    ]
    plain_text = ""
    if version.format_tier == "PLAIN_TEXT" and version.legacy_script_id is not None:
        plain_text = (
            await session.scalar(
                select(Script.content).where(
                    Script.id == version.legacy_script_id,
                    Script.project_id == version.project_id,
                    Script.deleted_at.is_(None),
                )
            )
            or ""
        )
    data = StructuredScriptVersionRead.model_validate(version).model_dump()
    data["scenes"] = scene_reads
    data["plain_text"] = plain_text
    return StructuredScriptVersionRead.model_validate(data)


async def list_structured_script_versions(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
) -> list[StructuredScriptVersionRead]:
    script = await get_or_create_structured_script(session, episode_id, project_id)
    versions = list(
        (
            await session.scalars(
                select(StructuredScriptVersion)
                .where(StructuredScriptVersion.structured_script_id == script.id)
                .order_by(StructuredScriptVersion.version_no.desc())
            )
        ).all()
    )
    return [await structured_version_read(session, version) for version in versions]


async def get_structured_script_version(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> StructuredScriptVersionRead:
    await get_project_for_content(session, project_id)
    version = await session.scalar(
        select(StructuredScriptVersion).where(
            StructuredScriptVersion.id == version_id,
            StructuredScriptVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_VERSION_NOT_FOUND", "结构化剧本版本不存在")
    return await structured_version_read(session, version)


async def _validate_binding(
    session: AsyncSession,
    project_id: UUID,
    binding: ScriptSourceBinding,
) -> None:
    if binding.source_version_id is None:
        return
    await validate_source_anchor_binding(
        session,
        project_id=project_id,
        source_version_id=binding.source_version_id,
        start_codepoint=binding.start_codepoint or 0,
        end_codepoint=binding.end_codepoint or 0,
        anchor_digest=binding.anchor_digest or "",
    )


async def _validate_structure(
    session: AsyncSession,
    project_id: UUID,
    payload: StructuredScriptVersionCreate,
) -> None:
    try:
        tier = ScriptFormatTier(payload.format_tier.upper())
    except ValueError as exc:
        raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "未知剧本格式层级") from exc
    if tier == ScriptFormatTier.PLAIN_TEXT and payload.scenes:
        raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "PLAIN_TEXT 版本不能包含场景结构")
    if tier == ScriptFormatTier.STRUCTURED and not payload.scenes:
        raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "STRUCTURED 版本至少需要一个场景")

    scene_orders = [scene.scene_order for scene in payload.scenes]
    scene_keys = [scene.scene_key for scene in payload.scenes]
    if len(scene_orders) != len(set(scene_orders)) or len(scene_keys) != len(set(scene_keys)):
        raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "场景顺序或 scene_key 重复")

    block_keys: list[UUID] = []
    line_keys: list[UUID] = []
    for scene in payload.scenes:
        block_orders = [block.block_order for block in scene.blocks]
        if len(block_orders) != len(set(block_orders)):
            raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "同一场景的 block_order 重复")
        await _validate_binding(session, project_id, scene)
        for block in scene.blocks:
            normalized_type = block.block_type.upper()
            if normalized_type not in SCRIPT_BLOCK_TYPES:
                raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "未知 ScriptBlock 类型")
            block_keys.append(block.block_key)
            line_orders = [line.line_order for line in block.lines]
            if len(line_orders) != len(set(line_orders)):
                raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "同一 Block 的 line_order 重复")
            await _validate_binding(session, project_id, block)
            for line in block.lines:
                normalized_line_type = line.line_type.upper()
                if normalized_line_type not in SCRIPT_LINE_TYPES:
                    raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "未知 ScriptLine 类型")
                line_keys.append(line.line_key)
                if line.speaker_asset_id is not None:
                    await get_character_asset_or_404(
                        session,
                        line.speaker_asset_id,
                        project_id,
                        error_code="SCRIPT_SPEAKER_INVALID",
                    )
                elif normalized_line_type in {"DIALOGUE", "VOICE_OVER"}:
                    raise ApiError(422, "SCRIPT_SPEAKER_INVALID", "对白或画外音必须指定角色")
                await _validate_binding(session, project_id, line)
    if len(block_keys) != len(set(block_keys)):
        raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "block_key 在同一版本内必须唯一")
    if len(line_keys) != len(set(line_keys)):
        raise ApiError(422, "STRUCTURED_SCRIPT_INVALID", "line_key 在同一版本内必须唯一")


async def _validate_legacy_script(
    session: AsyncSession,
    *,
    project_id: UUID,
    episode_id: UUID,
    format_tier: str,
    legacy_script_id: UUID | None,
    legacy_script_revision_no: int | None,
) -> int | None:
    episode = await get_episode_or_404(session, episode_id, project_id)
    if legacy_script_id is None:
        if legacy_script_revision_no is not None:
            raise ApiError(
                422,
                "STRUCTURED_SCRIPT_INVALID",
                "提供 legacy_script_revision_no 时必须同时提供 legacy_script_id",
            )
        if format_tier == "PLAIN_TEXT":
            raise ApiError(
                422,
                "STRUCTURED_SCRIPT_INVALID",
                "PLAIN_TEXT 版本必须绑定当前 Episode 的 Legacy Script",
            )
        return None
    script = await session.scalar(
        select(Script).where(
            Script.id == legacy_script_id,
            Script.project_id == project_id,
            Script.deleted_at.is_(None),
        )
    )
    if script is None:
        raise ApiError(404, "SCRIPT_NOT_FOUND", "旧文本剧本不存在或无权访问")
    if legacy_script_id != episode.script_id:
        raise ApiError(
            422,
            "STRUCTURED_SCRIPT_LEGACY_MISMATCH",
            "Legacy Script 必须属于当前 Episode",
        )
    revision_no = legacy_script_revision_no or script.current_revision
    revision = await session.scalar(
        select(ScriptRevision.id).where(
            ScriptRevision.script_id == script.id,
            ScriptRevision.project_id == project_id,
            ScriptRevision.version_no == revision_no,
        )
    )
    if revision is None:
        raise ApiError(
            422,
            "STRUCTURED_SCRIPT_INVALID",
            "Legacy Script revision 不存在",
        )
    return revision_no


async def _validate_outline_relation(
    session: AsyncSession,
    *,
    project_id: UUID,
    episode_id: UUID,
    outline_version_id: UUID | None,
) -> None:
    if outline_version_id is None:
        return
    outline_episode_id = await session.scalar(
        select(EpisodeOutline.episode_id)
        .join(
            EpisodeOutlineVersion,
            EpisodeOutlineVersion.episode_outline_id == EpisodeOutline.id,
        )
        .where(
            EpisodeOutlineVersion.id == outline_version_id,
            EpisodeOutlineVersion.project_id == project_id,
        )
    )
    if outline_episode_id is None:
        raise ApiError(404, "EPISODE_OUTLINE_VERSION_NOT_FOUND", "分集大纲版本不存在")
    if outline_episode_id != episode_id:
        raise ApiError(
            422,
            "STRUCTURED_SCRIPT_OUTLINE_MISMATCH",
            "Outline Version 必须属于当前 Episode",
        )


async def create_structured_script_version(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
    payload: StructuredScriptVersionCreate,
    *,
    actor_ref: str = "development-user",
) -> StructuredScriptVersionRead:
    await get_project_for_content(session, project_id)
    episode = await get_episode_or_404(session, episode_id, project_id)
    script = await get_or_create_structured_script(
        session,
        episode_id,
        project_id,
        lock=True,
    )
    if payload.make_current:
        require_current_mutation(
            script,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session,
            project_id,
            "STRUCTURED_SCRIPT_VERSION",
            script.current_version_id,
        )
    await _validate_structure(session, project_id, payload)
    if payload.source_version_id is not None:
        await get_source_version_or_404(session, payload.source_version_id, project_id)
    await _validate_outline_relation(
        session,
        project_id=project_id,
        episode_id=episode.id,
        outline_version_id=payload.outline_version_id,
    )
    legacy_revision = await _validate_legacy_script(
        session,
        project_id=project_id,
        episode_id=episode.id,
        format_tier=payload.format_tier.upper(),
        legacy_script_id=payload.legacy_script_id,
        legacy_script_revision_no=payload.legacy_script_revision_no,
    )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(StructuredScriptVersion.version_no), 0)).where(
                    StructuredScriptVersion.structured_script_id == script.id
                )
            )
            or 0
        )
        + 1
    )
    content = payload.model_dump(
        exclude={"make_current", "base_revision", "expected_current_version_id"},
        mode="json",
    )
    version = StructuredScriptVersion(
        organization_id=script.organization_id,
        project_id=script.project_id,
        structured_script_id=script.id,
        episode_id=episode.id,
        version_no=next_no,
        legacy_script_id=payload.legacy_script_id,
        legacy_script_revision_no=legacy_revision,
        format_tier=payload.format_tier.upper(),
        source_version_id=payload.source_version_id,
        outline_version_id=payload.outline_version_id,
        schema_version=payload.schema_version,
        content_digest=digest_payload(content=content),
        basis_digest=digest_payload(
            legacy_script_id=payload.legacy_script_id,
            legacy_script_revision_no=legacy_revision,
            source_version_id=payload.source_version_id,
            outline_version_id=payload.outline_version_id,
        ),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    for scene_input in payload.scenes:
        scene = ScriptScene(
            organization_id=script.organization_id,
            project_id=script.project_id,
            structured_script_version_id=version.id,
            scene_key=scene_input.scene_key,
            scene_order=scene_input.scene_order,
            heading=scene_input.heading,
            location_text=scene_input.location_text,
            interior_exterior=scene_input.interior_exterior,
            time_text=scene_input.time_text,
            source_version_id=scene_input.source_version_id,
            source_start_codepoint=scene_input.start_codepoint,
            source_end_codepoint=scene_input.end_codepoint,
            source_anchor_digest=scene_input.anchor_digest,
        )
        session.add(scene)
        await session.flush()
        for block_input in scene_input.blocks:
            block = ScriptBlock(
                organization_id=script.organization_id,
                project_id=script.project_id,
                structured_script_version_id=version.id,
                script_scene_id=scene.id,
                block_key=block_input.block_key,
                block_order=block_input.block_order,
                block_type=block_input.block_type.upper(),
                text=block_input.text,
                source_version_id=block_input.source_version_id,
                source_start_codepoint=block_input.start_codepoint,
                source_end_codepoint=block_input.end_codepoint,
                source_anchor_digest=block_input.anchor_digest,
            )
            session.add(block)
            await session.flush()
            for line_input in block_input.lines:
                session.add(
                    ScriptLine(
                        organization_id=script.organization_id,
                        project_id=script.project_id,
                        structured_script_version_id=version.id,
                        script_block_id=block.id,
                        line_key=line_input.line_key,
                        line_order=line_input.line_order,
                        line_type=line_input.line_type.upper(),
                        speaker_asset_id=line_input.speaker_asset_id,
                        text=line_input.text,
                        estimated_duration_ms=line_input.estimated_duration_ms,
                        source_version_id=line_input.source_version_id,
                        source_start_codepoint=line_input.start_codepoint,
                        source_end_codepoint=line_input.end_codepoint,
                        source_anchor_digest=line_input.anchor_digest,
                    )
                )
    await session.flush()
    if payload.make_current:
        activate_version(script, version, version.id)
        script.legacy_script_id = payload.legacy_script_id or script.legacy_script_id
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="STRUCTURED_SCRIPT_VERSION",
            source_id=script.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await structured_version_read(session, version)


async def activate_structured_script_version(
    session: AsyncSession,
    project_id: UUID,
    version_id: UUID,
    payload: VersionActivation,
) -> StructuredScriptVersionRead:
    await get_project_for_content(session, project_id)
    version = await session.scalar(
        select(StructuredScriptVersion).where(
            StructuredScriptVersion.id == version_id,
            StructuredScriptVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_VERSION_NOT_FOUND", "结构化剧本版本不存在")
    episode = await get_episode_or_404(session, version.episode_id, project_id)
    await _validate_outline_relation(
        session,
        project_id=project_id,
        episode_id=episode.id,
        outline_version_id=version.outline_version_id,
    )
    validated_revision = await _validate_legacy_script(
        session,
        project_id=project_id,
        episode_id=episode.id,
        format_tier=version.format_tier,
        legacy_script_id=version.legacy_script_id,
        legacy_script_revision_no=version.legacy_script_revision_no,
    )
    if version.legacy_script_revision_no != validated_revision:
        raise ApiError(
            422,
            "STRUCTURED_SCRIPT_INVALID",
            "Legacy Script revision 与版本记录不一致",
        )
    script = await session.scalar(
        select(StructuredScript)
        .where(
            StructuredScript.id == version.structured_script_id,
            StructuredScript.project_id == project_id,
            StructuredScript.episode_id == episode.id,
        )
        .with_for_update()
    )
    if script is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_NOT_FOUND", "结构化剧本不存在")
    require_current_mutation(
        script,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(
        session,
        project_id,
        "STRUCTURED_SCRIPT_VERSION",
        script.current_version_id,
    )
    activate_version(script, version, version.id)
    if version.legacy_script_id is not None:
        script.legacy_script_id = version.legacy_script_id
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type="STRUCTURED_SCRIPT_VERSION",
        source_id=script.id,
        source_version_id=version.id,
        actor_ref="structured-script-activation",
    )
    await session.flush()
    return await structured_version_read(session, version)
