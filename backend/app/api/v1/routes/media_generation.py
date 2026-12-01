from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, status

from app.api.v1.dependencies import SessionDep
from app.application import context_image_generation, media_generation
from app.application.authorization import actor_from_session
from app.application.common import get_project_or_404
from app.schemas.media_generation import (
    ContextImageCapabilityRead,
    ContextImageGenerationJobCreate,
    ContextImageGenerationJobListRead,
    ContextImageGenerationJobRead,
    ImageGenerationJobCreate,
    ImageGenerationJobListRead,
    ImageGenerationJobRead,
    ImageModelListRead,
    ImageProviderCapabilitiesRead,
    MediaCandidateAdoptionCreate,
    MediaCandidateAdoptionListRead,
    MediaCandidateAdoptionRead,
    MediaCandidateRejectCreate,
    MediaGenerationAttemptRead,
    MediaGenerationEventRead,
    MediaGenerationOutputRead,
    MediaJobRetryRequest,
    MediaProviderUsageRead,
)

router = APIRouter(tags=["media-generation"])


@router.get(
    "/projects/{project_id}/media/image-models",
    response_model=ImageModelListRead,
)
async def list_image_models(
    project_id: UUID,
    request: Request,
    session: SessionDep,
) -> ImageModelListRead:
    result = await media_generation.list_project_image_models(
        session,
        project_id,
        request.app.state.settings,
    )
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/media/image-provider",
    response_model=ImageProviderCapabilitiesRead,
)
async def image_provider_capabilities(
    project_id: UUID,
    request: Request,
    session: SessionDep,
) -> ImageProviderCapabilitiesRead:
    await get_project_or_404(session, project_id)
    return media_generation.provider_capabilities(request.app.state.settings)


@router.post(
    "/projects/{project_id}/media/image-jobs",
    response_model=ImageGenerationJobRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_image_job(
    project_id: UUID,
    payload: ImageGenerationJobCreate,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ImageGenerationJobRead:
    job, created = await media_generation.create_image_job(
        session,
        project_id,
        payload,
        idempotency_key=idempotency_key,
        settings=request.app.state.settings,
        actor_ref=actor_from_session(session).user_ref,
    )
    await session.commit()
    if not created:
        await session.refresh(job)
    return ImageGenerationJobRead.model_validate(job)


@router.get(
    "/projects/{project_id}/media/image-jobs",
    response_model=ImageGenerationJobListRead,
)
async def list_image_jobs(
    project_id: UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ImageGenerationJobListRead:
    rows, total = await media_generation.list_image_jobs(
        session,
        project_id,
        limit=limit,
        offset=offset,
    )
    return ImageGenerationJobListRead(
        items=[ImageGenerationJobRead.model_validate(row) for row in rows],
        total=total,
    )


@router.get(
    "/media/image-jobs/{job_id}",
    response_model=ImageGenerationJobRead,
)
async def get_image_job(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ImageGenerationJobRead:
    job = await media_generation.get_image_job_or_404(session, job_id, project_id)
    return ImageGenerationJobRead.model_validate(job)


@router.get(
    "/media/image-jobs/{job_id}/attempts",
    response_model=list[MediaGenerationAttemptRead],
)
async def list_image_job_attempts(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[MediaGenerationAttemptRead]:
    return await media_generation.list_image_job_attempts(session, job_id, project_id)


@router.get(
    "/media/image-jobs/{job_id}/events",
    response_model=list[MediaGenerationEventRead],
)
async def list_image_job_events(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
    after_seq: Annotated[int, Query(ge=0)] = 0,
) -> list[MediaGenerationEventRead]:
    return await media_generation.list_image_job_events(
        session,
        job_id,
        project_id,
        after_seq=after_seq,
    )


@router.get(
    "/media/image-jobs/{job_id}/outputs",
    response_model=list[MediaGenerationOutputRead],
)
async def list_image_job_outputs(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[MediaGenerationOutputRead]:
    return await media_generation.list_image_job_outputs(session, job_id, project_id)


@router.get(
    "/media/image-jobs/{job_id}/usage",
    response_model=list[MediaProviderUsageRead],
)
async def list_image_job_usage(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[MediaProviderUsageRead]:
    return await media_generation.list_image_job_usage(session, job_id, project_id)


@router.post(
    "/media/image-jobs/{job_id}/cancel",
    response_model=ImageGenerationJobRead,
)
async def cancel_image_job(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> ImageGenerationJobRead:
    job = await media_generation.cancel_image_job(
        session,
        job_id,
        project_id,
        actor_ref=actor_from_session(session).user_ref,
    )
    await session.commit()
    await session.refresh(job)
    return ImageGenerationJobRead.model_validate(job)


@router.post(
    "/media/image-jobs/{job_id}/retry",
    response_model=ImageGenerationJobRead,
)
async def retry_image_job(
    job_id: UUID,
    project_id: UUID,
    payload: MediaJobRetryRequest,
    session: SessionDep,
) -> ImageGenerationJobRead:
    job = await media_generation.retry_image_job(
        session,
        job_id,
        project_id,
        actor_ref=actor_from_session(session).user_ref,
        reason=payload.reason,
    )
    await session.commit()
    await session.refresh(job)
    return ImageGenerationJobRead.model_validate(job)


@router.post(
    "/media/image-jobs/{job_id}/retry-download",
    response_model=ImageGenerationJobRead,
)
async def retry_image_download(
    job_id: UUID,
    project_id: UUID,
    payload: MediaJobRetryRequest,
    session: SessionDep,
) -> ImageGenerationJobRead:
    job = await media_generation.retry_image_download(
        session,
        job_id,
        project_id,
        actor_ref=actor_from_session(session).user_ref,
        reason=payload.reason,
    )
    await session.commit()
    await session.refresh(job)
    return ImageGenerationJobRead.model_validate(job)


@router.get(
    "/projects/{project_id}/media/context-image-generation/capability",
    response_model=ContextImageCapabilityRead,
)
async def context_image_generation_capability(
    project_id: UUID,
    request: Request,
    session: SessionDep,
) -> ContextImageCapabilityRead:
    result = await context_image_generation.get_context_image_capability(
        session,
        project_id,
        request.app.state.settings,
    )
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/media/context-image-generation/jobs",
    response_model=ContextImageGenerationJobRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_context_image_generation_job(
    project_id: UUID,
    payload: ContextImageGenerationJobCreate,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> ContextImageGenerationJobRead:
    job, _ = await context_image_generation.create_context_image_job(
        session,
        project_id,
        payload,
        idempotency_key=idempotency_key,
        settings=request.app.state.settings,
        actor_ref=actor_from_session(session).user_ref,
    )
    await session.commit()
    return job


@router.get(
    "/projects/{project_id}/media/context-image-generation/jobs",
    response_model=ContextImageGenerationJobListRead,
)
async def list_context_image_generation_jobs(
    project_id: UUID,
    session: SessionDep,
    target_type: Annotated[str | None, Query()] = None,
    target_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ContextImageGenerationJobListRead:
    return await context_image_generation.list_context_image_jobs(
        session,
        project_id,
        target_type=target_type,
        target_id=target_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/projects/{project_id}/media/context-image-generation/jobs/{job_id}",
    response_model=ContextImageGenerationJobRead,
)
async def get_context_image_generation_job(
    project_id: UUID,
    job_id: UUID,
    session: SessionDep,
) -> ContextImageGenerationJobRead:
    return await context_image_generation.get_context_image_job(session, project_id, job_id)


@router.post(
    "/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/adopt",
    response_model=MediaCandidateAdoptionRead,
    status_code=status.HTTP_201_CREATED,
)
async def adopt_context_image_candidate(
    project_id: UUID,
    job_id: UUID,
    output_id: UUID,
    payload: MediaCandidateAdoptionCreate,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> MediaCandidateAdoptionRead:
    adoption, _ = await context_image_generation.adopt_candidate_output(
        session,
        project_id,
        job_id,
        output_id,
        payload,
        idempotency_key=idempotency_key,
        actor_ref=actor_from_session(session).user_ref,
    )
    await session.commit()
    return adoption


@router.post(
    "/projects/{project_id}/media/context-image-generation/jobs/{job_id}/outputs/{output_id}/reject",
    response_model=MediaCandidateAdoptionRead,
    status_code=status.HTTP_201_CREATED,
)
async def reject_context_image_candidate(
    project_id: UUID,
    job_id: UUID,
    output_id: UUID,
    payload: MediaCandidateRejectCreate,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> MediaCandidateAdoptionRead:
    adoption, _ = await context_image_generation.reject_candidate_output(
        session,
        project_id,
        job_id,
        output_id,
        payload,
        idempotency_key=idempotency_key,
        actor_ref=actor_from_session(session).user_ref,
    )
    await session.commit()
    return adoption


@router.get(
    "/projects/{project_id}/media/context-image-generation/adoptions",
    response_model=MediaCandidateAdoptionListRead,
)
async def list_context_image_adoptions(
    project_id: UUID,
    session: SessionDep,
    target_type: Annotated[str | None, Query()] = None,
    target_id: Annotated[UUID | None, Query()] = None,
    job_id: Annotated[UUID | None, Query()] = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> MediaCandidateAdoptionListRead:
    return await context_image_generation.list_candidate_adoptions(
        session,
        project_id,
        target_type=target_type,
        target_id=target_id,
        job_id=job_id,
        status_filter=status_filter,
    )
