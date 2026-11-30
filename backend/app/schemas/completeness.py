from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class CompletenessModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", str_strip_whitespace=True)


ProductionType = Literal["LIVE_ACTION", "ANIME_2D", "ANIME_3D", "MOTION_COMIC"]
MemberRole = Literal["OWNER", "EDITOR", "REVIEWER", "VIEWER"]


class ProjectTypeConversionPreview(CompletenessModel):
    project_id: UUID
    current_type: str
    target_type: ProductionType
    profile_revision: int
    counts: dict[str, int]
    blocked: bool
    blockers: list[str]
    warnings: list[str]
    preview_digest: str


class ProjectTypeConversionRequest(CompletenessModel):
    target_type: ProductionType
    base_revision: int = Field(ge=1)
    expected_current_type: str
    preview_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    confirm: Literal[True]


class ProjectTypeConversionRead(CompletenessModel):
    event_id: UUID
    project_id: UUID
    from_type: str
    to_type: str
    profile_revision: int
    counts: dict[str, int]
    actor_ref: str
    created_at: datetime


class ProjectMembershipCreate(CompletenessModel):
    user_ref: str = Field(min_length=1, max_length=120)
    role: MemberRole


class ProjectMembershipRead(CompletenessModel):
    id: UUID
    project_id: UUID
    user_ref: str
    role: MemberRole
    status: str
    created_at: datetime


class ScriptParseRequest(CompletenessModel):
    episode_id: UUID
    script_revision_no: int | None = Field(default=None, ge=1)


class ScriptParseSceneInput(CompletenessModel):
    heading: str = Field(min_length=1, max_length=240)
    location_text: str = ""
    interior_exterior: Literal["INTERIOR", "EXTERIOR", "MIXED", ""] = ""
    time_text: str = ""
    source_excerpt: str = ""
    blocks: list[ScriptParseBlockInput] = Field(default_factory=list)


class ScriptParseLineInput(CompletenessModel):
    line_type: Literal["ACTION", "DIALOGUE", "VOICE_OVER", "PARENTHETICAL"]
    speaker_name_hint: str = ""
    text: str = Field(min_length=1, max_length=20_000)
    source_excerpt: str = ""
    estimated_duration_ms: int | None = Field(default=None, ge=0)


class ScriptParseBlockInput(CompletenessModel):
    block_type: Literal["ACTION", "DIALOGUE", "TRANSITION", "NOTE"]
    text: str = Field(min_length=1, max_length=50_000)
    source_excerpt: str = ""
    lines: list[ScriptParseLineInput] = Field(default_factory=list)


class ScriptParseCandidate(CompletenessModel):
    candidate_type: Literal["CHARACTER", "SCENE", "PROP", "COSTUME", "EVENT", "SHOT"]
    name_hint: str = Field(min_length=1, max_length=240)
    matched_asset_id: UUID | None = None
    unresolved: bool = True
    evidence: str = ""


class ScriptParseDraftCreate(CompletenessModel):
    episode_id: UUID
    script_revision_no: int = Field(ge=1)
    scenes: list[ScriptParseSceneInput] = Field(min_length=1, max_length=100)
    candidates: list[ScriptParseCandidate] = Field(default_factory=list, max_length=500)
    source_excerpt: str = ""


class ScriptParseDraftRead(CompletenessModel):
    id: UUID
    project_id: UUID
    script_id: UUID
    script_revision_no: int
    episode_id: UUID
    status: str
    source_digest: str
    payload: dict[str, object]
    model_name: str
    input_tokens: int
    output_tokens: int
    duration_ms: int
    confirmed_version_id: UUID | None
    created_at: datetime
    confirmed_at: datetime | None


class ScriptParseConfirmRequest(CompletenessModel):
    base_revision: int = Field(ge=1)
    expected_current_version_id: UUID | None


class ContinuityFindingInput(CompletenessModel):
    episode_id: UUID | None = None
    scene_id: UUID | None = None
    shot_id: UUID | None = None
    asset_id: UUID | None = None
    issue_type: Literal[
        "CHARACTER", "COSTUME", "PROP", "SPACE", "TIME", "KNOWLEDGE", "DIALOGUE", "VISUAL"
    ]
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    description: str = Field(min_length=1, max_length=20_000)
    suggestion: str = Field(default="", max_length=20_000)
    evidence_ids: list[UUID] = Field(default_factory=list, max_length=100)


class ContinuityScanDraftCreate(CompletenessModel):
    episode_id: UUID
    findings: list[ContinuityFindingInput] = Field(default_factory=list, max_length=100)


class ContinuityScanDraftRead(CompletenessModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    status: str
    input_digest: str
    findings: list[dict[str, object]]
    model_name: str
    input_tokens: int
    output_tokens: int
    duration_ms: int
    confirmed_issue_ids: list[str]
    created_at: datetime
    confirmed_at: datetime | None


class ContinuityScanConfirmRequest(CompletenessModel):
    selected_indexes: list[int] = Field(min_length=1, max_length=100)


class PromptAdapterRead(CompletenessModel):
    adapter_key: str
    adapter_version: int
    production_type: str
    generation_purpose: str
    supported_purposes: list[str]
    capability_snapshot: dict[str, object]


class ShotTransformRequest(CompletenessModel):
    base_revision: int = Field(ge=1)
    expected_current_version_id: UUID | None
    split_at_ms: int | None = Field(default=None, ge=100)

    @model_validator(mode="after")
    def require_split_point(self) -> ShotTransformRequest:
        if self.split_at_ms is None:
            raise ValueError("拆分镜头必须提供 split_at_ms")
        return self


class ShotMergeRequest(CompletenessModel):
    target_shot_id: UUID
    base_revision: int = Field(ge=1)
    expected_current_version_id: UUID | None


class ScriptImpactSummary(CompletenessModel):
    source_version_id: UUID
    shots: int = Field(ge=0)
    prompts: int = Field(ge=0)
    artifacts: int = Field(ge=0)
    downstream_artifacts: int = Field(ge=0)


class ScriptVersionDiffRead(CompletenessModel):
    from_version_id: UUID
    to_version_id: UUID
    unified_diff: str
    added_lines: int
    removed_lines: int
    impact: ScriptImpactSummary


class StructuredScriptRewriteRequest(CompletenessModel):
    source_version_id: UUID
    target_type: Literal["SCENE", "CHARACTER", "DIALOGUE"]
    target_id: UUID
    instruction: str = Field(min_length=1, max_length=20_000)


class StructuredScriptRewritePatch(CompletenessModel):
    target_line_id: UUID
    text: str = Field(min_length=1, max_length=20_000)


class StructuredScriptRewriteOutput(CompletenessModel):
    summary: str = Field(min_length=1, max_length=10_000)
    scene_heading: str | None = Field(default=None, max_length=240)
    patches: list[StructuredScriptRewritePatch] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def require_scene_or_patch_change(self) -> StructuredScriptRewriteOutput:
        if not self.patches and self.scene_heading is None:
            raise ValueError("局部重写至少需要 Line patch 或 Scene 标题变更")
        return self


class StructuredScriptRewritePatchRead(CompletenessModel):
    target_line_id: UUID
    original_text: str
    proposed_text: str


class StructuredScriptRewriteDraftRead(CompletenessModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    source_structured_script_version_id: UUID
    target_type: str
    target_id: UUID
    instruction: str
    status: str
    summary: str
    scene_heading: str | None
    patches: list[StructuredScriptRewritePatchRead]
    impact: ScriptImpactSummary
    source_digest: str
    request_digest: str
    model_name: str
    input_tokens: int
    output_tokens: int
    duration_ms: int
    confirmed_version_id: UUID | None
    created_at: datetime
    confirmed_at: datetime | None


class StructuredScriptRewriteConfirmRequest(CompletenessModel):
    base_revision: int = Field(ge=1)
    expected_current_version_id: UUID | None
