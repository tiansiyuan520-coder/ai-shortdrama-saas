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
from app.infrastructure.database_models import (
    AgentInvocationBusinessLink,
    AgentSessionContext,
    Asset,
    Episode,
    ProductionTask,
    Script,
)
from app.infrastructure.production_governance_models import ProductionArtifact, Prompt
from app.infrastructure.production_storyboard_models import Scene, Shot, Storyboard
from app.schemas.agent import AgentBusinessLinkRead, AgentContextRead, AgentContextSelection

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
