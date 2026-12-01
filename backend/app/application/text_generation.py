from __future__ import annotations

import difflib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.authorization import authorize_project
from app.application.character_bibles import (
    create_character_bible,
    create_character_bible_version,
)
from app.application.common import get_project_or_404, utcnow
from app.application.episode_outlines import create_outline_version, get_or_create_episode_outline
from app.application.scripts import save_script_content
from app.application.story_bibles import create_story_version, get_or_create_story_bible
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.database_models import Asset, Episode, Script, ScriptRevision
from app.infrastructure.production_governance_models import ProductionArtifact, Prompt
from app.infrastructure.production_storyboard_models import Scene, Shot, Storyboard
from app.infrastructure.story_models import (
    CharacterBible,
    EpisodeOutline,
    EpisodeOutlineVersion,
    SourceDocument,
    SourceVersion,
    StoryBible,
    StoryBibleVersion,
    StructuredScriptVersion,
)
from app.infrastructure.text_generation_models import (
    TextGenerationDraft,
    TextGenerationDraftRevision,
)
from app.schemas.story_content import (
    CharacterBibleCreate,
    CharacterBibleVersionCreate,
    EpisodeOutlineVersionCreate,
    StoryBibleVersionCreate,
)
from app.schemas.studio import ScriptSave
from app.schemas.text_generation import (
    TEXT_GENERATION_TASK_TYPES,
    CharacterCardOutput,
    ContinuityCheckOutput,
    EpisodeOutlineOutput,
    LocalRewriteOutput,
    ScriptDraftOutput,
    StoryboardBreakdownOutput,
    StoryDirectionCardOutput,
    TextGenerationAcceptResult,
    TextGenerationCapabilityRead,
    TextGenerationCostStatus,
    TextGenerationDraftListRead,
    TextGenerationDraftRead,
    TextGenerationImpactRead,
    TextGenerationRequest,
    TextGenerationRevisionRead,
    TextGenerationTaskProfile,
)

ACCEPT_MODES: dict[str, str] = {
    "STORY_DIRECTION_CARD": "STORY_BIBLE_VERSION",
    "CHARACTER_CARD": "CHARACTER_BIBLE_VERSION",
    "EPISODE_OUTLINE": "EPISODE_OUTLINE_VERSION",
    "SCRIPT_DRAFT": "SCRIPT_REVISION",
    "STORYBOARD_BREAKDOWN": "PREVIEW_ONLY",
    "CONTINUITY_CHECK": "PREVIEW_ONLY",
    "LOCAL_REWRITE": "PREVIEW_ONLY",
}

OUTPUT_MODELS: dict[str, type[BaseModel]] = {
    "STORY_DIRECTION_CARD": StoryDirectionCardOutput,
    "CHARACTER_CARD": CharacterCardOutput,
    "EPISODE_OUTLINE": EpisodeOutlineOutput,
    "SCRIPT_DRAFT": ScriptDraftOutput,
    "STORYBOARD_BREAKDOWN": StoryboardBreakdownOutput,
    "CONTINUITY_CHECK": ContinuityCheckOutput,
    "LOCAL_REWRITE": LocalRewriteOutput,
}

SYSTEM_PROMPTS: dict[str, str] = {
    "STORY_DIRECTION_CARD": (
        "你是短剧故事策划。只基于输入项目、源文与现有故事资料，输出一张可执行的故事方向卡。"
        "不得虚构输入中不存在的角色资产 UUID 或既有事实。只输出 JSON Schema 要求的结构。"
    ),
    "CHARACTER_CARD": (
        "你是短剧角色策划。只基于输入角色资产与项目上下文补全角色卡。"
        "保持角色既有姓名与身份不变，不发明资产 UUID。只输出 JSON Schema 要求的结构。"
    ),
    "EPISODE_OUTLINE": (
        "你是短剧分集大纲编剧。只基于输入项目、源文、故事圣经与目标分集输出一集结构完整的大纲。"
        "不得改变已确认事实。只输出 JSON Schema 要求的结构。"
    ),
    "SCRIPT_DRAFT": (
        "你是短剧剧本编剧。只基于输入大纲、分集与角色资料输出一段可继续编辑的剧本草稿。"
        "对白需带角色名，保持场景可拍摄、事实自洽。只输出 JSON Schema 要求的结构。"
    ),
    "STORYBOARD_BREAKDOWN": (
        "你是短剧分镜师。只基于输入剧本与分集内容拆解为可拍摄镜头。"
        "每个镜头说明景别、运动、视觉动作、对白摘要与转场。只输出 JSON Schema 要求的结构。"
    ),
    "CONTINUITY_CHECK": (
        "你是短剧连贯性审校器。只报告输入资料之间可证实的角色、服装、道具、空间、时间、"
        "知情、对白与视觉冲突。没有问题时 findings 返回空数组。只输出 JSON Schema 要求的结构。"
    ),
    "LOCAL_REWRITE": (
        "你是受控剧本局部改写顾问。只对输入给定的段落或台词给出局部改写建议，"
        "保留人物与事实，不做整剧重写。只输出 JSON Schema 要求的结构。"
    ),
}

TARGET_RULES: dict[str, frozenset[str]] = {
    "STORY_DIRECTION_CARD": frozenset({"PROJECT"}),
    "CHARACTER_CARD": frozenset({"ASSET"}),
    "EPISODE_OUTLINE": frozenset({"EPISODE"}),
    "SCRIPT_DRAFT": frozenset({"EPISODE", "SCRIPT"}),
    "STORYBOARD_BREAKDOWN": frozenset({"EPISODE"}),
    "CONTINUITY_CHECK": frozenset({"EPISODE"}),
    "LOCAL_REWRITE": frozenset({"EPISODE", "SCRIPT", "SHOT"}),
}

MAX_CONTEXT_CHARS = 24_000


class TextGenerationModelResult(BaseModel):
    output: Any
    model_name: str
    provider: str
    input_tokens: int
    output_tokens: int
    duration_ms: int
    request_id: str | None = None


ModelCall = Callable[
    [type[BaseModel], str, dict[str, object]],
    Awaitable[TextGenerationModelResult],
]


@dataclass(frozen=True)
class GenerationContext:
    project_id: UUID
    organization_id: UUID
    task_type: str
    target_type: str
    target_id: UUID
    episode_id: UUID | None
    script_id: UUID | None
    asset_id: UUID | None
    source_version_id: UUID | None
    goal: str
    quality: str
    model_payload: dict[str, object]
    input_summary: str
    context_refs: dict[str, object]
    request_digest: str
    accept_mode: str


def capability_read(settings: Settings) -> TextGenerationCapabilityRead:
    available = settings.agent_provider_configured
    return TextGenerationCapabilityRead(
        available=available,
        unavailable_reason=(
            None
            if available
            else "服务端尚未配置可用的文本模型。请联系管理员配置后重试，系统不会生成占位结果。"
        ),
        auto_model=True,
        task_profiles=[
            TextGenerationTaskProfile(
                key="FAST",
                label="快速草稿",
                quality="FAST",
                description="响应更快，适合先拿到方向与结构，再由你修改。",
            ),
            TextGenerationTaskProfile(
                key="DEEP",
                label="深度创作",
                quality="DEEP",
                description="更注重结构完整与上下文一致性，耗时更长。",
            ),
        ],
        supported_task_types=list(TEXT_GENERATION_TASK_TYPES),
        cost=TextGenerationCostStatus(
            status="LEDGER_UNAVAILABLE",
            currency=None,
            amount_minor=None,
            note="文本生成尚未接入费用账本，不显示估算金额；实际 Token 与耗时在草稿中可查。",
        ),
    )


def _truncate(value: str, limit: int) -> str:
    return value if len(value) <= limit else value[:limit] + "…"


def _require_task_target(task_type: str, target_type: str) -> None:
    allowed = TARGET_RULES[task_type]
    if target_type not in allowed:
        raise ApiError(
            422,
            "TEXT_GENERATION_TASK_TARGET_MISMATCH",
            f"{task_type} 只能面向 {'/'.join(sorted(allowed))} 上下文",
            {"task_type": task_type, "target_type": target_type},
        )


async def _resolve_target(
    session: AsyncSession,
    project_id: UUID,
    payload: TextGenerationRequest,
) -> tuple[Episode | None, Script | None, Asset | None]:
    target_type = payload.target_type
    target_id = payload.target_id
    episode: Episode | None = None
    script: Script | None = None
    asset: Asset | None = None
    if target_type == "PROJECT":
        if target_id != project_id:
            raise ApiError(
                409,
                "TEXT_GENERATION_TARGET_SCOPE_CONFLICT",
                "项目级生成的目标必须是当前项目",
            )
        return None, None, None
    if target_type == "EPISODE":
        episode = await session.scalar(
            select(Episode).where(
                Episode.id == target_id,
                Episode.project_id == project_id,
                Episode.deleted_at.is_(None),
            )
        )
        if episode is None:
            raise ApiError(
                409,
                "TEXT_GENERATION_TARGET_SCOPE_CONFLICT",
                "目标分集不存在或不属于当前项目",
            )
        script = await session.get(Script, episode.script_id)
        return episode, script, None
    if target_type == "SCRIPT":
        script = await session.scalar(
            select(Script).where(
                Script.id == target_id,
                Script.project_id == project_id,
                Script.deleted_at.is_(None),
            )
        )
        if script is None:
            raise ApiError(
                409,
                "TEXT_GENERATION_TARGET_SCOPE_CONFLICT",
                "目标剧本不存在或不属于当前项目",
            )
        return None, script, None
    if target_type == "ASSET":
        asset = await session.scalar(
            select(Asset).where(
                Asset.id == target_id,
                Asset.project_id == project_id,
                Asset.deleted_at.is_(None),
            )
        )
        if asset is None:
            raise ApiError(
                409,
                "TEXT_GENERATION_TARGET_SCOPE_CONFLICT",
                "目标资产不存在或不属于当前项目",
            )
        if payload.task_type == "CHARACTER_CARD" and asset.asset_type != "character":
            raise ApiError(
                422,
                "TEXT_GENERATION_TARGET_KIND_MISMATCH",
                "角色卡必须面向当前项目中的角色资产",
            )
        return None, None, asset
    if target_type == "STORYBOARD":
        storyboard = await session.scalar(
            select(Storyboard).where(
                Storyboard.id == target_id, Storyboard.project_id == project_id
            )
        )
        if storyboard is None:
            raise ApiError(
                409,
                "TEXT_GENERATION_TARGET_SCOPE_CONFLICT",
                "目标故事板不存在或不属于当前项目",
            )
        return await session.get(Episode, storyboard.episode_id), None, None
    if target_type == "SHOT":
        shot = await session.scalar(
            select(Shot).where(Shot.id == target_id, Shot.project_id == project_id)
        )
        if shot is None:
            raise ApiError(
                409,
                "TEXT_GENERATION_TARGET_SCOPE_CONFLICT",
                "目标镜头不存在或不属于当前项目",
            )
        episode = await session.get(Episode, shot.episode_id)
        script = await session.get(Script, episode.script_id) if episode else None
        return episode, script, None
    raise ApiError(422, "TEXT_GENERATION_TARGET_INVALID", "未知目标类型")


async def _build_context(
    session: AsyncSession,
    project_id: UUID,
    payload: TextGenerationRequest,
) -> GenerationContext:
    await authorize_project(session, project_id, minimum_role="VIEWER")
    _require_task_target(payload.task_type, payload.target_type)
    project = await get_project_or_404(session, project_id)
    episode, script, asset = await _resolve_target(session, project_id, payload)

    source_document = await session.scalar(
        select(SourceDocument)
        .where(SourceDocument.project_id == project_id)
        .order_by(SourceDocument.updated_at.desc())
    )
    source_version: SourceVersion | None = None
    effective_source_version_id: UUID | None = None
    if payload.source_version_id is not None:
        source_version = await session.scalar(
            select(SourceVersion).where(
                SourceVersion.id == payload.source_version_id,
                SourceVersion.project_id == project_id,
                SourceVersion.organization_id == project.organization_id,
            )
        )
        if source_version is None:
            raise ApiError(
                409,
                "TEXT_GENERATION_SOURCE_VERSION_SCOPE_CONFLICT",
                "指定的源文版本不存在或不属于当前项目",
            )
        source_document = await session.scalar(
            select(SourceDocument).where(
                SourceDocument.id == source_version.source_document_id,
                SourceDocument.project_id == project_id,
            )
        )
        effective_source_version_id = source_version.id
    elif source_document and source_document.current_version_id:
        source_version = await session.scalar(
            select(SourceVersion).where(
                SourceVersion.id == source_document.current_version_id,
                SourceVersion.project_id == project_id,
                SourceVersion.organization_id == project.organization_id,
            )
        )
    source_text = _truncate(source_version.text_content, 8_000) if source_version else ""

    story_bible = await session.scalar(
        select(StoryBible).where(StoryBible.project_id == project_id)
    )
    story_bible_payload: dict[str, object] | None = None
    if story_bible and story_bible.current_version_id:
        sb_version = await session.get(StoryBibleVersion, story_bible.current_version_id)
        if sb_version is not None:
            story_bible_payload = {
                "premise": sb_version.premise,
                "theme": sb_version.theme,
                "logline": sb_version.logline,
                "worldview": _truncate(sb_version.worldview, 4_000),
                "core_conflict": sb_version.core_conflict,
                "tone": sb_version.tone,
            }

    outline_payload: dict[str, object] | None = None
    structured_payload: dict[str, object] | None = None
    if episode is not None:
        outline = await session.scalar(
            select(EpisodeOutline).where(
                EpisodeOutline.episode_id == episode.id,
                EpisodeOutline.project_id == project_id,
            )
        )
        if outline and outline.current_version_id:
            row = await session.get(EpisodeOutlineVersion, outline.current_version_id)
            if row is not None:
                outline_payload = {
                    "title": row.title,
                    "hook": row.hook,
                    "summary": row.summary,
                    "core_event": row.core_event,
                    "conflict": row.conflict,
                    "climax": row.climax,
                    "ending_hook": row.ending_hook,
                }
        structured = await session.scalar(
            select(StructuredScriptVersion)
            .where(
                StructuredScriptVersion.episode_id == episode.id,
                StructuredScriptVersion.project_id == project_id,
            )
            .order_by(StructuredScriptVersion.version_no.desc())
        )
        if structured is not None:
            structured_payload = {
                "id": str(structured.id),
                "version_no": structured.version_no,
                "format_tier": structured.format_tier,
            }

    characters = list(
        (
            await session.scalars(
                select(Asset)
                .where(
                    Asset.project_id == project_id,
                    Asset.deleted_at.is_(None),
                    Asset.asset_type == "character",
                )
                .order_by(Asset.name)
                .limit(60)
            )
        ).all()
    )
    character_payload = [
        {
            "asset_id": str(row.id),
            "name": row.name,
            "description": _truncate(row.description or "", 600),
        }
        for row in characters
    ]

    context: dict[str, object] = {
        "project": {
            "name": project.name,
            "project_type": project.project_type,
            "content_mode": project.project_type,
            "genre": project.genre,
            "style": project.style,
            "description": _truncate(project.description or "", 2_000),
        },
        "goal": payload.goal,
        "task_type": payload.task_type,
        "quality": payload.quality,
        "source_text": source_text,
        "story_bible": story_bible_payload,
        "characters": character_payload,
    }
    if episode is not None:
        context["episode"] = {
            "episode_id": str(episode.id),
            "episode_no": episode.episode_no,
            "title": episode.title,
            "summary": _truncate(episode.summary or "", 2_000),
            "content": _truncate(episode.content or "", 8_000),
        }
        context["outline"] = outline_payload
        context["structured_script"] = structured_payload
    if asset is not None:
        context["asset"] = {
            "asset_id": str(asset.id),
            "asset_type": asset.asset_type,
            "name": asset.name,
            "description": _truncate(asset.description or "", 2_000),
        }
    if script is not None:
        context["script"] = {
            "script_id": str(script.id),
            "title": script.title,
            "current_revision": script.current_revision,
            "status": script.status,
        }
    if payload.target_type == "SHOT":
        shot = await session.get(Shot, payload.target_id)
        if shot is not None:
            context["shot"] = {"shot_id": str(shot.id), "name": shot.name}

    summary = (
        f"{payload.task_type} · {payload.target_type} · 目标 {payload.target_id} · "
        f"{payload.quality}"
    )
    refs: dict[str, object] = {
        "project_id": str(project_id),
        "target_type": payload.target_type,
        "target_id": str(payload.target_id),
        "goal": payload.goal,
        "quality": payload.quality,
        "source_document_id": str(source_document.id) if source_document else None,
        "episode_id": str(episode.id) if episode else None,
        "script_id": str(script.id) if script else None,
        "asset_id": str(asset.id) if asset else None,
        "source_version_id": str(effective_source_version_id)
        if effective_source_version_id
        else None,
    }
    digest = content_digest(
        {
            "task_type": payload.task_type,
            "target_type": payload.target_type,
            "target_id": str(payload.target_id),
            "goal": payload.goal,
            "quality": payload.quality,
            "source_version_id": (
                str(effective_source_version_id) if effective_source_version_id else None
            ),
            "parameters": payload.parameters,
        }
    )
    return GenerationContext(
        project_id=project.id,
        organization_id=project.organization_id,
        task_type=payload.task_type,
        target_type=payload.target_type,
        target_id=payload.target_id,
        episode_id=episode.id if episode else None,
        script_id=script.id if script else None,
        asset_id=asset.id if asset else None,
        source_version_id=effective_source_version_id,
        goal=payload.goal,
        quality=payload.quality,
        model_payload=context,
        input_summary=summary,
        context_refs=refs,
        request_digest=digest,
        accept_mode=ACCEPT_MODES[payload.task_type],
    )


CONTROL_FIELDS = frozenset(
    {
        "make_current",
        "base_revision",
        "expected_current_version_id",
        "source_version_id",
        "characters",
        "sources",
    }
)


def _payload_lines(task_type: str, payload: dict[str, object]) -> list[str]:
    lines: list[str] = []
    for key in sorted(payload.keys()):
        if key in CONTROL_FIELDS:
            continue
        value = payload[key]
        if isinstance(value, list):
            lines.append(f"{key}:")
            for index, item in enumerate(value):
                if isinstance(item, dict):
                    rendered = "; ".join(f"{k}={v}" for k, v in item.items())
                    lines.append(f"  [{index}] {rendered}")
                else:
                    lines.append(f"  [{index}] {item}")
        elif isinstance(value, dict):
            lines.append(f"{key}:")
            for sub_key in sorted(value.keys()):
                lines.append(f"  {sub_key}={value[sub_key]}")
        else:
            lines.append(f"{key}: {value}")
    return lines


async def _previous_lines(
    session: AsyncSession,
    context: GenerationContext,
    current_revision_no: int,
) -> list[str]:
    if current_revision_no > 1:
        previous = await session.scalar(
            select(TextGenerationDraftRevision).where(
                TextGenerationDraftRevision.draft_id == context.target_id,
                TextGenerationDraftRevision.revision_no == current_revision_no - 1,
            )
        )
        if previous is not None:
            return _payload_lines(context.task_type, previous.structured_payload)
    try:
        if context.task_type == "STORY_DIRECTION_CARD":
            bible = await session.scalar(
                select(StoryBible).where(StoryBible.project_id == context.project_id)
            )
            if bible and bible.current_version_id:
                row = await session.get(StoryBibleVersion, bible.current_version_id)
                if row is not None:
                    return _payload_lines(
                        context.task_type,
                        StoryBibleVersionCreate(
                            premise=row.premise,
                            theme=row.theme,
                            logline=row.logline,
                            worldview=row.worldview,
                            core_conflict=row.core_conflict,
                            narrative_voice=row.narrative_voice,
                            tone=row.tone,
                            visual_premise=row.visual_premise,
                        ).model_dump(mode="json"),
                    )
        if context.task_type == "EPISODE_OUTLINE" and context.episode_id:
            outline = await session.scalar(
                select(EpisodeOutline).where(EpisodeOutline.episode_id == context.episode_id)
            )
            if outline and outline.current_version_id:
                row = await session.get(EpisodeOutlineVersion, outline.current_version_id)
                if row is not None:
                    return _payload_lines(
                        context.task_type,
                        EpisodeOutlineVersionCreate(
                            title=row.title,
                            hook=row.hook,
                            summary=row.summary,
                            core_event=row.core_event,
                            conflict=row.conflict,
                            climax=row.climax,
                            ending_hook=row.ending_hook,
                        ).model_dump(mode="json"),
                    )
        if context.task_type == "SCRIPT_DRAFT" and context.script_id:
            script = await session.get(Script, context.script_id)
            if script is not None and script.content.strip():
                return script.content.splitlines()
    except Exception:
        return []
    return []


def _diff(previous: list[str], current: list[str]) -> str:
    if not previous and not current:
        return ""
    diff_lines = list(
        difflib.unified_diff(
            previous,
            current,
            fromfile="previous",
            tofile="candidate",
            lineterm="",
        )
    )
    return "\n".join(diff_lines)


async def _impact(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    episode_id: UUID | None,
    script_id: UUID | None,
) -> TextGenerationImpactRead:
    episode_filter = [Episode.project_id == project_id, Episode.deleted_at.is_(None)]
    if script_id is not None:
        episode_filter.append(Episode.script_id == script_id)
    elif episode_id is not None:
        episode_filter.append(Episode.id == episode_id)
    episodes = int(
        await session.scalar(select(func.count()).select_from(Episode).where(*episode_filter)) or 0
    )
    if episode_id is not None:
        scenes = int(
            await session.scalar(
                select(func.count())
                .select_from(Scene)
                .where(Scene.project_id == project_id, Scene.episode_id == episode_id)
            )
            or 0
        )
        shots = int(
            await session.scalar(
                select(func.count())
                .select_from(Shot)
                .where(Shot.project_id == project_id, Shot.episode_id == episode_id)
            )
            or 0
        )
        storyboards = int(
            await session.scalar(
                select(func.count())
                .select_from(Storyboard)
                .where(
                    Storyboard.project_id == project_id,
                    Storyboard.episode_id == episode_id,
                )
            )
            or 0
        )
    else:
        scenes = int(
            await session.scalar(
                select(func.count()).select_from(Scene).where(Scene.project_id == project_id)
            )
            or 0
        )
        shots = int(
            await session.scalar(
                select(func.count()).select_from(Shot).where(Shot.project_id == project_id)
            )
            or 0
        )
        storyboards = int(
            await session.scalar(
                select(func.count())
                .select_from(Storyboard)
                .where(Storyboard.project_id == project_id)
            )
            or 0
        )
    prompts = int(
        await session.scalar(
            select(func.count()).select_from(Prompt).where(Prompt.project_id == project_id)
        )
        or 0
    )
    artifacts = int(
        await session.scalar(
            select(func.count())
            .select_from(ProductionArtifact)
            .where(ProductionArtifact.project_id == project_id)
        )
        or 0
    )
    note = "影响统计来自当前项目真实业务对象；仅供接受前判断范围。"
    if target_type == "PROJECT":
        note = "项目级故事方向影响项目内分集、分镜与画面描述；统计为当前真实对象数量。"
    return TextGenerationImpactRead(
        target_type=target_type,
        episodes=episodes,
        scenes=scenes,
        shots=shots,
        storyboards=storyboards,
        prompts=prompts,
        artifacts=artifacts,
        note=note,
    )


def _revision_read(row: TextGenerationDraftRevision) -> TextGenerationRevisionRead:
    return TextGenerationRevisionRead(
        id=row.id,
        revision_no=row.revision_no,
        origin=row.origin,
        task_profile=row.task_profile,
        input_summary=row.input_summary,
        context_refs=row.context_refs,
        source_version_id=row.source_version_id,
        structured_payload=row.structured_payload,
        diff_vs_previous=row.diff_vs_previous,
        model_name=row.model_name,
        provider=row.provider,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        duration_ms=row.duration_ms,
        request_id=row.request_id,
        status=row.status,
        error_code=row.error_code,
        error_summary=row.error_summary,
        created_at=row.created_at,
    )


def _ref_uuid(value: object) -> UUID | None:
    return UUID(str(value)) if value else None


async def draft_read(session: AsyncSession, row: TextGenerationDraft) -> TextGenerationDraftRead:
    revisions = list(
        (
            await session.scalars(
                select(TextGenerationDraftRevision)
                .where(TextGenerationDraftRevision.draft_id == row.id)
                .order_by(TextGenerationDraftRevision.revision_no.asc())
            )
        ).all()
    )
    current = next(
        (item for item in revisions if item.revision_no == row.current_revision_no),
        revisions[-1] if revisions else None,
    )
    if current is None:
        raise ApiError(500, "TEXT_GENERATION_REVISION_MISSING", "草稿缺少有效修订")
    impact = await _impact(
        session,
        row.project_id,
        row.target_type,
        _ref_uuid(current.context_refs.get("episode_id")),
        _ref_uuid(current.context_refs.get("script_id")),
    )
    return TextGenerationDraftRead(
        id=row.id,
        project_id=row.project_id,
        task_type=row.task_type,
        target_type=row.target_type,
        target_id=row.target_id,
        status=row.status,
        current_revision_no=row.current_revision_no,
        accepted_version_id=row.accepted_version_id,
        accepted_version_type=row.accepted_version_type,
        accept_mode=row.accept_mode,
        request_digest=row.request_digest,
        created_by=row.created_by,
        created_at=row.created_at,
        updated_at=row.updated_at,
        accepted_at=row.accepted_at,
        impact=impact,
        revision=_revision_read(current),
        revisions=[_revision_read(item) for item in revisions],
    )


async def _lock_idempotency(session: AsyncSession, project_id: UUID, key: str) -> None:
    lock_key = f"text-generation:{project_id}:{key}"
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(lock_key))))


def _model_settings(quality: str) -> dict[str, object]:
    if quality == "DEEP":
        return {"temperature": 0.15, "max_tokens": 6_000}
    return {"temperature": 0.35, "max_tokens": 3_000}


def _render_beat_dialogue(beat: dict[str, object]) -> list[str]:
    lines: list[str] = []
    action = beat.get("action")
    if isinstance(action, str) and action.strip():
        lines.append(action.strip())
    dialogue = beat.get("dialogue")
    if isinstance(dialogue, list):
        for item in dialogue:
            if not isinstance(item, dict):
                continue
            character = str(item.get("character") or "").strip()
            text = str(item.get("line") or "").strip()
            if not text:
                continue
            lines.append(f"{character}：{text}" if character else text)
    return lines


def _render_script_payload(payload: dict[str, object]) -> dict[str, object]:
    """Render a model-supplied screenplay structure into readable plain-text content."""

    content = payload.get("content")
    if not isinstance(content, str):
        return payload
    stripped = content.strip()
    if stripped.startswith('"'):
        try:
            decoded = json.loads(stripped)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, str):
            payload = {**payload, "content": decoded}
            content = decoded
            stripped = decoded.strip()
    if not stripped.startswith("{"):
        return {
            **payload,
            "content": (content.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\n")),
        }
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        return payload
    if not isinstance(parsed, dict):
        return payload
    beats = parsed.get("beats")
    if not isinstance(beats, list) or not beats:
        return payload
    scene = parsed.get("scene") if isinstance(parsed.get("scene"), dict) else {}
    heading_parts = [
        str(scene.get("scene_no") or "").strip(),
        str(scene.get("slug") or "").strip(),
        str(scene.get("time") or "").strip(),
    ]
    heading = " ／ ".join(part for part in heading_parts if part) or "场景"
    rendered = [heading]
    location = str(scene.get("location") or "").strip()
    if location:
        rendered.append(f"地点：{location}")
    rendered.append("")
    for beat in beats:
        if not isinstance(beat, dict):
            continue
        rendered.append("")
        rendered.extend(_render_beat_dialogue(beat))
    ending = parsed.get("ending_note")
    if isinstance(ending, str) and ending.strip():
        rendered.extend(["", f"（{ending.strip()}）"])
    return {**payload, "content": "\n".join(rendered).strip() + "\n"}


def _normalize_output(task_type: str, output: BaseModel) -> dict[str, object]:
    output_type = OUTPUT_MODELS[task_type]
    if not isinstance(output, output_type):
        raise ApiError(502, "TEXT_GENERATION_OUTPUT_INVALID", "模型未返回预期结构")
    structured = output.model_dump(mode="json")
    if task_type == "SCRIPT_DRAFT":
        structured = _render_script_payload(structured)
    if not structured:
        raise ApiError(502, "TEXT_GENERATION_OUTPUT_EMPTY", "模型返回了空结果")
    if task_type == "SCRIPT_DRAFT" and not str(structured.get("content") or "").strip():
        raise ApiError(502, "TEXT_GENERATION_OUTPUT_EMPTY", "剧本草稿正文为空")
    return structured


async def generate_draft(
    session: AsyncSession,
    settings: Settings,
    project_id: UUID,
    payload: TextGenerationRequest,
    *,
    idempotency_key: str,
    actor_ref: str,
    model_call: ModelCall,
) -> TextGenerationDraftRead:
    await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")
    if not settings.agent_provider_configured:
        raise ApiError(
            503,
            "TEXT_GENERATION_MODEL_UNAVAILABLE",
            "服务端尚未配置可用的文本模型，不会生成占位结果。",
        )
    await _lock_idempotency(session, project_id, idempotency_key)
    context = await _build_context(session, project_id, payload)
    existing = await session.scalar(
        select(TextGenerationDraft).where(
            TextGenerationDraft.project_id == project_id,
            TextGenerationDraft.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_digest != context.request_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能提交不同的文本生成请求")
        return await draft_read(session, existing)

    output_type = OUTPUT_MODELS[payload.task_type]
    try:
        result = await model_call(
            output_type,
            SYSTEM_PROMPTS[payload.task_type],
            {**context.model_payload, "model_settings": _model_settings(payload.quality)},
        )
    except ValidationError as exc:
        raise ApiError(502, "TEXT_GENERATION_OUTPUT_INVALID", "模型输出未通过结构校验") from exc
    structured = _normalize_output(payload.task_type, result.output)

    previous = await _previous_lines(session, context, 1)
    draft_row = TextGenerationDraft(
        organization_id=context.organization_id,
        project_id=project_id,
        task_type=payload.task_type,
        target_type=payload.target_type,
        target_id=payload.target_id,
        status="DRAFT",
        current_revision_no=1,
        accept_mode=context.accept_mode,
        idempotency_key=idempotency_key,
        request_digest=context.request_digest,
        created_by=actor_ref[:120],
    )
    session.add(draft_row)
    await session.flush()
    revision = TextGenerationDraftRevision(
        organization_id=context.organization_id,
        project_id=project_id,
        draft_id=draft_row.id,
        revision_no=1,
        origin="MODEL",
        task_profile=payload.quality,
        input_summary=context.input_summary,
        context_refs=context.context_refs,
        source_version_id=context.source_version_id,
        structured_payload=structured,
        diff_vs_previous=_diff(previous, _payload_lines(payload.task_type, structured)),
        model_name=result.model_name[:160],
        provider=result.provider[:60],
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        duration_ms=result.duration_ms,
        request_id=result.request_id,
        status="DRAFT",
        created_by=actor_ref[:120],
    )
    session.add(revision)
    await session.flush()
    return await draft_read(session, draft_row)


async def _get_draft_locked(
    session: AsyncSession, project_id: UUID, draft_id: UUID
) -> TextGenerationDraft:
    await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")
    row = await session.scalar(
        select(TextGenerationDraft)
        .where(
            TextGenerationDraft.id == draft_id,
            TextGenerationDraft.project_id == project_id,
        )
        .with_for_update()
    )
    if row is None:
        raise ApiError(404, "TEXT_GENERATION_DRAFT_NOT_FOUND", "文本生成草稿不存在")
    return row


async def list_drafts(
    session: AsyncSession,
    project_id: UUID,
    *,
    task_type: str | None = None,
    target_id: UUID | None = None,
) -> TextGenerationDraftListRead:
    await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="VIEWER")
    statement = select(TextGenerationDraft).where(TextGenerationDraft.project_id == project_id)
    if task_type:
        statement = statement.where(TextGenerationDraft.task_type == task_type)
    if target_id:
        statement = statement.where(TextGenerationDraft.target_id == target_id)
    rows = list(
        (await session.scalars(statement.order_by(TextGenerationDraft.created_at.desc()))).all()
    )
    items = [await draft_read(session, row) for row in rows]
    return TextGenerationDraftListRead(items=items, total=len(items))


async def get_draft(
    session: AsyncSession, project_id: UUID, draft_id: UUID
) -> TextGenerationDraftRead:
    await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="VIEWER")
    row = await session.scalar(
        select(TextGenerationDraft).where(
            TextGenerationDraft.id == draft_id,
            TextGenerationDraft.project_id == project_id,
        )
    )
    if row is None:
        raise ApiError(404, "TEXT_GENERATION_DRAFT_NOT_FOUND", "文本生成草稿不存在")
    return await draft_read(session, row)


async def regenerate_draft(
    session: AsyncSession,
    settings: Settings,
    project_id: UUID,
    draft_id: UUID,
    *,
    goal: str | None,
    quality: str | None,
    actor_ref: str,
    model_call: ModelCall,
) -> TextGenerationDraftRead:
    if not settings.agent_provider_configured:
        raise ApiError(
            503,
            "TEXT_GENERATION_MODEL_UNAVAILABLE",
            "服务端尚未配置可用的文本模型，不会生成占位结果。",
        )
    row = await _get_draft_locked(session, project_id, draft_id)
    if row.status != "DRAFT":
        raise ApiError(409, "TEXT_GENERATION_DRAFT_NOT_EDITABLE", "该草稿已处理，不能重新生成")
    current = await session.scalar(
        select(TextGenerationDraftRevision).where(
            TextGenerationDraftRevision.draft_id == row.id,
            TextGenerationDraftRevision.revision_no == row.current_revision_no,
        )
    )
    if current is None:
        raise ApiError(500, "TEXT_GENERATION_REVISION_MISSING", "草稿缺少有效修订")
    effective_goal = goal or str(current.context_refs.get("goal") or "")
    effective_quality = quality or str(current.context_refs.get("quality") or "FAST")
    if not effective_goal.strip():
        raise ApiError(422, "TEXT_GENERATION_GOAL_REQUIRED", "重新生成需要生成目标")
    payload = TextGenerationRequest(
        task_type=row.task_type,
        target_type=row.target_type,
        target_id=row.target_id,
        goal=effective_goal,
        quality=effective_quality,
        source_version_id=current.source_version_id,
    )
    context = await _build_context(session, project_id, payload)
    output_type = OUTPUT_MODELS[row.task_type]
    try:
        result = await model_call(
            output_type,
            SYSTEM_PROMPTS[row.task_type],
            {**context.model_payload, "model_settings": _model_settings(effective_quality)},
        )
    except ValidationError as exc:
        raise ApiError(502, "TEXT_GENERATION_OUTPUT_INVALID", "模型输出未通过结构校验") from exc
    structured = _normalize_output(row.task_type, result.output)
    next_no = row.current_revision_no + 1
    revision = TextGenerationDraftRevision(
        organization_id=row.organization_id,
        project_id=project_id,
        draft_id=row.id,
        revision_no=next_no,
        origin="MODEL",
        task_profile=effective_quality,
        input_summary=context.input_summary,
        context_refs=context.context_refs,
        source_version_id=context.source_version_id,
        structured_payload=structured,
        diff_vs_previous=_diff(
            _payload_lines(row.task_type, current.structured_payload),
            _payload_lines(row.task_type, structured),
        ),
        model_name=result.model_name[:160],
        provider=result.provider[:60],
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        duration_ms=result.duration_ms,
        request_id=result.request_id,
        status="DRAFT",
        created_by=actor_ref[:120],
    )
    session.add(revision)
    row.current_revision_no = next_no
    row.updated_at = utcnow()
    await session.flush()
    return await draft_read(session, row)


async def revise_draft(
    session: AsyncSession,
    project_id: UUID,
    draft_id: UUID,
    *,
    structured_payload: dict[str, object],
    note: str,
    actor_ref: str,
) -> TextGenerationDraftRead:
    row = await _get_draft_locked(session, project_id, draft_id)
    if row.status != "DRAFT":
        raise ApiError(409, "TEXT_GENERATION_DRAFT_NOT_EDITABLE", "该草稿已处理，不能继续修改")
    output_type = OUTPUT_MODELS[row.task_type]
    try:
        validated = output_type.model_validate(structured_payload)
    except ValidationError as exc:
        raise ApiError(422, "TEXT_GENERATION_EDIT_INVALID", "局部修改内容未通过结构校验") from exc
    current = await session.scalar(
        select(TextGenerationDraftRevision).where(
            TextGenerationDraftRevision.draft_id == row.id,
            TextGenerationDraftRevision.revision_no == row.current_revision_no,
        )
    )
    next_no = row.current_revision_no + 1
    structured = _normalize_output(row.task_type, validated)
    revision = TextGenerationDraftRevision(
        organization_id=row.organization_id,
        project_id=project_id,
        draft_id=row.id,
        revision_no=next_no,
        origin="USER_EDIT",
        task_profile=current.task_profile if current else "FAST",
        input_summary=(note or "人工局部修改")[:500],
        context_refs=current.context_refs if current else {},
        source_version_id=current.source_version_id if current else None,
        structured_payload=structured,
        diff_vs_previous=_diff(
            _payload_lines(row.task_type, current.structured_payload) if current else [],
            _payload_lines(row.task_type, structured),
        ),
        model_name="",
        provider="",
        input_tokens=0,
        output_tokens=0,
        duration_ms=0,
        status="DRAFT",
        created_by=actor_ref[:120],
    )
    session.add(revision)
    row.current_revision_no = next_no
    row.updated_at = utcnow()
    await session.flush()
    return await draft_read(session, row)


async def reject_draft(
    session: AsyncSession,
    project_id: UUID,
    draft_id: UUID,
    *,
    reason: str,
) -> TextGenerationDraftRead:
    row = await _get_draft_locked(session, project_id, draft_id)
    if row.status == "ACCEPTED":
        raise ApiError(409, "TEXT_GENERATION_DRAFT_ALREADY_ACCEPTED", "已接受的草稿不能放弃")
    if row.status != "REJECTED":
        row.status = "REJECTED"
        row.updated_at = utcnow()
        await session.flush()
    return await draft_read(session, row)


async def _accept_story_bible(
    session: AsyncSession,
    context: GenerationContext,
    structured: dict[str, object],
    actor_ref: str,
) -> tuple[UUID, str]:
    bible = await get_or_create_story_bible(session, context.project_id, lock=True)
    version = await create_story_version(
        session,
        context.project_id,
        StoryBibleVersionCreate(
            **structured,
            source_version_id=context.source_version_id,
            make_current=True,
            base_revision=bible.revision,
            expected_current_version_id=bible.current_version_id,
        ),
        actor_ref=actor_ref,
    )
    return version.id, "STORY_BIBLE_VERSION"


async def _accept_character_bible(
    session: AsyncSession,
    context: GenerationContext,
    structured: dict[str, object],
    actor_ref: str,
) -> tuple[UUID, str]:
    if context.asset_id is None:
        raise ApiError(422, "TEXT_GENERATION_TARGET_REQUIRED", "角色卡必须绑定真实角色资产")
    bible = await session.scalar(
        select(CharacterBible).where(
            CharacterBible.project_id == context.project_id,
            CharacterBible.asset_id == context.asset_id,
        )
    )
    if bible is None:
        bible = await create_character_bible(
            session,
            context.project_id,
            CharacterBibleCreate(asset_id=context.asset_id),
        )
    await session.refresh(bible)
    version = await create_character_bible_version(
        session,
        bible.id,
        context.project_id,
        CharacterBibleVersionCreate(
            **structured,
            make_current=True,
            base_revision=bible.revision,
            expected_current_version_id=bible.current_version_id,
        ),
        actor_ref=actor_ref,
    )
    return version.id, "CHARACTER_BIBLE_VERSION"


async def _accept_outline(
    session: AsyncSession,
    context: GenerationContext,
    structured: dict[str, object],
    actor_ref: str,
) -> tuple[UUID, str]:
    if context.episode_id is None:
        raise ApiError(422, "TEXT_GENERATION_TARGET_REQUIRED", "大纲必须绑定真实分集")
    outline = await get_or_create_episode_outline(
        session, context.episode_id, context.project_id, lock=True
    )
    version = await create_outline_version(
        session,
        context.episode_id,
        context.project_id,
        EpisodeOutlineVersionCreate(
            **structured,
            make_current=True,
            base_revision=outline.revision,
            expected_current_version_id=outline.current_version_id,
        ),
        actor_ref=actor_ref,
    )
    return version.id, "EPISODE_OUTLINE_VERSION"


async def _accept_script(
    session: AsyncSession,
    context: GenerationContext,
    structured: dict[str, object],
    actor_ref: str,
) -> tuple[UUID, str]:
    if context.script_id is None:
        raise ApiError(422, "TEXT_GENERATION_TARGET_REQUIRED", "剧本草稿必须绑定真实剧本")
    content = str(structured.get("content") or "")
    if not content.strip():
        raise ApiError(422, "TEXT_GENERATION_OUTPUT_EMPTY", "剧本草稿正文为空")
    script = await save_script_content(
        session,
        context.script_id,
        ScriptSave(
            content=content,
            note=f"AI 文本生成草稿（{context.task_type}）",
            status=None,
        ),
    )
    revision = await session.scalar(
        select(ScriptRevision)
        .where(
            ScriptRevision.script_id == context.script_id,
            ScriptRevision.version_no == script.current_revision,
        )
        .order_by(ScriptRevision.created_at.desc())
    )
    if revision is None:
        raise ApiError(500, "TEXT_GENERATION_ACCEPT_FAILED", "剧本版本创建后无法读取")
    return revision.id, "SCRIPT_REVISION"


async def accept_draft(
    session: AsyncSession,
    project_id: UUID,
    draft_id: UUID,
    *,
    expected_revision_no: int | None,
    actor_ref: str,
) -> TextGenerationAcceptResult:
    row = await _get_draft_locked(session, project_id, draft_id)
    current = await session.scalar(
        select(TextGenerationDraftRevision).where(
            TextGenerationDraftRevision.draft_id == row.id,
            TextGenerationDraftRevision.revision_no == row.current_revision_no,
        )
    )
    if current is None:
        raise ApiError(500, "TEXT_GENERATION_REVISION_MISSING", "草稿缺少有效修订")
    impact = await _impact(
        session,
        row.project_id,
        row.target_type,
        _ref_uuid(current.context_refs.get("episode_id")),
        _ref_uuid(current.context_refs.get("script_id")),
    )
    if row.status == "ACCEPTED":
        return TextGenerationAcceptResult(
            draft_id=row.id,
            status=row.status,
            accepted_version_id=row.accepted_version_id,
            accepted_version_type=row.accepted_version_type,
            impact=impact,
            already_applied=True,
        )
    if row.status == "REJECTED":
        raise ApiError(409, "TEXT_GENERATION_DRAFT_REJECTED", "已放弃的草稿不能接受")
    if expected_revision_no is not None and expected_revision_no != row.current_revision_no:
        raise ApiError(
            409,
            "TEXT_GENERATION_REVISION_STALE",
            "草稿已更新，请刷新后再接受最新修订",
            {
                "current_revision_no": row.current_revision_no,
                "expected_revision_no": expected_revision_no,
            },
        )
    mode = ACCEPT_MODES[row.task_type]
    if mode == "PREVIEW_ONLY":
        raise ApiError(
            409,
            "TEXT_GENERATION_ACCEPT_NOT_SUPPORTED",
            "该生成类型当前仅作为预览/建议，请使用对应的正式编辑或审核流程创建版本。",
            {"task_type": row.task_type, "accept_mode": mode},
        )
    context = GenerationContext(
        project_id=row.project_id,
        organization_id=row.organization_id,
        task_type=row.task_type,
        target_type=row.target_type,
        target_id=row.target_id,
        episode_id=_ref_uuid(current.context_refs.get("episode_id")),
        script_id=_ref_uuid(current.context_refs.get("script_id")),
        asset_id=_ref_uuid(current.context_refs.get("asset_id")),
        source_version_id=current.source_version_id,
        goal=str(current.context_refs.get("goal") or ""),
        quality=current.task_profile,
        model_payload={},
        input_summary=current.input_summary,
        context_refs=current.context_refs,
        request_digest=row.request_digest,
        accept_mode=mode,
    )
    structured = current.structured_payload
    if mode == "STORY_BIBLE_VERSION":
        version_id, version_type = await _accept_story_bible(
            session, context, structured, actor_ref
        )
    elif mode == "CHARACTER_BIBLE_VERSION":
        version_id, version_type = await _accept_character_bible(
            session, context, structured, actor_ref
        )
    elif mode == "EPISODE_OUTLINE_VERSION":
        version_id, version_type = await _accept_outline(session, context, structured, actor_ref)
    elif mode == "SCRIPT_REVISION":
        version_id, version_type = await _accept_script(session, context, structured, actor_ref)
    else:
        raise ApiError(409, "TEXT_GENERATION_ACCEPT_NOT_SUPPORTED", "未知接受方式")
    row.status = "ACCEPTED"
    row.accepted_version_id = version_id
    row.accepted_version_type = version_type
    row.accepted_at = utcnow()
    row.updated_at = utcnow()
    await session.flush()
    return TextGenerationAcceptResult(
        draft_id=row.id,
        status=row.status,
        accepted_version_id=version_id,
        accepted_version_type=version_type,
        impact=impact,
    )
