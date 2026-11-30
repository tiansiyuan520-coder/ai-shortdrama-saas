from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

ExportSourceType = Literal[
    "STRUCTURED_SCRIPT_VERSION",
    "ASSET_VERSION",
    "ASSET_VARIANT_VERSION",
    "CHARACTER_STATE_VERSION",
    "CHARACTER_OUTFIT_VERSION",
    "SCENE_VERSION",
    "SHOT_VERSION",
    "STORYBOARD_VERSION",
    "PROMPT_VERSION",
    "PRODUCTION_ARTIFACT_VERSION",
    "MEDIA",
]


class ExportModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", str_strip_whitespace=True)


class ExportSourceInput(ExportModel):
    source_type: ExportSourceType
    source_id: UUID
    source_version_id: UUID


class ExportItemsInput(ExportModel):
    items: list[ExportSourceInput] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def reject_duplicate_sources(self) -> ExportItemsInput:
        keys = [(item.source_type, item.source_id, item.source_version_id) for item in self.items]
        if len(keys) != len(set(keys)):
            raise ValueError("导出源版本不得重复")
        return self


class ExportCreate(ExportItemsInput):
    name: str = Field(min_length=1, max_length=160)


class ExportVersionCreate(ExportItemsInput):
    base_revision: int = Field(ge=1)
    expected_current_version_id: UUID | None


class ExportItemRead(ExportModel):
    id: UUID
    export_version_id: UUID
    ordinal: int
    relative_path: str
    source_type: ExportSourceType
    source_id: UUID
    source_version_id: UUID
    media_id: UUID | None
    source_content_digest: str
    sha256: str
    mime_type: str
    size_bytes: int


class ExportVersionSummary(ExportModel):
    id: UUID
    project_id: UUID
    export_id: UUID
    version_no: int
    manifest_schema_version: int
    application_version: str
    content_schema_version: str
    export_digest: str
    basis_digest: str
    zip_media_id: UUID
    item_count: int
    total_bytes: int
    generated_at: datetime
    idempotency_key: str
    request_digest: str
    created_by: str
    created_at: datetime


class ExportVersionRead(ExportVersionSummary):
    items: list[ExportItemRead] = Field(default_factory=list)


class ExportRead(ExportModel):
    id: UUID
    project_id: UUID
    name: str
    status: Literal["ACTIVE", "ARCHIVED"]
    revision: int
    current_version_id: UUID | None
    current_version: ExportVersionRead | None = None
    created_at: datetime
    updated_at: datetime


class ExportListRead(ExportModel):
    items: list[ExportRead]
    total: int


class ExportSourceRead(ExportModel):
    source_type: ExportSourceType
    source_id: UUID
    source_version_id: UUID
    label: str
    content_digest: str
    size_bytes: int | None = None
    mime_type: str | None = None


class ExportSourceListRead(ExportModel):
    items: list[ExportSourceRead]
    total: int
    limited: bool


class ExportVerificationRead(ExportModel):
    export_id: UUID
    version_id: UUID
    valid: bool
    export_digest: str
    manifest_digest: str
    zip_sha256: str
    item_count: int
    zip_entry_count: int
    total_bytes: int
    controls: dict[str, bool]
    errors: list[str] = Field(default_factory=list)
