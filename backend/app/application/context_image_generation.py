from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import image_models, media_generation, prompts
from app.application.authorization import authorize_project
from app.application.common import get_project_or_404, utcnow
from app.application.production_profiles import get_profile
from app.application.version_governance import enforce_current_unlocked, resolve_version_target
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.prompt_adapters import resolve_prompt_adapter
from app.domain.version_contract import content_digest
from app.infrastructure.asset_models import AssetMediaBinding
from app.infrastructure.database_models import Asset, MediaAsset
from app.infrastructure.media_generation_models import (
    MediaCandidateAdoption,
    MediaGenerationJob,
    MediaGenerationOutput,
    MediaProviderModel,
    MediaProviderUsage,
)
from app.infrastructure.production_governance_models import (
    Prompt,
    PromptReferenceSlot,
    PromptVersion,
)
from app.infrastructure.production_storyboard_models import Scene, Shot, Storyboard
from app.schemas.governance import PromptCreate, PromptReferenceInput, PromptVersionCreate
from app.schemas.media_generation import (
    CandidateAdoptionRole,
    ContextImageCapabilityRead,
    ContextImageGenerationJobCreate,
    ContextImageGenerationJobListRead,
    ContextImageGenerationJobRead,
    ContextImagePurpose,
    ContextImageReferenceRead,
    ContextImageReferenceUsage,
    ImageGenerationJobCreate,
    MediaCandidateAdoptionCreate,
    MediaCandidateAdoptionListRead,
    MediaCandidateAdoptionRead,
    MediaCandidateRejectCreate,
    MediaGenerationOutputRead,
    MediaProviderUsageRead,
)

ASSET_TYPE_PURPOSES: dict[str, frozenset[ContextImagePurpose]] = {
    "character": frozenset(
        {
            "CHARACTER_CONCEPT",
            "CHARACTER_TURNAROUND",
            "CHARACTER_EXPRESSION",
            "CHARACTER_COSTUME",
        }
    ),
    "scene": frozenset({"SCENE_CONCEPT", "SCENE_ATMOSPHERE", "SCENE_COMPOSITION"}),
    "prop": frozenset({"PROP_CONCEPT", "PROP_MATERIAL"}),
}

TARGET_TYPE_PURPOSES: dict[str, frozenset[ContextImagePurpose]] = {
    "ASSET": frozenset(
        {
            "CHARACTER_CONCEPT",
            "CHARACTER_TURNAROUND",
            "CHARACTER_EXPRESSION",
            "CHARACTER_COSTUME",
            "SCENE_CONCEPT",
            "SCENE_ATMOSPHERE",
            "SCENE_COMPOSITION",
            "PROP_CONCEPT",
            "PROP_MATERIAL",
        }
    ),
    "SCENE": frozenset({"SCENE_CONCEPT", "SCENE_ATMOSPHERE", "SCENE_COMPOSITION"}),
    "STORYBOARD": frozenset({"STORYBOARD_STILL"}),
    "SHOT": frozenset({"SHOT_FIRST_FRAME", "SHOT_LAST_FRAME"}),
}

ASSET_TYPE_ADOPTION_ROLES: dict[str, frozenset[CandidateAdoptionRole]] = {
    "character": frozenset(
        {
            "CHARACTER_CONCEPT",
            "CHARACTER_TURNAROUND",
            "CHARACTER_EXPRESSION",
            "CHARACTER_COSTUME",
        }
    ),
    "scene": frozenset({"SCENE_REFERENCE"}),
    "prop": frozenset({"PROP_REFERENCE"}),
}

TARGET_TYPE_ADOPTION_ROLES: dict[str, frozenset[CandidateAdoptionRole]] = {
    "ASSET": frozenset(
        {
            "CHARACTER_CONCEPT",
            "CHARACTER_TURNAROUND",
            "CHARACTER_EXPRESSION",
            "CHARACTER_COSTUME",
            "SCENE_REFERENCE",
            "PROP_REFERENCE",
        }
    ),
    "SCENE": frozenset({"SCENE_REFERENCE"}),
    "STORYBOARD": frozenset({"STORYBOARD_STILL"}),
    "SHOT": frozenset({"SHOT_FIRST_FRAME", "SHOT_LAST_FRAME"}),
}

PURPOSE_LABELS: dict[ContextImagePurpose, str] = {
    "CHARACTER_CONCEPT": "角色定妆图",
    "CHARACTER_TURNAROUND": "角色三视图",
    "CHARACTER_EXPRESSION": "角色表情参考",
    "CHARACTER_COSTUME": "角色服装/造型参考",
    "SCENE_CONCEPT": "场景概念图",
    "SCENE_ATMOSPHERE": "场景气氛图",
    "SCENE_COMPOSITION": "场景构图参考",
    "PROP_CONCEPT": "道具图",
    "PROP_MATERIAL": "道具材质与外观参考",
    "STORYBOARD_STILL": "分镜静帧",
    "SHOT_FIRST_FRAME": "镜头首帧",
    "SHOT_LAST_FRAME": "镜头尾帧",
}

REFERENCE_USAGE_LABELS: dict[ContextImageReferenceUsage, str] = {
    "CHARACTER": "人物参考",
    "STYLE": "画风参考",
    "SCENE": "场景参考",
    "COMPOSITION": "构图参考",
    "ACTION": "动作参考",
    "CAMERA": "镜头参考",
}

PRODUCTION_TYPE_ADAPTERS: dict[str, tuple[str, int, str]] = {
    "LIVE_ACTION": ("live-action-image-v1", 1, "IMAGE"),
    "ANIME_2D": ("anime-2d-image-v1", 1, "IMAGE"),
    "MOTION_COMIC": ("motion-comic-panel-v1", 1, "PANEL_IMAGE"),
}

LEDGER_UNAVAILABLE_CODE = "LEDGER_UNAVAILABLE"
LEDGER_UNAVAILABLE_NOTE = "费用账本未接入，不显示估算金额"
ESTIMATED_TIME_NOTE = "由 Provider 决定"


async def get_context_image_capability(
    session: AsyncSession,
    project_id: UUID,
    settings: Settings,
) -> ContextImageCapabilityRead:
    project = await get_project_or_404(session, project_id)
    catalog, default_model_id = await image_models.list_project_image_model_catalog(
        session, project, settings
    )
    return ContextImageCapabilityRead(
        models=catalog,
        total_models=len(catalog),
        default_model_id=default_model_id,
        cost_status=LEDGER_UNAVAILABLE_CODE,
        cost_note=LEDGER_UNAVAILABLE_NOTE,
        estimated_time_note=ESTIMATED_TIME_NOTE,
        supported_purposes=list(PURPOSE_LABELS.keys()),
        supported_reference_usages=list(REFERENCE_USAGE_LABELS.keys()),
    )


async def _load_stable_target(
    session: AsyncSession,
    project_id: UUID,
    target_type: str,
    target_id: UUID,
    *,
    lock: bool = False,
) -> tuple[str, UUID | None, str | None]:
    """Return (target_name, current_version_id, asset_type_or_none)."""
    if target_type == "ASSET":
        stmt = select(Asset).where(
            Asset.id == target_id,
            Asset.project_id == project_id,
            Asset.deleted_at.is_(None),
        )
        if lock:
            stmt = stmt.with_for_update()
        asset = await session.scalar(stmt)
        if asset is None:
            raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标资产不存在或不属于当前项目")
        return asset.name, asset.current_version_id, asset.asset_type
    if target_type == "SCENE":
        stmt = select(Scene).where(Scene.id == target_id, Scene.project_id == project_id)
        if lock:
            stmt = stmt.with_for_update()
        scene = await session.scalar(stmt)
        if scene is None:
            raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标场景不存在或不属于当前项目")
        return scene.name, scene.current_version_id, None
    if target_type == "STORYBOARD":
        stmt = select(Storyboard).where(
            Storyboard.id == target_id, Storyboard.project_id == project_id
        )
        if lock:
            stmt = stmt.with_for_update()
        storyboard = await session.scalar(stmt)
        if storyboard is None:
            raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标分镜不存在或不属于当前项目")
        return storyboard.name, storyboard.current_version_id, None
    if target_type == "SHOT":
        stmt = select(Shot).where(Shot.id == target_id, Shot.project_id == project_id)
        if lock:
            stmt = stmt.with_for_update()
        shot = await session.scalar(stmt)
        if shot is None:
            raise ApiError(404, "MEDIA_TARGET_SCOPE_DENIED", "目标镜头不存在或不属于当前项目")
        return shot.name, shot.current_version_id, None
    raise ApiError(422, "MEDIA_TARGET_TYPE_UNSUPPORTED", "不支持的目标对象类型")


async def _validate_target_and_current_version(
    session: AsyncSession,
    project_id: UUID,
    payload: ContextImageGenerationJobCreate,
) -> tuple[str, str, str]:
    allowed_purposes = TARGET_TYPE_PURPOSES.get(payload.target_type, frozenset())
    if payload.purpose not in allowed_purposes:
        raise ApiError(
            422,
            "CONTEXT_IMAGE_PURPOSE_MISMATCH",
            "生成用途与当前业务对象类型不匹配",
        )

    target_name, current_version_id, asset_type = await _load_stable_target(
        session, project_id, payload.target_type, payload.target_id
    )
    if payload.target_type == "ASSET" and asset_type is not None:
        asset_purposes = ASSET_TYPE_PURPOSES.get(asset_type, frozenset())
        if payload.purpose not in asset_purposes:
            raise ApiError(
                422,
                "CONTEXT_IMAGE_ASSET_PURPOSE_MISMATCH",
                f"{asset_type} 资产不支持 {payload.purpose} 生成用途",
            )

    if current_version_id is None:
        raise ApiError(
            409,
            "TARGET_CURRENT_VERSION_MISSING",
            "当前目标对象缺少可用当前版本，无法提交图片生成",
        )

    version_type = media_generation.TARGET_VERSION_TYPES[payload.target_type]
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
            "只能针对目标对象的当前版本提交图片生成",
        )
    await enforce_current_unlocked(
        session,
        project_id,
        media_generation.TARGET_VERSION_TYPES[payload.target_type],
        payload.target_version_id,
    )
    return target_name, target_content_digest, target_basis_digest


async def _validate_reference_media(
    session: AsyncSession,
    project_id: UUID,
    payload: ContextImageGenerationJobCreate,
) -> list[tuple[MediaAsset, ContextImageReferenceUsage]]:
    resolved: list[tuple[MediaAsset, ContextImageReferenceUsage]] = []
    for ref in payload.references:
        media = await session.scalar(
            select(MediaAsset).where(
                MediaAsset.id == ref.media_id,
                MediaAsset.project_id == project_id,
                MediaAsset.deleted_at.is_(None),
            )
        )
        if media is None:
            raise ApiError(
                404,
                "REFERENCE_MEDIA_SCOPE_DENIED",
                "参考素材不存在、已删除或不属于当前项目",
            )
        if media.status != "active":
            raise ApiError(
                409,
                "REFERENCE_MEDIA_UNAVAILABLE",
                "参考素材当前状态不可用于图片生成",
            )
        if media.media_kind != "image":
            raise ApiError(
                422,
                "REFERENCE_MEDIA_KIND_INVALID",
                "参考素材必须为可用图片类型",
            )
        resolved.append((media, ref.usage))
    return resolved


async def _reject_video_model(session: AsyncSession, model_id: UUID | None) -> None:
    if model_id is None:
        return
    row = await session.scalar(select(MediaProviderModel).where(MediaProviderModel.id == model_id))
    if row is not None and row.media_type != "IMAGE":
        raise ApiError(
            409,
            "MEDIA_MODEL_NOT_IMAGE",
            "对象上下文图片生成不允许调用视频或非图片模型",
        )


def _resolve_adapter_spec(production_type: str) -> tuple[str, int, str]:
    if production_type == "ANIME_3D":
        raise ApiError(409, "CAPABILITY_UNAVAILABLE", "3D 动漫真实图片生成能力尚未开放")
    spec = PRODUCTION_TYPE_ADAPTERS.get(production_type)
    if spec is None:
        raise ApiError(
            409,
            "CAPABILITY_UNAVAILABLE",
            f"当前项目制作类型（{production_type}）未配置图片 Prompt 适配器",
        )
    adapter_key, adapter_version, generation_purpose = spec
    try:
        resolve_prompt_adapter(adapter_key, adapter_version, production_type, generation_purpose)
    except ValueError as exc:
        code = str(exc)
        raise ApiError(409 if code == "CAPABILITY_UNAVAILABLE" else 422, code, code) from exc
    return adapter_key, adapter_version, generation_purpose


def _compose_instruction(
    payload: ContextImageGenerationJobCreate,
    target_name: str,
    resolved_refs: list[tuple[MediaAsset, ContextImageReferenceUsage]],
) -> str:
    purpose_label = PURPOSE_LABELS[payload.purpose]
    lines = [
        f"【生成用途】{purpose_label}（目标：{target_name}）",
        f"【质量档位】{payload.quality}",
        f"【生成目标】{payload.goal}",
    ]
    if resolved_refs:
        ref_summary = "；".join(
            f"{REFERENCE_USAGE_LABELS[usage]}:{media.display_name}"
            for media, usage in resolved_refs
        )
        lines.append(f"【参考素材】{ref_summary}")
    return "\n".join(lines)


def _adoption_read(row: MediaCandidateAdoption) -> MediaCandidateAdoptionRead:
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
        idempotency_key=row.idempotency_key,
        note=row.note,
        acted_by=row.acted_by,
        acted_at=row.acted_at,
        content_url=f"/api/v1/media/{row.media_id}/content",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _load_job_references(
    session: AsyncSession,
    project_id: UUID,
    prompt_version_ids: list[UUID],
) -> dict[UUID, list[ContextImageReferenceRead]]:
    if not prompt_version_ids:
        return {}
    rows = list(
        (
            await session.scalars(
                select(PromptReferenceSlot)
                .where(
                    PromptReferenceSlot.project_id == project_id,
                    PromptReferenceSlot.prompt_version_id.in_(prompt_version_ids),
                    PromptReferenceSlot.source_type == "MEDIA",
                )
                .order_by(PromptReferenceSlot.ordinal.asc())
            )
        ).all()
    )
    media_ids = list({row.source_id for row in rows})
    media_map: dict[UUID, MediaAsset] = {}
    if media_ids:
        media_rows = list(
            (
                await session.scalars(
                    select(MediaAsset).where(
                        MediaAsset.project_id == project_id,
                        MediaAsset.id.in_(media_ids),
                    )
                )
            ).all()
        )
        media_map = {item.id: item for item in media_rows}

    grouped: dict[UUID, list[ContextImageReferenceRead]] = {}
    for row in rows:
        media = media_map.get(row.source_id)
        grouped.setdefault(row.prompt_version_id, []).append(
            ContextImageReferenceRead(
                slot_key=row.slot_key,
                media_id=row.source_id,
                usage=row.role,  # type: ignore[arg-type]
                display_name=media.display_name if media else None,
                ordinal=row.ordinal,
                source_content_digest=row.source_content_digest,
            )
        )
    return grouped


async def _load_job_outputs_usage_adoptions(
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
    adoptions_by_job: dict[UUID, list[MediaCandidateAdoptionRead]] = {}
    for row in adoption_rows:
        adoptions_by_job.setdefault(row.job_id, []).append(_adoption_read(row))

    return outputs_by_job, usage_by_job, adoptions_by_job


async def _validate_adoption_role(
    session: AsyncSession,
    project_id: UUID,
    job: MediaGenerationJob,
    adoption_role: CandidateAdoptionRole,
    *,
    lock_target: bool,
) -> UUID | None:
    allowed_roles = TARGET_TYPE_ADOPTION_ROLES.get(job.target_type, frozenset())
    if adoption_role not in allowed_roles:
        raise ApiError(
            422,
            "ADOPTION_ROLE_MISMATCH",
            "候选用途与目标业务对象类型不匹配",
        )

    _, current_version_id, asset_type = await _load_stable_target(
        session,
        project_id,
        job.target_type,
        job.target_id,
        lock=lock_target,
    )
    if job.target_type == "ASSET" and asset_type is not None:
        asset_roles = ASSET_TYPE_ADOPTION_ROLES.get(asset_type, frozenset())
        if adoption_role not in asset_roles:
            raise ApiError(
                422,
                "ADOPTION_ASSET_ROLE_MISMATCH",
                f"{asset_type} 资产不支持候选用途 {adoption_role}",
            )
    return current_version_id


def _to_context_job_read(
    job: MediaGenerationJob,
    references: list[ContextImageReferenceRead],
    outputs: list[MediaGenerationOutputRead] | None = None,
    usage: list[MediaProviderUsageRead] | None = None,
    adoptions: list[MediaCandidateAdoptionRead] | None = None,
    prompt_instruction: str | None = None,
) -> ContextImageGenerationJobRead:
    snapshot = job.capability_snapshot if isinstance(job.capability_snapshot, dict) else {}
    return ContextImageGenerationJobRead(
        id=job.id,
        project_id=job.project_id,
        production_task_id=job.production_task_id,
        prompt_id=job.prompt_id,
        prompt_version_id=job.prompt_version_id,
        target_type=job.target_type,
        target_id=job.target_id,
        target_version_id=job.target_version_id,
        purpose=str(snapshot.get("context_purpose") or ""),
        quality=str(snapshot.get("quality_tier") or "STANDARD"),
        goal=str(snapshot.get("context_goal") or prompt_instruction or ""),
        provider_key=job.provider_key,
        provider_model_id=job.provider_model_id,
        model_key=job.model_key,
        display_name=str(snapshot.get("display_name") or job.model_key),
        capability_snapshot=snapshot,
        requested_size=job.requested_size,
        width=job.width,
        height=job.height,
        seed=job.seed,
        image_count=job.image_count,
        idempotency_key=job.idempotency_key,
        request_digest=job.request_digest,
        status=job.status,
        provider_request_id=job.provider_request_id,
        cost_status=str(snapshot.get("cost_status") or LEDGER_UNAVAILABLE_CODE),
        estimated_time_note=str(snapshot.get("estimated_time_note") or ESTIMATED_TIME_NOTE),
        error_class=job.error_class,
        error_code=job.error_code,
        error_summary=job.error_summary,
        requested_by=job.requested_by,
        submitted_at=job.submitted_at,
        completed_at=job.completed_at,
        references=references,
        outputs=outputs or [],
        usage=usage or [],
        adoptions=adoptions or [],
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


async def create_context_image_job(
    session: AsyncSession,
    project_id: UUID,
    payload: ContextImageGenerationJobCreate,
    *,
    idempotency_key: str,
    settings: Settings,
    actor_ref: str,
) -> tuple[ContextImageGenerationJobRead, bool]:
    project = await get_project_or_404(session, project_id)
    await authorize_project(session, project_id, minimum_role="EDITOR")

    await _reject_video_model(session, payload.model_id)
    model, _ = await image_models.resolve_project_image_model(
        session, project, settings, payload.model_id
    )
    if not settings.provider_configured(model.provider_key):
        raise ApiError(
            503,
            "MEDIA_PROVIDER_NOT_CONFIGURED",
            f"{model.provider_key} 图片 Provider 未配置；真实生成未启动",
            {"status": "BLOCKED_PROVIDER_CREDENTIALS"},
        )
    image_models.validate_model_request(
        model,
        width=payload.width,
        height=payload.height,
        output_format=payload.output_format,
    )

    (
        target_name,
        target_content_digest,
        target_basis_digest,
    ) = await _validate_target_and_current_version(session, project.id, payload)
    resolved_refs = await _validate_reference_media(session, project.id, payload)
    profile = await get_profile(session, project.id)
    adapter_key, adapter_version, generation_purpose = _resolve_adapter_spec(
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
            "goal": payload.goal,
            "negative_prompt": payload.negative_prompt,
            "width": payload.width,
            "height": payload.height,
            "count": payload.count,
            "quality": payload.quality,
            "output_format": payload.output_format,
            "model_id": str(model.id),
            "seed": payload.seed,
            "references": [
                {"media_id": str(media.id), "usage": usage, "sha256": media.sha256}
                for media, usage in resolved_refs
            ],
        }
    )

    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"context-image:{project.id}:{idempotency_key}"},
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
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同上下文图片请求")
        refs_by_pv = await _load_job_references(session, project.id, [existing.prompt_version_id])
        outs, usages, adoptions = await _load_job_outputs_usage_adoptions(
            session, project.id, [existing.id]
        )
        return (
            _to_context_job_read(
                existing,
                refs_by_pv.get(existing.prompt_version_id, []),
                outs.get(existing.id, []),
                usages.get(existing.id, []),
                adoptions.get(existing.id, []),
            ),
            False,
        )

    prompt_purpose = f"CONTEXT_IMAGE:{payload.purpose}"
    instruction = _compose_instruction(payload, target_name, resolved_refs)
    prompt_references = [
        PromptReferenceInput(
            slot_key=f"ref_{idx}_{usage.lower()}",
            role=usage,
            source_type="MEDIA",
            source_id=media.id,
            source_version_id=media.id,
            required=True,
            ordinal=idx,
        )
        for idx, (media, usage) in enumerate(resolved_refs)
    ]

    # Guard concurrent first-time Prompt creation for the same target.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {
            "lock_key": (
                f"context-image-prompt:{project.id}:{prompt_purpose}:"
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
                references=prompt_references,
            ),
        )

        job, created = await media_generation.create_image_job(
            session,
            project.id,
            ImageGenerationJobCreate(
                prompt_version_id=prompt_version.id,
                target_type=payload.target_type,
                target_id=payload.target_id,
                target_version_id=payload.target_version_id,
                model_id=model.id,
                width=payload.width,
                height=payload.height,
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
                "quality_tier": payload.quality,
                "reference_count": len(resolved_refs),
                "context_request_digest": context_request_digest,
                "cost_status": LEDGER_UNAVAILABLE_CODE,
                "estimated_time_note": ESTIMATED_TIME_NOTE,
            },
        )

    refs_by_pv = await _load_job_references(session, project.id, [job.prompt_version_id])
    return (
        _to_context_job_read(
            job,
            refs_by_pv.get(job.prompt_version_id, []),
            [],
            [],
            [],
            instruction,
        ),
        created,
    )


async def get_context_image_job(
    session: AsyncSession,
    project_id: UUID,
    job_id: UUID,
) -> ContextImageGenerationJobRead:
    await get_project_or_404(session, project_id)
    job = await session.scalar(
        select(MediaGenerationJob).where(
            MediaGenerationJob.id == job_id,
            MediaGenerationJob.project_id == project_id,
            MediaGenerationJob.media_type == "IMAGE",
        )
    )
    if job is None:
        raise ApiError(404, "MEDIA_JOB_NOT_FOUND", "图片生成任务不存在或不属于当前项目")
    refs_by_pv = await _load_job_references(session, project_id, [job.prompt_version_id])
    outs, usages, adoptions = await _load_job_outputs_usage_adoptions(session, project_id, [job.id])
    instruction = await session.scalar(
        select(PromptVersion.instruction).where(
            PromptVersion.project_id == project_id,
            PromptVersion.id == job.prompt_version_id,
        )
    )
    return _to_context_job_read(
        job,
        refs_by_pv.get(job.prompt_version_id, []),
        outs.get(job.id, []),
        usages.get(job.id, []),
        adoptions.get(job.id, []),
        instruction,
    )


async def list_context_image_jobs(
    session: AsyncSession,
    project_id: UUID,
    *,
    target_type: str | None = None,
    target_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ContextImageGenerationJobListRead:
    await get_project_or_404(session, project_id)
    filters = [
        MediaGenerationJob.project_id == project_id,
        MediaGenerationJob.media_type == "IMAGE",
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
    refs_by_pv = await _load_job_references(session, project_id, pv_ids)
    outs_by_job, usages_by_job, adoptions_by_job = await _load_job_outputs_usage_adoptions(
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

    return ContextImageGenerationJobListRead(
        items=[
            _to_context_job_read(
                row,
                refs_by_pv.get(row.prompt_version_id, []),
                outs_by_job.get(row.id, []),
                usages_by_job.get(row.id, []),
                adoptions_by_job.get(row.id, []),
                instructions_by_pv.get(row.prompt_version_id),
            )
            for row in rows
        ],
        total=total,
    )


async def adopt_candidate_output(
    session: AsyncSession,
    project_id: UUID,
    job_id: UUID,
    output_id: UUID,
    payload: MediaCandidateAdoptionCreate,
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
            MediaGenerationJob.media_type == "IMAGE",
        )
    )
    if job is None:
        raise ApiError(404, "MEDIA_JOB_NOT_FOUND", "图片生成任务不存在或不属于当前项目")
    if job.status != "SUCCEEDED":
        raise ApiError(
            409,
            "CANDIDATE_JOB_NOT_REAL_SUCCEEDED",
            "只有真实图片 Provider 执行成功（SUCCEEDED）的候选结果才能采用为正式业务图片",
        )

    output = await session.scalar(
        select(MediaGenerationOutput).where(
            MediaGenerationOutput.id == output_id,
            MediaGenerationOutput.job_id == job.id,
            MediaGenerationOutput.project_id == project.id,
            MediaGenerationOutput.media_type == "IMAGE",
        )
    )
    if output is None:
        raise ApiError(404, "MEDIA_OUTPUT_NOT_FOUND", "候选图片输出不存在或不属于当前任务")

    # Lock target row to prevent concurrent adoption/version race conditions.
    current_version_id = await _validate_adoption_role(
        session,
        project.id,
        job,
        payload.adoption_role,
        lock_target=True,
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

    # Never overwrite a locked approved version!
    version_type = media_generation.TARGET_VERSION_TYPES[job.target_type]
    await enforce_current_unlocked(session, project.id, version_type, current_version_id)

    req_digest = content_digest(
        {
            "action": "ADOPT",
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
        {"lock_key": f"candidate-adopt:{project.id}:{idempotency_key}"},
    )
    existing_by_key = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.idempotency_key == idempotency_key,
        )
    )
    if existing_by_key is not None:
        if existing_by_key.request_digest != req_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同的候选采用请求")
        return _adoption_read(existing_by_key), False

    existing_by_role = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.output_id == output.id,
            MediaCandidateAdoption.adoption_role == payload.adoption_role,
        )
    )
    if existing_by_role is not None:
        if existing_by_role.status == "REJECTED":
            raise ApiError(409, "CANDIDATE_ALREADY_REJECTED", "该候选图在该用途下已放弃")
        return _adoption_read(existing_by_role), False

    async with session.begin_nested():
        binding_id: UUID | None = None
        if job.target_type == "ASSET":
            binding_role = payload.adoption_role.lower()
            existing_binding = await session.scalar(
                select(AssetMediaBinding).where(
                    AssetMediaBinding.project_id == project.id,
                    AssetMediaBinding.asset_version_id == current_version_id,
                    AssetMediaBinding.media_id == output.media_id,
                    AssetMediaBinding.role == binding_role,
                )
            )
            if existing_binding is not None:
                binding_id = existing_binding.id
            else:
                next_ordinal = (
                    int(
                        await session.scalar(
                            select(func.coalesce(func.max(AssetMediaBinding.ordinal), -1)).where(
                                AssetMediaBinding.asset_version_id == current_version_id
                            )
                        )
                        or -1
                    )
                    + 1
                )
                binding = AssetMediaBinding(
                    id=uuid4(),
                    organization_id=project.organization_id,
                    project_id=project.id,
                    asset_version_id=current_version_id,
                    asset_variant_version_id=None,
                    media_id=output.media_id,
                    role=binding_role,
                    ordinal=next_ordinal,
                )
                session.add(binding)
                await session.flush()
                binding_id = binding.id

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
            asset_media_binding_id=binding_id,
            idempotency_key=idempotency_key,
            request_digest=req_digest,
            note=payload.note,
            acted_by=actor_ref[:120],
            acted_at=utcnow(),
        )
        session.add(adoption)
        await session.flush()

    return _adoption_read(adoption), True


async def reject_candidate_output(
    session: AsyncSession,
    project_id: UUID,
    job_id: UUID,
    output_id: UUID,
    payload: MediaCandidateRejectCreate,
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
            MediaGenerationJob.media_type == "IMAGE",
        )
    )
    if job is None:
        raise ApiError(404, "MEDIA_JOB_NOT_FOUND", "图片生成任务不存在或不属于当前项目")

    output = await session.scalar(
        select(MediaGenerationOutput).where(
            MediaGenerationOutput.id == output_id,
            MediaGenerationOutput.job_id == job.id,
            MediaGenerationOutput.project_id == project.id,
            MediaGenerationOutput.media_type == "IMAGE",
        )
    )
    if output is None:
        raise ApiError(404, "MEDIA_OUTPUT_NOT_FOUND", "候选图片输出不存在或不属于当前任务")

    await _validate_adoption_role(
        session,
        project.id,
        job,
        payload.adoption_role,
        lock_target=False,
    )

    req_digest = content_digest(
        {
            "action": "REJECT",
            "project_id": str(project.id),
            "job_id": str(job.id),
            "output_id": str(output.id),
            "adoption_role": payload.adoption_role,
            "reason": payload.reason,
        }
    )

    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"candidate-reject:{project.id}:{idempotency_key}"},
    )
    existing_by_key = await session.scalar(
        select(MediaCandidateAdoption).where(
            MediaCandidateAdoption.project_id == project.id,
            MediaCandidateAdoption.idempotency_key == idempotency_key,
        )
    )
    if existing_by_key is not None:
        if existing_by_key.request_digest != req_digest:
            raise ApiError(409, "IDEMPOTENCY_KEY_REUSED", "同一幂等键不能用于不同的候选放弃请求")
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
            raise ApiError(409, "CANDIDATE_ALREADY_ADOPTED", "已采用的候选图不能直接放弃")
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


async def list_candidate_adoptions(
    session: AsyncSession,
    project_id: UUID,
    *,
    target_type: str | None = None,
    target_id: UUID | None = None,
    job_id: UUID | None = None,
    status_filter: str | None = None,
) -> MediaCandidateAdoptionListRead:
    await get_project_or_404(session, project_id)
    filters = [MediaCandidateAdoption.project_id == project_id]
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
    return MediaCandidateAdoptionListRead(
        items=[_adoption_read(row) for row in rows],
        total=total,
    )
