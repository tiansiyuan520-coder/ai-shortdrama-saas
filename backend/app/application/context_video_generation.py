from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import prompts, video_generation, video_models
from app.application.authorization import authorize_project
from app.application.common import get_project_or_404, utcnow
from app.application.production_profiles import get_profile
from app.application.version_governance import enforce_current_unlocked, resolve_version_target
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.prompt_adapters import resolve_prompt_adapter
from app.domain.version_contract import content_digest
from app.infrastructure.media_generation_models import (
    MediaCandidateAdoption,
    MediaGenerationJob,
    MediaGenerationOutput,
    MediaProviderModel,
    MediaProviderUsage,
    TargetVideoBinding,
)
from app.infrastructure.production_governance_models import Prompt, PromptVersion
from app.infrastructure.production_storyboard_models import Shot, Storyboard
from app.schemas.governance import PromptCreate, PromptVersionCreate
from app.schemas.media_generation import (
    ContextVideoCapabilityRead,
    ContextVideoGenerationJobCreate,
    ContextVideoGenerationJobListRead,
    ContextVideoGenerationJobRead,
    ContextVideoPurpose,
    MediaCandidateAdoptionListRead,
    MediaCandidateAdoptionRead,
    MediaGenerationOutputRead,
    MediaProviderUsageRead,
    TargetVideoBindingListRead,
    TargetVideoBindingRead,
    VideoCandidateAdoptionCreate,
    VideoCandidateAdoptionRole,
    VideoCandidateRejectCreate,
    VideoGenerationJobCreate,
)

TARGET_TYPE_PURPOSES: dict[str, frozenset[ContextVideoPurpose]] = {
    "SHOT": frozenset({"SHOT_VIDEO_CLIP"}),
    "STORYBOARD": frozenset({"STORYBOARD_VIDEO_PREVIEW"}),
}

TARGET_TYPE_ADOPTION_ROLES: dict[str, frozenset[VideoCandidateAdoptionRole]] = {
    "SHOT": frozenset({"SHOT_VIDEO_CLIP"}),
    "STORYBOARD": frozenset({"STORYBOARD_VIDEO_PREVIEW"}),
}

PURPOSE_LABELS: dict[ContextVideoPurpose, str] = {
    "SHOT_VIDEO_CLIP": "镜头视频片段",
    "STORYBOARD_VIDEO_PREVIEW": "分镜动态预览",
}

VIDEO_PRODUCTION_TYPE_ADAPTERS: dict[str, tuple[str, int, str]] = {
    "LIVE_ACTION": ("live-action-image-v1", 1, "VIDEO"),
    "ANIME_2D": ("anime-2d-image-v1", 1, "ANIMATION"),
    "MOTION_COMIC": ("motion-comic-panel-v1", 1, "PANEL_ANIMATION"),
}

LEDGER_UNAVAILABLE_CODE = "LEDGER_UNAVAILABLE"
LEDGER_UNAVAILABLE_NOTE = "费用账本未接入，不显示估算金额"
SIMULATED_COST_NOTE = "开发/测试本地模拟（SIMULATED_NO_CHARGE，不产生真实视频费用）"
ESTIMATED_TIME_NOTE = "由 Provider 决定"


async def get_context_video_capability(
    session: AsyncSession,
    project_id: UUID,
    settings: Settings,
) -> ContextVideoCapabilityRead:
    project = await get_project_or_404(session, project_id)
    model_list = await video_models.list_project_video_models(session, project, settings)
    caps = await video_models.video_capabilities(session, project_id, settings)
    default_model = next((m for m in model_list.items if m.id == model_list.default_model_id), None)
    is_sim = bool(default_model and default_model.simulation_only)
    return ContextVideoCapabilityRead(
        models=model_list.items,
        total_models=model_list.total,
        default_model_id=model_list.default_model_id,
        simulation_enabled=caps.simulation_enabled,
        production_blocked=caps.production_blocked,
        external_video_provider_calls_allowed=caps.external_video_provider_calls_allowed,
        cost_status="SIMULATED_NO_CHARGE" if is_sim else LEDGER_UNAVAILABLE_CODE,
        cost_note=SIMULATED_COST_NOTE if is_sim else LEDGER_UNAVAILABLE_NOTE,
        estimated_time_note=ESTIMATED_TIME_NOTE,
        supported_target_types=["SHOT", "STORYBOARD"],
        supported_purposes=list(PURPOSE_LABELS.keys()),
        supported_generation_modes=["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"],
        supported_parameters=caps.supported_parameters,
    )


async def _load_video_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
    *,
    lock: bool = False,
) -> tuple[str, UUID | None]:
    if target_type == "SHOT":
        stmt = select(Shot).where(Shot.id == target_id, Shot.project_id == project_id)
        if lock:
            stmt = stmt.with_for_update()
        shot = await session.scalar(stmt)
        if shot is None:
            raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标镜头不存在或不属于当前项目")
        return shot.name, shot.current_version_id
    if target_type == "STORYBOARD":
        stmt = select(Storyboard).where(
            Storyboard.id == target_id, Storyboard.project_id == project_id
        )
        if lock:
            stmt = stmt.with_for_update()
        storyboard = await session.scalar(stmt)
        if storyboard is None:
            raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标分镜不存在或不属于当前项目")
        return storyboard.name, storyboard.current_version_id
    raise ApiError(
        422,
        "CONTEXT_VIDEO_TARGET_UNSUPPORTED",
        "对象上下文视频生成仅支持 SHOT 或 STORYBOARD",
    )


async def _validate_target_and_current_version(
    session: AsyncSession,
    project_id: UUID,
    payload: ContextVideoGenerationJobCreate,
) -> tuple[str, str, str]:
    allowed_purposes = TARGET_TYPE_PURPOSES.get(payload.target_type, frozenset())
    if payload.purpose not in allowed_purposes:
        raise ApiError(
            422,
            "CONTEXT_VIDEO_PURPOSE_MISMATCH",
            "视频生成用途与当前业务对象类型不匹配",
        )
    target_name, current_version_id = await _load_video_target(
        session, project_id, payload.target_type, payload.target_id
    )
    if current_version_id is None:
        raise ApiError(
            409,
            "TARGET_CURRENT_VERSION_MISSING",
            "当前目标对象缺少可用当前版本，无法提交视频生成",
        )
    version_type = video_generation.TARGET_VERSION_TYPES[payload.target_type]
    _, stable_id, target_content_digest, target_basis_digest = await resolve_version_target(
        session,
        project_id,
        version_type,
        payload.target_version_id,
    )
    if stable_id != payload.target_id:
        raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标版本不属于指定目标对象")
    if current_version_id != payload.target_version_id:
        raise ApiError(
            409,
            "TARGET_VERSION_NOT_CURRENT",
            "只能针对目标对象的当前版本提交视频生成",
        )
    await enforce_current_unlocked(
        session,
        project_id,
        video_generation.TARGET_VERSION_TYPES[payload.target_type],
        payload.target_version_id,
    )
    return target_name, target_content_digest, target_basis_digest


async def _reject_non_video_model(session: AsyncSession, model_id: UUID | None) -> None:
    if model_id is None:
        return
    row = await session.scalar(select(MediaProviderModel).where(MediaProviderModel.id == model_id))
    if row is not None and row.media_type != "VIDEO":
        raise ApiError(
            409,
            "MEDIA_MODEL_NOT_VIDEO",
            "对象上下文视频生成不允许调用图片或非视频模型",
        )


def _resolve_video_adapter_spec(production_type: str) -> tuple[str, int, str]:
    if production_type == "ANIME_3D":
        raise ApiError(409, "CAPABILITY_UNAVAILABLE", "3D 动漫视频生成能力尚未开放")
    spec = VIDEO_PRODUCTION_TYPE_ADAPTERS.get(production_type)
    if spec is None:
        raise ApiError(
            409,
            "CAPABILITY_UNAVAILABLE",
            f"当前项目制作类型（{production_type}）未配置视频 Prompt 适配器",
        )
    adapter_key, adapter_version, generation_purpose = spec
    try:
        resolve_prompt_adapter(adapter_key, adapter_version, production_type, generation_purpose)
    except ValueError as exc:
        code = str(exc)
        raise ApiError(409 if code == "CAPABILITY_UNAVAILABLE" else 422, code, code) from exc
    return adapter_key, adapter_version, generation_purpose


def _compose_video_instruction(payload: ContextVideoGenerationJobCreate, target_name: str) -> str:
    purpose_label = PURPOSE_LABELS[payload.purpose]
    audio_flag = "开" if payload.audio_enabled else "关"
    spec_line = (
        f"【参数】{payload.width}x{payload.height} · {payload.duration_seconds}s · "
        f"{payload.fps}fps · 音频={audio_flag}"
    )
    return "\n".join(
        [
            f"【视频用途】{purpose_label}（目标：{target_name}）",
            f"【生成模式】{payload.generation_mode}",
            spec_line,
            f"【镜头描述】{payload.goal}",
        ]
    )


def _binding_read(row: TargetVideoBinding) -> TargetVideoBindingRead:
    return TargetVideoBindingRead(
        id=row.id,
        project_id=row.project_id,
        target_type=row.target_type,  # type: ignore[arg-type]
        target_id=row.target_id,
        target_version_id=row.target_version_id,
        binding_role=row.binding_role,  # type: ignore[arg-type]
        adoption_id=row.adoption_id,
        job_id=row.job_id,
        output_id=row.output_id,
        media_id=row.media_id,
        artifact_id=row.artifact_id,
        artifact_version_id=row.artifact_version_id,
        is_active=row.is_active,
        bound_by=row.bound_by,
        bound_at=row.bound_at,
        content_url=f"/api/v1/media/{row.media_id}/content",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _adoption_read(
    row: MediaCandidateAdoption,
    target_video_binding_id: UUID | None = None,
) -> MediaCandidateAdoptionRead:
    return MediaCandidateAdoptionRead(
        id=row.id,
        project_id=row.project_id,
        job_id=row.job_id,
        output_id=row.output_id,
        media_id=row.media_id,
        artifact_id=row.artifact_id,
        artifact_version_id=row.artifact_version_id,
        target_type=row.target_type,
        target_id=row.target_id,
        target_version_id=row.target_version_id,
        adoption_role=row.adoption_role,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        asset_media_binding_id=row.asset_media_binding_id,
        target_video_binding_id=target_video_binding_id,
        idempotency_key=row.idempotency_key,
        note=row.note,
        acted_by=row.acted_by,
        acted_at=row.acted_at,
        content_url=f"/api/v1/media/{row.media_id}/content",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _binding_ids_by_adoption(
    session: AsyncSession,
    project_id: UUID,
    adoption_ids: list[UUID],
) -> dict[UUID, UUID]:
    if not adoption_ids:
        return {}
    rows = list(
        (
            await session.execute(
                select(TargetVideoBinding.adoption_id, TargetVideoBinding.id).where(
                    TargetVideoBinding.project_id == project_id,
                    TargetVideoBinding.adoption_id.in_(adoption_ids),
                )
            )
        ).all()
    )
    return {adoption_id: binding_id for adoption_id, binding_id in rows}


async def _load_video_job_extras(
    session: AsyncSession,
    project_id: UUID,
    job_ids: list[UUID],
) -> tuple[
    dict[UUID, list[MediaGenerationOutputRead]],
    dict[UUID, list[MediaProviderUsageRead]],
    dict[UUID, list[MediaCandidateAdoptionRead]],
]:
    if not job_ids:
        return {}, {}, {}

    outputs_rows = list(
        (
            await session.scalars(
                select(MediaGenerationOutput)
                .where(
                    MediaGenerationOutput.project_id == project_id,
                    MediaGenerationOutput.job_id.in_(job_ids),
                    MediaGenerationOutput.media_type == "VIDEO",
                )
                .order_by(MediaGenerationOutput.output_index.asc())
            )
        ).all()
    )
    outputs_by_job: dict[UUID, list[MediaGenerationOutputRead]] = {}
    for row in outputs_rows:
        outputs_by_job.setdefault(row.job_id, []).append(
            MediaGenerationOutputRead(
                id=row.id,
                job_id=row.job_id,
                attempt_id=row.attempt_id,
                media_id=row.media_id,
                artifact_id=row.artifact_id,
                artifact_version_id=row.artifact_version_id,
                output_index=row.output_index,
                media_type=row.media_type,  # type: ignore[arg-type]
                mime_type=row.mime_type,
                output_format=row.output_format,
                size_bytes=row.size_bytes,
                sha256=row.sha256,
                width=row.width,
                height=row.height,
                duration_ms=row.duration_ms,
                fps=row.fps,
                audio_enabled=row.audio_enabled,
                background=row.background,
                provider_url=row.provider_url,
                download_final_url=row.download_final_url,
                content_url=f"/api/v1/media/{row.media_id}/content",
                created_at=row.created_at,
            )
        )

    usage_rows = list(
        (
            await session.scalars(
                select(MediaProviderUsage)
                .where(
                    MediaProviderUsage.project_id == project_id,
                    MediaProviderUsage.job_id.in_(job_ids),
                )
                .order_by(MediaProviderUsage.created_at.desc())
            )
        ).all()
    )
    usage_by_job: dict[UUID, list[MediaProviderUsageRead]] = {}
    for row in usage_rows:
        usage_by_job.setdefault(row.job_id, []).append(MediaProviderUsageRead.model_validate(row))

    adoption_rows = list(
        (
            await session.scalars(
                select(MediaCandidateAdoption)
                .where(
                    MediaCandidateAdoption.project_id == project_id,
                    MediaCandidateAdoption.job_id.in_(job_ids),
                )
                .order_by(MediaCandidateAdoption.acted_at.desc())
            )
        ).all()
    )
    binding_map = await _binding_ids_by_adoption(
        session, project_id, [row.id for row in adoption_rows]
    )
    adoptions_by_job: dict[UUID, list[MediaCandidateAdoptionRead]] = {}
    for row in adoption_rows:
        adoptions_by_job.setdefault(row.job_id, []).append(
            _adoption_read(row, binding_map.get(row.id))
        )

    return outputs_by_job, usage_by_job, adoptions_by_job


def _to_context_video_job_read(
    job: MediaGenerationJob,
    outputs: list[MediaGenerationOutputRead] | None = None,
    usage: list[MediaProviderUsageRead] | None = None,
    adoptions: list[MediaCandidateAdoptionRead] | None = None,
    prompt_instruction: str | None = None,
) -> ContextVideoGenerationJobRead:
    snapshot = job.capability_snapshot if isinstance(job.capability_snapshot, dict) else {}
    simulation_only = bool(
        snapshot.get("simulation_only") or job.provider_key == video_models.SIMULATED_PROVIDER_KEY
    )
    return ContextVideoGenerationJobRead(
        id=job.id,
        project_id=job.project_id,
        production_task_id=job.production_task_id,
        prompt_id=job.prompt_id,
        prompt_version_id=job.prompt_version_id,
        target_type=job.target_type,
        target_id=job.target_id,
        target_version_id=job.target_version_id,
        media_type="VIDEO",
        purpose=str(snapshot.get("context_purpose") or ""),
        generation_mode=str(job.generation_mode or "TEXT_TO_VIDEO"),
        goal=str(snapshot.get("context_goal") or prompt_instruction or ""),
        provider_key=job.provider_key,
        provider_model_id=job.provider_model_id,
        model_key=job.model_key,
        display_name=str(snapshot.get("display_name") or job.model_key),
        simulation_only=simulation_only,
        capability_snapshot=snapshot,
        requested_size=job.requested_size,
        width=job.width,
        height=job.height,
        duration_seconds=int(job.duration_seconds or 5),
        fps=int(job.fps or 30),
        audio_enabled=bool(job.audio_enabled) if job.audio_enabled is not None else True,
        video_count=int(job.video_count or 1),
        seed=job.seed,
        output_format=str(snapshot.get("output_format") or "mp4"),
        first_frame_media_id=job.first_frame_media_id,
        last_frame_media_id=job.last_frame_media_id,
        idempotency_key=job.idempotency_key,
        request_digest=job.request_digest,
        status=job.status,
        provider_request_id=None if simulation_only else job.provider_request_id,
        cost_status=str(
            snapshot.get("cost_status")
            or ("SIMULATED_NO_CHARGE" if simulation_only else LEDGER_UNAVAILABLE_CODE)
        ),
        estimated_time_note=str(snapshot.get("estimated_time_note") or ESTIMATED_TIME_NOTE),
        error_class=job.error_class,
        error_code=job.error_code,
        error_summary=job.error_summary,
        requested_by=job.requested_by,
        submitted_at=job.submitted_at,
        completed_at=job.completed_at,
        outputs=outputs or [],
        usage=usage or [],
        adoptions=adoptions or [],
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


async def create_context_video_job(
    session: AsyncSession,
    project_id: UUID,
    payload: ContextVideoGenerationJobCreate,
    *,
    idempotency_key: str,
    settings: Settings,
    actor_ref: str,
) -> tuple[ContextVideoGenerationJobRead, bool]:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")

    await _reject_non_video_model(session, payload.model_id)
    model, _ = await video_models.resolve_project_video_model(
        session, project, settings, payload.model_id
    )
    video_models.validate_video_request(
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

    (
        target_name,
        target_content_digest,
        target_basis_digest,
    ) = await _validate_target_and_current_version(session, project.id, payload)
    profile = await get_profile(session, project.id)
    adapter_key, adapter_version, generation_purpose = _resolve_video_adapter_spec(
        profile.production_type
    )

    context_request_digest = content_digest(
        {
            "project_id": str(project.id),
            "target_type": payload.target_type,
            "target_id": str(payload.target_id),
            "target_version_id": str(payload.target_version_id),
            "target_content_digest": target_content_digest,
            "target_basis_digest": target_basis_digest,
            "purpose": payload.purpose,
            "generation_mode": payload.generation_mode,
            "goal": payload.goal,
            "negative_prompt": payload.negative_prompt,
            "width": payload.width,
            "height": payload.height,
            "duration_seconds": payload.duration_seconds,
            "fps": payload.fps,
            "audio_enabled": payload.audio_enabled,
            "video_count": payload.video_count,
            "seed": payload.seed,
            "output_format": payload.output_format,
            "first_frame_media_id": (
                str(payload.first_frame_media_id) if payload.first_frame_media_id else None
            ),
            "last_frame_media_id": (
                str(payload.last_frame_media_id) if payload.last_frame_media_id else None
            ),
            "model_id": str(model.id),
        }
    )

    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"context-video:{project.id}:{idempotency_key}"},
    )
    existing = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.project_id == project.id,
            MediaGenerationJob.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        existing_snapshot = (
            existing.capability_snapshot if isinstance(existing.capability_snapshot, dict) else {}
        )
        if existing_snapshot.get("context_request_digest") != context_request_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同上下文视频请求")
        outs, usages, adoptions = await _load_video_job_extras(session, project.id, [existing.id])
        return (
            _to_context_video_job_read(
                existing,
                outs.get(existing.id, []),
                usages.get(existing.id, []),
                adoptions.get(existing.id, []),
            ),
            False,
        )

    prompt_purpose = f"CONTEXT_VIDEO:{payload.purpose}"
    instruction = _compose_video_instruction(payload, target_name)

    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {
            "lock_key": (
                f"context-video-prompt:{project.id}:{prompt_purpose}:"
                f"{payload.target_type}:{payload.target_id}"
            )
        },
    )

    async with session.begin_nested():
        prompt_row = await session.scalar(
            select(Prompt)
            .where(
                Prompt.project_id == project.id,
                Prompt.purpose == prompt_purpose,
                Prompt.target_type == payload.target_type,
                Prompt.target_id == payload.target_id,
                Prompt.status != "ARCHIVED",
            )
            .with_for_update()
        )
        if prompt_row is None:
            created_prompt = await prompts.create_prompt(
                session,
                project.id,
                PromptCreate(
                    name=f"{PURPOSE_LABELS[payload.purpose]} · {target_name}"[:160],
                    purpose=prompt_purpose,
                    target_type=payload.target_type,
                    target_id=payload.target_id,
                ),
            )
            prompt_id = created_prompt.id
            base_revision = 1
            expected_current_version_id = None
        else:
            prompt_id = prompt_row.id
            base_revision = prompt_row.revision
            expected_current_version_id = prompt_row.current_version_id

        prompt_version = await prompts.create_prompt_version(
            session,
            prompt_id,
            project.id,
            PromptVersionCreate(
                instruction=instruction,
                negative_prompt=payload.negative_prompt,
                adapter_key=adapter_key,
                adapter_version=adapter_version,
                generation_purpose=generation_purpose,
                schema_version=1,
                make_current=True,
                base_revision=base_revision,
                expected_current_version_id=expected_current_version_id,
                references=[],
            ),
        )

        job, created = await video_generation.create_video_job(
            session,
            project.id,
            VideoGenerationJobCreate(
                prompt_version_id=prompt_version.id,
                target_type=payload.target_type,
                target_id=payload.target_id,
                target_version_id=payload.target_version_id,
                model_id=model.id,
                generation_mode=payload.generation_mode,
                first_frame_media_id=payload.first_frame_media_id,
                last_frame_media_id=payload.last_frame_media_id,
                width=payload.width,
                height=payload.height,
                duration_seconds=payload.duration_seconds,
                fps=payload.fps,
                audio_enabled=payload.audio_enabled,
                video_count=payload.video_count,
                seed=payload.seed,
                output_format=payload.output_format,
                priority=payload.priority,
            ),
            idempotency_key=idempotency_key,
            settings=settings,
            actor_ref=actor_ref,
            extra_capability_snapshot={
                "context_entry": "STANDARD_WORKBENCH_OBJECT",
                "context_purpose": payload.purpose,
                "context_goal": payload.goal[:500],
                "context_request_digest": context_request_digest,
                "estimated_time_note": ESTIMATED_TIME_NOTE,
            },
        )

    return _to_context_video_job_read(job, [], [], [], instruction), created


async def get_context_video_job(
    session: AsyncSession,
    project_id: UUID,
    job_id: UUID,
) -> ContextVideoGenerationJobRead:
    await get_project_or_404(session, project_id)
    job = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.id == job_id,
            MediaGenerationJob.project_id == project_id,
            MediaGenerationJob.media_type == "VIDEO",
        )
    )
    if job is None:
        raise ApiError(404, "MEDIA_JOB_NOT_FOUND", "视频生成任务不存在或不属于当前项目")
    outs, usages, adoptions = await _load_video_job_extras(session, project_id, [job.id])
    instruction = await session.scalar(
        select(PromptVersion.instruction).where(
            PromptVersion.project_id == project_id,
            PromptVersion.id == job.prompt_version_id,
        )
    )
    return _to_context_video_job_read(
        job,
        outs.get(job.id, []),
        usages.get(job.id, []),
        adoptions.get(job.id, []),
        instruction,
    )


async def list_context_video_jobs(
    session: AsyncSession,
    project_id: UUID,
    *,
    target_type: str | None = None,
    target_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ContextVideoGenerationJobListRead:
    await get_project_or_404(session, project_id)
    filters = [
        MediaGenerationJob.project_id == project_id,
        MediaGenerationJob.media_type == "VIDEO",
    ]
    if target_type is not None:
        filters.append(MediaGenerationJob.target_type == target_type)
    if target_id is not None:
        filters.append(MediaGenerationJob.target_id == target_id)

    total = int(
        await session.scalar(select(func.count()).select_from(MediaGenerationJob).where(*filters))
        or 0
    )
    rows = list(
        (
            await session.scalars(
                select(MediaGenerationJob)
                .where(*filters)
                .order_by(MediaGenerationJob.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        ).all()
    )
    job_ids = [row.id for row in rows]
    pv_ids = [row.prompt_version_id for row in rows]
    outs_by_job, usages_by_job, adoptions_by_job = await _load_video_job_extras(
        session, project_id, job_ids
    )
    instructions_by_pv: dict[UUID, str] = {}
    if pv_ids:
        pv_rows = list(
            (
                await session.execute(
                    select(PromptVersion.id, PromptVersion.instruction).where(
                        PromptVersion.project_id == project_id,
                        PromptVersion.id.in_(pv_ids),
                    )
                )
            ).all()
        )
        instructions_by_pv = {pv_id: instr for pv_id, instr in pv_rows}

    return ContextVideoGenerationJobListRead(
        items=[
            _to_context_video_job_read(
                row,
                outs_by_job.get(row.id, []),
                usages_by_job.get(row.id, []),
                adoptions_by_job.get(row.id, []),
                instructions_by_pv.get(row.prompt_version_id),
            )
            for row in rows
        ],
        total=total,
    )


async def adopt_video_candidate_output(
    session: AsyncSession,
    project_id: UUID,
    job_id: UUID,
    output_id: UUID,
    payload: VideoCandidateAdoptionCreate,
    *,
    idempotency_key: str,
    actor_ref: str,
) -> tuple[MediaCandidateAdoptionRead, bool]:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")

    job = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.id == job_id,
            MediaGenerationJob.project_id == project.id,
            MediaGenerationJob.media_type == "VIDEO",
        )
    )
    if job is None:
        raise ApiError(404, "MEDIA_JOB_NOT_FOUND", "视频生成任务不存在或不属于当前项目")
    if (
        job.provider_key == video_models.SIMULATED_PROVIDER_KEY
        or job.status == "SIMULATED_SUCCEEDED"
    ):
        raise ApiError(
            409,
            "SIMULATED_VIDEO_ADOPTION_FORBIDDEN",
            "simulated_video 模拟视频禁止采用为正式业务视频结果",
        )
    if job.status != "SUCCEEDED":
        raise ApiError(
            409,
            "CANDIDATE_JOB_NOT_REAL_SUCCEEDED",
            "只有真实视频 Provider 执行成功（SUCCEEDED）的候选结果才能采用为正式业务视频",
        )

    output = await session.scalar(
        select(MediaGenerationOutput).where(
            MediaGenerationOutput.id == output_id,
            MediaGenerationOutput.job_id == job.id,
            MediaGenerationOutput.project_id == project.id,
            MediaGenerationOutput.media_type == "VIDEO",
        )
    )
    if output is None:
        raise ApiError(404, "MEDIA_OUTPUT_NOT_FOUND", "候选视频输出不存在或不属于当前任务")

    allowed_roles = TARGET_TYPE_ADOPTION_ROLES.get(job.target_type, frozenset())
    if payload.adoption_role not in allowed_roles:
        raise ApiError(422, "ADOPTION_ROLE_MISMATCH", "视频采用用途与目标业务对象类型不匹配")

    _, current_version_id = await _load_video_target(
        session, project.id, job.target_type, job.target_id, lock=True
    )
    if current_version_id is None:
        raise ApiError(409, "TARGET_CURRENT_VERSION_MISSING", "目标对象缺少可用当前版本")
    if current_version_id != payload.expected_target_version_id:
        raise ApiError(
            409,
            "TARGET_VERSION_CONFLICT",
            "目标当前版本已变更，请刷新后确认最新版本再采用",
            {
                "expected_target_version_id": str(payload.expected_target_version_id),
                "current_target_version_id": str(current_version_id),
            },
        )

    version_type = video_generation.TARGET_VERSION_TYPES[job.target_type]
    await enforce_current_unlocked(session, project.id, version_type, current_version_id)

    req_digest = content_digest(
        {
            "action": "ADOPT_VIDEO",
            "project_id": str(project.id),
            "job_id": str(job.id),
            "output_id": str(output.id),
            "target_type": job.target_type,
            "target_id": str(job.target_id),
            "target_version_id": str(current_version_id),
            "adoption_role": payload.adoption_role,
            "note": payload.note,
        }
    )

    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"video-candidate-adopt:{project.id}:{idempotency_key}"},
    )
    existing_by_key = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.idempotency_key == idempotency_key,
        )
    )
    if existing_by_key is not None:
        if existing_by_key.request_digest != req_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同的视频采用请求")
        bmap = await _binding_ids_by_adoption(session, project.id, [existing_by_key.id])
        return _adoption_read(existing_by_key, bmap.get(existing_by_key.id)), False

    existing_by_role = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.output_id == output.id,
            MediaCandidateAdoption.adoption_role == payload.adoption_role,
        )
    )
    if existing_by_role is not None:
        if existing_by_role.status == "REJECTED":
            raise ApiError(409, "CANDIDATE_ALREADY_REJECTED", "该候选视频在该用途下已放弃")
        bmap = await _binding_ids_by_adoption(session, project.id, [existing_by_role.id])
        return _adoption_read(existing_by_role, bmap.get(existing_by_role.id)), False

    now = utcnow()
    async with session.begin_nested():
        adoption = MediaCandidateAdoption(
            id=uuid4(),
            organization_id=project.organization_id,
            project_id=project.id,
            job_id=job.id,
            output_id=output.id,
            media_id=output.media_id,
            artifact_id=output.artifact_id,
            artifact_version_id=output.artifact_version_id,
            target_type=job.target_type,
            target_id=job.target_id,
            target_version_id=current_version_id,
            adoption_role=payload.adoption_role,
            status="ADOPTED",
            asset_media_binding_id=None,
            idempotency_key=idempotency_key,
            request_digest=req_digest,
            note=payload.note,
            acted_by=actor_ref[:120],
            acted_at=now,
        )
        session.add(adoption)
        await session.flush()

        # Deactivate prior active binding for the same (target, binding_role) and bind the new
        # formally adopted video so Shot / Storyboard downstream consumers read one active binding.
        await session.execute(
            update(TargetVideoBinding)
            .where(
                TargetVideoBinding.project_id == project.id,
                TargetVideoBinding.target_type == job.target_type,
                TargetVideoBinding.target_id == job.target_id,
                TargetVideoBinding.binding_role == payload.adoption_role,
                TargetVideoBinding.is_active.is_(True),
            )
            .values(is_active=False)
        )
        binding = TargetVideoBinding(
            id=uuid4(),
            organization_id=project.organization_id,
            project_id=project.id,
            target_type=job.target_type,
            target_id=job.target_id,
            target_version_id=current_version_id,
            binding_role=payload.adoption_role,
            adoption_id=adoption.id,
            job_id=job.id,
            output_id=output.id,
            media_id=output.media_id,
            artifact_id=output.artifact_id,
            artifact_version_id=output.artifact_version_id,
            is_active=True,
            bound_by=actor_ref[:120],
            bound_at=now,
        )
        session.add(binding)
        await session.flush()

    return _adoption_read(adoption, binding.id), True


async def reject_video_candidate_output(
    session: AsyncSession,
    project_id: UUID,
    job_id: UUID,
    output_id: UUID,
    payload: VideoCandidateRejectCreate,
    *,
    idempotency_key: str,
    actor_ref: str,
) -> tuple[MediaCandidateAdoptionRead, bool]:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")

    job = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.id == job_id,
            MediaGenerationJob.project_id == project.id,
            MediaGenerationJob.media_type == "VIDEO",
        )
    )
    if job is None:
        raise ApiError(404, "MEDIA_JOB_NOT_FOUND", "视频生成任务不存在或不属于当前项目")

    output = await session.scalar(
        select(MediaGenerationOutput).where(
            MediaGenerationOutput.id == output_id,
            MediaGenerationOutput.job_id == job.id,
            MediaGenerationOutput.project_id == project.id,
            MediaGenerationOutput.media_type == "VIDEO",
        )
    )
    if output is None:
        raise ApiError(404, "MEDIA_OUTPUT_NOT_FOUND", "候选视频输出不存在或不属于当前任务")

    req_digest = content_digest(
        {
            "action": "REJECT_VIDEO",
            "project_id": str(project.id),
            "job_id": str(job.id),
            "output_id": str(output.id),
            "adoption_role": payload.adoption_role,
            "reason": payload.reason,
        }
    )

    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"video-candidate-reject:{project.id}:{idempotency_key}"},
    )
    existing_by_key = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.idempotency_key == idempotency_key,
        )
    )
    if existing_by_key is not None:
        if existing_by_key.request_digest != req_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同的视频放弃请求")
        return _adoption_read(existing_by_key), False

    existing_by_role = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.output_id == output.id,
            MediaCandidateAdoption.adoption_role == payload.adoption_role,
        )
    )
    if existing_by_role is not None:
        if existing_by_role.status == "ADOPTED":
            raise ApiError(409, "CANDIDATE_ALREADY_ADOPTED", "已采用的候选视频不能直接放弃")
        return _adoption_read(existing_by_role), False

    rejection = MediaCandidateAdoption(
        id=uuid4(),
        organization_id=project.organization_id,
        project_id=project.id,
        job_id=job.id,
        output_id=output.id,
        media_id=output.media_id,
        artifact_id=output.artifact_id,
        artifact_version_id=output.artifact_version_id,
        target_type=job.target_type,
        target_id=job.target_id,
        target_version_id=job.target_version_id,
        adoption_role=payload.adoption_role,
        status="REJECTED",
        asset_media_binding_id=None,
        idempotency_key=idempotency_key,
        request_digest=req_digest,
        note=payload.reason,
        acted_by=actor_ref[:120],
        acted_at=utcnow(),
    )
    session.add(rejection)
    await session.flush()
    return _adoption_read(rejection), True


async def list_video_candidate_adoptions(
    session: AsyncSession,
    project_id: UUID,
    *,
    target_type: str | None = None,
    target_id: UUID | None = None,
    job_id: UUID | None = None,
    status_filter: str | None = None,
) -> MediaCandidateAdoptionListRead:
    await get_project_or_404(session, project_id)
    filters = [
        MediaCandidateAdoption.project_id == project_id,
        MediaCandidateAdoption.adoption_role.in_(("SHOT_VIDEO_CLIP", "STORYBOARD_VIDEO_PREVIEW")),
    ]
    if target_type is not None:
        filters.append(MediaCandidateAdoption.target_type == target_type)
    if target_id is not None:
        filters.append(MediaCandidateAdoption.target_id == target_id)
    if job_id is not None:
        filters.append(MediaCandidateAdoption.job_id == job_id)
    if status_filter is not None:
        filters.append(MediaCandidateAdoption.status == status_filter)

    total = int(
        await session.scalar(
            select(func.count()).select_from(MediaCandidateAdoption).where(*filters)
        )
        or 0
    )
    rows = list(
        (
            await session.scalars(
                select(MediaCandidateAdoption)
                .where(*filters)
                .order_by(MediaCandidateAdoption.acted_at.desc())
            )
        ).all()
    )
    bmap = await _binding_ids_by_adoption(session, project_id, [row.id for row in rows])
    return MediaCandidateAdoptionListRead(
        items=[_adoption_read(row, bmap.get(row.id)) for row in rows],
        total=total,
    )


async def list_target_video_bindings(
    session: AsyncSession,
    project_id: UUID,
    *,
    target_type: str | None = None,
    target_id: UUID | None = None,
    active_only: bool = True,
) -> TargetVideoBindingListRead:
    await get_project_or_404(session, project_id)
    filters = [TargetVideoBinding.project_id == project_id]
    if target_type is not None:
        filters.append(TargetVideoBinding.target_type == target_type)
    if target_id is not None:
        filters.append(TargetVideoBinding.target_id == target_id)
    if active_only:
        filters.append(TargetVideoBinding.is_active.is_(True))

    total = int(
        await session.scalar(select(func.count()).select_from(TargetVideoBinding).where(*filters))
        or 0
    )
    rows = list(
        (
            await session.scalars(
                select(TargetVideoBinding)
                .where(*filters)
                .order_by(TargetVideoBinding.bound_at.desc())
            )
        ).all()
    )
    return TargetVideoBindingListRead(
        items=[_binding_read(row) for row in rows],
        total=total,
    )
