from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

TextGenerationTaskType = Literal[
    "STORY_DIRECTION_CARD",
    "CHARACTER_CARD",
    "EPISODE_OUTLINE",
    "SCRIPT_DRAFT",
    "STORYBOARD_BREAKDOWN",
    "CONTINUITY_CHECK",
    "LOCAL_REWRITE",
]

TextGenerationTargetType = Literal["PROJECT", "SCRIPT", "EPISODE", "ASSET", "STORYBOARD", "SHOT"]

TextGenerationQuality = Literal["FAST", "DEEP"]

TEXT_GENERATION_TASK_TYPES: tuple[str, ...] = (
    "STORY_DIRECTION_CARD",
    "CHARACTER_CARD",
    "EPISODE_OUTLINE",
    "SCRIPT_DRAFT",
    "STORYBOARD_BREAKDOWN",
    "CONTINUITY_CHECK",
    "LOCAL_REWRITE",
)


class TextGenerationModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", str_strip_whitespace=True)


class TextGenerationRequest(TextGenerationModel):
    task_type: TextGenerationTaskType
    target_type: TextGenerationTargetType
    target_id: UUID
    goal: str = Field(min_length=1, max_length=20_000)
    quality: TextGenerationQuality = "FAST"
    source_version_id: UUID | None = None
    parameters: dict[str, object] = Field(default_factory=dict)


class TextGenerationRegenerateRequest(TextGenerationModel):
    goal: str | None = Field(default=None, min_length=1, max_length=20_000)
    quality: TextGenerationQuality | None = None


class TextGenerationManualEditRequest(TextGenerationModel):
    structured_payload: dict[str, object]
    note: str = Field(default="", max_length=500)


class TextGenerationAcceptRequest(TextGenerationModel):
    expected_revision_no: int | None = Field(default=None, ge=1)


class TextGenerationRejectRequest(TextGenerationModel):
    reason: str = Field(default="", max_length=500)


# ---- Structured model outputs (validated by Pydantic before persisting) ----


class StoryDirectionCardOutput(TextGenerationModel):
    premise: str = Field(min_length=1, max_length=20_000)
    theme: str = Field(default="", max_length=10_000)
    logline: str = Field(default="", max_length=10_000)
    worldview: str = Field(default="", max_length=30_000)
    core_conflict: str = Field(default="", max_length=10_000)
    narrative_voice: str = Field(default="", max_length=10_000)
    tone: str = Field(default="", max_length=10_000)
    visual_premise: str = Field(default="", max_length=20_000)


class CharacterCardOutput(TextGenerationModel):
    role_function: str = Field(default="", max_length=10_000)
    public_identity: str = Field(default="", max_length=10_000)
    private_identity: str = Field(default="", max_length=10_000)
    age_context: str = Field(default="", max_length=5000)
    goal: str = Field(default="", max_length=10_000)
    motivation: str = Field(default="", max_length=10_000)
    flaw: str = Field(default="", max_length=10_000)
    growth_arc: str = Field(default="", max_length=10_000)
    key_experience: str = Field(default="", max_length=10_000)
    secret: str = Field(default="", max_length=10_000)
    knowledge_rule: str = Field(default="", max_length=10_000)
    restriction_rule: str = Field(default="", max_length=10_000)

    @model_validator(mode="after")
    def require_card_body(self) -> CharacterCardOutput:
        if not any(
            (
                self.role_function,
                self.public_identity,
                self.goal,
                self.motivation,
            )
        ):
            raise ValueError("角色卡至少需要角色功能、公开身份、目标或动机之一")
        return self


class EpisodeOutlineOutput(TextGenerationModel):
    title: str = Field(min_length=1, max_length=180)
    hook: str = Field(default="", max_length=10_000)
    summary: str = Field(default="", max_length=20_000)
    core_event: str = Field(default="", max_length=10_000)
    conflict: str = Field(default="", max_length=10_000)
    climax: str = Field(default="", max_length=10_000)
    ending_hook: str = Field(default="", max_length=10_000)
    target_duration_seconds: int | None = Field(default=None, ge=1, le=7200)


class ScriptDraftOutput(TextGenerationModel):
    title: str = Field(min_length=1, max_length=160)
    summary: str = Field(default="", max_length=10_000)
    content: str = Field(min_length=1, max_length=200_000)


class StoryboardShotOutput(TextGenerationModel):
    ordinal: int = Field(ge=0, le=200)
    shot_size: str = Field(default="", max_length=60)
    camera_movement: str = Field(default="", max_length=120)
    visual_action: str = Field(default="", max_length=10_000)
    dialogue_summary: str = Field(default="", max_length=10_000)
    transition: str = Field(default="", max_length=120)
    estimated_duration_ms: int | None = Field(default=None, ge=0, le=600_000)


class StoryboardBreakdownOutput(TextGenerationModel):
    summary: str = Field(default="", max_length=10_000)
    shots: list[StoryboardShotOutput] = Field(default_factory=list, max_length=120)


class ContinuityFindingOutput(TextGenerationModel):
    issue_type: Literal[
        "CHARACTER", "COSTUME", "PROP", "SPACE", "TIME", "KNOWLEDGE", "DIALOGUE", "VISUAL"
    ]
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    description: str = Field(min_length=1, max_length=20_000)
    suggestion: str = Field(default="", max_length=20_000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=100)


class ContinuityCheckOutput(TextGenerationModel):
    findings: list[ContinuityFindingOutput] = Field(default_factory=list, max_length=100)


class LocalRewriteSuggestion(TextGenerationModel):
    target_label: str = Field(default="", max_length=240)
    original_excerpt: str = Field(default="", max_length=20_000)
    suggested_text: str = Field(min_length=1, max_length=20_000)
    rationale: str = Field(default="", max_length=10_000)


class LocalRewriteOutput(TextGenerationModel):
    summary: str = Field(min_length=1, max_length=10_000)
    suggestions: list[LocalRewriteSuggestion] = Field(min_length=1, max_length=50)


# ---- API read models ----


class TextGenerationRevisionRead(TextGenerationModel):
    id: UUID
    revision_no: int
    origin: str
    task_profile: str
    input_summary: str
    context_refs: dict[str, object]
    source_version_id: UUID | None
    structured_payload: dict[str, object]
    diff_vs_previous: str
    model_name: str
    provider: str
    input_tokens: int
    output_tokens: int
    duration_ms: int
    request_id: str | None
    status: str
    error_code: str | None
    error_summary: str | None
    created_at: datetime


class TextGenerationImpactRead(TextGenerationModel):
    target_type: str
    episodes: int = Field(ge=0)
    scenes: int = Field(ge=0)
    shots: int = Field(ge=0)
    storyboards: int = Field(ge=0)
    prompts: int = Field(ge=0)
    artifacts: int = Field(ge=0)
    note: str = ""


class TextGenerationDraftRead(TextGenerationModel):
    id: UUID
    project_id: UUID
    task_type: str
    target_type: str
    target_id: UUID
    status: str
    current_revision_no: int
    accepted_version_id: UUID | None
    accepted_version_type: str | None
    accept_mode: str
    request_digest: str
    created_by: str
    created_at: datetime
    updated_at: datetime
    accepted_at: datetime | None
    impact: TextGenerationImpactRead
    revision: TextGenerationRevisionRead
    revisions: list[TextGenerationRevisionRead] = Field(default_factory=list)


class TextGenerationDraftListRead(TextGenerationModel):
    items: list[TextGenerationDraftRead]
    total: int


class TextGenerationAcceptResult(TextGenerationModel):
    draft_id: UUID
    status: str
    accepted_version_id: UUID | None
    accepted_version_type: str | None
    impact: TextGenerationImpactRead
    already_applied: bool = False


class TextGenerationTaskProfile(TextGenerationModel):
    key: str
    label: str
    quality: TextGenerationQuality
    description: str


class TextGenerationCostStatus(TextGenerationModel):
    status: str
    currency: str | None = None
    amount_minor: int | None = None
    note: str


class TextGenerationCapabilityRead(TextGenerationModel):
    available: bool
    unavailable_reason: str | None
    auto_model: bool
    task_profiles: list[TextGenerationTaskProfile]
    supported_task_types: list[str]
    cost: TextGenerationCostStatus
