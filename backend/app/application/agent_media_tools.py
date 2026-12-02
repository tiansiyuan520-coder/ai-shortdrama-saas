from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.application import (
    canvas_generation,
    context_image_generation,
    context_video_generation,
    image_models,
    video_generation,
    video_models,
)
from app.application.common import get_project_or_404
from app.application.production_profiles import get_profile
from app.application.version_governance import enforce_current_unlocked
from app.schemas.media_generation import (
    ContextImageGenerationJobCreate,
    ContextImagePurpose,
    ContextImageQuality,
    ContextImageReferenceInput,
    ContextVideoGenerationJobCreate,
    ContextVideoPurpose,
    VideoGenerationMode,
)

if TYPE_CHECKING:
    from app.application.agent_tools import RegisteredTool, ToolContext
    from app.core.config import Settings


class CanvasMediaPlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    node_id: UUID
    media_type: Literal["IMAGE", "VIDEO"]


class CanvasImageRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    node_id: UUID
    purpose: ContextImagePurpose | None = None
    goal: str = Field(min_length=1, max_length=10_000)
    negative_prompt: str = Field(default="", max_length=4_000)
    width: int = Field(default=2048, ge=64, le=8192)
    height: int = Field(default=2048, ge=64, le=8192)
    quality: ContextImageQuality = "STANDARD"
    output_format: Literal["png", "jpeg", "webp"] = "png"
    model_id: UUID | None = None
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    references: list[ContextImageReferenceInput] = Field(default_factory=list, max_length=8)


class CanvasVideoRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow_id: UUID
    node_id: UUID
    purpose: ContextVideoPurpose | None = None
    generation_mode: VideoGenerationMode = "TEXT_TO_VIDEO"
    goal: str = Field(min_length=1, max_length=10_000)
    negative_prompt: str = Field(default="", max_length=4_000)
    first_frame_media_id: UUID | None = None
    last_frame_media_id: UUID | None = None
    width: int = Field(default=960, ge=64, le=8192)
    height: int = Field(default=540, ge=64, le=8192)
    duration_seconds: int = Field(default=5, ge=1, le=30)
    fps: int = Field(default=30, ge=12, le=60)
    audio_enabled: bool = True
    video_count: int = Field(default=1, ge=1, le=4)
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    output_format: Literal["mp4", "webm"] = "mp4"
    model_id: UUID | None = None


def _default_image_purpose(target_type: str, ref_kind: str) -> ContextImagePurpose:
    if target_type == "SHOT":
        return "SHOT_FIRST_FRAME"
    if target_type == "STORYBOARD":
        return "STORYBOARD_STILL"
    if target_type == "SCENE" or ref_kind == "scene":
        return "SCENE_CONCEPT"
    if ref_kind == "prop":
        return "PROP_CONCEPT"
    return "CHARACTER_CONCEPT"


def _default_video_purpose(target_type: str) -> ContextVideoPurpose:
    return "STORYBOARD_VIDEO_PREVIEW" if target_type == "STORYBOARD" else "SHOT_VIDEO_CLIP"


async def _resolve_source(
    ctx: ToolContext,
    workflow_id: UUID,
    node_id: UUID,
) -> dict[str, Any]:
    return await canvas_generation.resolve_generation_source(
        ctx.session,
        ctx.project_id,
        workflow_id,
        node_id,
    )


def _public_model(model: Any) -> dict[str, Any]:
    return {
        "id": str(model.id),
        "provider_key": model.provider_key,
        "model_key": getattr(
            model,
            "model_key",
            getattr(model, "provider_model_key", ""),
        ),
        "display_name": model.display_name,
        "verification_status": model.verification_status,
        "capability_snapshot": model.capability_snapshot,
        "pricing_status": model.pricing_status,
        "enabled": getattr(model, "enabled", True),
        "project_enabled": getattr(model, "project_enabled", True),
        "provider_configured": getattr(
            model,
            "provider_configured",
            getattr(model, "simulation_only", False),
        ),
        "available": getattr(model, "available", True),
        "unavailable_reason": getattr(model, "unavailable_reason", None),
        "simulation_only": getattr(
            model,
            "simulation_only",
            model.provider_key == "simulated_video",
        ),
    }


async def _build_image_plan(
    ctx: ToolContext,
    workflow_id: UUID,
    node_id: UUID,
) -> tuple[dict[str, Any], ContextImageGenerationJobCreate | None]:
    source = await _resolve_source(ctx, workflow_id, node_id)
    projection = source["projection"]
    purpose = _default_image_purpose(projection.target_type, source["ref_kind"])
    capability = await context_image_generation.get_context_image_capability(
        ctx.session,
        ctx.project_id,
        ctx.settings,
    )
    plan = {
        "media_type": "IMAGE",
        "supported": bool(capability.default_model_id),
        "source": {
            "node_id": str(node_id),
            "workflow_id": str(workflow_id),
            "target_type": projection.target_type,
            "target_id": str(projection.target_id),
            "version_id": str(projection.version_id),
            "name": projection.name,
            "version_label": projection.version_label,
            "ref_kind": source["ref_kind"],
        },
        "default_purpose": purpose,
        "supported_purposes": capability.supported_purposes,
        "supported_reference_usages": capability.supported_reference_usages,
        "default_model_id": (
            str(capability.default_model_id) if capability.default_model_id else None
        ),
        "models": [_public_model(model) for model in capability.models],
        "cost_status": capability.cost_status,
        "cost_note": capability.cost_note,
        "estimated_time_note": capability.estimated_time_note,
        "parameters": {
            "count": 1,
            "quality": list(ContextImageQuality.__args__),
            "output_format": ["png", "jpeg", "webp"],
            "seed": {"required": False, "min": 0, "max": 2_147_483_647},
        },
        "side_effects": "NONE_READ_ONLY",
    }
    if not capability.default_model_id:
        return plan, None
    payload = ContextImageGenerationJobCreate(
        target_type=projection.target_type,
        target_id=projection.target_id,
        target_version_id=projection.version_id,
        purpose=purpose,
        goal="生成计划预检",
        count=1,
    )
    return plan, payload


async def _build_video_plan(
    ctx: ToolContext,
    workflow_id: UUID,
    node_id: UUID,
) -> tuple[dict[str, Any], ContextVideoGenerationJobCreate | None]:
    source = await _resolve_source(ctx, workflow_id, node_id)
    projection = source["projection"]
    if projection.target_type not in {"SHOT", "STORYBOARD"}:
        from app.application.agent_tools import ToolExecutionError

        raise ToolExecutionError(
            "CANVAS_VIDEO_TARGET_UNSUPPORTED",
            "当前画布对象不支持视频生成；仅镜头和分镜可作为视频目标",
        )
    purpose = _default_video_purpose(projection.target_type)
    capability = await context_video_generation.get_context_video_capability(
        ctx.session,
        ctx.project_id,
        ctx.settings,
    )
    plan = {
        "media_type": "VIDEO",
        "supported": bool(capability.default_model_id),
        "source": {
            "node_id": str(node_id),
            "workflow_id": str(workflow_id),
            "target_type": projection.target_type,
            "target_id": str(projection.target_id),
            "version_id": str(projection.version_id),
            "name": projection.name,
            "version_label": projection.version_label,
            "ref_kind": source["ref_kind"],
        },
        "default_purpose": purpose,
        "supported_purposes": capability.supported_purposes,
        "supported_generation_modes": capability.supported_generation_modes,
        "default_model_id": (
            str(capability.default_model_id) if capability.default_model_id else None
        ),
        "models": [_public_model(model) for model in capability.models],
        "simulation_enabled": capability.simulation_enabled,
        "production_blocked": capability.production_blocked,
        "external_video_provider_calls_allowed": (capability.external_video_provider_calls_allowed),
        "cost_status": capability.cost_status,
        "cost_note": capability.cost_note,
        "estimated_time_note": capability.estimated_time_note,
        "parameters": {
            "duration_seconds": {"min": 1, "max": 30},
            "fps": {"min": 12, "max": 60},
            "video_count": {"min": 1, "max": 4},
            "audio_enabled": [True, False],
            "seed": {"required": False, "min": 0, "max": 2_147_483_647},
            "output_format": ["mp4", "webm"],
        },
        "side_effects": "NONE_READ_ONLY",
    }
    if not capability.default_model_id:
        return plan, None
    payload = ContextVideoGenerationJobCreate(
        target_type=projection.target_type,
        target_id=projection.target_id,
        target_version_id=projection.version_id,
        purpose=purpose,
        goal="生成计划预检",
        video_count=1,
    )
    return plan, payload


async def _canvas_media_plan(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    payload = CanvasMediaPlanInput.model_validate(raw)
    if payload.media_type == "IMAGE":
        plan, _ = await _build_image_plan(ctx, payload.workflow_id, payload.node_id)
    else:
        plan, _ = await _build_video_plan(ctx, payload.workflow_id, payload.node_id)
    return plan


async def _preflight_image(
    ctx: ToolContext,
    payload: CanvasImageRequestInput,
) -> tuple[
    ContextImageGenerationJobCreate,
    Any,
    dict[str, Any],
]:
    from app.application.agent_tools import ToolExecutionError

    source = await _resolve_source(ctx, payload.workflow_id, payload.node_id)
    projection = source["projection"]
    purpose = payload.purpose or _default_image_purpose(
        projection.target_type,
        source["ref_kind"],
    )
    request = ContextImageGenerationJobCreate(
        target_type=projection.target_type,
        target_id=projection.target_id,
        target_version_id=projection.version_id,
        purpose=purpose,
        goal=payload.goal,
        negative_prompt=payload.negative_prompt,
        width=payload.width,
        height=payload.height,
        count=1,
        quality=payload.quality,
        output_format=payload.output_format,
        model_id=payload.model_id,
        seed=payload.seed,
        references=payload.references,
    )
    try:
        project = await get_project_or_404(ctx.session, ctx.project_id)
        await context_image_generation._reject_video_model(ctx.session, request.model_id)
        model, _ = await image_models.resolve_project_image_model(
            ctx.session,
            project,
            ctx.settings,
            request.model_id,
        )
        if not ctx.settings.provider_configured(model.provider_key):
            raise ToolExecutionError(
                "MEDIA_PROVIDER_NOT_CONFIGURED",
                f"{model.provider_key} 图片 Provider 未配置，生成入口保持关闭",
            )
        image_models.validate_model_request(
            model,
            width=request.width,
            height=request.height,
            output_format=request.output_format,
        )
        await context_image_generation._validate_target_and_current_version(
            ctx.session,
            project.id,
            request,
        )
        await enforce_current_unlocked(
            ctx.session,
            project.id,
            context_image_generation.media_generation.TARGET_VERSION_TYPES[request.target_type],
            request.target_version_id,
        )
        await context_image_generation._validate_reference_media(
            ctx.session,
            project.id,
            request,
        )
        profile = await get_profile(ctx.session, project.id)
        context_image_generation._resolve_adapter_spec(profile.production_type)
    except ToolExecutionError:
        raise
    except Exception as exc:
        from app.core.errors import ApiError

        if isinstance(exc, ApiError):
            raise ToolExecutionError(exc.code, exc.message) from exc
        raise
    plan, _ = await _build_image_plan(ctx, payload.workflow_id, payload.node_id)
    return (
        request,
        model,
        {
            **plan,
            "selected_model": _public_model(model),
            "purpose": purpose,
        },
    )


async def _preflight_video(
    ctx: ToolContext,
    payload: CanvasVideoRequestInput,
) -> tuple[
    ContextVideoGenerationJobCreate,
    Any,
    dict[str, Any],
]:
    from app.application.agent_tools import ToolExecutionError
    from app.core.errors import ApiError

    source = await _resolve_source(ctx, payload.workflow_id, payload.node_id)
    projection = source["projection"]
    if projection.target_type not in {"SHOT", "STORYBOARD"}:
        raise ToolExecutionError(
            "CANVAS_VIDEO_TARGET_UNSUPPORTED",
            "当前画布对象不支持视频生成；仅镜头和分镜可作为视频目标",
        )
    purpose = payload.purpose or _default_video_purpose(projection.target_type)
    request = ContextVideoGenerationJobCreate(
        target_type=projection.target_type,
        target_id=projection.target_id,
        target_version_id=projection.version_id,
        purpose=purpose,
        generation_mode=payload.generation_mode,
        goal=payload.goal,
        negative_prompt=payload.negative_prompt,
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
        model_id=payload.model_id,
    )
    try:
        project = await get_project_or_404(ctx.session, ctx.project_id)
        await context_video_generation._reject_non_video_model(
            ctx.session,
            request.model_id,
        )
        model, _ = await video_models.resolve_project_video_model(
            ctx.session,
            project,
            ctx.settings,
            request.model_id,
        )
        video_models.validate_video_request(
            model,
            generation_mode=request.generation_mode,
            width=request.width,
            height=request.height,
            duration_seconds=request.duration_seconds,
            fps=request.fps,
            audio_enabled=request.audio_enabled,
            video_count=request.video_count,
            seed=request.seed,
            output_format=request.output_format,
        )
        await context_video_generation._validate_target_and_current_version(
            ctx.session,
            project.id,
            request,
        )
        await enforce_current_unlocked(
            ctx.session,
            project.id,
            video_generation.TARGET_VERSION_TYPES[request.target_type],
            request.target_version_id,
        )
        profile = await get_profile(ctx.session, project.id)
        context_video_generation._resolve_video_adapter_spec(profile.production_type)
    except ToolExecutionError:
        raise
    except ApiError as exc:
        raise ToolExecutionError(exc.code, exc.message) from exc
    plan, _ = await _build_video_plan(ctx, payload.workflow_id, payload.node_id)
    return (
        request,
        model,
        {
            **plan,
            "selected_model": _public_model(model),
            "purpose": purpose,
        },
    )


def _approval_text_image(
    payload: CanvasImageRequestInput,
    preflight: dict[str, Any],
) -> str:
    model = preflight["selected_model"]
    refs = len(payload.references)
    return (
        f"将创建真实图片生成任务：源对象「{preflight['source']['name']}」"
        f" {preflight['source']['version_label']}；"
        f"模型 {model['display_name']}（{model['provider_key']}）；"
        f"用途 {preflight['purpose']}；尺寸 {payload.width}×{payload.height}；"
        f"质量 {payload.quality}；格式 {payload.output_format.upper()}；"
        f"数量 1；参考素材 {refs} 个；Seed "
        f"{payload.seed if payload.seed is not None else '自动'}；"
        f"费用状态 {preflight['cost_status']}；"
        "批准后才会创建 ProductionTask/MediaGenerationJob，生成不会修改正式或锁定版本。"
    )


def _approval_text_video(
    payload: CanvasVideoRequestInput,
    preflight: dict[str, Any],
) -> str:
    model = preflight["selected_model"]
    simulation = "；SIMULATED，不调用真实视频 Provider，不计费" if model["simulation_only"] else ""
    return (
        f"将创建视频生成任务：源对象「{preflight['source']['name']}」"
        f" {preflight['source']['version_label']}；"
        f"模型 {model['display_name']}（{model['provider_key']}）{simulation}；"
        f"模式 {payload.generation_mode}；尺寸 {payload.width}×{payload.height}；"
        f"时长 {payload.duration_seconds}s；FPS {payload.fps}；"
        f"音轨 {'开启' if payload.audio_enabled else '关闭'}；"
        f"格式 {payload.output_format.upper()}；数量 {payload.video_count}；Seed "
        f"{payload.seed if payload.seed is not None else '自动'}；"
        f"费用状态 {preflight['cost_status']}；"
        "批准后才会创建 ProductionTask/MediaGenerationJob，生成不会修改正式或锁定版本。"
    )


async def _approval_summary_image(ctx: ToolContext, raw: BaseModel) -> str:
    payload = CanvasImageRequestInput.model_validate(raw)
    _, _, preflight = await _preflight_image(ctx, payload)
    return _approval_text_image(payload, preflight)


async def _approval_summary_video(ctx: ToolContext, raw: BaseModel) -> str:
    payload = CanvasVideoRequestInput.model_validate(raw)
    _, _, preflight = await _preflight_video(ctx, payload)
    return _approval_text_video(payload, preflight)


async def _request_image(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_canvas_tools import _effective_idempotency_key
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasImageRequestInput.model_validate(raw)
    request, _, preflight = await _preflight_image(ctx, payload)
    idempotency_key = _effective_idempotency_key(
        ctx,
        None,
        "agent-canvas-image",
        (f"{payload.workflow_id}:{payload.node_id}:{request.model_dump_json()}:{ctx.run_id}"),
    )
    job, created = await context_image_generation.create_context_image_job(
        ctx.session,
        ctx.project_id,
        request,
        idempotency_key=idempotency_key,
        settings=ctx.settings,
        actor_ref=ctx.user_ref,
    )
    synced = await canvas_generation.sync_generation_references(
        ctx.session,
        ctx.project_id,
        payload.workflow_id,
        payload.node_id,
        [job.id],
        idempotency_key=idempotency_key,
    )
    task_item = next((item for item in synced.items if item.reference_kind == "task"), None)
    if task_item is None:
        raise ToolExecutionError("CANVAS_GENERATION_REFERENCE_FAILED", "任务引用节点未写入画布")
    model = preflight["selected_model"]
    content = {
        "job_id": str(job.id),
        "task_id": str(job.production_task_id),
        "status": job.status,
        "cost_status": job.cost_status,
        "simulation_only": False,
        "provider_key": job.provider_key,
        "model_key": job.model_key,
        "model_display_name": model["display_name"],
        "workflow_id": str(payload.workflow_id),
        "workflow_revision": synced.workflow_revision,
        "canvas_node_id": str(task_item.node_id),
        "business_route": f"/projects/{ctx.project_id}/tasks?taskId={job.production_task_id}",
        "candidate_route": (
            f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}"
            f"?focusNodeId={task_item.node_id}"
        ),
        "idempotent_replay": not created,
        "_business_links": [
            {
                "target_type": "PRODUCTION_TASK",
                "target_id": str(job.production_task_id),
                "action": "CREATED",
                "label": f"图片生成任务 · {preflight['source']['name']}",
                "route": f"/projects/{ctx.project_id}/tasks?taskId={job.production_task_id}",
            },
            {
                "target_type": "CANVAS_NODE",
                "target_id": str(task_item.node_id),
                "action": "CREATED",
                "label": task_item.name,
                "route": (
                    f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}"
                    f"?focusNodeId={task_item.node_id}"
                ),
            },
        ],
    }
    return content


async def _request_video(ctx: ToolContext, raw: BaseModel) -> dict[str, Any]:
    from app.application.agent_canvas_tools import _effective_idempotency_key
    from app.application.agent_tools import ToolExecutionError

    payload = CanvasVideoRequestInput.model_validate(raw)
    request, _, preflight = await _preflight_video(ctx, payload)
    idempotency_key = _effective_idempotency_key(
        ctx,
        None,
        "agent-canvas-video",
        (f"{payload.workflow_id}:{payload.node_id}:{request.model_dump_json()}:{ctx.run_id}"),
    )
    job, created = await context_video_generation.create_context_video_job(
        ctx.session,
        ctx.project_id,
        request,
        idempotency_key=idempotency_key,
        settings=ctx.settings,
        actor_ref=ctx.user_ref,
    )
    synced = await canvas_generation.sync_generation_references(
        ctx.session,
        ctx.project_id,
        payload.workflow_id,
        payload.node_id,
        [job.id],
        idempotency_key=idempotency_key,
    )
    task_item = next((item for item in synced.items if item.reference_kind == "task"), None)
    if task_item is None:
        raise ToolExecutionError("CANVAS_GENERATION_REFERENCE_FAILED", "任务引用节点未写入画布")
    model = preflight["selected_model"]
    content = {
        "job_id": str(job.id),
        "task_id": str(job.production_task_id),
        "status": job.status,
        "cost_status": job.cost_status,
        "simulation_only": job.simulation_only,
        "provider_key": job.provider_key,
        "model_key": job.model_key,
        "model_display_name": model["display_name"],
        "workflow_id": str(payload.workflow_id),
        "workflow_revision": synced.workflow_revision,
        "canvas_node_id": str(task_item.node_id),
        "business_route": f"/projects/{ctx.project_id}/tasks?taskId={job.production_task_id}",
        "candidate_route": (
            f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}"
            f"?focusNodeId={task_item.node_id}"
        ),
        "idempotent_replay": not created,
        "_business_links": [
            {
                "target_type": "PRODUCTION_TASK",
                "target_id": str(job.production_task_id),
                "action": "CREATED",
                "label": f"视频生成任务 · {preflight['source']['name']}",
                "route": f"/projects/{ctx.project_id}/tasks?taskId={job.production_task_id}",
            },
            {
                "target_type": "CANVAS_NODE",
                "target_id": str(task_item.node_id),
                "action": "CREATED",
                "label": task_item.name,
                "route": (
                    f"/projects/{ctx.project_id}/workflows/{payload.workflow_id}"
                    f"?focusNodeId={task_item.node_id}"
                ),
            },
        ],
    }
    return content


def register_media_tools(tools: dict[str, RegisteredTool], settings: Settings) -> None:
    from app.application.agent_tools import RegisteredTool, _manifest

    _ = settings
    tools.update(
        {
            "media.plan_canvas_generation": RegisteredTool(
                _manifest(
                    "media.plan_canvas_generation",
                    "规划画布节点媒体生成",
                    "只读解析画布源节点、current version、服务端模型目录、"
                    "参数范围、费用与能力状态；不创建任务。",
                    "read",
                    CanvasMediaPlanInput,
                    required_scopes=["media:read", "workflow:read"],
                    timeout_seconds=15,
                ),
                CanvasMediaPlanInput,
                _canvas_media_plan,
            ),
            "media.request_canvas_image": RegisteredTool(
                _manifest(
                    "media.request_canvas_image",
                    "创建画布图片生成任务",
                    "审批后由服务端解析 workflow_id+node_id 的真实源对象和 current version，"
                    "复用现有对象图片生成 Use Case 创建任务与画布引用。",
                    "write",
                    CanvasImageRequestInput,
                    required_scopes=["media:write", "workflow:write"],
                    risk_level="high",
                    approval_policy="always",
                    timeout_seconds=45,
                    idempotency="required",
                    audit_level="full",
                ),
                CanvasImageRequestInput,
                _request_image,
                approval_summary=_approval_summary_image,
            ),
            "media.request_canvas_video": RegisteredTool(
                _manifest(
                    "media.request_canvas_video",
                    "创建画布视频生成任务",
                    "审批后由服务端解析 workflow_id+node_id 的真实源对象和 current version，"
                    "复用现有对象视频生成 Use Case 创建任务与画布引用。",
                    "write",
                    CanvasVideoRequestInput,
                    required_scopes=["media:write", "workflow:write"],
                    risk_level="high",
                    approval_policy="always",
                    timeout_seconds=45,
                    idempotency="required",
                    audit_level="full",
                ),
                CanvasVideoRequestInput,
                _request_video,
                approval_summary=_approval_summary_video,
            ),
        }
    )
