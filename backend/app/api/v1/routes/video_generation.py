from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Query, Request, status

from app.api.v1.dependencies import SessionDep
from app.application import video_generation, video_models
from app.application.authorization import actor_from_session
from app.schemas.media_generation import (
    MediaGenerationAttemptRead,
    MediaGenerationEventRead,
    MediaGenerationOutputRead,
    MediaJobRetryRequest,
    MediaProviderUsageRead,
    VideoCapabilitiesRead,
    VideoGenerationJobCreate,
    VideoGenerationJobListRead,
    VideoGenerationJobRead,
    VideoModelListRead,
)

router = APIRouter(tags=["video-generation"])


@router.get(
    "/projects/{project_id}/media/video-models",
    response_model=VideoModelListRead,
)
async def list_video_models(
    project_id: UUID,
    request: Request,
    session: SessionDep,
) -> VideoModelListRead:
    from app.application.common import get_project_or_404

    project = await get_project_or_404(session, project_id)
    result = await video_models.list_project_video_models(
        session,
        project,
        request.app.state.settings,
    )
    await session.commit()
    return result


@router.get(
    "/projects/{project_id}/media/video-capabilities",
    response_model=VideoCapabilitiesRead,
)
async def video_capabilities(
    project_id: UUID,
    request: Request,
    session: SessionDep,
) -> VideoCapabilitiesRead:
    result = await video_models.video_capabilities(
        session,
        project_id,
        request.app.state.settings,
    )
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/media/video-jobs",
    response_model=VideoGenerationJobRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_video_job(
    project_id: UUID,
    payload: VideoGenerationJobCreate,
    request: Request,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=120)],
) -> VideoGenerationJobRead:
    job, created = await video_generation.create_video_job(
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
    return video_generation.video_job_read(job)


@router.get(
    "/projects/{project_id}/media/video-jobs",
    response_model=VideoGenerationJobListRead,
)
async def list_video_jobs(
    project_id: UUID,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> VideoGenerationJobListRead:
    rows, total = await video_generation.list_video_jobs(
        session,
        project_id,
        limit=limit,
        offset=offset,
    )
    return VideoGenerationJobListRead(
        items=[video_generation.video_job_read(row) for row in rows],
        total=total,
    )


@router.get(
    "/media/video-jobs/{job_id}",
    response_model=VideoGenerationJobRead,
)
async def get_video_job(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> VideoGenerationJobRead:
    job = await video_generation.get_video_job_or_404(session, job_id, project_id)
    return video_generation.video_job_read(job)


@router.get(
    "/media/video-jobs/{job_id}/attempts",
    response_model=list[MediaGenerationAttemptRead],
)
async def list_video_job_attempts(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[MediaGenerationAttemptRead]:
    return await video_generation.list_video_job_attempts(session, job_id, project_id)


@router.get(
    "/media/video-jobs/{job_id}/events",
    response_model=list[MediaGenerationEventRead],
)
async def list_video_job_events(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
    after_seq: Annotated[int, Query(ge=0)] = 0,
) -> list[MediaGenerationEventRead]:
    return await video_generation.list_video_job_events(
        session,
        job_id,
        project_id,
        after_seq=after_seq,
    )


@router.get(
    "/media/video-jobs/{job_id}/outputs",
    response_model=list[MediaGenerationOutputRead],
)
async def list_video_job_outputs(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[MediaGenerationOutputRead]:
    return await video_generation.list_video_job_outputs(session, job_id, project_id)


@router.get(
    "/media/video-jobs/{job_id}/usage",
    response_model=list[MediaProviderUsageRead],
)
async def list_video_job_usage(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> list[MediaProviderUsageRead]:
    return await video_generation.list_video_job_usage(session, job_id, project_id)


@router.post(
    "/media/video-jobs/{job_id}/cancel",
    response_model=VideoGenerationJobRead,
)
async def cancel_video_job(
    job_id: UUID,
    project_id: UUID,
    session: SessionDep,
) -> VideoGenerationJobRead:
    job = await video_generation.cancel_video_job(
        session,
        job_id,
        project_id,
        actor_ref=actor_from_session(session).user_ref,
    )
    await session.commit()
    await session.refresh(job)
    return video_generation.video_job_read(job)


@router.post(
    "/media/video-jobs/{job_id}/retry",
    response_model=VideoGenerationJobRead,
)
async def retry_video_job(
    job_id: UUID,
    project_id: UUID,
    payload: MediaJobRetryRequest,
    session: SessionDep,
) -> VideoGenerationJobRead:
    job = await video_generation.retry_video_job(
        session,
        job_id,
        project_id,
        actor_ref=actor_from_session(session).user_ref,
        reason=payload.reason,
    )
    await session.commit()
    await session.refresh(job)
    return video_generation.video_job_read(job)
