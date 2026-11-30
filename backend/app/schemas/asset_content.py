from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.story_content import VersionActivation

AssetStatus = Literal["draft", "active", "archived"]
AssetType = Literal["character", "scene", "prop"]
VariantType = Literal[
    "COSTUME",
    "AGE",
    "INJURY",
    "WEATHER",
    "STATE",
    "PRODUCT_CONFIGURATION",
]
BindingRole = Literal[
    "REFERENCE",
    "MODEL_SHEET",
    "MULTI_ANGLE",
    "VOICE",
    "GENERATED_LOOK",
]


class AssetContentModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True, extra="forbid")


class CharacterVersionDetailInput(AssetContentModel):
    gender: str = Field(default="", max_length=60)
    age_description: str = Field(default="", max_length=120)
    personality: str = Field(default="", max_length=10_000)
    appearance: str = Field(default="", max_length=20_000)
    background: str = Field(default="", max_length=20_000)
    role: str = Field(default="", max_length=120)


class SceneVersionDetailInput(AssetContentModel):
    scene_type: str = Field(default="", max_length=80)
    location: str = Field(default="", max_length=160)
    time_atmosphere: str = Field(default="", max_length=160)
    lighting_atmosphere: str = Field(default="", max_length=10_000)
    style_description: str = Field(default="", max_length=20_000)


class PropVersionDetailInput(AssetContentModel):
    prop_type: str = Field(default="", max_length=80)
    appearance: str = Field(default="", max_length=20_000)
    usage_status: str = Field(default="", max_length=80)


class AssetVersionCreate(AssetContentModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=160)
    summary: str | None = Field(default=None, max_length=20_000)
    description: str | None = Field(default=None, max_length=50_000)
    alias_summary: str | None = Field(default=None, max_length=1000)
    status: AssetStatus | None = None
    character: CharacterVersionDetailInput | None = None
    scene: SceneVersionDetailInput | None = None
    prop: PropVersionDetailInput | None = None
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> AssetVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class AssetVersionDetailRead(AssetContentModel):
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


class AssetMediaBindingRead(AssetContentModel):
    id: UUID
    asset_version_id: UUID | None
    asset_variant_version_id: UUID | None
    media_id: UUID
    display_name: str
    media_kind: str
    role: str
    ordinal: int
    content_url: str
    created_at: datetime


class AssetVersionRead(AssetContentModel):
    id: UUID
    project_id: UUID
    asset_id: UUID
    asset_type: AssetType
    version_no: int
    display_name: str
    summary: str
    description: str
    alias_summary: str
    status: AssetStatus
    content_digest: str
    basis_digest: str
    detail: AssetVersionDetailRead
    media_bindings: list[AssetMediaBindingRead] = Field(default_factory=list)
    created_by: str
    created_at: datetime


class AssetVersionListRead(AssetContentModel):
    items: list[AssetVersionRead]
    total: int


class AssetAliasCreate(AssetContentModel):
    alias: str = Field(min_length=1, max_length=240)
    locale: str = Field(default="zh-CN", min_length=2, max_length=20)
    source: str = Field(default="USER", min_length=1, max_length=30)


class AssetAliasRead(AssetContentModel):
    id: UUID
    asset_id: UUID
    alias: str
    normalized_alias: str
    locale: str
    source: str
    created_at: datetime


class AssetAliasImportPreview(AssetContentModel):
    legacy_aliases: str
    candidates: list[str]
    note: str


class MediaBindingCreate(AssetContentModel):
    media_id: UUID
    role: BindingRole | str = "REFERENCE"
    ordinal: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def normalize_role(self) -> MediaBindingCreate:
        self.role = str(self.role).strip().upper() or "REFERENCE"
        if len(self.role) > 80:
            raise ValueError("role 超过 80 个字符")
        return self


class AssetVariantCreate(AssetContentModel):
    variant_type: VariantType | str
    name: str = Field(min_length=1, max_length=160)
    status: Literal["DRAFT", "ACTIVE", "ARCHIVED"] = "DRAFT"

    @model_validator(mode="after")
    def normalize_type(self) -> AssetVariantCreate:
        self.variant_type = str(self.variant_type).strip().upper()
        if self.variant_type not in {
            "COSTUME",
            "AGE",
            "INJURY",
            "WEATHER",
            "STATE",
            "PRODUCT_CONFIGURATION",
        }:
            raise ValueError("未知的 variant_type")
        return self


class AssetVariantVersionCreate(AssetContentModel):
    display_name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=50_000)
    attributes: dict[str, object] = Field(default_factory=dict)
    attributes_schema_version: int = Field(default=1, ge=1, le=100)
    source_asset_version_id: UUID | None = None
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> AssetVariantVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class AssetVariantRead(AssetContentModel):
    id: UUID
    project_id: UUID
    asset_id: UUID
    variant_type: str
    name: str
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class AssetVariantListRead(AssetContentModel):
    items: list[AssetVariantRead]
    total: int


class AssetVariantVersionRead(AssetContentModel):
    id: UUID
    project_id: UUID
    asset_id: UUID
    variant_id: UUID
    version_no: int
    display_name: str
    description: str
    attributes: dict[str, object]
    attributes_schema_version: int
    source_asset_version_id: UUID
    source_asset_version_no: int
    source_asset_version_digest: str
    media_bindings: list[AssetMediaBindingRead] = Field(default_factory=list)
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class CharacterStateCreate(AssetContentModel):
    name: str = Field(min_length=1, max_length=160)
    status: Literal["DRAFT", "ACTIVE", "ARCHIVED"] = "DRAFT"


class CharacterStateVersionCreate(AssetContentModel):
    age_description: str = Field(default="", max_length=120)
    injury_state: str = Field(default="", max_length=20_000)
    emotion_state: str = Field(default="", max_length=20_000)
    knowledge_state: str = Field(default="", max_length=20_000)
    physical_state: str = Field(default="", max_length=20_000)
    valid_from_episode_id: UUID | None = None
    valid_to_episode_id: UUID | None = None
    reason: str = Field(default="", max_length=20_000)
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> CharacterStateVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class CharacterStateRead(AssetContentModel):
    id: UUID
    project_id: UUID
    character_asset_id: UUID
    name: str
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class CharacterStateListRead(AssetContentModel):
    items: list[CharacterStateRead]
    total: int


class CharacterStateVersionRead(AssetContentModel):
    id: UUID
    project_id: UUID
    character_asset_id: UUID
    state_id: UUID
    version_no: int
    age_description: str
    injury_state: str
    emotion_state: str
    knowledge_state: str
    physical_state: str
    valid_from_episode_id: UUID | None
    valid_to_episode_id: UUID | None
    reason: str
    content_digest: str
    created_by: str
    created_at: datetime


class CharacterOutfitCreate(AssetContentModel):
    name: str = Field(min_length=1, max_length=160)
    status: Literal["DRAFT", "ACTIVE", "ARCHIVED"] = "DRAFT"


class CharacterOutfitVersionCreate(AssetContentModel):
    display_name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=50_000)
    asset_variant_version_id: UUID | None = None
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> CharacterOutfitVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class CharacterOutfitRead(AssetContentModel):
    id: UUID
    project_id: UUID
    character_asset_id: UUID
    name: str
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class CharacterOutfitListRead(AssetContentModel):
    items: list[CharacterOutfitRead]
    total: int


class CharacterOutfitVersionRead(AssetContentModel):
    id: UUID
    project_id: UUID
    character_asset_id: UUID
    outfit_id: UUID
    version_no: int
    display_name: str
    description: str
    asset_variant_version_id: UUID | None
    content_digest: str
    created_by: str
    created_at: datetime


class CharacterStateOutfitLinkCreate(AssetContentModel):
    character_outfit_version_id: UUID
    role: str = Field(default="PRIMARY", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class CharacterStateOutfitLinkRead(AssetContentModel):
    id: UUID
    character_asset_id: UUID
    character_state_version_id: UUID
    character_outfit_version_id: UUID
    outfit_display_name: str
    role: str
    ordinal: int
    created_at: datetime


__all__ = [
    "AssetAliasCreate",
    "AssetAliasImportPreview",
    "AssetAliasRead",
    "AssetMediaBindingRead",
    "AssetVariantCreate",
    "AssetVariantListRead",
    "AssetVariantRead",
    "AssetVariantVersionCreate",
    "AssetVariantVersionRead",
    "AssetVersionCreate",
    "AssetVersionListRead",
    "AssetVersionRead",
    "CharacterOutfitCreate",
    "CharacterOutfitListRead",
    "CharacterOutfitRead",
    "CharacterOutfitVersionCreate",
    "CharacterOutfitVersionRead",
    "CharacterStateCreate",
    "CharacterStateListRead",
    "CharacterStateOutfitLinkCreate",
    "CharacterStateOutfitLinkRead",
    "CharacterStateRead",
    "CharacterStateVersionCreate",
    "CharacterStateVersionRead",
    "MediaBindingCreate",
    "VersionActivation",
]
