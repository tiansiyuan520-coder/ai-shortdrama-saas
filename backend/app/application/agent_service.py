from __future__ import annotations

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.agent_business_links import (
    get_run_context_snapshot,
    list_run_business_links,
    list_session_contexts,
    persist_run_context_snapshot,
    persist_session_contexts,
)
from app.application.agent_tools import ToolRegistry
from app.application.authorization import actor_from_session
from app.application.common import get_project_or_404, utcnow
from app.application.production_profiles import get_profile
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.agent_profiles import PROFILES, scoped_tool_scope
from app.domain.agent_runtime import validate_run_transition
from app.infrastructure.agent_mcp import mcp_test_worker
from app.infrastructure.agent_skills import SkillRegistry
from app.infrastructure.database_models import (
    AgentApproval,
    AgentDefinition,
    AgentDefinitionVersion,
    AgentMcpConnection,
    AgentMessage,
    AgentRun,
    AgentRunEvent,
    AgentSession,
    AgentStep,
    AgentToolInvocation,
)
from app.schemas.agent import (
    AgentApprovalDecision,
    AgentApprovalRead,
    AgentBusinessLinkRead,
    AgentContextRead,
    AgentMcpConnectionRead,
    AgentMcpTestRead,
    AgentMessageCreate,
    AgentMessagePostRead,
    AgentMessageRead,
    AgentProfileRead,
    AgentRunContextSnapshotRead,
    AgentRunEventRead,
    AgentRunRead,
    AgentSessionCreate,
    AgentSessionRead,
    AgentSkillRead,
    AgentStepRead,
    ApprovalStatus,
    ToolManifestRead,
)


def _content_digest(content: str) -> str:
    return sha256(content.encode("utf-8")).hexdigest()


async def session_dto(
    session: AsyncSession,
    agent_session: AgentSession,
    *,
    context: list[AgentContextRead] | None = None,
) -> AgentSessionRead:
    return AgentSessionRead(
        id=agent_session.id,
        project_id=agent_session.project_id,
        user_ref=agent_session.user_ref,
        profile_slug=agent_session.profile_slug,
        title=agent_session.title,
        status=agent_session.status,
        model_policy=agent_session.model_policy,
        tool_scope_snapshot=agent_session.tool_scope_snapshot,
        skill_allowlist=agent_session.skill_allowlist,
        budget_limit_tokens=agent_session.budget_limit_tokens,
        production_type=agent_session.production_type,
        generation_route=agent_session.generation_route,
        capability_status=agent_session.capability_status,
        context=(
            context
            if context is not None
            else await list_session_contexts(session, agent_session.id)
        ),
        created_at=agent_session.created_at,
        updated_at=agent_session.updated_at,
    )


def _run_dto(
    run: AgentRun,
    *,
    context_snapshot: AgentRunContextSnapshotRead | None = None,
) -> AgentRunRead:
    dto = AgentRunRead.model_validate(run)
    if context_snapshot is not None:
        dto = dto.model_copy(update={"context_snapshot": context_snapshot})
    return dto


def _message_dto(message: AgentMessage) -> AgentMessageRead:
    return AgentMessageRead.model_validate(message)


async def get_session_or_404(session: AsyncSession, session_id: UUID) -> AgentSession:
    agent_session = await session.scalar(
        select(AgentSession).where(
            AgentSession.id == session_id,
            AgentSession.status != "archived",
        )
    )
    if agent_session is None:
        raise ApiError(404, "AGENT_SESSION_NOT_FOUND", "Agent Session 不存在或无权访问")
    await get_project_or_404(session, agent_session.project_id)
    return agent_session


async def ensure_project_registry(session: AsyncSession, project_id: UUID) -> None:
    project = await get_project_or_404(session, project_id)
    for profile in PROFILES.values():
        definition = await session.scalar(
            select(AgentDefinition).where(
                AgentDefinition.organization_id == project.organization_id,
                AgentDefinition.project_id == project.id,
                AgentDefinition.slug == profile.slug,
            )
        )
        if definition is None:
            definition = AgentDefinition(
                organization_id=project.organization_id,
                project_id=project.id,
                slug=profile.slug,
                name=profile.name,
                description=profile.description,
                active=True,
            )
            session.add(definition)
            await session.flush()
        version = await session.scalar(
            select(AgentDefinitionVersion).where(
                AgentDefinitionVersion.definition_id == definition.id,
                AgentDefinitionVersion.version == profile.version,
            )
        )
        if version is None:
            session.add(
                AgentDefinitionVersion(
                    organization_id=project.organization_id,
                    project_id=project.id,
                    definition_id=definition.id,
                    version=profile.version,
                    system_prompt=profile.system_prompt,
                    skill_allowlist=list(profile.skill_allowlist),
                    tool_scope=list(profile.tool_scope),
                    model_policy=profile.model_policy,
                )
            )
        else:
            if list(version.tool_scope) != list(profile.tool_scope):
                version.tool_scope = list(profile.tool_scope)
            if list(version.skill_allowlist) != list(profile.skill_allowlist):
                version.skill_allowlist = list(profile.skill_allowlist)
    connection = await session.scalar(
        select(AgentMcpConnection).where(
            AgentMcpConnection.organization_id == project.organization_id,
            AgentMcpConnection.project_id == project.id,
            AgentMcpConnection.name == "local-development-whitelist",
        )
    )
    if connection is None:
        session.add(
            AgentMcpConnection(
                organization_id=project.organization_id,
                project_id=project.id,
                name="local-development-whitelist",
                transport="stdio",
                server_ref="app.agent.mcp_test_server",
                allowed_tools=["echo_project", "server_info"],
                status="enabled",
                config={"environment": "development", "external_content_trusted": False},
            )
        )
    await session.flush()


async def create_session(
    session: AsyncSession,
    project_id: UUID,
    payload: AgentSessionCreate,
    settings: Settings,
) -> AgentSessionRead:
    if payload.profile_slug not in PROFILES:
        raise ApiError(400, "AGENT_PROFILE_NOT_FOUND", "Agent Profile 不存在")
    await ensure_project_registry(session, project_id)
    project = await get_project_or_404(session, project_id)
    actor = actor_from_session(session)
    profile = PROFILES[payload.profile_slug]
    production_profile = await get_profile(session, project_id)
    definition_version = await session.scalar(
        select(AgentDefinitionVersion)
        .join(AgentDefinition, AgentDefinition.id == AgentDefinitionVersion.definition_id)
        .where(
            AgentDefinition.organization_id == project.organization_id,
            AgentDefinition.project_id == project.id,
            AgentDefinition.slug == payload.profile_slug,
            AgentDefinitionVersion.version == profile.version,
        )
    )
    if definition_version is None:
        raise ApiError(500, "AGENT_DEFINITION_UNAVAILABLE", "Agent Definition 未正确初始化")
    model_policy = {
        **profile.model_policy,
        "provider": settings.normalized_agent_provider,
        "model": settings.agent_model.strip(),
        "thinking_enabled": settings.agent_thinking_enabled,
    }
    tool_scope_snapshot = list(
        scoped_tool_scope(
            profile,
            {selection.target_type.upper() for selection in payload.context},
        )
    )
    agent_session = AgentSession(
        organization_id=project.organization_id,
        project_id=project.id,
        user_ref=actor.user_ref,
        definition_version_id=definition_version.id,
        profile_slug=profile.slug,
        production_type=production_profile.production_type,
        generation_route=production_profile.generation_route,
        capability_status=production_profile.capability_status,
        title=payload.title,
        status="created",
        model_policy=model_policy,
        tool_scope_snapshot=tool_scope_snapshot,
        skill_allowlist=list(profile.skill_allowlist),
        budget_limit_tokens=payload.budget_limit_tokens,
    )
    session.add(agent_session)
    await session.flush()
    context_rows = await persist_session_contexts(
        session,
        organization_id=project.organization_id,
        project_id=project.id,
        session_id=agent_session.id,
        selections=payload.context,
    )
    return await session_dto(
        session,
        agent_session,
        context=[
            AgentContextRead(
                target_type=row.target_type,
                target_id=row.target_id,
                target_version_id=row.target_version_id,
                role=row.role,
                ordinal=row.ordinal,
                label=row.label,
                route=row.route,
            )
            for row in context_rows
        ],
    )


async def list_sessions(
    session: AsyncSession, project_id: UUID, *, limit: int = 50
) -> list[AgentSessionRead]:
    await get_project_or_404(session, project_id)
    rows = list(
        (
            await session.scalars(
                select(AgentSession)
                .where(
                    AgentSession.project_id == project_id,
                    AgentSession.status != "archived",
                )
                .order_by(AgentSession.updated_at.desc())
                .limit(limit)
            )
        ).all()
    )
    return [await session_dto(session, row) for row in rows]


async def get_session_read(
    session: AsyncSession,
    session_id: UUID,
) -> AgentSessionRead:
    agent_session = await get_session_or_404(session, session_id)
    return await session_dto(session, agent_session)


async def list_agent_business_links(
    session: AsyncSession,
    run_id: UUID,
    project_id: UUID,
) -> list[AgentBusinessLinkRead]:
    return await list_run_business_links(session, run_id, project_id)


async def get_run_or_404(session: AsyncSession, run_id: UUID) -> AgentRun:
    run = await session.scalar(select(AgentRun).where(AgentRun.id == run_id))
    if run is None:
        raise ApiError(404, "AGENT_RUN_NOT_FOUND", "Agent Run 不存在或无权访问")
    await get_project_or_404(session, run.project_id)
    return run


async def list_session_messages(session: AsyncSession, session_id: UUID) -> list[AgentMessageRead]:
    await get_session_or_404(session, session_id)
    rows = list(
        (
            await session.scalars(
                select(AgentMessage)
                .where(AgentMessage.session_id == session_id)
                .order_by(AgentMessage.created_at.asc())
            )
        ).all()
    )
    return [_message_dto(row) for row in rows]


async def list_session_runs(session: AsyncSession, session_id: UUID) -> list[AgentRunRead]:
    agent_session = await get_session_or_404(session, session_id)
    rows = list(
        (
            await session.scalars(
                select(AgentRun)
                .where(AgentRun.session_id == session_id)
                .order_by(AgentRun.created_at.desc())
            )
        ).all()
    )
    results: list[AgentRunRead] = []
    for row in rows:
        snap = await get_run_context_snapshot(session, row.id, agent_session.project_id)
        results.append(_run_dto(row, context_snapshot=snap))
    return results


async def get_run_read(session: AsyncSession, run_id: UUID) -> AgentRunRead:
    run = await get_run_or_404(session, run_id)
    snap = await get_run_context_snapshot(session, run.id, run.project_id)
    return _run_dto(run, context_snapshot=snap)


async def get_run_snapshot_read(
    session: AsyncSession, run_id: UUID
) -> AgentRunContextSnapshotRead | None:
    run = await get_run_or_404(session, run_id)
    return await get_run_context_snapshot(session, run.id, run.project_id)


async def append_event(
    session: AsyncSession,
    run: AgentRun,
    event_type: str,
    payload: dict[str, Any] | None = None,
    *,
    actor_ref: str = "agent-worker",
) -> AgentRunEvent:
    next_seq = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(AgentRunEvent.seq), 0)).where(
                    AgentRunEvent.run_id == run.id
                )
            )
            or 0
        )
        + 1
    )
    event = AgentRunEvent(
        organization_id=run.organization_id,
        project_id=run.project_id,
        run_id=run.id,
        seq=next_seq,
        event_type=event_type,
        payload=payload or {},
        actor_ref=actor_ref,
    )
    session.add(event)
    await session.flush()
    return event


async def create_message_and_run(
    session: AsyncSession, session_id: UUID, payload: AgentMessageCreate
) -> AgentMessagePostRead:
    agent_session = await get_session_or_404(session, session_id)
    unavailable = set(payload.skill_ids) - set(agent_session.skill_allowlist)
    if unavailable:
        raise ApiError(
            400,
            "AGENT_SKILL_NOT_ALLOWED",
            "所选 Skill 不在当前 Agent Session 的 allowlist 中",
            {"skill_ids": sorted(unavailable)},
        )
    profile = PROFILES.get(agent_session.profile_slug)
    if profile is None:
        raise ApiError(500, "AGENT_PROFILE_UNAVAILABLE", "Agent Profile 定义不可用")
    message = AgentMessage(
        organization_id=agent_session.organization_id,
        project_id=agent_session.project_id,
        session_id=agent_session.id,
        role="user",
        content=payload.content,
        content_digest=_content_digest(payload.content),
    )
    session.add(message)
    await session.flush()
    run = AgentRun(
        organization_id=agent_session.organization_id,
        project_id=agent_session.project_id,
        session_id=agent_session.id,
        definition_version_id=agent_session.definition_version_id,
        profile_slug=agent_session.profile_slug,
        goal=payload.content,
        status="queued",
        plan={"selected_skill_ids": payload.skill_ids},
        result_summary="",
        model_policy=agent_session.model_policy,
        tool_scope_snapshot=agent_session.tool_scope_snapshot,
        budget_limit_tokens=agent_session.budget_limit_tokens,
        max_attempts=3,
    )
    session.add(run)
    await session.flush()
    message.run_id = run.id
    snapshot: AgentRunContextSnapshotRead | None = None
    if payload.canvas_context is not None:
        snapshot = await persist_run_context_snapshot(
            session,
            organization_id=agent_session.organization_id,
            project_id=agent_session.project_id,
            session_id=agent_session.id,
            run_id=run.id,
            canvas_context=payload.canvas_context,
        )
    agent_session.status = "active"
    if agent_session.title == "新对话":
        agent_session.title = payload.content.strip().splitlines()[0][:40]
    await append_event(
        session,
        run,
        "run.queued",
        {
            "profile": agent_session.profile_slug,
            "selected_skill_ids": payload.skill_ids,
            "goal_preview": payload.content[:240],
            "workflow_id": str(snapshot.workflow_id) if snapshot and snapshot.workflow_id else None,
            "selected_node_ids": snapshot.selected_node_ids if snapshot else [],
        },
        actor_ref="agent-api",
    )
    await session.flush()
    return AgentMessagePostRead(
        message=_message_dto(message),
        run=_run_dto(run, context_snapshot=snapshot),
    )


async def list_steps(session: AsyncSession, run_id: UUID) -> list[AgentStepRead]:
    await get_run_or_404(session, run_id)
    rows = list(
        (
            await session.scalars(
                select(AgentStep)
                .where(AgentStep.run_id == run_id)
                .order_by(AgentStep.step_no.asc())
            )
        ).all()
    )
    return [AgentStepRead.model_validate(row) for row in rows]


async def list_events(
    session: AsyncSession, run_id: UUID, *, after_seq: int = 0
) -> list[AgentRunEventRead]:
    await get_run_or_404(session, run_id)
    rows = list(
        (
            await session.scalars(
                select(AgentRunEvent)
                .where(AgentRunEvent.run_id == run_id, AgentRunEvent.seq > after_seq)
                .order_by(AgentRunEvent.seq.asc())
            )
        ).all()
    )
    return [AgentRunEventRead.model_validate(row) for row in rows]


async def cancel_run(
    session: AsyncSession, run_id: UUID, actor_ref: str = "development-user"
) -> AgentRunRead:
    run = await session.scalar(select(AgentRun).where(AgentRun.id == run_id).with_for_update())
    if run is None:
        raise ApiError(404, "AGENT_RUN_NOT_FOUND", "Agent Run 不存在或无权访问")
    if run.status in {"completed", "failed", "cancelled"}:
        raise ApiError(409, "AGENT_RUN_TERMINAL", "Agent Run 已结束，不能取消")
    previous_status = run.status
    validate_run_transition(run.status, "cancelled")
    now = utcnow()
    run.status = "cancelled"
    run.cancel_requested_at = now
    run.finished_at = now
    run.lease_owner = None
    run.lease_expires_at = None
    await session.execute(
        update(AgentApproval)
        .where(AgentApproval.run_id == run.id, AgentApproval.status == "pending")
        .values(status="cancelled", decided_at=now, reason="Run 已取消")
    )
    await session.execute(
        update(AgentToolInvocation)
        .where(
            AgentToolInvocation.run_id == run.id,
            AgentToolInvocation.status.in_(["pending_approval", "approved", "running"]),
        )
        .values(status="cancelled", finished_at=now, error_code="RUN_CANCELLED")
    )
    await session.execute(
        update(AgentStep)
        .where(
            AgentStep.run_id == run.id,
            AgentStep.status.in_(["pending", "running"]),
        )
        .values(status="cancelled", finished_at=now, error_code="RUN_CANCELLED")
    )
    await append_event(
        session,
        run,
        "run.cancelled",
        {"previous_status": previous_status},
        actor_ref=actor_ref,
    )
    await session.flush()
    await session.refresh(run)
    return _run_dto(run)


async def list_approvals(
    session: AsyncSession,
    *,
    status: ApprovalStatus = "pending",
    project_id: UUID,
) -> list[AgentApprovalRead]:
    await get_project_or_404(session, project_id)
    statement = select(AgentApproval).where(
        AgentApproval.status == status,
        AgentApproval.project_id == project_id,
    )
    rows = list((await session.scalars(statement.order_by(AgentApproval.created_at.asc()))).all())
    return [AgentApprovalRead.model_validate(row) for row in rows]


async def decide_approval(
    session: AsyncSession,
    approval_id: UUID,
    payload: AgentApprovalDecision,
    *,
    project_id: UUID,
) -> AgentApprovalRead:
    await get_project_or_404(session, project_id)
    approval = await session.scalar(
        select(AgentApproval)
        .where(
            AgentApproval.id == approval_id,
            AgentApproval.project_id == project_id,
        )
        .with_for_update()
    )
    if approval is None:
        raise ApiError(404, "AGENT_APPROVAL_NOT_FOUND", "审批不存在")
    if approval.status != "pending":
        raise ApiError(409, "AGENT_APPROVAL_ALREADY_DECIDED", "审批已处理")
    now = utcnow()
    if approval.expires_at <= now:
        approval.status = "expired"
        approval.decided_at = now
        await session.flush()
        raise ApiError(409, "AGENT_APPROVAL_EXPIRED", "审批已过期")
    run = await session.scalar(
        select(AgentRun).where(AgentRun.id == approval.run_id).with_for_update()
    )
    invocation = await session.scalar(
        select(AgentToolInvocation)
        .where(AgentToolInvocation.id == approval.invocation_id)
        .with_for_update()
    )
    if run is None or invocation is None:
        raise ApiError(409, "AGENT_APPROVAL_INVALID", "审批关联的 Run 或 Tool Invocation 不存在")
    if run.status == "cancelled":
        raise ApiError(409, "AGENT_RUN_CANCELLED", "Agent Run 已取消")
    approval.status = payload.decision
    approval.approver_ref = "development-user"
    approval.decided_at = now
    approval.reason = payload.note or None
    if payload.decision == "approved":
        if run.status != "waiting_approval":
            raise ApiError(409, "AGENT_APPROVAL_STALE", "Run 已不处于等待审批状态")
        invocation.status = "approved"
        validate_run_transition(run.status, "queued")
        run.status = "queued"
        run.lease_owner = None
        run.lease_expires_at = None
        run.available_at = now
        event_type = "approval.approved"
    else:
        invocation.status = "rejected"
        invocation.finished_at = now
        invocation.error_code = "APPROVAL_REJECTED"
        validate_run_transition(run.status, "cancelled")
        run.status = "cancelled"
        run.finished_at = now
        run.result_summary = "人工审批拒绝，Run 已停止。"
        await session.execute(
            update(AgentStep)
            .where(AgentStep.id == invocation.step_id)
            .values(status="skipped", finished_at=now, error_code="APPROVAL_REJECTED")
        )
        event_type = "approval.rejected"
    await append_event(
        session,
        run,
        event_type,
        {
            "approval_id": str(approval.id),
            "invocation_id": str(invocation.id),
            "tool_id": approval.tool_id,
            "note": payload.note[:240],
        },
        actor_ref="development-user",
    )
    await session.flush()
    return AgentApprovalRead.model_validate(approval)


async def list_connections(
    session: AsyncSession, project_id: UUID | None = None
) -> list[AgentMcpConnectionRead]:
    statement = select(AgentMcpConnection)
    if project_id is not None:
        await get_project_or_404(session, project_id)
        statement = statement.where(AgentMcpConnection.project_id == project_id)
    rows = list(
        (await session.scalars(statement.order_by(AgentMcpConnection.created_at.asc()))).all()
    )
    return [AgentMcpConnectionRead.model_validate(row) for row in rows]


async def test_connection(session: AsyncSession, connection_id: UUID) -> AgentMcpTestRead:
    connection = await session.scalar(
        select(AgentMcpConnection).where(AgentMcpConnection.id == connection_id)
    )
    if connection is None:
        raise ApiError(404, "AGENT_MCP_CONNECTION_NOT_FOUND", "MCP 连接不存在")
    result = await mcp_test_worker(
        server_ref=connection.server_ref,
        allowed_tools=connection.allowed_tools,
        timeout_seconds=20,
        call_tool="echo_project" if "echo_project" in connection.allowed_tools else "",
        call_arguments={"project_name": "connection-test"},
    )
    connection.status = "enabled" if result.connected else "unhealthy"
    await session.flush()
    return result


async def get_approval_or_404(session: AsyncSession, approval_id: UUID) -> AgentApproval:
    approval = await session.scalar(select(AgentApproval).where(AgentApproval.id == approval_id))
    if approval is None:
        raise ApiError(404, "AGENT_APPROVAL_NOT_FOUND", "审批不存在")
    return approval


def profile_catalog(settings: Settings) -> list[AgentProfileRead]:
    return [
        AgentProfileRead(
            slug=profile.slug,
            name=profile.name,
            description=profile.description,
            version=profile.version,
            skill_allowlist=list(profile.skill_allowlist),
            tool_scope=list(profile.tool_scope),
            supported_production_types=list(profile.supported_production_types),
            capability_policy=profile.capability_policy,
            model_policy=profile.model_policy,
            provider_configured=settings.agent_provider_configured,
        )
        for profile in PROFILES.values()
    ]


def tool_catalog(registry: ToolRegistry) -> list[ToolManifestRead]:
    return registry.list_manifests()


def skill_catalog(registry: SkillRegistry) -> list[AgentSkillRead]:
    return registry.list_catalog()


def approval_expiry(settings: Settings, now: datetime | None = None) -> datetime:
    base = now or datetime.now(UTC)
    return base + timedelta(seconds=settings.agent_approval_ttl_seconds)
