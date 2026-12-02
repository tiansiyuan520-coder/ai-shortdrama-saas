from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class MediaGenerationModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


class ImageGenerationJobCreate(MediaGenerationModel):
    prompt_version_id: UUID
    target_type: Literal["ASSET", "SCENE", "SHOT", "STORYBOARD"]
    target_id: UUID
    target_version_id: UUID
    model_id: UUID | None = None
    width: int = Field(default=2048, ge=64, le=8192)
    height: int = Field(default=2048, ge=64, le=8192)
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    output_format: Literal["png", "jpeg", "webp"] = "png"
    priority: int = Field(default=70, ge=0, le=100)

    @model_validator(mode="after")
    def validate_geometry(self):
        pixels = self.width * self.height
        aspect = self.width / self.height
        if not 4_096 <= pixels <= 67_108_864:
            raise ValueError("图片总像素必须在 4096..67108864 范围内")
        if not 1 / 16 <= aspect <= 16:
            raise ValueError("图片宽高比必须在 1/16..16 范围内")
        return self


class ImageGenerationJobRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    production_task_id: UUID
    prompt_id: UUID
    prompt_version_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    provider_key: str
    provider_model_id: UUID | None
    model_key: str
    endpoint_url: str
    capability_snapshot: dict[str, Any]
    requested_size: str
    width: int
    height: int
    seed: int | None
    image_count: int
    idempotency_key: str
    request_digest: str
    status: str
    provider_request_id: str | None
    error_class: str | None
    error_code: str | None
    error_summary: str | None
    requested_by: str
    submitted_at: datetime | None
    completed_at: datetime | None
    revision: int
    created_at: datetime
    updated_at: datetime


class ImageGenerationJobListRead(MediaGenerationModel):
    items: list[ImageGenerationJobRead]
    total: int


VideoGenerationMode = Literal["TEXT_TO_VIDEO", "IMAGE_TO_VIDEO", "FIRST_LAST_FRAME"]


class VideoGenerationJobCreate(MediaGenerationModel):
    prompt_version_id: UUID
    target_type: Literal["ASSET", "SCENE", "SHOT", "STORYBOARD"]
    target_id: UUID
    target_version_id: UUID
    model_id: UUID | None = None
    generation_mode: VideoGenerationMode = "TEXT_TO_VIDEO"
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
    priority: int = Field(default=70, ge=0, le=100)

    @model_validator(mode="after")
    def validate_geometry(self):
        pixels = self.width * self.height
        aspect = self.width / self.height
        if not 4_096 <= pixels <= 67_108_864:
            raise ValueError("视频总像素必须在 4096..67108864 范围内")
        if not 1 / 16 <= aspect <= 16:
            raise ValueError("视频宽高比必须在 1/16..16 范围内")
        return self


class VideoGenerationJobRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    production_task_id: UUID
    prompt_id: UUID
    prompt_version_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    media_type: Literal["VIDEO"]
    generation_mode: str
    provider_key: str
    provider_model_id: UUID | None
    model_key: str
    endpoint_url: str
    capability_snapshot: dict[str, Any]
    requested_size: str
    width: int
    height: int
    seed: int | None
    image_count: int
    video_count: int
    duration_seconds: int
    fps: int
    audio_enabled: bool
    first_frame_media_id: UUID | None
    last_frame_media_id: UUID | None
    output_format: str
    idempotency_key: str
    request_digest: str
    status: str
    provider_request_id: str | None
    error_class: str | None
    error_code: str | None
    error_summary: str | None
    requested_by: str
    submitted_at: datetime | None
    completed_at: datetime | None
    revision: int
    created_at: datetime
    updated_at: datetime


class VideoGenerationJobListRead(MediaGenerationModel):
    items: list[VideoGenerationJobRead]
    total: int


class MediaGenerationAttemptRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    job_id: UUID
    production_task_attempt_id: UUID
    attempt_no: int
    status: str
    provider_request_id: str | None
    http_status: int | None
    error_class: str | None
    error_code: str | None
    error_summary: str | None
    submission_possible: bool
    request_digest: str
    response_digest: str | None
    duration_ms: int | None
    started_at: datetime
    submitted_at: datetime | None
    downloaded_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MediaGenerationEventRead(MediaGenerationModel):
    id: UUID
    job_id: UUID
    attempt_id: UUID | None
    seq: int
    event_type: str
    payload: dict[str, Any]
    actor_ref: str
    created_at: datetime


class MediaGenerationOutputRead(MediaGenerationModel):
    id: UUID
    job_id: UUID
    attempt_id: UUID
    media_id: UUID
    artifact_id: UUID
    artifact_version_id: UUID
    output_index: int
    media_type: Literal["IMAGE", "VIDEO"] = "IMAGE"
    mime_type: str
    output_format: str
    size_bytes: int
    sha256: str
    width: int
    height: int
    duration_ms: int | None = None
    fps: int | None = None
    audio_enabled: bool | None = None
    background: str | None
    provider_url: str
    download_final_url: str
    content_url: str
    created_at: datetime


class MediaProviderUsageRead(MediaGenerationModel):
    id: UUID
    job_id: UUID
    attempt_id: UUID
    output_id: UUID | None
    provider_key: str
    model_key: str
    media_type: Literal["IMAGE", "VIDEO"] = "IMAGE"
    generated_images: int
    generated_videos: int = 0
    input_images: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    width: int
    height: int
    duration_ms: int | None = None
    fps: int | None = None
    audio_enabled: bool | None = None
    execution_ms: int
    cost_status: str
    currency: str | None
    provider_cost_minor: int | None
    created_at: datetime


class ImageProviderCapabilitiesRead(MediaGenerationModel):
    provider_key: str
    configured: bool
    model_key: str
    endpoint_url: str
    credential_status: Literal["CONFIGURED", "BLOCKED_PROVIDER_CREDENTIALS"]
    capabilities: dict[str, Any]
    limits: dict[str, Any]


class ImageModelRead(MediaGenerationModel):
    id: UUID
    provider_key: str
    model_key: str
    provider_model_key: str
    endpoint_url: str
    display_name: str
    verification_status: str
    capability_snapshot: dict[str, Any]
    pricing_status: str
    default: bool
    provider_configured: bool


class ImageModelListRead(MediaGenerationModel):
    items: list[ImageModelRead]
    total: int
    default_model_id: UUID | None


class VideoModelRead(MediaGenerationModel):
    id: UUID
    provider_key: str
    model_key: str
    provider_model_key: str
    endpoint_url: str
    display_name: str
    verification_status: str
    capability_snapshot: dict[str, Any]
    pricing_status: str
    enabled: bool
    project_enabled: bool
    provider_configured: bool
    default: bool
    available: bool
    simulation_only: bool
    unavailable_reason: str | None


class VideoModelListRead(MediaGenerationModel):
    items: list[VideoModelRead]
    total: int
    default_model_id: UUID | None


class VideoProviderSummaryRead(MediaGenerationModel):
    provider_key: str
    enabled: bool
    verification_status: str
    external_network_required: bool
    unavailable_reason: str | None


class VideoCapabilitiesRead(MediaGenerationModel):
    simulation_enabled: bool
    environment: str
    production_blocked: bool
    simulated_provider_key: str
    simulated_model_key: str
    simulated_endpoint_url: str
    simulation_verification_status: str
    simulation_pricing_status: str
    external_video_provider_calls_allowed: bool
    supported_parameters: list[str]
    real_video_providers: list[VideoProviderSummaryRead]


class MediaJobRetryRequest(MediaGenerationModel):
    reason: str = Field(min_length=1, max_length=500)


ContextImagePurpose = Literal[
    "CHARACTER_CONCEPT",
    "CHARACTER_TURNAROUND",
    "CHARACTER_EXPRESSION",
    "CHARACTER_COSTUME",
    "SCENE_CONCEPT",
    "SCENE_ATMOSPHERE",
    "SCENE_COMPOSITION",
    "PROP_CONCEPT",
    "PROP_MATERIAL",
    "STORYBOARD_STILL",
    "SHOT_FIRST_FRAME",
    "SHOT_LAST_FRAME",
]

CandidateAdoptionRole = Literal[
    "CHARACTER_CONCEPT",
    "CHARACTER_TURNAROUND",
    "CHARACTER_EXPRESSION",
    "CHARACTER_COSTUME",
    "SCENE_REFERENCE",
    "PROP_REFERENCE",
    "STORYBOARD_STILL",
    "SHOT_FIRST_FRAME",
    "SHOT_LAST_FRAME",
    "SHOT_VIDEO_CLIP",
    "STORYBOARD_VIDEO_PREVIEW",
]

ContextVideoPurpose = Literal[
    "SHOT_VIDEO_CLIP",
    "STORYBOARD_VIDEO_PREVIEW",
]

VideoCandidateAdoptionRole = Literal[
    "SHOT_VIDEO_CLIP",
    "STORYBOARD_VIDEO_PREVIEW",
]

ContextImageReferenceUsage = Literal[
    "CHARACTER",
    "STYLE",
    "SCENE",
    "COMPOSITION",
    "ACTION",
    "CAMERA",
]

ContextImageQuality = Literal["PREVIEW", "STANDARD", "HIGH"]


class ContextImageReferenceInput(MediaGenerationModel):
    media_id: UUID
    usage: ContextImageReferenceUsage


class ContextImageReferenceRead(MediaGenerationModel):
    slot_key: str
    media_id: UUID
    usage: ContextImageReferenceUsage
    display_name: str | None = None
    ordinal: int
    source_content_digest: str


class ContextImageModelRead(MediaGenerationModel):
    id: UUID
    provider_key: str
    model_key: str
    display_name: str
    verification_status: str
    capability_snapshot: dict[str, Any]
    pricing_status: str
    enabled: bool
    project_enabled: bool
    provider_configured: bool
    default: bool
    available: bool
    unavailable_reason: str | None = None


class ContextImageCapabilityRead(MediaGenerationModel):
    models: list[ContextImageModelRead]
    total_models: int
    default_model_id: UUID | None
    cost_status: Literal["LEDGER_UNAVAILABLE"] = "LEDGER_UNAVAILABLE"
    cost_note: str
    estimated_time_note: str
    supported_purposes: list[ContextImagePurpose]
    supported_reference_usages: list[ContextImageReferenceUsage]


class ContextImageGenerationJobCreate(MediaGenerationModel):
    target_type: Literal["ASSET", "SCENE", "SHOT", "STORYBOARD"]
    target_id: UUID
    target_version_id: UUID
    purpose: ContextImagePurpose
    goal: str = Field(min_length=1, max_length=10_000)
    negative_prompt: str = Field(default="", max_length=4_000)
    width: int = Field(default=2048, ge=64, le=8192)
    height: int = Field(default=2048, ge=64, le=8192)
    count: int = Field(default=1, ge=1, le=1)
    quality: ContextImageQuality = "STANDARD"
    output_format: Literal["png", "jpeg", "webp"] = "png"
    model_id: UUID | None = None
    seed: int | None = Field(default=None, ge=0, le=2_147_483_647)
    priority: int = Field(default=70, ge=0, le=100)
    references: list[ContextImageReferenceInput] = Field(default_factory=list, max_length=8)

    @model_validator(mode="after")
    def validate_geometry_and_references(self):
        pixels = self.width * self.height
        aspect = self.width / self.height
        if not 4_096 <= pixels <= 67_108_864:
            raise ValueError("图片总像素必须在 4096..67108864 范围内")
        if not 1 / 16 <= aspect <= 16:
            raise ValueError("图片宽高比必须在 1/16..16 范围内")
        seen_pairs: set[tuple[UUID, str]] = set()
        for ref in self.references:
            pair = (ref.media_id, ref.usage)
            if pair in seen_pairs:
                raise ValueError("参考素材与用途组合不能重复")
            seen_pairs.add(pair)
        return self


class MediaCandidateAdoptionCreate(MediaGenerationModel):
    adoption_role: CandidateAdoptionRole
    expected_target_version_id: UUID
    note: str = Field(default="", max_length=500)


class MediaCandidateRejectCreate(MediaGenerationModel):
    adoption_role: CandidateAdoptionRole
    reason: str = Field(default="", max_length=500)


class MediaCandidateAdoptionRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    job_id: UUID
    output_id: UUID
    media_id: UUID
    artifact_id: UUID
    artifact_version_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    adoption_role: CandidateAdoptionRole
    status: Literal["ADOPTED", "REJECTED"]
    asset_media_binding_id: UUID | None = None
    target_video_binding_id: UUID | None = None
    idempotency_key: str
    note: str
    acted_by: str
    acted_at: datetime
    content_url: str
    created_at: datetime
    updated_at: datetime


class MediaCandidateAdoptionListRead(MediaGenerationModel):
    items: list[MediaCandidateAdoptionRead]
    total: int


class ContextImageGenerationJobRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    production_task_id: UUID
    prompt_id: UUID
    prompt_version_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    purpose: str
    quality: str
    goal: str
    provider_key: str
    provider_model_id: UUID | None
    model_key: str
    display_name: str
    capability_snapshot: dict[str, Any]
    requested_size: str
    width: int
    height: int
    seed: int | None
    image_count: int
    idempotency_key: str
    request_digest: str
    status: str
    provider_request_id: str | None = None
    cost_status: str
    estimated_time_note: str
    error_class: str | None
    error_code: str | None
    error_summary: str | None
    requested_by: str
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    references: list[ContextImageReferenceRead] = Field(default_factory=list)
    outputs: list[MediaGenerationOutputRead] = Field(default_factory=list)
    usage: list[MediaProviderUsageRead] = Field(default_factory=list)
    adoptions: list[MediaCandidateAdoptionRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ContextImageGenerationJobListRead(MediaGenerationModel):
    items: list[ContextImageGenerationJobRead]
    total: int


class ContextVideoCapabilityRead(MediaGenerationModel):
    models: list[VideoModelRead]
    total_models: int
    default_model_id: UUID | None
    simulation_enabled: bool
    production_blocked: bool
    external_video_provider_calls_allowed: bool
    cost_status: Literal["LEDGER_UNAVAILABLE", "SIMULATED_NO_CHARGE"]
    cost_note: str
    estimated_time_note: str
    supported_target_types: list[Literal["SHOT", "STORYBOARD"]]
    supported_purposes: list[ContextVideoPurpose]
    supported_generation_modes: list[VideoGenerationMode]
    supported_parameters: list[str]


class ContextVideoGenerationJobCreate(MediaGenerationModel):
    target_type: Literal["SHOT", "STORYBOARD"]
    target_id: UUID
    target_version_id: UUID
    purpose: ContextVideoPurpose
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
    priority: int = Field(default=70, ge=0, le=100)

    @model_validator(mode="after")
    def validate_geometry(self):
        pixels = self.width * self.height
        aspect = self.width / self.height
        if not 4_096 <= pixels <= 67_108_864:
            raise ValueError("视频总像素必须在 4096..67108864 范围内")
        if not 1 / 16 <= aspect <= 16:
            raise ValueError("视频宽高比必须在 1/16..16 范围内")
        return self


class VideoCandidateAdoptionCreate(MediaGenerationModel):
    adoption_role: VideoCandidateAdoptionRole
    expected_target_version_id: UUID
    note: str = Field(default="", max_length=500)


class VideoCandidateRejectCreate(MediaGenerationModel):
    adoption_role: VideoCandidateAdoptionRole
    reason: str = Field(default="", max_length=500)


class ContextVideoGenerationJobRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    production_task_id: UUID
    prompt_id: UUID
    prompt_version_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    media_type: Literal["VIDEO"] = "VIDEO"
    purpose: str
    generation_mode: str
    goal: str
    provider_key: str
    provider_model_id: UUID | None
    model_key: str
    display_name: str
    simulation_only: bool
    capability_snapshot: dict[str, Any]
    requested_size: str
    width: int
    height: int
    duration_seconds: int
    fps: int
    audio_enabled: bool
    video_count: int
    seed: int | None
    output_format: str
    first_frame_media_id: UUID | None
    last_frame_media_id: UUID | None
    idempotency_key: str
    request_digest: str
    status: str
    provider_request_id: str | None = None
    cost_status: str
    estimated_time_note: str
    error_class: str | None
    error_code: str | None
    error_summary: str | None
    requested_by: str
    submitted_at: datetime | None = None
    completed_at: datetime | None = None
    outputs: list[MediaGenerationOutputRead] = Field(default_factory=list)
    usage: list[MediaProviderUsageRead] = Field(default_factory=list)
    adoptions: list[MediaCandidateAdoptionRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ContextVideoGenerationJobListRead(MediaGenerationModel):
    items: list[ContextVideoGenerationJobRead]
    total: int


class TargetVideoBindingRead(MediaGenerationModel):
    id: UUID
    project_id: UUID
    target_type: Literal["SHOT", "STORYBOARD"]
    target_id: UUID
    target_version_id: UUID
    binding_role: VideoCandidateAdoptionRole
    adoption_id: UUID
    job_id: UUID
    output_id: UUID
    media_id: UUID
    artifact_id: UUID
    artifact_version_id: UUID
    is_active: bool
    bound_by: str
    bound_at: datetime
    content_url: str
    created_at: datetime
    updated_at: datetime


class TargetVideoBindingListRead(MediaGenerationModel):
    items: list[TargetVideoBindingRead]
    total: int
