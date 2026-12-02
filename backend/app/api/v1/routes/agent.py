import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, status
from fastapi.responses import StreamingResponse

from app.api.v1.dependencies import SessionDep
from app.application import agent_service
from app.core.errors import ApiError
from app.schemas.agent import (
    AgentApprovalDecision,
    AgentApprovalRead,
    AgentBusinessLinkRead,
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
    AgentSessionListRead,
    AgentSessionRead,
    AgentSkillRead,
    AgentStepRead,
    ApprovalStatus,
    ToolManifestRead,
)

router = APIRouter(tags=["agent"])


@router.get(
    "/projects/{project_id}/agent-sessions",
    response_model=AgentSessionListRead,
)
async def list_agent_sessions(
    project_id: UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AgentSessionListRead:
    items = await agent_service.list_sessions(session, project_id, limit=limit)
    return AgentSessionListRead(items=items, total=len(items))


@router.post(
    "/projects/{project_id}/agent-sessions",
    response_model=AgentSessionRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_agent_session(
    project_id: UUID,
    payload: AgentSessionCreate,
    request: Request,
    session: SessionDep,
) -> AgentSessionRead:
    result = await agent_service.create_session(
        session, project_id, payload, request.app.state.settings
    )
    await session.commit()
    return result


@router.get("/agent-sessions/{session_id}", response_model=AgentSessionRead)
async def get_agent_session(session_id: UUID, session: SessionDep) -> AgentSessionRead:
    return await agent_service.get_session_read(session, session_id)


@router.get(
    "/agent-sessions/{session_id}/messages",
    response_model=list[AgentMessageRead],
)
async def list_agent_messages(session_id: UUID, session: SessionDep) -> list[AgentMessageRead]:
    return await agent_service.list_session_messages(session, session_id)


@router.post(
    "/agent-sessions/{session_id}/messages",
    response_model=AgentMessagePostRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_agent_message(
    session_id: UUID,
    payload: AgentMessageCreate,
    session: SessionDep,
) -> AgentMessagePostRead:
    result = await agent_service.create_message_and_run(session, session_id, payload)
    await session.commit()
    return result


@router.get(
    "/agent-sessions/{session_id}/runs",
    response_model=list[AgentRunRead],
)
async def list_agent_runs(session_id: UUID, session: SessionDep) -> list[AgentRunRead]:
    return await agent_service.list_session_runs(session, session_id)


@router.get("/agent-runs/{run_id}", response_model=AgentRunRead)
async def get_agent_run(run_id: UUID, session: SessionDep) -> AgentRunRead:
    return await agent_service.get_run_read(session, run_id)


@router.get(
    "/agent-runs/{run_id}/context-snapshot",
    response_model=AgentRunContextSnapshotRead | None,
)
async def get_agent_run_context_snapshot(
    run_id: UUID, session: SessionDep
) -> AgentRunContextSnapshotRead | None:
    return await agent_service.get_run_snapshot_read(session, run_id)


@router.get("/agent-runs/{run_id}/steps", response_model=list[AgentStepRead])
async def list_agent_steps(run_id: UUID, session: SessionDep) -> list[AgentStepRead]:
    return await agent_service.list_steps(session, run_id)


@router.get("/agent-runs/{run_id}/events", response_model=list[AgentRunEventRead])
async def list_agent_events(
    run_id: UUID,
    session: SessionDep,
    after_seq: Annotated[int, Query(ge=0)] = 0,
) -> list[AgentRunEventRead]:
    return await agent_service.list_events(session, run_id, after_seq=after_seq)


@router.get("/agent-runs/{run_id}/events/stream")
async def stream_agent_events(
    run_id: UUID,
    request: Request,
    last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
) -> StreamingResponse:
    try:
        initial_seq = int(last_event_id or "0")
    except ValueError:
        initial_seq = 0

    async def event_stream() -> AsyncIterator[str]:
        seq = initial_seq
        terminal_seen = False
        while True:
            if await request.is_disconnected():
                break
            async with request.app.state.database.session_factory() as db_session:
                run = await agent_service.get_run_or_404(db_session, run_id)
                events = await agent_service.list_events(db_session, run_id, after_seq=seq)
                terminal = run.status in {"completed", "failed", "cancelled"}
            for event in events:
                seq = event.seq
                payload = event.model_dump(mode="json")
                yield (
                    f"id: {event.seq}\n"
                    f"event: {event.event_type}\n"
                    f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                )
            if terminal and not events:
                terminal_seen = True
            if terminal_seen:
                break
            await asyncio.sleep(1)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/agent-runs/{run_id}/business-links",
    response_model=list[AgentBusinessLinkRead],
)
async def list_agent_business_links(
    run_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[AgentBusinessLinkRead]:
    return await agent_service.list_agent_business_links(session, run_id, project_id)


@router.post("/agent-runs/{run_id}/cancel", response_model=AgentRunRead)
async def cancel_agent_run(run_id: UUID, session: SessionDep) -> AgentRunRead:
    result = await agent_service.cancel_run(session, run_id)
    await session.commit()
    return result


@router.get("/agent-approvals", response_model=list[AgentApprovalRead])
async def list_agent_approvals(
    session: SessionDep,
    status_filter: Annotated[ApprovalStatus, Query(alias="status")] = "pending",
    project_id: Annotated[UUID | None, Query()] = None,
) -> list[AgentApprovalRead]:
    if project_id is None:
        raise ApiError(400, "APPROVAL_PROJECT_REQUIRED", "必须指定项目作用域")
    return await agent_service.list_approvals(session, status=status_filter, project_id=project_id)


@router.post(
    "/agent-approvals/{approval_id}/decide",
    response_model=AgentApprovalRead,
)
async def decide_agent_approval(
    approval_id: UUID,
    payload: AgentApprovalDecision,
    session: SessionDep,
    project_id: Annotated[UUID | None, Query()] = None,
) -> AgentApprovalRead:
    if project_id is None:
        raise ApiError(400, "APPROVAL_PROJECT_REQUIRED", "必须指定项目作用域")
    result = await agent_service.decide_approval(
        session,
        approval_id,
        payload,
        project_id=project_id,
    )
    await session.commit()
    return result


@router.get("/agent-profiles", response_model=list[AgentProfileRead])
async def list_agent_profiles(request: Request) -> list[AgentProfileRead]:
    return agent_service.profile_catalog(request.app.state.settings)


@router.get("/agent-tools", response_model=list[ToolManifestRead])
async def list_agent_tools(request: Request) -> list[ToolManifestRead]:
    return agent_service.tool_catalog(request.app.state.agent_tool_registry)


@router.get("/agent-skills", response_model=list[AgentSkillRead])
async def list_agent_skills(request: Request) -> list[AgentSkillRead]:
    return agent_service.skill_catalog(request.app.state.agent_skill_registry)


@router.get(
    "/agent-mcp-connections",
    response_model=list[AgentMcpConnectionRead],
)
async def list_agent_mcp_connections(
    session: SessionDep, project_id: UUID | None = None
) -> list[AgentMcpConnectionRead]:
    return await agent_service.list_connections(session, project_id)


@router.post(
    "/agent-mcp-connections/{connection_id}/test",
    response_model=AgentMcpTestRead,
)
async def test_agent_mcp_connection(connection_id: UUID, session: SessionDep) -> AgentMcpTestRead:
    result = await agent_service.test_connection(session, connection_id)
    await session.commit()
    return result
