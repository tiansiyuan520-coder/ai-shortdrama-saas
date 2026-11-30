from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, status
from sqlalchemy import select

from app.api.v1.dependencies import SessionDep
from app.application import completeness, parse_drafts, script_rewrites, shot_editing
from app.application.common import get_project_or_404
from app.core.errors import ApiError
from app.domain.prompt_adapters import PROMPT_ADAPTERS
from app.infrastructure.database_models import Asset, Episode, Script, ScriptRevision
from app.infrastructure.production_storyboard_models import (
    Scene,
    SceneVersion,
    Shot,
    ShotVersion,
)
from app.infrastructure.pydantic_ai_runtime import AgentRuntimeError
from app.schemas.completeness import (
    ContinuityScanConfirmRequest,
    ContinuityScanDraftCreate,
    ContinuityScanDraftRead,
    PromptAdapterRead,
    ScriptParseConfirmRequest,
    ScriptParseDraftCreate,
    ScriptParseDraftRead,
    ScriptParseRequest,
    ScriptVersionDiffRead,
    ShotMergeRequest,
    ShotTransformRequest,
    StructuredScriptRewriteConfirmRequest,
    StructuredScriptRewriteDraftRead,
    StructuredScriptRewriteRequest,
)
from app.schemas.storyboard import ShotVersionRead
from app.schemas.structured_script import StructuredScriptVersionRead

router = APIRouter(tags=["completeness"])


@router.post("/shots/{shot_id}/copy", response_model=ShotVersionRead)
async def copy_shot(shot_id: UUID, project_id: UUID, session: SessionDep) -> ShotVersionRead:
    result = await shot_editing.copy_shot(session, shot_id, project_id)
    await session.commit()
    return result


@router.post("/shots/{shot_id}/split", response_model=ShotVersionRead)
async def split_shot(
    shot_id: UUID, project_id: UUID, payload: ShotTransformRequest, session: SessionDep
) -> ShotVersionRead:
    result = await shot_editing.split_shot(session, shot_id, project_id, payload)
    await session.commit()
    return result


@router.post("/shots/{shot_id}/merge", response_model=ShotVersionRead)
async def merge_shots(
    shot_id: UUID, project_id: UUID, payload: ShotMergeRequest, session: SessionDep
) -> ShotVersionRead:
    result = await shot_editing.merge_shots(session, shot_id, project_id, payload)
    await session.commit()
    return result


@router.get(
    "/structured-script-versions/diff",
    response_model=ScriptVersionDiffRead,
)
async def diff_structured_script_versions(
    project_id: UUID,
    from_version_id: UUID,
    to_version_id: UUID,
    session: SessionDep,
) -> ScriptVersionDiffRead:
    return await completeness.structured_script_diff(
        session, project_id, from_version_id, to_version_id
    )


@router.get("/prompt-adapters", response_model=list[PromptAdapterRead])
async def list_prompt_adapters() -> list[PromptAdapterRead]:
    return [
        PromptAdapterRead(
            adapter_key=adapter.adapter_key,
            adapter_version=adapter.adapter_version,
            production_type=adapter.production_type,
            generation_purpose=adapter.generation_purpose,
            supported_purposes=list(adapter.supported_purposes),
            capability_snapshot=adapter.capability_snapshot,
        )
        for adapter in PROMPT_ADAPTERS.values()
    ]


@router.get(
    "/projects/{project_id}/structured-script-rewrite-drafts",
    response_model=list[StructuredScriptRewriteDraftRead],
)
async def list_structured_script_rewrite_drafts(
    project_id: UUID,
    session: SessionDep,
    episode_id: UUID | None = None,
) -> list[StructuredScriptRewriteDraftRead]:
    return await script_rewrites.list_structured_script_rewrite_drafts(
        session,
        project_id,
        episode_id=episode_id,
    )


@router.post(
    "/projects/{project_id}/structured-script-rewrite-drafts/generate",
    response_model=StructuredScriptRewriteDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_structured_script_rewrite_draft(
    project_id: UUID,
    payload: StructuredScriptRewriteRequest,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> StructuredScriptRewriteDraftRead:
    try:
        result = await script_rewrites.generate_structured_script_rewrite_draft(
            session,
            project_id,
            payload,
            idempotency_key=idempotency_key,
            actor_ref=str(session.info.get("actor_ref") or "development-user"),
            model_call=request.app.state.structured_extraction.rewrite_structured_script,
        )
    except AgentRuntimeError as exc:
        raise ApiError(503, exc.code, exc.message) from exc
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/structured-script-rewrite-drafts/{draft_id}/confirm",
    response_model=StructuredScriptVersionRead,
)
async def confirm_structured_script_rewrite_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: StructuredScriptRewriteConfirmRequest,
    session: SessionDep,
) -> StructuredScriptVersionRead:
    result = await script_rewrites.confirm_structured_script_rewrite_draft(
        session,
        draft_id,
        project_id,
        payload,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
    )
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/script-parse-drafts",
    response_model=list[ScriptParseDraftRead],
)
async def list_script_parse_drafts(
    project_id: UUID, session: SessionDep
) -> list[ScriptParseDraftRead]:
    return await parse_drafts.list_script_parse_drafts(session, project_id)


@router.post(
    "/projects/{project_id}/script-parse-drafts",
    response_model=ScriptParseDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_script_parse_draft(
    project_id: UUID,
    payload: ScriptParseDraftCreate,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ScriptParseDraftRead:
    result = await parse_drafts.create_script_parse_draft(
        session,
        project_id,
        payload,
        idempotency_key=idempotency_key,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
        model_name="agent-structured-draft",
    )
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/script-parse-drafts/generate",
    response_model=ScriptParseDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_script_parse_draft(
    project_id: UUID,
    payload: ScriptParseRequest,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ScriptParseDraftRead:
    await get_project_or_404(session, project_id)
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
    revision_no = payload.script_revision_no or script.current_revision
    revision = await session.scalar(
        select(ScriptRevision).where(
            ScriptRevision.script_id == script.id,
            ScriptRevision.version_no == revision_no,
            ScriptRevision.project_id == project_id,
        )
    )
    if revision is None:
        raise ApiError(422, "SCRIPT_REVISION_NOT_FOUND", "剧本版本不存在")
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
    try:
        result = await request.app.state.structured_extraction.parse_script(
            {
                "episode_id": str(episode.id),
                "script_revision_no": revision_no,
                "episode": {"title": episode.title, "summary": episode.summary},
                "script": {"title": script.title, "content": revision.content},
                "known_assets": [
                    {
                        "asset_id": str(asset.id),
                        "asset_type": asset.asset_type,
                        "name": asset.name,
                    }
                    for asset in assets
                ],
            }
        )
    except AgentRuntimeError as exc:
        raise ApiError(503, exc.code, exc.message) from exc
    output = result.output
    if not isinstance(output, ScriptParseDraftCreate):
        raise ApiError(502, "MODEL_OUTPUT_INVALID", "模型未返回剧本解析草稿")
    normalized = output.model_copy(
        update={"episode_id": episode.id, "script_revision_no": revision_no}
    )
    draft = await parse_drafts.create_script_parse_draft(
        session,
        project_id,
        normalized,
        idempotency_key=idempotency_key,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
        model_name=result.model_name,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        duration_ms=result.duration_ms,
    )
    await session.commit()
    return draft


@router.post(
    "/projects/{project_id}/script-parse-drafts/{draft_id}/confirm",
    response_model=StructuredScriptVersionRead,
)
async def confirm_script_parse_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: ScriptParseConfirmRequest,
    session: SessionDep,
) -> StructuredScriptVersionRead:
    result = await parse_drafts.confirm_script_parse_draft(
        session,
        draft_id,
        project_id,
        payload,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
    )
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/continuity-scan-drafts",
    response_model=list[ContinuityScanDraftRead],
)
async def list_continuity_scan_drafts(
    project_id: UUID, session: SessionDep
) -> list[ContinuityScanDraftRead]:
    return await parse_drafts.list_continuity_scan_drafts(session, project_id)


@router.post(
    "/projects/{project_id}/continuity-scan-drafts",
    response_model=ContinuityScanDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_continuity_scan_draft(
    project_id: UUID,
    payload: ContinuityScanDraftCreate,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ContinuityScanDraftRead:
    result = await parse_drafts.create_continuity_scan_draft(
        session,
        project_id,
        payload,
        idempotency_key=idempotency_key,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
        model_name="agent-continuity-scan",
    )
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/continuity-scan-drafts/generate",
    response_model=ContinuityScanDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_continuity_scan_draft(
    project_id: UUID,
    episode_id: UUID,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ContinuityScanDraftRead:
    await get_project_or_404(session, project_id)
    episode = await session.scalar(
        select(Episode).where(
            Episode.id == episode_id,
            Episode.project_id == project_id,
            Episode.deleted_at.is_(None),
        )
    )
    if episode is None:
        raise ApiError(404, "EPISODE_NOT_FOUND", "分集不存在")
    scenes = list(
        (
            await session.scalars(
                select(Scene).where(
                    Scene.project_id == project_id,
                    Scene.episode_id == episode_id,
                    Scene.current_version_id.is_not(None),
                )
            )
        ).all()
    )
    shots = list(
        (
            await session.scalars(
                select(Shot).where(
                    Shot.project_id == project_id,
                    Shot.episode_id == episode_id,
                    Shot.current_version_id.is_not(None),
                )
            )
        ).all()
    )
    scene_versions = [await session.get(SceneVersion, scene.current_version_id) for scene in scenes]
    shot_versions = [await session.get(ShotVersion, shot.current_version_id) for shot in shots]
    try:
        result = await request.app.state.structured_extraction.scan_continuity(
            {
                "episode_id": str(episode.id),
                "episode": {"title": episode.title, "content": episode.content},
                "scenes": [
                    {
                        "scene_id": str(scene.id),
                        "scene_version_id": str(scene.current_version_id),
                        "name": scene.name,
                        "version": (
                            {
                                "summary": version.summary,
                                "time_text": version.time_text,
                                "location_text": version.location_text,
                            }
                            if version
                            else None
                        ),
                    }
                    for scene, version in zip(scenes, scene_versions, strict=True)
                ],
                "shots": [
                    {
                        "shot_id": str(shot.id),
                        "shot_version_id": str(shot.current_version_id),
                        "name": shot.name,
                        "version": (
                            {
                                "visual_action": version.visual_action,
                                "dialogue_summary": version.dialogue_summary,
                                "movement": version.movement,
                                "transition": version.transition,
                            }
                            if version
                            else None
                        ),
                    }
                    for shot, version in zip(shots, shot_versions, strict=True)
                ],
            }
        )
    except AgentRuntimeError as exc:
        raise ApiError(503, exc.code, exc.message) from exc
    output = result.output
    if not isinstance(output, ContinuityScanDraftCreate):
        raise ApiError(502, "MODEL_OUTPUT_INVALID", "模型未返回连续性扫描草稿")
    draft = await parse_drafts.create_continuity_scan_draft(
        session,
        project_id,
        output.model_copy(update={"episode_id": episode.id}),
        idempotency_key=idempotency_key,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
        model_name=result.model_name,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        duration_ms=result.duration_ms,
    )
    await session.commit()
    return draft


@router.post(
    "/projects/{project_id}/continuity-scan-drafts/{draft_id}/confirm",
    response_model=list[dict],
)
async def confirm_continuity_scan_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: ContinuityScanConfirmRequest,
    session: SessionDep,
) -> list[dict]:
    result = await parse_drafts.confirm_continuity_scan(
        session,
        draft_id,
        project_id,
        payload,
        actor_ref=str(session.info.get("actor_ref") or "development-user"),
    )
    await session.commit()
    return result
