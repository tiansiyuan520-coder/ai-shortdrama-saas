from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

ProjectStatus = Literal["planning", "in_production", "completed", "archived"]
ProjectType = Literal["drama", "narration", "ad"]
ScriptStatus = Literal["draft", "writing", "review", "final", "archived"]
EpisodeStatus = Literal["draft", "ready", "review", "final", "archived"]
AssetType = Literal["character", "scene", "prop"]
AssetStatus = Literal["draft", "active", "archived"]
MediaKind = Literal["image", "video", "audio", "document", "other"]
ProductionType = Literal["LIVE_ACTION", "ANIME_2D", "ANIME_3D", "MOTION_COMIC"]
WorkspaceMode = Literal["OVERVIEW", "AI_DIRECTOR", "STANDARD_WORKBENCH", "CANVAS"]


class StudioModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class ProjectCreate(StudioModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)
    project_type: ProjectType | None = None
    content_mode: ProjectType | None = None
    genre: str = Field(default="", max_length=120)
    style: str = Field(default="", max_length=160)
    target_audience: str = Field(default="", max_length=120)
    planned_episode_count: int = Field(default=12, ge=1, le=500)
    episode_duration_seconds: int = Field(default=90, ge=10, le=3600)
    status: ProjectStatus = "planning"
    cover_media_id: UUID | None = None
    production_type: ProductionType | None = None
    style_id: UUID | None = None
    genre_key: str | None = Field(default=None, min_length=1, max_length=40)

    @model_validator(mode="after")
    def validate_content_mode(self) -> "ProjectCreate":
        if (
            self.project_type is not None
            and self.content_mode is not None
            and self.project_type != self.content_mode
        ):
            raise ValueError("content_mode 与 project_type 不一致")
        if (self.style_id is None) != (self.genre_key is None):
            raise ValueError("style_id 与 genre_key 必须同时提供")
        return self

    def resolved_content_mode(self) -> ProjectType:
        return self.content_mode or self.project_type or "drama"


class ProjectUpdate(StudioModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=20_000)
    project_type: ProjectType | None = None
    content_mode: ProjectType | None = None
    genre: str | None = Field(default=None, max_length=120)
    style: str | None = Field(default=None, max_length=160)
    target_audience: str | None = Field(default=None, max_length=120)
    planned_episode_count: int | None = Field(default=None, ge=1, le=500)
    episode_duration_seconds: int | None = Field(default=None, ge=10, le=3600)
    status: ProjectStatus | None = None
    cover_media_id: UUID | None = None

    @model_validator(mode="after")
    def validate_content_mode(self) -> "ProjectUpdate":
        if (
            self.project_type is not None
            and self.content_mode is not None
            and self.project_type != self.content_mode
        ):
            raise ValueError("content_mode 与 project_type 不一致")
        return self


class ProjectRead(StudioModel):
    id: UUID
    name: str
    description: str
    cover_media_id: UUID | None
    project_type: str
    content_mode: str
    genre: str
    style: str
    target_audience: str
    planned_episode_count: int
    episode_duration_seconds: int
    status: ProjectStatus
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None
    production_type: str = "UNSPECIFIED"
    capability_status: str = "UNAVAILABLE"


class ProjectListRead(StudioModel):
    items: list[ProjectRead]
    total: int


class ProjectRecyclePurgeRequest(StudioModel):
    project_ids: list[UUID] = Field(min_length=1, max_length=200)


class ProjectRecyclePurgeRead(StudioModel):
    purged_count: int


class ProjectWorkspaceStateUpdate(StudioModel):
    workspace_mode: WorkspaceMode | None = None
    current_script_id: UUID | None = None
    current_episode_id: UUID | None = None
    current_asset_id: UUID | None = None
    current_storyboard_id: UUID | None = None
    current_shot_id: UUID | None = None
    current_workflow_id: UUID | None = None


class ProjectWorkspaceStateRead(StudioModel):
    project_id: UUID
    workspace_mode: WorkspaceMode
    current_script_id: UUID | None
    current_episode_id: UUID | None
    current_asset_id: UUID | None
    current_storyboard_id: UUID | None
    current_shot_id: UUID | None
    current_workflow_id: UUID | None
    updated_at: datetime | None


class ScriptCreate(StudioModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)
    content: str = Field(default="", max_length=2_000_000)
    status: ScriptStatus = "draft"


class ScriptUpdate(StudioModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=20_000)
    status: ScriptStatus | None = None


class ScriptSave(StudioModel):
    content: str = Field(max_length=2_000_000)
    note: str = Field(default="", max_length=240)
    status: ScriptStatus | None = None


class ScriptRevisionRead(StudioModel):
    id: UUID
    version_no: int
    note: str
    content: str
    created_at: datetime


class ScriptRead(StudioModel):
    id: UUID
    project_id: UUID
    title: str
    description: str
    content: str
    status: ScriptStatus
    current_revision: int
    created_at: datetime
    updated_at: datetime


class ScriptListRead(StudioModel):
    items: list[ScriptRead]
    total: int


class EpisodeCreate(StudioModel):
    script_id: UUID
    title: str = Field(min_length=1, max_length=180)
    summary: str = Field(default="", max_length=20_000)
    content: str = Field(default="", max_length=2_000_000)
    duration_seconds: int | None = Field(default=None, ge=1, le=7200)
    status: EpisodeStatus = "draft"


class EpisodeUpdate(StudioModel):
    script_id: UUID | None = None
    title: str | None = Field(default=None, min_length=1, max_length=180)
    summary: str | None = Field(default=None, max_length=20_000)
    content: str | None = Field(default=None, max_length=2_000_000)
    duration_seconds: int | None = Field(default=None, ge=1, le=7200)
    status: EpisodeStatus | None = None


class EpisodeRead(StudioModel):
    id: UUID
    project_id: UUID
    script_id: UUID
    episode_no: int
    order_index: int
    title: str
    summary: str
    content: str
    duration_seconds: int | None
    status: EpisodeStatus
    created_at: datetime
    updated_at: datetime


class EpisodeListRead(StudioModel):
    items: list[EpisodeRead]
    total: int


class EpisodeReorder(StudioModel):
    ordered_ids: list[UUID] = Field(min_length=1)


class AssetCreate(StudioModel):
    asset_type: AssetType
    name: str = Field(min_length=1, max_length=160)
    aliases: str = Field(default="", max_length=1000)
    summary: str = Field(default="", max_length=20_000)
    description: str = Field(default="", max_length=50_000)
    status: AssetStatus = "draft"
    gender: str = Field(default="", max_length=60)
    age_description: str = Field(default="", max_length=120)
    personality: str = Field(default="", max_length=10_000)
    appearance: str = Field(default="", max_length=20_000)
    background: str = Field(default="", max_length=20_000)
    role: str = Field(default="", max_length=120)
    scene_type: str = Field(default="", max_length=80)
    location: str = Field(default="", max_length=160)
    time_atmosphere: str = Field(default="", max_length=160)
    lighting_atmosphere: str = Field(default="", max_length=10_000)
    style_description: str = Field(default="", max_length=20_000)
    prop_type: str = Field(default="", max_length=80)
    prop_appearance: str = Field(default="", max_length=20_000)
    usage_status: str = Field(default="", max_length=80)
    reference_media_id: UUID | None = None


class AssetUpdate(StudioModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    aliases: str | None = Field(default=None, max_length=1000)
    summary: str | None = Field(default=None, max_length=20_000)
    description: str | None = Field(default=None, max_length=50_000)
    status: AssetStatus | None = None
    gender: str | None = Field(default=None, max_length=60)
    age_description: str | None = Field(default=None, max_length=120)
    personality: str | None = Field(default=None, max_length=10_000)
    appearance: str | None = Field(default=None, max_length=20_000)
    background: str | None = Field(default=None, max_length=20_000)
    role: str | None = Field(default=None, max_length=120)
    scene_type: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=160)
    time_atmosphere: str | None = Field(default=None, max_length=160)
    lighting_atmosphere: str | None = Field(default=None, max_length=10_000)
    style_description: str | None = Field(default=None, max_length=20_000)
    prop_type: str | None = Field(default=None, max_length=80)
    prop_appearance: str | None = Field(default=None, max_length=20_000)
    usage_status: str | None = Field(default=None, max_length=80)
    reference_media_id: UUID | None = None


class MediaReferenceRead(StudioModel):
    media_id: UUID
    display_name: str
    media_kind: MediaKind
    role: str
    content_url: str


class EpisodeReferenceRead(StudioModel):
    episode_id: UUID
    title: str
    episode_no: int
    role: str


class AssetRead(StudioModel):
    id: UUID
    project_id: UUID
    asset_type: AssetType
    name: str
    aliases: str
    summary: str
    description: str
    status: AssetStatus
    gender: str = ""
    age_description: str = ""
    personality: str = ""
    appearance: str = ""
    background: str = ""
    role: str = ""
    scene_type: str = ""
    location: str = ""
    time_atmosphere: str = ""
    lighting_atmosphere: str = ""
    style_description: str = ""
    prop_type: str = ""
    prop_appearance: str = ""
    usage_status: str = ""
    reference_media: list[MediaReferenceRead] = Field(default_factory=list)
    episodes: list[EpisodeReferenceRead] = Field(default_factory=list)
    current_version_id: UUID | None = None
    current_version_no: int | None = None
    revision: int = 1
    legacy: bool = False
    content_digest: str | None = None
    basis_digest: str | None = None
    created_at: datetime
    updated_at: datetime


class AssetListRead(StudioModel):
    items: list[AssetRead]
    total: int


class MediaLinkCreate(StudioModel):
    media_id: UUID
    role: str = Field(default="reference", min_length=1, max_length=80)


class EpisodeAssetLinkCreate(StudioModel):
    asset_id: UUID
    role: str = Field(default="", max_length=80)
    note: str = Field(default="", max_length=2_000)


class EpisodeMediaLinkCreate(StudioModel):
    media_id: UUID
    role: str = Field(default="reference", min_length=1, max_length=80)


class EpisodeAssetLinkRead(StudioModel):
    asset_id: UUID
    asset_type: AssetType
    name: str
    role: str
    note: str


class EpisodeMediaLinkRead(StudioModel):
    media_id: UUID
    display_name: str
    media_kind: MediaKind
    role: str
    content_url: str


class MediaRead(StudioModel):
    id: UUID
    project_id: UUID
    original_filename: str
    display_name: str
    media_kind: MediaKind
    mime_type: str
    size_bytes: int
    sha256: str
    description: str
    status: Literal["active", "deleted"]
    content_url: str
    created_at: datetime
    updated_at: datetime


class MediaListRead(StudioModel):
    items: list[MediaRead]
    total: int


class MediaUpdate(StudioModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=240)
    description: str | None = Field(default=None, max_length=20_000)
