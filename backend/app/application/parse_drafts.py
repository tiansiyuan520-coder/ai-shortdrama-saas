from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_project_or_404, utcnow
from app.application.continuity_issues import create_issue
from app.application.structured_scripts import (
    create_structured_script_version,
    get_or_create_structured_script,
)
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.completeness_models import (
    ContinuityScanDraft,
    ScriptParseDraft,
)
from app.infrastructure.database_models import Asset, Episode, Script, ScriptRevision
from app.infrastructure.production_storyboard_models import Scene, Shot
from app.schemas.completeness import (
    ContinuityScanConfirmRequest,
    ContinuityScanDraftCreate,
    ContinuityScanDraftRead,
    ScriptParseConfirmRequest,
    ScriptParseDraftCreate,
    ScriptParseDraftRead,
)
from app.schemas.governance import ContinuityIssueCreate, ReviewEvidenceInput
from app.schemas.structured_script import (
    ScriptBlockInput,
    ScriptLineInput,
    ScriptSceneInput,
    StructuredScriptVersionCreate,
)


def parse_draft_read(row: ScriptParseDraft) -> ScriptParseDraftRead:
    return ScriptParseDraftRead.model_validate(row)


def scan_draft_read(row: ContinuityScanDraft) -> ContinuityScanDraftRead:
    return ContinuityScanDraftRead.model_validate(row)


async def create_script_parse_draft(
    session: AsyncSession,
    project_id: UUID,
    payload: ScriptParseDraftCreate,
    *,
    idempotency_key: str,
    actor_ref: str,
    model_name: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    duration_ms: int = 0,
) -> ScriptParseDraftRead:
    project = await get_project_or_404(session, project_id)
    episode = await session.scalar(
        select(Episode).where(
            Episode.id == payload.episode_id,
            Episode.project_id == project_id,
            Episode.deleted_at.is_(None),
        )
    )
    if episode is None:
        raise ApiError(404, "EPISODE_NOT_FOUND", "分集不存在")
    script = await session.scalar(
        select(Script).where(
            Script.id == episode.script_id,
            Script.project_id == project_id,
            Script.deleted_at.is_(None),
        )
    )
    if script is None:
        raise ApiError(404, "SCRIPT_NOT_FOUND", "剧本不存在")
    revision = await session.scalar(
        select(ScriptRevision).where(
            ScriptRevision.script_id == script.id,
            ScriptRevision.version_no == payload.script_revision_no,
            ScriptRevision.project_id == project_id,
        )
    )
    if revision is None:
        raise ApiError(422, "SCRIPT_REVISION_NOT_FOUND", "指定剧本版本不存在")
    assets = list(
        (
            await session.scalars(
                select(Asset).where(
                    Asset.project_id == project_id,
                    Asset.deleted_at.is_(None),
                )
            )
        ).all()
    )
    by_name = {asset.name.casefold(): asset.id for asset in assets}
    asset_ids = {asset.id for asset in assets}
    normalized = payload.model_dump(mode="json")
    for candidate in normalized["candidates"]:
        if (
            candidate.get("matched_asset_id")
            and UUID(candidate["matched_asset_id"]) not in asset_ids
        ):
            raise ApiError(
                422,
                "PARSE_DRAFT_ASSET_SCOPE_INVALID",
                "候选资产必须真实存在且属于当前项目",
            )
        if candidate.get("candidate_type") == "CHARACTER" and not candidate.get("matched_asset_id"):
            matched = by_name.get(str(candidate["name_hint"]).casefold())
            candidate["matched_asset_id"] = str(matched) if matched else None
            candidate["unresolved"] = matched is None
    for scene in normalized["scenes"]:
        scene_excerpt = scene.get("source_excerpt", "")
        if not scene_excerpt or scene_excerpt not in revision.content:
            raise ApiError(
                422,
                "PARSE_DRAFT_SOURCE_NOT_TRACEABLE",
                f"场景来源片段无法在剧本版本中定位：{scene['heading']}",
            )
        start = revision.content.find(scene_excerpt)
        scene["source_start_codepoint"] = start
        scene["source_end_codepoint"] = start + len(scene_excerpt)
        for block in scene.get("blocks", []):
            block_excerpt = block.get("source_excerpt", "")
            if not block_excerpt or block_excerpt not in revision.content:
                raise ApiError(
                    422,
                    "PARSE_DRAFT_SOURCE_NOT_TRACEABLE",
                    "Block 来源片段无法在剧本版本中定位",
                )
            for line in block.get("lines", []):
                line_excerpt = line.get("source_excerpt", "")
                if not line_excerpt or line_excerpt not in revision.content:
                    raise ApiError(
                        422,
                        "PARSE_DRAFT_SOURCE_NOT_TRACEABLE",
                        "Line 来源片段无法在剧本版本中定位",
                    )
    source_digest = content_digest(
        {"script_id": str(script.id), "revision": revision.version_no, "content": revision.content}
    )
    existing = await session.scalar(
        select(ScriptParseDraft).where(
            ScriptParseDraft.project_id == project_id,
            ScriptParseDraft.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.payload != normalized or existing.source_digest != source_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能提交不同解析草稿")
        return parse_draft_read(existing)
    row = ScriptParseDraft(
        organization_id=project.organization_id,
        project_id=project.id,
        script_id=script.id,
        script_revision_no=revision.version_no,
        episode_id=episode.id,
        status="DRAFT",
        source_digest=source_digest,
        payload=normalized,
        idempotency_key=idempotency_key,
        model_name=model_name[:120],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        duration_ms=duration_ms,
        created_by=actor_ref[:120],
    )
    session.add(row)
    await session.flush()
    return parse_draft_read(row)


async def list_script_parse_drafts(
    session: AsyncSession, project_id: UUID
) -> list[ScriptParseDraftRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ScriptParseDraft)
                .where(ScriptParseDraft.project_id == project_id)
                .order_by(ScriptParseDraft.created_at.desc())
            )
        ).all()
    )
    return [parse_draft_read(row) for row in rows]


async def confirm_script_parse_draft(
    session: AsyncSession,
    draft_id: UUID,
    project_id: UUID,
    payload: ScriptParseConfirmRequest,
    *,
    actor_ref: str,
):
    await get_project_or_404(session, project_id)
    draft = await session.scalar(
        select(ScriptParseDraft)
        .where(
            ScriptParseDraft.id == draft_id,
            ScriptParseDraft.project_id == project_id,
        )
        .with_for_update()
    )
    if draft is None:
        raise ApiError(404, "PARSE_DRAFT_NOT_FOUND", "解析草稿不存在")
    if draft.status != "DRAFT":
        raise ApiError(409, "PARSE_DRAFT_NOT_EDITABLE", "解析草稿已处理")
    stable = await get_or_create_structured_script(session, draft.episode_id, project_id, lock=True)
    if (
        stable.revision != payload.base_revision
        or stable.current_version_id != payload.expected_current_version_id
    ):
        raise ApiError(409, "REVISION_CONFLICT", "结构化剧本已变化")
    assets = list(
        (
            await session.scalars(
                select(Asset).where(
                    Asset.project_id == project_id,
                    Asset.deleted_at.is_(None),
                    Asset.asset_type == "character",
                )
            )
        ).all()
    )
    by_name = {asset.name.casefold(): asset.id for asset in assets}
    scenes: list[ScriptSceneInput] = []
    for scene_index, scene in enumerate(draft.payload["scenes"]):
        blocks = []
        for block_index, block in enumerate(scene.get("blocks", [])):
            lines = []
            for line_index, line in enumerate(block.get("lines", [])):
                speaker = by_name.get(str(line.get("speaker_name_hint", "")).casefold())
                if line["line_type"] in {"DIALOGUE", "VOICE_OVER"} and speaker is None:
                    raise ApiError(
                        422,
                        "PARSE_DRAFT_UNRESOLVED_SPEAKER",
                        f"未匹配对白角色：{line.get('speaker_name_hint', '')}",
                    )
                lines.append(
                    ScriptLineInput(
                        line_key=uuid5(
                            NAMESPACE_URL,
                            f"{draft.id}:line:{scene_index}:{block_index}:{line_index}",
                        ),
                        line_order=line_index,
                        line_type=line["line_type"],
                        speaker_asset_id=speaker,
                        text=line["text"],
                        estimated_duration_ms=line.get("estimated_duration_ms"),
                    )
                )
            blocks.append(
                ScriptBlockInput(
                    block_key=uuid5(NAMESPACE_URL, f"{draft.id}:block:{scene_index}:{block_index}"),
                    block_order=block_index,
                    block_type=block["block_type"],
                    text=block["text"],
                    lines=lines,
                )
            )
        scenes.append(
            ScriptSceneInput(
                scene_key=uuid5(NAMESPACE_URL, f"{draft.id}:scene:{scene_index}"),
                scene_order=scene_index,
                heading=scene["heading"],
                location_text=scene.get("location_text", ""),
                interior_exterior=scene.get("interior_exterior", ""),
                time_text=scene.get("time_text", ""),
                blocks=blocks,
            )
        )
    version = await create_structured_script_version(
        session,
        draft.episode_id,
        project_id,
        StructuredScriptVersionCreate(
            format_tier="STRUCTURED",
            legacy_script_id=draft.script_id,
            legacy_script_revision_no=draft.script_revision_no,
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


async def create_continuity_scan_draft(
    session: AsyncSession,
    project_id: UUID,
    payload: ContinuityScanDraftCreate,
    *,
    idempotency_key: str,
    actor_ref: str,
    model_name: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    duration_ms: int = 0,
) -> ContinuityScanDraftRead:
    project = await get_project_or_404(session, project_id)
    episode = await session.scalar(
        select(Episode.id).where(
            Episode.id == payload.episode_id,
            Episode.project_id == project_id,
            Episode.deleted_at.is_(None),
        )
    )
    if episode is None:
        raise ApiError(404, "EPISODE_NOT_FOUND", "分集不存在")
    findings = [item.model_dump(mode="json") for item in payload.findings]
    existing = await session.scalar(
        select(ContinuityScanDraft).where(
            ContinuityScanDraft.project_id == project_id,
            ContinuityScanDraft.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.findings != findings or existing.episode_id != payload.episode_id:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能提交不同扫描草稿")
        return scan_draft_read(existing)
    row = ContinuityScanDraft(
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        status="DRAFT",
        input_digest=content_digest(findings),
        findings=findings,
        idempotency_key=idempotency_key,
        model_name=model_name[:120],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        duration_ms=duration_ms,
        created_by=actor_ref[:120],
    )
    session.add(row)
    await session.flush()
    return scan_draft_read(row)


async def list_continuity_scan_drafts(
    session: AsyncSession, project_id: UUID
) -> list[ContinuityScanDraftRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(ContinuityScanDraft)
                .where(ContinuityScanDraft.project_id == project_id)
                .order_by(ContinuityScanDraft.created_at.desc())
            )
        ).all()
    )
    return [scan_draft_read(row) for row in rows]


async def confirm_continuity_scan(
    session: AsyncSession,
    draft_id: UUID,
    project_id: UUID,
    payload: ContinuityScanConfirmRequest,
    *,
    actor_ref: str,
) -> list[dict[str, object]]:
    await get_project_or_404(session, project_id)
    draft = await session.scalar(
        select(ContinuityScanDraft)
        .where(
            ContinuityScanDraft.id == draft_id,
            ContinuityScanDraft.project_id == project_id,
        )
        .with_for_update()
    )
    if draft is None:
        raise ApiError(404, "CONTINUITY_SCAN_DRAFT_NOT_FOUND", "连续性扫描草稿不存在")
    if draft.status != "DRAFT":
        raise ApiError(409, "CONTINUITY_SCAN_DRAFT_NOT_EDITABLE", "扫描草稿已处理")
    scenes = {
        row.id: row
        for row in (
            await session.scalars(select(Scene).where(Scene.project_id == project_id))
        ).all()
    }
    shots = {
        row.id: row
        for row in (await session.scalars(select(Shot).where(Shot.project_id == project_id))).all()
    }
    if len(set(payload.selected_indexes)) != len(payload.selected_indexes):
        raise ApiError(422, "CONTINUITY_SELECTION_INVALID", "连续性确认索引不能重复")
    if any(index < 0 or index >= len(draft.findings) for index in payload.selected_indexes):
        raise ApiError(422, "CONTINUITY_SELECTION_INVALID", "连续性确认索引越界")
    created = []
    for index in payload.selected_indexes:
        finding = draft.findings[index]
        if finding.get("episode_id") not in {None, str(draft.episode_id)}:
            raise ApiError(422, "CONTINUITY_EVIDENCE_INVALID", "问题分集超出扫描范围")
        if finding.get("scene_id") and UUID(finding["scene_id"]) not in scenes:
            raise ApiError(422, "CONTINUITY_EVIDENCE_INVALID", "问题 Scene 不属于当前项目")
        if finding.get("shot_id") and UUID(finding["shot_id"]) not in shots:
            raise ApiError(422, "CONTINUITY_EVIDENCE_INVALID", "问题 Shot 不属于当前项目")
        evidence_ids = [UUID(value) for value in finding.get("evidence_ids", [])]
        if not evidence_ids or any(
            value not in scenes and value not in shots for value in evidence_ids
        ):
            raise ApiError(422, "CONTINUITY_EVIDENCE_INVALID", "扫描问题缺少真实 Scene/Shot 证据")
        evidence = []
        for ordinal, value in enumerate(evidence_ids):
            if value in scenes:
                scene = scenes[value]
                if scene.current_version_id is None:
                    raise ApiError(422, "CONTINUITY_EVIDENCE_INVALID", "证据场景缺少 current 版本")
                evidence.append(
                    ReviewEvidenceInput(
                        source_type="SCENE_VERSION",
                        source_id=scene.id,
                        source_version_id=scene.current_version_id,
                        role="CONTINUITY",
                        ordinal=ordinal,
                    )
                )
            else:
                shot = shots[value]
                if shot.current_version_id is None:
                    raise ApiError(422, "CONTINUITY_EVIDENCE_INVALID", "证据镜头缺少 current 版本")
                evidence.append(
                    ReviewEvidenceInput(
                        source_type="SHOT_VERSION",
                        source_id=shot.id,
                        source_version_id=shot.current_version_id,
                        role="CONTINUITY",
                        ordinal=ordinal,
                    )
                )
        issue = await create_issue(
            session,
            project_id,
            ContinuityIssueCreate(
                episode_id=UUID(finding["episode_id"])
                if finding.get("episode_id")
                else draft.episode_id,
                scene_id=UUID(finding["scene_id"]) if finding.get("scene_id") else None,
                shot_id=UUID(finding["shot_id"]) if finding.get("shot_id") else None,
                asset_id=UUID(finding["asset_id"]) if finding.get("asset_id") else None,
                issue_type=finding["issue_type"],
                severity=finding["severity"],
                description=f"{finding['description']}\n建议：{finding.get('suggestion', '')}",
                evidence=evidence,
            ),
        )
        created.append(issue.model_dump(mode="json"))
    draft.status = "CONFIRMED"
    draft.confirmed_issue_ids = [item["id"] for item in created]
    draft.confirmed_at = utcnow()
    await session.flush()
    return created
