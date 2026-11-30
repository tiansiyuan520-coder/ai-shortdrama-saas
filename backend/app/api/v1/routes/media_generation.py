from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, status

from app.api.v1.dependencies import SessionDep
from app.application import media_generation
from app.application.authorization import actor_from_session
from app.application.common import get_project_or_404
from app.schemas.media_generation import (
    ImageGenerationJobCreate,
    ImageGenerationJobListRead,
    ImageGenerationJobRead,
    ImageModelListRead,
    ImageProviderCapabilitiesRead,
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
