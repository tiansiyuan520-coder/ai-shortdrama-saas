from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import artifacts, production_tasks, prompts, video_models
from app.application.authorization import authorize_project
from app.application.common import get_project_or_404, utcnow
from app.application.media_generation import AsyncBytesReader, append_media_event
from app.application.production_profiles import get_profile
from app.application.version_governance import resolve_version_target
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.prompt_adapters import resolve_prompt_adapter
from app.domain.version_contract import content_digest
from app.infrastructure.database_models import MediaAsset, ProductionTask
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
from app.infrastructure.simulated_video import load_simulated_video_fixture
from app.infrastructure.storage import MediaStoragePort, StorageObjectNotFoundError
from app.schemas.governance import (
    ArtifactCreate,
    ArtifactInputSpec,
    ArtifactMediaSpec,
    ArtifactVersionCreate,
)
from app.schemas.media_generation import (
    MediaGenerationAttemptRead,
    MediaGenerationEventRead,
    MediaGenerationOutputRead,
    MediaProviderUsageRead,
    VideoGenerationJobCreate,
    VideoGenerationJobRead,
)
from app.schemas.production import ProductionTaskCreate

TARGET_VERSION_TYPES = {
    "ASSET": "ASSET_VERSION",
    "SCENE": "SCENE_VERSION",
    "SHOT": "SHOT_VERSION",
    "STORYBOARD": "STORYBOARD_VERSION",
}

VIDEO_ACTIVE_STATUSES = frozenset({"QUEUED", "SIMULATING", "COMMITTING"})


@dataclass(frozen=True)
class VideoExecutionContext:
    task_id: UUID
    attempt_id: UUID
    project_id: UUID
    lease_owner: str
    settings: Settings
    storage: MediaStoragePort


def video_job_read(job: MediaGenerationJob) -> VideoGenerationJobRead:
    if job.media_type != "VIDEO":
        raise ApiError(409, "MEDIA_TYPE_MISMATCH", "请求的 Job 不是视频任务")
    output_format = str(job.capability_snapshot.get("output_format") or "mp4")
    return VideoGenerationJobRead.model_validate(
        {
            field: getattr(job, field)
            for field in VideoGenerationJobRead.model_fields
            if field != "output_format"
        }
        | {"output_format": output_format}
    )


async def _prompt_and_version(
    session: AsyncSession,
    project_id: UUID,
    prompt_version_id: UUID,
    *,
    require_current: bool = True,
) -> tuple[Prompt, PromptVersion]:
    """Load a job's immutable PromptVersion snapshot.

    New jobs must use the prompt's active current version. Worker execution and retry use
    the PromptVersion frozen on the MediaGenerationJob so a later prompt revision cannot
    invalidate an already persisted job.
    """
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
    if require_current and (prompt.current_version_id != version.id or prompt.status != "ACTIVE"):
        raise ApiError(
            409,
            "PROMPT_VERSION_NOT_CURRENT",
            "视频生成必须使用 is_current 的 ACTIVE PromptVersion",
        )
    return prompt, version


async def _validate_target_scope(
    session: AsyncSession,
    project_id: UUID,
    prompt: Prompt,
    payload: VideoGenerationJobCreate,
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
            "Prompt 的稳定目标与视频生成目标不一致",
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


async def _validate_frame_media(
    session: AsyncSession,
    project_id: UUID,
    media_id: UUID | None,
    *,
    label: str,
) -> MediaAsset | None:
    if media_id is None:
        return None
    media = await session.scalar(
        select(MediaAsset).where(
            MediaAsset.id == media_id,
            MediaAsset.project_id == project_id,
            MediaAsset.status == "active",
            MediaAsset.deleted_at.is_(None),
        )
    )
    if media is None:
        raise ApiError(404, "VIDEO_INPUT_MEDIA_NOT_FOUND", f"{label} Media 不存在或无权访问")
    if media.media_kind != "image" or media.mime_type not in {
        "image/png",
        "image/jpeg",
        "image/webp",
    }:
        raise ApiError(422, "VIDEO_INPUT_MEDIA_KIND_INVALID", f"{label} 必须是受支持图片")
    return media


async def create_video_job(
    session: AsyncSession,
    project_id: UUID,
    payload: VideoGenerationJobCreate,
    *,
    idempotency_key: str,
    settings: Settings,
    actor_ref: str,
    extra_capability_snapshot: dict[str, object] | None = None,
) -> tuple[MediaGenerationJob, bool]:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")
    model, _ = await video_models.resolve_project_video_model(
        session,
        project,
        settings,
        payload.model_id,
    )
    endpoint_url = video_models.SIMULATED_ENDPOINT_URL
    requested = video_models.validate_video_request(
        model,
        generation_mode=payload.generation_mode,
        width=payload.width,
        height=payload.height,
        duration_seconds=payload.duration_seconds,
        fps=payload.fps,
        audio_enabled=payload.audio_enabled,
        video_count=payload.video_count,
        seed=payload.seed,
        output_format=payload.output_format,
    )
    if payload.generation_mode == "TEXT_TO_VIDEO":
        if payload.first_frame_media_id is not None or payload.last_frame_media_id is not None:
            raise ApiError(422, "VIDEO_MODE_INPUT_INVALID", "文生视频不能提交首尾帧 Media")
    elif payload.generation_mode == "IMAGE_TO_VIDEO":
        if payload.first_frame_media_id is None or payload.last_frame_media_id is not None:
            raise ApiError(422, "VIDEO_MODE_INPUT_INVALID", "图生视频必须只提供首帧 Media")
    else:
        if payload.first_frame_media_id is None or payload.last_frame_media_id is None:
            raise ApiError(422, "VIDEO_MODE_INPUT_INVALID", "首尾帧模式必须同时提供首帧和尾帧")
    first_frame = await _validate_frame_media(
        session,
        project_id,
        payload.first_frame_media_id,
        label="首帧",
    )
    last_frame = await _validate_frame_media(
        session,
        project_id,
        payload.last_frame_media_id,
        label="尾帧",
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
        "media_type": "VIDEO",
        "simulation_only": True,
        "real_provider_called": False,
        "cost_status": "SIMULATED_NO_CHARGE",
        "target_type": payload.target_type,
        "target_version_type": TARGET_VERSION_TYPES[payload.target_type],
        "generation_mode": payload.generation_mode,
        "width": payload.width,
        "height": payload.height,
        "duration_seconds": payload.duration_seconds,
        "fps": payload.fps,
        "audio_enabled": payload.audio_enabled,
        "video_count": payload.video_count,
        "seed": payload.seed,
        "first_frame_media_id": (str(first_frame.id) if first_frame is not None else None),
        "last_frame_media_id": str(last_frame.id) if last_frame is not None else None,
        "output_format": payload.output_format,
        "selected_size": requested["selected_size"],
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
        {"lock_key": f"media-video:{project.id}:{idempotency_key}"},
    )
    existing = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.project_id == project.id,
            MediaGenerationJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_digest != request_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同视频请求")
        return existing, False
    active_jobs = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationJob)
            .where(
                MediaGenerationJob.project_id == project.id,
                MediaGenerationJob.status.in_(
                    {"QUEUED", "SUBMITTING", "SUBMITTED", "DOWNLOADING", "COMMITTING", "SIMULATING"}
                ),
            )
        )
        or 0
    )
    if active_jobs >= settings.media_max_active_jobs_per_project:
        raise ApiError(429, "MEDIA_PROJECT_CONCURRENCY_LIMIT", "项目并发生成任务已达到配置上限")
    day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    daily_jobs = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationJob)
            .where(
                MediaGenerationJob.project_id == project.id,
                MediaGenerationJob.media_type == "VIDEO",
                MediaGenerationJob.created_at >= day_start,
            )
        )
        or 0
    )
    if daily_jobs >= settings.media_daily_jobs_per_project:
        raise ApiError(429, "MEDIA_PROJECT_DAILY_LIMIT", "项目今日视频模拟次数已达到上限")
    task, _ = await production_tasks.create_task(
        session,
        project.id,
        ProductionTaskCreate(
            task_type="MEDIA_VIDEO_GENERATE",
            title=f"模拟视频任务 · {prompt.name} v{version.version_no}",
            description="本地模拟 fixture，不调用真实视频 Provider，不产生 Provider 费用",
            target_type=TARGET_VERSION_TYPES[payload.target_type],
            target_id=payload.target_id,
            target_version_id=payload.target_version_id,
            priority=payload.priority,
            timeout_seconds=settings.simulated_video_task_timeout_seconds,
        ),
        idempotency_key=f"media-video:{idempotency_key}"[:120],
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
        media_type="VIDEO",
        generation_mode=payload.generation_mode,
        provider_key=model.provider_key,
        provider_model_id=model.id,
        model_key=model.model_key,
        endpoint_url=endpoint_url,
        capability_snapshot=capability_snapshot,
        requested_size=f"{payload.width}x{payload.height}",
        width=payload.width,
        height=payload.height,
        seed=payload.seed,
        image_count=0,
        video_count=payload.video_count,
        duration_seconds=payload.duration_seconds,
        fps=payload.fps,
        audio_enabled=payload.audio_enabled,
        first_frame_media_id=first_frame.id if first_frame else None,
        last_frame_media_id=last_frame.id if last_frame else None,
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
        "simulated_queued",
        {
            "production_task_id": str(task.id),
            "prompt_version_id": str(version.id),
            "model": model.model_key,
            "provider": model.provider_key,
            "size": job.requested_size,
            "generation_mode": payload.generation_mode,
            "simulated": True,
            "real_provider_called": False,
            "cost_status": "SIMULATED_NO_CHARGE",
        },
        actor_ref=actor_ref,
    )
    return job, True


async def get_video_job_or_404(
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
        MediaGenerationJob.media_type == "VIDEO",
    )
    if lock:
        statement = statement.with_for_update()
    job = await session.scalar(statement)
    if job is None:
        raise ApiError(404, "MEDIA_VIDEO_JOB_NOT_FOUND", "模拟视频任务不存在")
    return job


async def list_video_jobs(
    session: AsyncSession,
    project_id: UUID,
    *,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[MediaGenerationJob], int]:
    await get_project_or_404(session, project_id)
    statement = select(MediaGenerationJob).where(
        MediaGenerationJob.project_id == project_id,
        MediaGenerationJob.media_type == "VIDEO",
    )
    total = int(
        await session.scalar(
            select(func.count())
            .select_from(MediaGenerationJob)
            .where(
                MediaGenerationJob.project_id == project_id,
                MediaGenerationJob.media_type == "VIDEO",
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


async def list_video_job_attempts(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
) -> list[MediaGenerationAttemptRead]:
    await get_video_job_or_404(session, job_id, project_id)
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


async def list_video_job_events(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    after_seq: int = 0,
) -> list[MediaGenerationEventRead]:
    await get_video_job_or_404(session, job_id, project_id)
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


async def list_video_job_outputs(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
) -> list[MediaGenerationOutputRead]:
    await get_video_job_or_404(session, job_id, project_id)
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


async def list_video_job_usage(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
) -> list[MediaProviderUsageRead]:
    await get_video_job_or_404(session, job_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(MediaProviderUsage).where(MediaProviderUsage.job_id == job_id)
            )
        ).all()
    )
    return [MediaProviderUsageRead.model_validate(row) for row in rows]


async def cancel_video_job(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    actor_ref: str,
) -> MediaGenerationJob:
    job = await get_video_job_or_404(session, job_id, project_id, lock=True)
    task = await production_tasks.cancel_task(
        session,
        job.production_task_id,
        project_id=project_id,
        actor_ref=actor_ref,
    )
    if job.status not in {"SIMULATED_SUCCEEDED", "FAILED", "TIMED_OUT", "CANCELLED"}:
        job.status = "CANCELLED"
        job.error_class = "CANCELLED"
        job.error_code = "MEDIA_SIMULATION_CANCELLED"
        job.error_summary = "用户取消模拟视频任务"
        job.completed_at = utcnow()
        job.revision += 1
        await append_media_event(
            session,
            job,
            "cancelled",
            {
                "task_status": task.status,
                "simulated": True,
                "real_provider_called": False,
            },
            actor_ref=actor_ref,
        )
    return job


async def retry_video_job(
    session: AsyncSession,
    job_id: UUID,
    project_id: UUID,
    *,
    actor_ref: str,
    reason: str,
) -> MediaGenerationJob:
    job = await get_video_job_or_404(session, job_id, project_id, lock=True)
    task = await production_tasks.get_task_or_404(
        session, job.production_task_id, project_id=project_id, lock=True
    )
    if job.status not in {"FAILED", "TIMED_OUT"} or task.status != "FAILED":
        raise ApiError(409, "MEDIA_VIDEO_RETRY_INVALID", "只有失败的模拟视频任务可以重试")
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
            "simulated": True,
            "real_provider_called": False,
        },
        actor_ref=actor_ref,
    )
    return job


async def _mark_cancelled(
    session: AsyncSession,
    execution: VideoExecutionContext,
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
    attempt.error_code = "MEDIA_SIMULATION_CANCELLED"
    attempt.error_summary = "用户已取消模拟视频任务"
    attempt.finished_at = now
    job.status = "CANCELLED"
    job.error_class = "CANCELLED"
    job.error_code = "MEDIA_SIMULATION_CANCELLED"
    job.error_summary = "用户已取消模拟视频任务"
    job.completed_at = now
    job.revision += 1
    await append_media_event(
        session,
        job,
        "cancelled",
        {
            "attempt_id": str(attempt.id),
            "attempt_no": attempt.attempt_no,
            "simulated": True,
            "real_provider_called": False,
        },
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    await session.commit()
    return True


async def execute_video_generation(
    session: AsyncSession,
    task: ProductionTask,
    execution: VideoExecutionContext,
) -> dict[str, object]:
    job = await session.scalar(
        select(MediaGenerationJob)
        .where(
            MediaGenerationJob.production_task_id == task.id,
            MediaGenerationJob.project_id == execution.project_id,
            MediaGenerationJob.media_type == "VIDEO",
        )
        .with_for_update()
    )
    if job is None:
        raise ApiError(404, "MEDIA_VIDEO_JOB_NOT_FOUND", "视频任务缺少媒体 Job")
    if job.status == "SIMULATED_SUCCEEDED":
        outputs = await list_video_job_outputs(session, job.id, job.project_id)
        return {
            "executor": "MEDIA_VIDEO_GENERATE",
            "executor_version": 1,
            "job_id": str(job.id),
            "status": job.status,
            "simulated": True,
            "real_provider_called": False,
            "outputs": [output.model_dump(mode="json") for output in outputs],
        }
    if job.provider_key != video_models.SIMULATED_PROVIDER_KEY:
        raise ApiError(
            409,
            "REAL_VIDEO_PROVIDER_BLOCKED",
            "本阶段禁止调用任何真实视频 Provider",
        )
    if execution.settings.environment == "production":
        raise ApiError(
            403,
            "SIMULATED_VIDEO_PRODUCTION_BLOCKED",
            "APP_ENV=production 无条件拒绝模拟视频",
        )
    if not execution.settings.simulated_video_enabled:
        raise ApiError(
            503,
            "MEDIA_SIMULATED_VIDEO_DISABLED",
            "ENABLE_DEV_SIMULATED_VIDEO 未启用",
        )

    attempt_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(MediaGenerationAttempt.attempt_no), 0)).where(
                    MediaGenerationAttempt.job_id == job.id
                )
            )
            or 0
        )
        + 1
    )
    attempt = MediaGenerationAttempt(
        organization_id=job.organization_id,
        project_id=job.project_id,
        job_id=job.id,
        production_task_attempt_id=execution.attempt_id,
        attempt_no=attempt_no,
        status="SIMULATING",
        request_digest=job.request_digest,
        submission_possible=False,
    )
    session.add(attempt)
    await session.flush()
    job.status = "SIMULATING"
    job.error_class = None
    job.error_code = None
    job.error_summary = None
    job.revision += 1
    await append_media_event(
        session,
        job,
        "simulation_started",
        {
            "attempt_id": str(attempt.id),
            "attempt_no": attempt_no,
            "simulated": True,
            "real_provider_called": False,
            "external_network_required": False,
            "cost_status": "SIMULATED_NO_CHARGE",
        },
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    await session.commit()
    if await _mark_cancelled(session, execution, job, attempt):
        raise ApiError(409, "MEDIA_SIMULATION_CANCELLED", "模拟视频任务已取消")

    if execution.settings.simulated_video_delay_ms:
        await asyncio.sleep(execution.settings.simulated_video_delay_ms / 1000)
    if await _mark_cancelled(session, execution, job, attempt):
        raise ApiError(409, "MEDIA_SIMULATION_CANCELLED", "模拟视频任务已取消")

    fixture = load_simulated_video_fixture()
    if (
        job.width != fixture.width
        or job.height != fixture.height
        or abs((job.duration_seconds or 0) * 1000 - fixture.duration_ms) > 1500
        or job.fps != fixture.fps
        or job.audio_enabled != fixture.audio_enabled
        or job.video_count != 1
        or str(job.capability_snapshot.get("output_format")) != fixture.output_format
    ):
        raise ApiError(
            502,
            "SIMULATED_VIDEO_FIXTURE_MISMATCH",
            "请求参数与登记 fixture 原生参数不一致",
        )
    await append_media_event(
        session,
        job,
        "simulation_fixture_validated",
        {
            "attempt_id": str(attempt.id),
            "fixture_source": fixture.source_url,
            "fixture_license": fixture.license,
            "fixture_sha256": fixture.sha256,
            "simulated": True,
            "real_provider_called": False,
        },
        attempt_id=attempt.id,
        actor_ref=execution.lease_owner,
    )
    job.status = "COMMITTING"
    attempt.status = "COMMITTING"
    await session.commit()
    if await _mark_cancelled(session, execution, job, attempt):
        raise ApiError(409, "MEDIA_SIMULATION_CANCELLED", "模拟视频任务已取消")

    media_id = uuid4()
    stored_key: str | None = None
    try:
        stored = await execution.storage.save(
            job.project_id,
            media_id,
            f"simulated-video-{job.id}.mp4",
            AsyncBytesReader(fixture.data),  # type: ignore[arg-type]
        )
        stored_key = stored.key
        if stored.size_bytes != len(fixture.data) or stored.sha256 != fixture.sha256:
            raise ApiError(
                502,
                "SIMULATED_VIDEO_STORAGE_DIGEST_MISMATCH",
                "MediaStorage 写入后的模拟视频摘要不一致",
            )
        media = MediaAsset(
            id=media_id,
            organization_id=job.organization_id,
            project_id=job.project_id,
            storage_key=stored.key,
            original_filename=f"simulated-video-{job.id}.mp4",
            display_name=f"模拟视频（非真实生成） {job.id.hex[:8]}",
            media_kind="video",
            mime_type=fixture.mime_type,
            size_bytes=stored.size_bytes,
            sha256=fixture.sha256,
            description="DEVELOPMENT/TEST ONLY：本地 CC0 fixture，未调用真实视频 Provider",
            status="active",
        )
        session.add(media)
        await session.flush()

        prompt, version = await _prompt_and_version(
            session,
            job.project_id,
            job.prompt_version_id,
            require_current=False,
        )
        artifact_name = f"{prompt.name} · 模拟视频"
        existing_artifact = await session.scalar(
            select(ProductionArtifact)
            .where(
                ProductionArtifact.project_id == job.project_id,
                ProductionArtifact.artifact_type == "VIDEO",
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
                    artifact_type="VIDEO",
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
        inputs = [
            ArtifactInputSpec(
                source_type="PROMPT_VERSION",
                source_id=prompt.id,
                source_version_id=version.id,
                role="PROMPT",
                ordinal=0,
            )
        ]
        ordinal = 1
        for media_ref, role in [
            (job.first_frame_media_id, "FIRST_FRAME"),
            (job.last_frame_media_id, "LAST_FRAME"),
        ]:
            if media_ref is not None:
                inputs.append(
                    ArtifactInputSpec(
                        source_type="MEDIA",
                        source_id=media_ref,
                        source_version_id=None,
                        role=role,
                        ordinal=ordinal,
                    )
                )
                ordinal += 1
        artifact_version = await artifacts.create_artifact_version(
            session,
            artifact_id,
            job.project_id,
            ArtifactVersionCreate(
                payload_type="SIMULATED_VIDEO_GENERATION",
                payload={
                    "media_id": str(media.id),
                    "provider": job.provider_key,
                    "model": job.model_key,
                    "request_id": None,
                    "width": fixture.width,
                    "height": fixture.height,
                    "duration_ms": fixture.duration_ms,
                    "fps": fixture.fps,
                    "audio_enabled": fixture.audio_enabled,
                    "sha256": fixture.sha256,
                    "simulated": True,
                    "real_provider_called": False,
                    "cost_status": "SIMULATED_NO_CHARGE",
                    "fixture_source": fixture.source_url,
                    "fixture_license": fixture.license,
                },
                payload_schema_version=1,
                summary=(
                    "本地模拟视频，非真实生成；"
                    f"{fixture.width}x{fixture.height}，{fixture.duration_ms}ms，"
                    f"SHA-256 {fixture.sha256}"
                ),
                inputs=inputs,
                media=[ArtifactMediaSpec(media_id=media.id, role="VIDEO", ordinal=0)],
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
            media_type="VIDEO",
            mime_type=fixture.mime_type,
            output_format=fixture.output_format,
            size_bytes=stored.size_bytes,
            sha256=fixture.sha256,
            width=fixture.width,
            height=fixture.height,
            duration_ms=fixture.duration_ms,
            fps=fixture.fps,
            audio_enabled=fixture.audio_enabled,
            background=None,
            provider_url=f"local://simulated-video/{fixture.sha256}",
            download_final_url=f"local://simulated-video/{fixture.sha256}",
        )
        session.add(output)
        await session.flush()
        usage = MediaProviderUsage(
            organization_id=job.organization_id,
            project_id=job.project_id,
            job_id=job.id,
            attempt_id=attempt.id,
            output_id=output.id,
            provider_key=job.provider_key,
            model_key=job.model_key,
            media_type="VIDEO",
            generated_images=0,
            generated_videos=1,
            input_images=int(bool(job.first_frame_media_id)) + int(bool(job.last_frame_media_id)),
            input_tokens=0,
            output_tokens=0,
            total_tokens=0,
            width=fixture.width,
            height=fixture.height,
            duration_ms=fixture.duration_ms,
            fps=fixture.fps,
            audio_enabled=fixture.audio_enabled,
            execution_ms=0,
            cost_status="SIMULATED_NO_CHARGE",
            currency=None,
            provider_cost_minor=None,
        )
        session.add(usage)
        now = utcnow()
        attempt.status = "SIMULATED_SUCCEEDED"
        attempt.duration_ms = max(
            0,
            int((now - attempt.started_at).total_seconds() * 1000),
        )
        usage.execution_ms = attempt.duration_ms
        attempt.response_digest = content_digest(
            {
                "simulated": True,
                "sha256": fixture.sha256,
                "fixture_source": fixture.source_url,
            }
        )
        attempt.finished_at = now
        job.status = "SIMULATED_SUCCEEDED"
        job.completed_at = now
        job.revision += 1
        await append_media_event(
            session,
            job,
            "simulated_succeeded",
            {
                "attempt_id": str(attempt.id),
                "media_id": str(media.id),
                "artifact_id": str(artifact_id),
                "artifact_version_id": str(artifact_version.id),
                "sha256": fixture.sha256,
                "size_bytes": stored.size_bytes,
                "width": fixture.width,
                "height": fixture.height,
                "duration_ms": fixture.duration_ms,
                "simulation_execution_ms": attempt.duration_ms,
                "fps": fixture.fps,
                "audio_enabled": fixture.audio_enabled,
                "simulated": True,
                "real_provider_called": False,
                "cost_status": "SIMULATED_NO_CHARGE",
            },
            attempt_id=attempt.id,
            actor_ref=execution.lease_owner,
        )
        summary = {
            "executor": "MEDIA_VIDEO_GENERATE",
            "executor_version": 1,
            "job_id": str(job.id),
            "status": "SIMULATED_SUCCEEDED",
            "simulated": True,
            "real_provider_called": False,
            "external_network_required": False,
            "media_id": str(media.id),
            "artifact_id": str(artifact_id),
            "artifact_version_id": str(artifact_version.id),
            "sha256": fixture.sha256,
            "width": fixture.width,
            "height": fixture.height,
            "duration_ms": fixture.duration_ms,
            "simulation_execution_ms": attempt.duration_ms,
            "fps": fixture.fps,
            "audio_enabled": fixture.audio_enabled,
            "cost_status": "SIMULATED_NO_CHARGE",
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
        await production_tasks.complete_task_attempt(
            session,
            task_id=task.id,
            attempt_id=execution.attempt_id,
            project_id=job.project_id,
            lease_owner=execution.lease_owner,
            output_digest=content_digest(summary),
            result=summary,
            output_tokens=0,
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
