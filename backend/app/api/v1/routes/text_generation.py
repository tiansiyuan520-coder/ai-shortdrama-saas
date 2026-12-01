from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import SessionDep
from app.application import text_generation
from app.application.text_generation import TextGenerationModelResult
from app.infrastructure.pydantic_ai_runtime import AgentRuntimeError
from app.schemas.text_generation import (
    TextGenerationAcceptRequest,
    TextGenerationAcceptResult,
    TextGenerationCapabilityRead,
    TextGenerationDraftListRead,
    TextGenerationDraftRead,
    TextGenerationManualEditRequest,
    TextGenerationRegenerateRequest,
    TextGenerationRejectRequest,
    TextGenerationRequest,
)

router = APIRouter(tags=["text-generation"])


def _actor(session: AsyncSession) -> str:
    return str(session.info.get("actor_ref") or "development-user")


async def _run_model(
    request: Request,
    output_type: type,
    system_prompt: str,
    payload: dict[str, object],
) -> TextGenerationModelResult:
    settings = request.app.state.settings
    model_settings = payload.get("model_settings")
    model_payload = {key: value for key, value in payload.items() if key != "model_settings"}
    try:
        adapter = request.app.state.structured_extraction
        runner = getattr(adapter, "render_plain_screenplay", None)
        if callable(runner) and model_payload.get("task_type") == "SCRIPT_DRAFT":
            result = await runner(
                output_type,
                system_prompt=system_prompt,
                payload=model_payload,
                model_settings=model_settings,
            )
        else:
            result = await adapter.run(
                output_type,
                system_prompt=system_prompt,
                payload=model_payload,
                model_settings=model_settings,
            )
    except AgentRuntimeError:
        raise
    return TextGenerationModelResult(
        output=result.output,
        model_name=result.model_name,
        provider=settings.normalized_agent_provider,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        duration_ms=result.duration_ms,
    )


@router.get(
    "/projects/{project_id}/text-generation/capability",
    response_model=TextGenerationCapabilityRead,
)
async def get_text_generation_capability(
    project_id: UUID,
    request: Request,
    session: SessionDep,
) -> TextGenerationCapabilityRead:
    from app.application.authorization import authorize_project
    from app.application.common import get_project_or_404

    await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="VIEWER")
    return text_generation.capability_read(request.app.state.settings)


@router.get(
    "/projects/{project_id}/text-generation/drafts",
    response_model=TextGenerationDraftListRead,
)
async def list_text_generation_drafts(
    project_id: UUID,
    session: SessionDep,
    task_type: str | None = None,
    target_id: UUID | None = None,
) -> TextGenerationDraftListRead:
    return await text_generation.list_drafts(
        session,
        project_id,
        task_type=task_type,
        target_id=target_id,
    )


@router.post(
    "/projects/{project_id}/text-generation/drafts/generate",
    response_model=TextGenerationDraftRead,
    status_code=status.HTTP_201_CREATED,
)
async def generate_text_generation_draft(
    project_id: UUID,
    payload: TextGenerationRequest,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> TextGenerationDraftRead:
    try:
        result = await text_generation.generate_draft(
            session,
            request.app.state.settings,
            project_id,
            payload,
            idempotency_key=idempotency_key,
            actor_ref=_actor(session),
            model_call=lambda output_type, system_prompt, model_payload: _run_model(
                request, output_type, system_prompt, model_payload
            ),
        )
    except AgentRuntimeError as exc:
        raise _api_error(exc) from exc
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/text-generation/drafts/{draft_id}",
    response_model=TextGenerationDraftRead,
)
async def get_text_generation_draft(
    project_id: UUID,
    draft_id: UUID,
    session: SessionDep,
) -> TextGenerationDraftRead:
    return await text_generation.get_draft(session, project_id, draft_id)


@router.post(
    "/projects/{project_id}/text-generation/drafts/{draft_id}/regenerate",
    response_model=TextGenerationDraftRead,
)
async def regenerate_text_generation_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: TextGenerationRegenerateRequest,
    request: Request,
    session: SessionDep,
) -> TextGenerationDraftRead:
    try:
        result = await text_generation.regenerate_draft(
            session,
            request.app.state.settings,
            project_id,
            draft_id,
            goal=payload.goal,
            quality=payload.quality,
            actor_ref=_actor(session),
            model_call=lambda output_type, system_prompt, model_payload: _run_model(
                request, output_type, system_prompt, model_payload
            ),
        )
    except AgentRuntimeError as exc:
        raise _api_error(exc) from exc
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/text-generation/drafts/{draft_id}/revise",
    response_model=TextGenerationDraftRead,
)
async def revise_text_generation_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: TextGenerationManualEditRequest,
    session: SessionDep,
) -> TextGenerationDraftRead:
    result = await text_generation.revise_draft(
        session,
        project_id,
        draft_id,
        structured_payload=payload.structured_payload,
        note=payload.note,
        actor_ref=_actor(session),
    )
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/text-generation/drafts/{draft_id}/accept",
    response_model=TextGenerationAcceptResult,
)
async def accept_text_generation_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: TextGenerationAcceptRequest,
    session: SessionDep,
) -> TextGenerationAcceptResult:
    result = await text_generation.accept_draft(
        session,
        project_id,
        draft_id,
        expected_revision_no=payload.expected_revision_no,
        actor_ref=_actor(session),
    )
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/text-generation/drafts/{draft_id}/reject",
    response_model=TextGenerationDraftRead,
)
async def reject_text_generation_draft(
    project_id: UUID,
    draft_id: UUID,
    payload: TextGenerationRejectRequest,
    session: SessionDep,
) -> TextGenerationDraftRead:
    result = await text_generation.reject_draft(
        session,
        project_id,
        draft_id,
        reason=payload.reason,
    )
    await session.commit()
    return result


def _api_error(exc: AgentRuntimeError):
    from app.core.errors import ApiError

    return ApiError(503, exc.code, exc.message)
