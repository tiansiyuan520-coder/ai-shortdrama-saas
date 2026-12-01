from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from io import BytesIO
from pathlib import PurePath
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import artifacts, image_models, production_tasks, prompts
from app.application.authorization import authorize_project
from app.application.common import get_project_or_404, utcnow
from app.application.production_profiles import get_profile
from app.application.version_governance import resolve_version_target
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.media_generation import (
    ImageDownloaderPort,
    ImageGenerationCommand,
    ImageProviderPort,
    MediaProviderError,
)
from app.domain.prompt_adapters import resolve_prompt_adapter
from app.domain.version_contract import content_digest
from app.infrastructure.database_models import MediaAsset, ProductionTask
from app.infrastructure.image_provider_registry import (
    build_image_provider,
    image_provider_endpoint,
)
from app.infrastructure.media_generation_models import (
    MediaGenerationAttempt,
    MediaGenerationEvent,
    MediaGenerationJob,
    MediaGenerationOutput,
    MediaProviderUsage,
)
from app.infrastructure.production_governance_models import (
    ProductionArtifact,
    ProductionVersionLock,
    Prompt,
    PromptVersion,
)
from app.infrastructure.storage import MediaStoragePort, StorageObjectNotFoundError
from app.schemas.governance import (
    ArtifactCreate,
    ArtifactInputSpec,
    ArtifactMediaSpec,
    ArtifactVersionCreate,
)
from app.schemas.media_generation import (
    ImageGenerationJobCreate,
    ImageModelListRead,
    ImageProviderCapabilitiesRead,
    MediaGenerationAttemptRead,
    MediaGenerationEventRead,
    MediaGenerationOutputRead,
    MediaProviderUsageRead,
)
from app.schemas.production import ProductionTaskCreate

TARGET_VERSION_TYPES = {
    "ASSET": "ASSET_VERSION",
    "SCENE": "SCENE_VERSION",
    "SHOT": "SHOT_VERSION",
    "STORYBOARD": "STORYBOARD_VERSION",
}

ACTIVE_MEDIA_STATUSES = frozenset(
    {"QUEUED", "SUBMITTING", "SUBMITTED", "DOWNLOADING", "COMMITTING", "SIMULATING"}
)


class AsyncBytesReader:
    def __init__(self, data: bytes) -> None:
        self._buffer = BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return await asyncio.to_thread(self._buffer.read, size)


@dataclass(frozen=True)
class ImageExecutionContext:
    task_id: UUID
    attempt_id: UUID
    project_id: UUID
    lease_owner: str
    settings: Settings
    storage: MediaStoragePort
    provider: ImageProviderPort | None
    downloader: ImageDownloaderPort


def provider_capabilities(settings: Settings) -> ImageProviderCapabilitiesRead:
    configured = settings.provider_configured("ark")
    return ImageProviderCapabilitiesRead(
        provider_key="ark",
        configured=configured,
        model_key=settings.ark_image_model,
        endpoint_url=settings.ark_image_endpoint,
        credential_status=("CONFIGURED" if configured else "BLOCKED_PROVIDER_CREDENTIALS"),
        capabilities={
            "media_type": "IMAGE",
            "input_modalities": ["TEXT"],
            "generation_count": 1,
            "prompt_languages": ["zh", "en"],
            "output_formats": ["png", "jpeg"],
            "download_retry": True,
            "submission_resume": False,
            "pricing": "UNPRICED",
        },
        limits={
            "min_pixels": 921_600,
            "max_pixels": 8_294_400,
            "min_aspect": 1 / 16,
            "max_aspect": 16,
            "configured_max_width": settings.ark_image_max_width,
            "configured_max_height": settings.ark_image_max_height,
            "max_output_bytes": settings.ark_image_max_output_bytes,
            "max_active_jobs_per_project": settings.media_max_active_jobs_per_project,
            "daily_job_limit_per_project": settings.media_daily_jobs_per_project,
        },
    )


async def list_project_image_models(
    session: AsyncSession,
    project_id: UUID,
    settings: Settings,
) -> ImageModelListRead:
    project = await get_project_or_404(session, project_id)
    return await image_models.list_project_image_models(session, project, settings)


async def _prompt_and_version(
    session: AsyncSession,
    project_id: UUID,
    prompt_version_id: UUID,
) -> tuple[Prompt, PromptVersion]:
    version = await session.scalar(
        select(PromptVersion).where(
            PromptVersion.id == prompt_version_id,
            PromptVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "PROMPT_VERSION_NOT_FOUND", "PromptVersion 不存在")
    prompt = await session.scalar(
        select(Prompt)
        .where(
            Prompt.id == version.prompt_id,
            Prompt.project_id == project_id,
            Prompt.status != "ARCHIVED",
        )
        .with_for_update()
    )
    if prompt is None:
        raise ApiError(404, "PROMPT_NOT_FOUND", "Prompt 不存在")
    if prompt.current_version_id != version.id or prompt.status != "ACTIVE":
        raise ApiError(
            409,
            "PROMPT_VERSION_NOT_CURRENT",
            "图片生成必须使用 is_current 的 ACTIVE PromptVersion",
        )
    return prompt, version


async def _validate_target_scope(
    session: AsyncSession,
    project_id: UUID,
    prompt: Prompt,
    payload: ImageGenerationJobCreate,
) -> str:
    version_type = TARGET_VERSION_TYPES[payload.target_type]
    _, stable_id, content_digest_value, basis_digest_value = await resolve_version_target(
        session,
        project_id,
        version_type,
        payload.target_version_id,
    )
    if stable_id != payload.target_id:
        raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标版本不属于指定目标对象")
    if prompt.target_type != payload.target_type or prompt.target_id != payload.target_id:
        raise ApiError(
            409,
            "PROMPT_TARGET_MISMATCH",
            "Prompt 的稳定目标与图片生成目标不一致",
        )
    return content_digest(
        {
            "target_type": payload.target_type,
            "target_id": str(payload.target_id),
            "target_version_type": version_type,
            "target_version_id": str(payload.target_version_id),
            "content_digest": content_digest_value,
            "basis_digest": basis_digest_value,
        }
    )


async def _active_lock(
    session: AsyncSession,
    project_id: UUID,
    prompt_version_id: UUID,
) -> ProductionVersionLock | None:
    return await session.scalar(
        select(ProductionVersionLock).where(
            ProductionVersionLock.project_id == project_id,
            ProductionVersionLock.target_type == "PROMPT_VERSION",
            ProductionVersionLock.target_version_id == prompt_version_id,
            ProductionVersionLock.status == "ACTIVE",
        )
    )


async def create_image_job(
    session: AsyncSession,
    project_id: UUID,
    payload: ImageGenerationJobCreate,
    *,
    idempotency_key: str,
    settings: Settings,
    actor_ref: str,
    extra_capability_snapshot: dict[str, object] | None = None,
) -> tuple[MediaGenerationJob, bool]:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")
    model, _ = await image_models.resolve_project_image_model(
        session,
        project,
        settings,
        payload.model_id,
    )
    if not settings.provider_configured(model.provider_key):
        raise ApiError(
            503,
            "MEDIA_PROVIDER_NOT_CONFIGURED",
            f"{model.provider_key} 图片 Provider 未配置；真实生成未启动",
            {"status": "BLOCKED_PROVIDER_CREDENTIALS"},
        )
    endpoint_url = image_provider_endpoint(settings, model.provider_key)
    requested = image_models.validate_model_request(
        model,
        width=payload.width,
        height=payload.height,
        output_format=payload.output_format,
    )
    prompt, version = await _prompt_and_version(session, project_id, payload.prompt_version_id)
    profile = await get_profile(session, project_id)
    try:
        adapter = resolve_prompt_adapter(
            version.adapter_key,
            version.adapter_version,
            profile.production_type,
            version.generation_purpose,
        )
    except ValueError as exc:
        code = str(exc)
        raise ApiError(409 if code == "CAPABILITY_UNAVAILABLE" else 422, code, code) from exc
    prompt_summary = await prompts.validate_prompt_version(
        session, project_id, prompt.id, version.id
    )
    target_digest = await _validate_target_scope(session, project_id, prompt, payload)
    lock = await _active_lock(session, project_id, version.id)
    capability_snapshot = {
        "provider_key": model.provider_key,
        "model_key": model.model_key,
        "provider_model_key": model.provider_model_key,
        "display_name": model.display_name,
        "endpoint_url": endpoint_url,
        "media_type": "IMAGE",
        "target_type": payload.target_type,
        "target_version_type": TARGET_VERSION_TYPES[payload.target_type],
        "width": payload.width,
        "height": payload.height,
        "image_count": 1,
        "response_format": "url",
        "output_format": payload.output_format,
        "selected_size": requested["selected_size"],
        "seed": payload.seed,
        "prompt_adapter_key": adapter.adapter_key,
        "prompt_adapter_version": adapter.adapter_version,
        "prompt_adapter_capability": adapter.capability_snapshot,
        "prompt_version_locked": lock is not None,
        "pricing_status": model.pricing_status,
        "model_capabilities": model.capability_snapshot,
    }
    if extra_capability_snapshot:
        capability_snapshot.update(extra_capability_snapshot)
    request_digest = content_digest(
        {
            "project_id": str(project.id),
            "prompt_version_id": str(payload.prompt_version_id),
            "prompt_content_digest": prompt_summary["content_digest"],
            "prompt_basis_digest": prompt_summary["basis_digest"],
            "target_digest": target_digest,
            "capability_snapshot": capability_snapshot,
        }
    )
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"media-image:{project.id}:{idempotency_key}"},
    )
    existing = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.project_id == project.id,
            MediaGenerationJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_digest != request_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同图片请求")
        return existing, False

    active_jobs = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationJob)
            .where(
                MediaGenerationJob.project_id == project.id,
                MediaGenerationJob.status.in_(ACTIVE_MEDIA_STATUSES),
            )
        )
        or 0
    )
    if active_jobs >= settings.media_max_active_jobs_per_project:
        raise ApiError(
            429,
            "MEDIA_PROJECT_CONCURRENCY_LIMIT",
            "项目并发生成任务已达到配置上限",
        )
    day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    daily_jobs = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationJob)
            .where(
                MediaGenerationJob.project_id == project.id,
                MediaGenerationJob.created_at >= day_start,
            )
        )
        or 0
    )
    if daily_jobs >= settings.media_daily_jobs_per_project:
        raise ApiError(429, "MEDIA_PROJECT_DAILY_LIMIT", "项目今日图片生成次数已达到上限")

    task_type = TARGET_VERSION_TYPES[payload.target_type]
    task, _ = await production_tasks.create_task(
        session,
        project.id,
        ProductionTaskCreate(
            task_type="MEDIA_IMAGE_GENERATE",
            title=f"{model.display_name} 图片生成 · {prompt.name} v{version.version_no}",
            description="真实图片 Provider 调用、结果验证与 Artifact 提交",
            target_type=task_type,
            target_id=payload.target_id,
            target_version_id=payload.target_version_id,
            priority=payload.priority,
            timeout_seconds=max(
                30,
                int(settings.media_provider_timeout_seconds)
                + int(settings.ark_image_download_timeout_seconds)
                + 20,
            ),
        ),
        idempotency_key=f"media-image:{idempotency_key}"[:120],
        actor_ref=actor_ref,
        default_max_attempts=settings.production_worker_max_attempts,
        default_timeout_seconds=settings.production_task_timeout_seconds,
    )
    job = MediaGenerationJob(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project.id,
        production_task_id=task.id,
        prompt_id=prompt.id,
        prompt_version_id=version.id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        target_version_id=payload.target_version_id,
        provider_key=model.provider_key,
        provider_model_id=model.id,
        model_key=model.model_key,
        endpoint_url=endpoint_url,
        capability_snapshot=capability_snapshot,
        requested_size=f"{payload.width}x{payload.height}",
        width=payload.width,
        height=payload.height,
        seed=payload.seed,
        image_count=1,
        idempotency_key=idempotency_key,
        request_digest=request_digest,
        status="QUEUED",
        requested_by=actor_ref[:120],
        revision=1,
    )
    session.add(job)
    await session.flush()
    await append_media_event(
        session,
        job,
        "queued",
        {
            "production_task_id": str(task.id),
            "prompt_version_id": str(version.id),
            "model": model.model_key,
            "provider": model.provider_key,
            "size": job.requested_size,
            "pricing": model.pricing_status,
        },
        actor_ref=actor_ref,
    )
    return job, True


async def list_image_jobs(
    session: AsyncSession,
    project_id: UUID,
    *,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[MediaGenerationJob], int]:
    await get_project_or_404(session, project_id)
    statement = select(MediaGenerationJob).where(
        MediaGenerationJob.project_id == project_id,
        MediaGenerationJob.media_type == "IMAGE",
    )
    total = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationJob)
            .where(
                MediaGenerationJob.project_id == project_id,
                MediaGenerationJob.media_type == "IMAGE",
            )
        )
        or 0
    )
    rows = list(
        (
            await session.scalars(
                statement.order_by(MediaGenerationJob.created_at.desc()).limit(limit).offset(offset)
            )
        ).all()
    )
    return rows, total


async def get_image_job_or_404(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> MediaGenerationJob:
    await get_project_or_404(session, project_id)
    statement = select(MediaGenerationJob).where(
        MediaGenerationJob.id == job_id,
        MediaGenerationJob.project_id == project_id,
        MediaGenerationJob.media_type == "IMAGE",
    )
    if lock:
        statement = statement.with_for_update()
    job = await session.scalar(statement)
    if job is None:
        raise ApiError(404, "MEDIA_GENERATION_JOB_NOT_FOUND", "图片生成任务不存在")
    return job


async def append_media_event(
    session: AsyncSession,
    job: MediaGenerationJob,
    event_type: str,
    payload: dict[str, object],
    *,
    attempt_id: UUID | None = None,
    actor_ref: str,
) -> MediaGenerationEvent:
    seq = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(MediaGenerationEvent.seq), 0)).where(
                    MediaGenerationEvent.job_id == job.id
                )
            )
            or 0
        )
        + 1
    )
    event = MediaGenerationEvent(
        organization_id=job.organization_id,
        project_id=job.project_id,
        job_id=job.id,
        attempt_id=attempt_id,
        seq=seq,
        event_type=event_type,
        payload=payload,
        actor_ref=actor_ref[:120],
    )
    session.add(event)
    await session.flush()
    return event


async def list_image_job_attempts(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
) -> list[MediaGenerationAttemptRead]:
    await get_image_job_or_404(session, job_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(MediaGenerationAttempt)
                .where(MediaGenerationAttempt.job_id == job_id)
                .order_by(MediaGenerationAttempt.attempt_no)
            )
        ).all()
    )
    return [MediaGenerationAttemptRead.model_validate(row) for row in rows]


async def list_image_job_events(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    after_seq: int = 0,
) -> list[MediaGenerationEventRead]:
    await get_image_job_or_404(session, job_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(MediaGenerationEvent)
                .where(
                    MediaGenerationEvent.job_id == job_id,
                    MediaGenerationEvent.seq > after_seq,
                )
                .order_by(MediaGenerationEvent.seq)
            )
        ).all()
    )
    return [MediaGenerationEventRead.model_validate(row) for row in rows]


async def list_image_job_outputs(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
) -> list[MediaGenerationOutputRead]:
    await get_image_job_or_404(session, job_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(MediaGenerationOutput)
                .where(MediaGenerationOutput.job_id == job_id)
                .order_by(MediaGenerationOutput.output_index)
            )
        ).all()
    )
    return [
        MediaGenerationOutputRead(
            **{
                field: getattr(row, field)
                for field in MediaGenerationOutputRead.model_fields
                if field != "content_url"
            },
            content_url=f"/api/v1/media/{row.media_id}/content",
        )
        for row in rows
    ]


async def list_image_job_usage(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
) -> list[MediaProviderUsageRead]:
    await get_image_job_or_404(session, job_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(MediaProviderUsage).where(MediaProviderUsage.job_id == job_id)
            )
        ).all()
    )
    return [MediaProviderUsageRead.model_validate(row) for row in rows]


def _provider_error_code(error: MediaProviderError) -> str:
    if error.code == "ModelNotOpen" or "not activated" in error.message.lower():
        return "MEDIA_PROVIDER_MODEL_NOT_ACTIVATED"
    if error.classification == "AUTH":
        return "MEDIA_PROVIDER_AUTH_FAILED"
    if error.classification == "QUOTA":
        return "MEDIA_PROVIDER_QUOTA_EXCEEDED"
    if error.classification == "RATE_LIMIT":
        return "MEDIA_PROVIDER_RATE_LIMITED"
    if error.classification == "MODERATION":
        return "MEDIA_PROVIDER_CONTENT_REJECTED"
    if error.classification in {"CONNECT_TIMEOUT", "CONNECT_ERROR"}:
        return "MEDIA_PROVIDER_CONNECT_FAILED"
    if error.classification == "PROVIDER_UNAVAILABLE":
        return "MEDIA_PROVIDER_UNAVAILABLE"
    if error.classification == "RESPONSE_INVALID":
        return "MEDIA_PROVIDER_RESPONSE_INVALID"
    if error.classification == "OUTPUT_TOO_LARGE":
        return "MEDIA_OUTPUT_TOO_LARGE"
    if error.classification == "OUTPUT_INVALID":
        return error.code
    return error.code or "MEDIA_PROVIDER_REQUEST_FAILED"


async def _next_attempt_no(session: AsyncSession, job_id: UUID) -> int:
    return (
        int(
            await session.scalar(
                select(func.coalesce(func.max(MediaGenerationAttempt.attempt_no), 0)).where(
                    MediaGenerationAttempt.job_id == job_id
                )
            )
            or 0
        )
        + 1
    )


async def _fail_job(
    session: AsyncSession,
    job: MediaGenerationJob,
    attempt: MediaGenerationAttempt,
    *,
    error_class: str,
    code: str,
    message: str,
    submission_possible: bool,
    http_status: int | None,
    request_id: str | None,
    duration_ms: int | None,
    actor_ref: str,
    download_failed: bool = False,
) -> None:
    now = utcnow()
    attempt.status = "FAILED"
    attempt.error_class = error_class[:80]
    attempt.error_code = code[:120]
    attempt.error_summary = message[:500]
    attempt.submission_possible = submission_possible
    attempt.http_status = http_status
    attempt.provider_request_id = request_id
    attempt.duration_ms = duration_ms
    attempt.finished_at = now
    job.status = "DOWNLOAD_FAILED" if download_failed else "FAILED"
    job.error_class = error_class[:80]
    job.error_code = code[:120]
    job.error_summary = message[:500]
    job.provider_request_id = request_id or job.provider_request_id
    job.completed_at = now
    job.revision += 1
    await append_media_event(
        session,
        job,
        "download_failed" if download_failed else "failed",
        {
            "attempt_id": str(attempt.id),
            "attempt_no": attempt.attempt_no,
            "error_class": error_class,
            "error_code": code,
            "error_summary": message[:500],
            "submission_possible": submission_possible,
            "http_status": http_status,
            "request_id": request_id,
            "duration_ms": duration_ms,
        },
        attempt_id=attempt.id,
        actor_ref=actor_ref,
    )
    await session.commit()


async def _mark_task_cancelled_if_requested(
    session: AsyncSession,
    execution: ImageExecutionContext,
    job: MediaGenerationJob,
    attempt: MediaGenerationAttempt,
) -> bool:
    task = await session.scalar(
        select(ProductionTask)
        .where(ProductionTask.id == execution.task_id)
        .execution_options(populate_existing=True)
    )
    if task is None or task.status != "CANCELLED":
        return False
    now = utcnow()
    attempt.status = "ABANDONED"
    attempt.error_class = "CANCELLED"
    attempt.error_code = "TASK_CANCELLED"
    attempt.error_summary = "用户已取消任务"
    attempt.finished_at = now
    job.status = "CANCELLED"
    job.error_class = "CANCELLED"
    job.error_code = "TASK_CANCELLED"
    job.error_summary = "用户已取消任务"
    job.completed_at = now
    job.revision += 1
    await append_media_event(
        session,
        job,
        "cancelled",
        {"attempt_id": str(attempt.id), "attempt_no": attempt.attempt_no},
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    await session.commit()
    return True


async def execute_image_generation(
    session: AsyncSession,
    task: ProductionTask,
    execution: ImageExecutionContext,
) -> dict[str, object]:
    job = await session.scalar(
        select(MediaGenerationJob)
        .where(
            MediaGenerationJob.production_task_id == task.id,
            MediaGenerationJob.project_id == execution.project_id,
            MediaGenerationJob.media_type == "IMAGE",
        )
        .with_for_update()
    )
    if job is None:
        raise ApiError(404, "MEDIA_GENERATION_JOB_NOT_FOUND", "媒体任务缺少生成 Job")
    if job.status == "SUCCEEDED":
        outputs = await list_image_job_outputs(session, job.id, job.project_id)
        return {
            "executor": "MEDIA_IMAGE_GENERATE",
            "executor_version": 1,
            "job_id": str(job.id),
            "status": job.status,
            "outputs": [output.model_dump(mode="json") for output in outputs],
        }
    ambiguous_submission = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationAttempt)
            .where(
                MediaGenerationAttempt.job_id == job.id,
                MediaGenerationAttempt.submission_possible.is_(True),
            )
        )
        or 0
    )
    if job.provider_result_url is None and ambiguous_submission:
        job.status = "FAILED"
        job.error_class = "SUBMISSION_UNKNOWN"
        job.error_code = "MEDIA_PROVIDER_SUBMISSION_UNKNOWN"
        job.error_summary = "Provider 可能已接收请求，禁止自动重新生成"
        job.completed_at = utcnow()
        job.revision += 1
        await append_media_event(
            session,
            job,
            "failed",
            {
                "error_class": "SUBMISSION_UNKNOWN",
                "error_code": "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
                "error_summary": "Provider 可能已接收请求，禁止自动重新生成",
                "submission_possible": True,
            },
            actor_ref=execution.lease_owner,
        )
        await session.commit()
        raise ApiError(
            409,
            "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
            "Provider 可能已被接收，禁止盲目重新提交",
        )
    existing_output = await session.scalar(
        select(MediaGenerationOutput).where(
            MediaGenerationOutput.job_id == job.id,
            MediaGenerationOutput.output_index == 0,
        )
    )
    if existing_output is not None:
        return {
            "executor": "MEDIA_IMAGE_GENERATE",
            "executor_version": 1,
            "job_id": str(job.id),
            "status": job.status,
            "media_id": str(existing_output.media_id),
            "artifact_id": str(existing_output.artifact_id),
            "artifact_version_id": str(existing_output.artifact_version_id),
        }

    prompt, version = await _prompt_and_version(session, job.project_id, job.prompt_version_id)
    if prompt.id != job.prompt_id:
        raise ApiError(409, "MEDIA_PROMPT_SCOPE_DRIFT", "生成 Job 的 Prompt 关系已变化")
    try:
        profile = await get_profile(session, job.project_id)
        resolve_prompt_adapter(
            version.adapter_key,
            version.adapter_version,
            profile.production_type,
            version.generation_purpose,
        )
        await prompts.validate_prompt_version(session, job.project_id, prompt.id, version.id)
    except (ApiError, ValueError):
        raise

    attempt_no = await _next_attempt_no(session, job.id)
    attempt = MediaGenerationAttempt(
        organization_id=job.organization_id,
        project_id=job.project_id,
        job_id=job.id,
        production_task_attempt_id=execution.attempt_id,
        attempt_no=attempt_no,
        status="SUBMITTING",
        request_digest=job.request_digest,
    )
    session.add(attempt)
    await session.flush()
    job.status = "SUBMITTING"
    job.error_class = None
    job.error_code = None
    job.error_summary = None
    job.revision += 1
    await append_media_event(
        session,
        job,
        "submitting",
        {
            "attempt_id": str(attempt.id),
            "attempt_no": attempt_no,
            "resume_download": job.provider_result_url is not None,
            "model": job.model_key,
            "size": job.requested_size,
        },
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    await session.commit()
    if await _mark_task_cancelled_if_requested(session, execution, job, attempt):
        raise ApiError(409, "TASK_CANCELLED", "图片生成任务已取消")

    if job.provider_result_url is None:
        attempt.submission_possible = True
        await session.commit()
        command = ImageGenerationCommand(
            prompt=version.instruction,
            negative_prompt=version.negative_prompt,
            width=job.width,
            height=job.height,
            seed=job.seed,
            output_format=str(job.capability_snapshot.get("output_format") or "png"),
        )
        try:
            selected_provider = execution.provider or build_image_provider(
                execution.settings,
                provider_key=job.provider_key,
                provider_model_key=str(
                    job.capability_snapshot.get("provider_model_key") or job.model_key
                ),
            )
            provider_result = await selected_provider.generate_image(command)
        except MediaProviderError as exc:
            await _fail_job(
                session,
                job,
                attempt,
                error_class=exc.classification,
                code=_provider_error_code(exc),
                message=exc.message,
                submission_possible=exc.submission_possible,
                http_status=exc.http_status,
                request_id=exc.request_id,
                duration_ms=exc.duration_ms,
                actor_ref=execution.lease_owner,
            )
            raise ApiError(502, _provider_error_code(exc), exc.message) from exc
        now = utcnow()
        attempt.status = "SUBMITTED"
        attempt.http_status = provider_result.http_status
        attempt.provider_request_id = provider_result.provider_request_id
        attempt.provider_result_url = provider_result.output.url
        attempt.submitted_at = now
        attempt.duration_ms = provider_result.duration_ms
        attempt.submission_possible = False
        attempt.response_digest = content_digest(
            {
                "request_id": provider_result.provider_request_id,
                "model": provider_result.model,
                "http_status": provider_result.http_status,
                "output": {
                    "url": provider_result.output.url,
                    "width": provider_result.output.width,
                    "height": provider_result.output.height,
                    "format": provider_result.output.output_format,
                },
                "usage": {
                    "generated_images": provider_result.usage.generated_images,
                    "input_images": provider_result.usage.input_images,
                    "input_tokens": provider_result.usage.input_tokens,
                    "output_tokens": provider_result.usage.output_tokens,
                    "total_tokens": provider_result.usage.total_tokens,
                },
            }
        )
        job.status = "SUBMITTED"
        job.provider_request_id = provider_result.provider_request_id
        job.provider_result_url = provider_result.output.url
        job.submitted_at = now
        job.revision += 1
        session.add(
            MediaProviderUsage(
                organization_id=job.organization_id,
                project_id=job.project_id,
                job_id=job.id,
                attempt_id=attempt.id,
                output_id=None,
                provider_key=job.provider_key,
                model_key=provider_result.model,
                generated_images=provider_result.usage.generated_images,
                input_images=provider_result.usage.input_images,
                input_tokens=provider_result.usage.input_tokens,
                output_tokens=provider_result.usage.output_tokens,
                total_tokens=provider_result.usage.total_tokens,
                width=provider_result.output.width,
                height=provider_result.output.height,
                execution_ms=provider_result.duration_ms,
                cost_status="UNPRICED",
            )
        )
        await append_media_event(
            session,
            job,
            "submitted",
            {
                "attempt_id": str(attempt.id),
                "request_id": provider_result.provider_request_id,
                "http_status": provider_result.http_status,
                "duration_ms": provider_result.duration_ms,
                "model": provider_result.model,
                "pricing": "UNPRICED",
            },
            attempt_id=attempt.id,
            actor_ref=execution.lease_owner,
        )
        await session.commit()
        if await _mark_task_cancelled_if_requested(session, execution, job, attempt):
            raise ApiError(409, "TASK_CANCELLED", "图片生成任务已取消")

    provider_url = job.provider_result_url
    if not provider_url:
        raise ApiError(502, "MEDIA_PROVIDER_RESULT_MISSING", "Provider 结果 URL 缺失")
    attempt.provider_request_id = job.provider_request_id
    attempt.provider_result_url = provider_url
    attempt.status = "DOWNLOADING"
    job.status = "DOWNLOADING"
    await append_media_event(
        session,
        job,
        "downloading",
        {"attempt_id": str(attempt.id), "request_id": job.provider_request_id},
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    await session.commit()
    try:
        downloaded = await execution.downloader.download(provider_url)
        if (
            downloaded.mime_type not in {"image/png", "image/jpeg", "image/webp"}
            or not downloaded.data
        ):
            raise MediaProviderError(
                "OUTPUT_INVALID",
                "MEDIA_IMAGE_MIME_REJECTED",
                "下载内容不是受支持的图片",
            )
    except MediaProviderError as exc:
        await _fail_job(
            session,
            job,
            attempt,
            error_class=exc.classification,
            code=_provider_error_code(exc),
            message=exc.message,
            submission_possible=False,
            http_status=None,
            request_id=job.provider_request_id,
            duration_ms=exc.duration_ms,
            actor_ref=execution.lease_owner,
            download_failed=True,
        )
        raise ApiError(
            502,
            _provider_error_code(exc),
            exc.message,
            {"retry_download": True},
        ) from exc

    attempt.status = "COMMITTING"
    attempt.downloaded_at = utcnow()
    job.status = "COMMITTING"
    await append_media_event(
        session,
        job,
        "committing",
        {
            "attempt_id": str(attempt.id),
            "size_bytes": len(downloaded.data),
            "mime_type": downloaded.mime_type,
        },
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    await session.commit()
    if await _mark_task_cancelled_if_requested(session, execution, job, attempt):
        raise ApiError(409, "TASK_CANCELLED", "图片生成任务已取消")

    from app.infrastructure.media_providers import validate_image_bytes

    validated = validate_image_bytes(
        downloaded.data,
        downloaded.mime_type,
        max_width=execution.settings.ark_image_max_width,
        max_height=execution.settings.ark_image_max_height,
    )
    if validated.width != job.width or validated.height != job.height:
        await _fail_job(
            session,
            job,
            attempt,
            error_class="OUTPUT_INVALID",
            code="MEDIA_IMAGE_SIZE_MISMATCH",
            message=(
                f"实际图片尺寸 {validated.width}x{validated.height} "
                f"与请求 {job.width}x{job.height} 不一致"
            ),
            submission_possible=False,
            http_status=attempt.http_status,
            request_id=job.provider_request_id,
            duration_ms=attempt.duration_ms,
            actor_ref=execution.lease_owner,
        )
        raise ApiError(502, "MEDIA_IMAGE_SIZE_MISMATCH", "图片实际尺寸与请求不一致")

    media_id = uuid4()
    extension = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
    }[validated.mime_type]
    stored_key: str | None = None
    try:
        stored = await execution.storage.save(
            job.project_id,
            media_id,
            f"ark-image-{job.id}{extension}",
            AsyncBytesReader(downloaded.data),  # type: ignore[arg-type]
        )
        stored_key = stored.key
        if stored.size_bytes != validated.size_bytes or stored.sha256 != validated.sha256:
            raise ApiError(
                502,
                "MEDIA_STORAGE_DIGEST_MISMATCH",
                "MediaStorage 写入后的摘要与验证结果不一致",
            )
        media = MediaAsset(
            id=media_id,
            organization_id=job.organization_id,
            project_id=job.project_id,
            storage_key=stored.key,
            original_filename=f"ark-image-{job.id}{extension}",
            display_name=f"Ark 图片 {job.id.hex[:8]}",
            media_kind="image",
            mime_type=validated.mime_type,
            size_bytes=validated.size_bytes,
            sha256=validated.sha256,
            description="Ark 图片生成真实产物",
            status="active",
        )
        session.add(media)
        await session.flush()

        artifact_name = f"{prompt.name} · 图片"
        existing_artifact = await session.scalar(
            select(ProductionArtifact)
            .where(
                ProductionArtifact.project_id == job.project_id,
                ProductionArtifact.artifact_type == "IMAGE",
                ProductionArtifact.target_type == job.target_type,
                ProductionArtifact.target_id == job.target_id,
                ProductionArtifact.name == artifact_name,
                ProductionArtifact.status != "ARCHIVED",
            )
            .with_for_update()
        )
        if existing_artifact is None:
            artifact = await artifacts.create_artifact(
                session,
                job.project_id,
                ArtifactCreate(
                    name=artifact_name,
                    artifact_type="IMAGE",
                    target_type=job.target_type,
                    target_id=job.target_id,
                ),
            )
            artifact_id = artifact.id
            artifact_revision = artifact.revision
            expected_current_version_id = artifact.current_version_id
        else:
            artifact_id = existing_artifact.id
            artifact_revision = existing_artifact.revision
            expected_current_version_id = existing_artifact.current_version_id
        artifact_version = await artifacts.create_artifact_version(
            session,
            artifact_id,
            job.project_id,
            ArtifactVersionCreate(
                payload_type="IMAGE_GENERATION",
                payload={
                    "media_id": str(media.id),
                    "provider": job.provider_key,
                    "model": job.model_key,
                    "request_id": job.provider_request_id,
                    "width": validated.width,
                    "height": validated.height,
                    "sha256": validated.sha256,
                },
                payload_schema_version=1,
                summary=(
                    f"Ark {job.model_key} 真实图片；{validated.width}x{validated.height}；"
                    f"SHA-256 {validated.sha256}"
                ),
                inputs=[
                    ArtifactInputSpec(
                        source_type="PROMPT_VERSION",
                        source_id=prompt.id,
                        source_version_id=version.id,
                        role="PROMPT",
                        ordinal=0,
                    )
                ],
                media=[
                    ArtifactMediaSpec(
                        media_id=media.id,
                        role="IMAGE",
                        ordinal=0,
                    )
                ],
                make_current=True,
                base_revision=artifact_revision,
                expected_current_version_id=expected_current_version_id,
            ),
        )
        output = MediaGenerationOutput(
            organization_id=job.organization_id,
            project_id=job.project_id,
            job_id=job.id,
            attempt_id=attempt.id,
            media_id=media.id,
            artifact_id=artifact_id,
            artifact_version_id=artifact_version.id,
            output_index=0,
            mime_type=validated.mime_type,
            output_format=validated.output_format,
            size_bytes=validated.size_bytes,
            sha256=validated.sha256,
            width=validated.width,
            height=validated.height,
            background=None,
            provider_url=provider_url,
            download_final_url=downloaded.final_url,
        )
        session.add(output)
        await session.flush()
        usage = await session.scalar(
            select(MediaProviderUsage)
            .where(MediaProviderUsage.job_id == job.id)
            .order_by(MediaProviderUsage.created_at.desc())
            .limit(1)
        )
        if usage is None:
            raise ApiError(
                502,
                "MEDIA_PROVIDER_USAGE_MISSING",
                "Provider 结果缺少可持久化用量",
            )
        usage.output_id = output.id
        usage.width = validated.width
        usage.height = validated.height
        now = utcnow()
        attempt.status = "SUCCEEDED"
        attempt.finished_at = now
        job.status = "SUCCEEDED"
        job.completed_at = now
        job.revision += 1
        await append_media_event(
            session,
            job,
            "succeeded",
            {
                "attempt_id": str(attempt.id),
                "media_id": str(media.id),
                "artifact_id": str(artifact_id),
                "artifact_version_id": str(artifact_version.id),
                "request_id": job.provider_request_id,
                "sha256": validated.sha256,
                "size_bytes": validated.size_bytes,
                "width": validated.width,
                "height": validated.height,
                "duration_ms": attempt.duration_ms,
                "pricing": "UNPRICED",
            },
            attempt_id=attempt.id,
            actor_ref=execution.lease_owner,
        )
        summary = {
            "executor": "MEDIA_IMAGE_GENERATE",
            "executor_version": 1,
            "job_id": str(job.id),
            "status": "SUCCEEDED",
            "media_id": str(media.id),
            "artifact_id": str(artifact_id),
            "artifact_version_id": str(artifact_version.id),
            "provider_request_id": job.provider_request_id,
            "sha256": validated.sha256,
            "width": validated.width,
            "height": validated.height,
            "cost_status": "UNPRICED",
        }
        await production_tasks.record_attempt_checkpoint(
            session,
            task_id=task.id,
            attempt_id=execution.attempt_id,
            project_id=job.project_id,
            lease_owner=execution.lease_owner,
            phase="executor_completed",
            state={
                "input_digest": task.input_digest,
                "summary": summary,
                "output_digest": content_digest(summary),
            },
        )
        task = await production_tasks.complete_task_attempt(
            session,
            task_id=task.id,
            attempt_id=execution.attempt_id,
            project_id=job.project_id,
            lease_owner=execution.lease_owner,
            output_digest=content_digest(summary),
            result=summary,
            output_tokens=usage.output_tokens,
            actor_ref=execution.lease_owner,
        )
        await session.commit()
        return summary
    except Exception:
        await session.rollback()
        if stored_key is not None:
            try:
                await execution.storage.archive(stored_key)
            except StorageObjectNotFoundError:
                pass
        raise


async def cancel_image_job(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    actor_ref: str,
) -> MediaGenerationJob:
    job = await get_image_job_or_404(session, job_id, project_id, lock=True)
    task = await production_tasks.cancel_task(
        session,
        job.production_task_id,
        project_id=project_id,
        actor_ref=actor_ref,
    )
    if job.status not in {"SUCCEEDED", "FAILED", "DOWNLOAD_FAILED", "CANCELLED"}:
        job.status = "CANCELLED"
        job.error_class = "CANCELLED"
        job.error_code = "TASK_CANCELLED"
        job.error_summary = "用户取消图片生成"
        job.completed_at = utcnow()
        job.revision += 1
        await append_media_event(
            session,
            job,
            "cancelled",
            {
                "task_status": task.status,
                "provider_side_effect_cancelled": False,
            },
            actor_ref=actor_ref,
        )
    return job


async def retry_image_job(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    actor_ref: str,
    reason: str,
) -> MediaGenerationJob:
    job = await get_image_job_or_404(session, job_id, project_id, lock=True)
    task = await production_tasks.get_task_or_404(
        session, job.production_task_id, project_id=project_id, lock=True
    )
    if task.status != "FAILED":
        raise ApiError(409, "MEDIA_JOB_RETRY_INVALID", "只有失败图片任务可以重试")
    ambiguous = bool(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationAttempt)
            .where(
                MediaGenerationAttempt.job_id == job.id,
                MediaGenerationAttempt.submission_possible.is_(True),
            )
        )
    )
    if ambiguous:
        raise ApiError(
            409,
            "MEDIA_PROVIDER_SUBMISSION_UNKNOWN",
            "上一请求可能已被 Provider 接收，禁止盲目重新生成",
        )
    await production_tasks.retry_task(
        session,
        task.id,
        project_id=project_id,
        actor_ref=actor_ref,
    )
    job.status = "QUEUED"
    job.error_class = None
    job.error_code = None
    job.error_summary = None
    job.completed_at = None
    job.revision += 1
    await append_media_event(
        session,
        job,
        "retry_queued",
        {
            "reason": reason[:500],
            "provider_submission_confirmed_absent": True,
        },
        actor_ref=actor_ref,
    )
    return job


async def retry_image_download(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    actor_ref: str,
    reason: str,
) -> MediaGenerationJob:
    job = await get_image_job_or_404(session, job_id, project_id, lock=True)
    output_exists = bool(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationOutput)
            .where(MediaGenerationOutput.job_id == job.id)
        )
    )
    recoverable_commit_failure = (
        job.status == "FAILED" and job.provider_result_url is not None and not output_exists
    )
    if (
        job.status != "DOWNLOAD_FAILED" and not recoverable_commit_failure
    ) or not job.provider_result_url:
        raise ApiError(
            409,
            "MEDIA_DOWNLOAD_RETRY_INVALID",
            "当前 Job 没有可重试的 Provider 结果 URL",
        )
    task = await production_tasks.get_task_or_404(
        session, job.production_task_id, project_id=project_id, lock=True
    )
    if task.status != "FAILED":
        raise ApiError(409, "MEDIA_DOWNLOAD_RETRY_INVALID", "关联 ProductionTask 不是 FAILED")
    await production_tasks.retry_task(
        session,
        task.id,
        project_id=project_id,
        actor_ref=actor_ref,
    )
    job.status = "QUEUED"
    job.error_class = None
    job.error_code = None
    job.error_summary = None
    job.completed_at = None
    job.revision += 1
    await append_media_event(
        session,
        job,
        "download_retry_queued",
        {"reason": reason[:500], "request_id": job.provider_request_id},
        actor_ref=actor_ref,
    )
    return job


def safe_filename(filename: str) -> str:
    return PurePath(filename).name[:255]
