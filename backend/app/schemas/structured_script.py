from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ScriptStructureModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True, extra="forbid")


class ScriptSourceBinding(ScriptStructureModel):
    source_version_id: UUID | None = None
    start_codepoint: int | None = Field(default=None, ge=0)
    end_codepoint: int | None = Field(default=None, gt=0)
    anchor_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_binding(self) -> ScriptSourceBinding:
        values = (
            self.source_version_id is not None,
            self.start_codepoint is not None,
            self.end_codepoint is not None,
            self.anchor_digest is not None,
        )
        if any(values) and not all(values):
            raise ValueError("source binding 字段必须全部提供或全部为空")
        if (
            self.start_codepoint is not None
            and self.end_codepoint is not None
            and self.end_codepoint <= self.start_codepoint
        ):
            raise ValueError("end_codepoint 必须大于 start_codepoint")
        return self


class ScriptLineInput(ScriptSourceBinding):
    line_key: UUID
    line_order: int = Field(ge=0)
    line_type: str = Field(min_length=1, max_length=20)
    speaker_asset_id: UUID | None = None
    text: str = Field(min_length=1, max_length=20_000)
    estimated_duration_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class ScriptBlockInput(ScriptSourceBinding):
    block_key: UUID
    block_order: int = Field(ge=0)
    block_type: str = Field(min_length=1, max_length=20)
    text: str = Field(min_length=1, max_length=50_000)
    lines: list[ScriptLineInput] = Field(default_factory=list, max_length=200)


class ScriptSceneInput(ScriptSourceBinding):
    scene_key: UUID
    scene_order: int = Field(ge=0)
    heading: str = Field(min_length=1, max_length=240)
    location_text: str = Field(default="", max_length=240)
    interior_exterior: str = Field(default="", max_length=20)
    time_text: str = Field(default="", max_length=120)
    blocks: list[ScriptBlockInput] = Field(default_factory=list, max_length=200)


class StructuredScriptVersionCreate(ScriptStructureModel):
    format_tier: str = Field(min_length=1, max_length=20)
    legacy_script_id: UUID | None = None
    legacy_script_revision_no: int | None = Field(default=None, ge=1)
    source_version_id: UUID | None = None
    outline_version_id: UUID | None = None
    schema_version: int = Field(default=1, ge=1, le=100)
    scenes: list[ScriptSceneInput] = Field(default_factory=list, max_length=500)
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> StructuredScriptVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class StructuredScriptRead(ScriptStructureModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    legacy_script_id: UUID | None
    current_version_id: UUID | None
    revision: int
    status: str
    created_at: datetime
    updated_at: datetime


class ScriptLineRead(ScriptStructureModel):
    id: UUID
    line_key: UUID
    line_order: int
    line_type: str
    speaker_asset_id: UUID | None
    text: str
    estimated_duration_ms: int | None
    source_version_id: UUID | None
    source_start_codepoint: int | None
    source_end_codepoint: int | None
    source_anchor_digest: str | None


class ScriptBlockRead(ScriptStructureModel):
    id: UUID
    block_key: UUID
    block_order: int
    block_type: str
    text: str
    source_version_id: UUID | None
    source_start_codepoint: int | None
    source_end_codepoint: int | None
    source_anchor_digest: str | None
    lines: list[ScriptLineRead] = Field(default_factory=list)


class ScriptSceneRead(ScriptStructureModel):
    id: UUID
    scene_key: UUID
    scene_order: int
    heading: str
    location_text: str
    interior_exterior: str
    time_text: str
    source_version_id: UUID | None
    source_start_codepoint: int | None
    source_end_codepoint: int | None
    source_anchor_digest: str | None
    blocks: list[ScriptBlockRead] = Field(default_factory=list)


class StructuredScriptVersionRead(ScriptStructureModel):
    id: UUID
    structured_script_id: UUID
    episode_id: UUID
    version_no: int
    legacy_script_id: UUID | None
    legacy_script_revision_no: int | None
    format_tier: str
    source_version_id: UUID | None
    outline_version_id: UUID | None
    schema_version: int
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    scenes: list[ScriptSceneRead] = Field(default_factory=list)
    plain_text: str = ""
