from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GovernanceModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


class CurrentVersionMutation(GovernanceModel):
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current(self):
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class PromptCreate(GovernanceModel):
    name: str = Field(min_length=1, max_length=160)
    purpose: str = Field(min_length=1, max_length=80)
    target_type: Literal[
        "SCRIPT",
        "EPISODE",
        "SCENE",
        "SHOT",
        "STORYBOARD",
        "ASSET",
        "ASSET_VERSION",
        "CHARACTER_STATE",
    ]
    target_id: UUID


class StablePromptRead(GovernanceModel):
    id: UUID
    project_id: UUID
    name: str
    purpose: str
    target_type: str
    target_id: UUID
    current_version_id: UUID | None
    revision: int
    status: str
    created_at: datetime
    updated_at: datetime


class PromptReferenceInput(GovernanceModel):
    slot_key: str = Field(min_length=1, max_length=80)
    role: str = Field(min_length=1, max_length=80)
    source_type: Literal[
        "ASSET_VERSION",
        "ASSET_VARIANT_VERSION",
        "CHARACTER_STATE_VERSION",
        "CHARACTER_OUTFIT_VERSION",
        "STRUCTURED_SCRIPT_VERSION",
        "SCENE_VERSION",
        "SHOT_VERSION",
        "STORYBOARD_VERSION",
        "PROMPT_VERSION",
        "PRODUCTION_ARTIFACT_VERSION",
        "MEDIA",
    ]
    source_id: UUID
    source_version_id: UUID | None = None
    required: bool = True
    ordinal: int = Field(ge=0)


class PromptConstraintInput(GovernanceModel):
    constraint_type: Literal["NEGATIVE", "CONTINUITY", "CONTENT", "PLATFORM"]
    text: str = Field(min_length=1, max_length=20_000)
    ordinal: int = Field(ge=0)


class PromptVersionCreate(CurrentVersionMutation):
    instruction: str = Field(min_length=1, max_length=50_000)
    negative_prompt: str = Field(default="", max_length=20_000)
    adapter_key: str = Field(default="", max_length=80)
    adapter_version: int = Field(default=0, ge=0)
    generation_purpose: str = Field(default="", max_length=40)
    generation_task_ref: UUID | None = None
    schema_version: int = Field(default=1, ge=1, le=100)
    references: list[PromptReferenceInput] = Field(default_factory=list, max_length=100)
    constraints: list[PromptConstraintInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_lists(self):
        keys = [ref.slot_key for ref in self.references]
        ordinals = [ref.ordinal for ref in self.references]
        constraint_ordinals = [(item.constraint_type, item.ordinal) for item in self.constraints]
        if len(keys) != len(set(keys)) or len(ordinals) != len(set(ordinals)):
            raise ValueError("Prompt reference slot_key/ordinal 必须唯一")
        if len(constraint_ordinals) != len(set(constraint_ordinals)):
            raise ValueError("Prompt constraint 类型/ordinal 必须唯一")
        return self


class PromptReferenceRead(PromptReferenceInput):
    source_content_digest: str


class PromptVersionRead(GovernanceModel):
    id: UUID
    project_id: UUID
    prompt_id: UUID
    version_no: int
    instruction: str
    negative_prompt: str
    adapter_key: str
    adapter_version: int
    generation_purpose: str
    generation_task_ref: UUID | None
    schema_version: int
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    references: list[PromptReferenceRead]
    constraints: list[PromptConstraintInput]


class ReviewEvidenceInput(GovernanceModel):
    source_type: Literal[
        "ASSET_VERSION",
        "ASSET_VARIANT_VERSION",
        "CHARACTER_STATE_VERSION",
        "CHARACTER_OUTFIT_VERSION",
        "STRUCTURED_SCRIPT_VERSION",
        "SCENE_VERSION",
        "SHOT_VERSION",
        "STORYBOARD_VERSION",
        "PROMPT_VERSION",
        "PRODUCTION_ARTIFACT_VERSION",
        "MEDIA",
    ]
    source_id: UUID
    source_version_id: UUID | None = None
    role: str = Field(min_length=1, max_length=80)
    ordinal: int = Field(ge=0)


class ReviewDecisionCreate(GovernanceModel):
    target_type: Literal[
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
    ]
    target_id: UUID
    target_version_id: UUID
    review_type: str = Field(min_length=1, max_length=80)
    decision: Literal["APPROVED", "REJECTED", "CHANGES_REQUESTED"]
    reviewer_ref: str = Field(min_length=1, max_length=120)
    reviewer_role: str = Field(min_length=1, max_length=80)
    note: str = Field(default="", max_length=20_000)
    supersedes_review_id: UUID | None = None
    evidence: list[ReviewEvidenceInput] = Field(default_factory=list, max_length=100)
    extra_evidence: dict[str, Any] = Field(default_factory=dict)
    extra_evidence_schema_version: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_evidence(self):
        if len(self.extra_evidence) > 16_384:
            raise ValueError("extra_evidence 过大")
        ordinals = [ref.ordinal for ref in self.evidence]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("review evidence ordinal 必须唯一")
        return self


class ReviewEvidenceRead(ReviewEvidenceInput):
    source_content_digest: str


class ReviewDecisionRead(GovernanceModel):
    id: UUID
    project_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    target_content_digest: str
    target_basis_digest: str
    review_type: str
    decision: str
    reviewer_ref: str
    reviewer_role: str
    note: str
    decided_at: datetime
    supersedes_review_id: UUID | None
    created_by: str
    evidence: list[ReviewEvidenceRead]


class LockRequest(GovernanceModel):
    locked_by: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=20_000)


class UnlockRequest(LockRequest):
    pass


class VersionLockRead(GovernanceModel):
    id: UUID
    project_id: UUID
    target_type: str
    target_id: UUID
    target_version_id: UUID
    target_content_digest: str
    target_basis_digest: str
    review_decision_id: UUID
    status: str
    locked_by: str
    lock_reason: str
    released_by: str | None
    release_reason: str | None
    released_at: datetime | None
    created_at: datetime


class ContinuityIssueCreate(GovernanceModel):
    episode_id: UUID | None = None
    scene_id: UUID | None = None
    shot_id: UUID | None = None
    asset_id: UUID | None = None
    issue_type: Literal[
        "CHARACTER",
        "COSTUME",
        "PROP",
        "SPACE",
        "TIME",
        "KNOWLEDGE",
        "DIALOGUE",
        "VISUAL",
    ]
    severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    description: str = Field(min_length=1, max_length=20_000)
    source_version_type: str | None = Field(default=None, max_length=40)
    source_version_id: UUID | None = None
    downstream_version_type: str | None = Field(default=None, max_length=40)
    downstream_version_id: UUID | None = None
    evidence: list[ReviewEvidenceInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_version_refs(self):
        for version_type, version_id, label in (
            (
                self.source_version_type,
                self.source_version_id,
                "source",
            ),
            (
                self.downstream_version_type,
                self.downstream_version_id,
                "downstream",
            ),
        ):
            if (version_type is None) != (version_id is None):
                raise ValueError(f"{label} version type/id 必须同时提供")
        return self


class ContinuityIssueRead(GovernanceModel):
    id: UUID
    project_id: UUID
    episode_id: UUID | None
    scene_id: UUID | None
    shot_id: UUID | None
    asset_id: UUID | None
    issue_type: str
    severity: str
    description: str
    status: str
    source_version_type: str | None
    source_version_id: UUID | None
    downstream_version_type: str | None
    downstream_version_id: UUID | None
    resolved_by: str | None
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    evidence: list[ReviewEvidenceRead]


class ContinuityStatusChange(GovernanceModel):
    status: Literal["OPEN", "ACKNOWLEDGED", "RESOLVED", "WAIVED"]
    actor_ref: str = Field(min_length=1, max_length=120)
    note: str = Field(default="", max_length=20_000)


class ContinuityEventRead(GovernanceModel):
    id: UUID
    issue_id: UUID
    seq: int
    previous_status: str | None
    status: str
    actor_ref: str
    note: str
    created_at: datetime


class ArtifactCreate(GovernanceModel):
    name: str = Field(min_length=1, max_length=160)
    artifact_type: str = Field(min_length=1, max_length=80)
    target_type: Literal[
        "SCRIPT",
        "EPISODE",
        "SCENE",
        "SHOT",
        "STORYBOARD",
        "ASSET",
        "ASSET_VERSION",
        "CHARACTER_STATE",
        "PROMPT",
    ]
    target_id: UUID


class ArtifactInputSpec(GovernanceModel):
    source_type: Literal[
        "ASSET_VERSION",
        "ASSET_VARIANT_VERSION",
        "CHARACTER_STATE_VERSION",
        "CHARACTER_OUTFIT_VERSION",
        "STRUCTURED_SCRIPT_VERSION",
        "SCENE_VERSION",
        "SHOT_VERSION",
        "STORYBOARD_VERSION",
        "PROMPT_VERSION",
        "PRODUCTION_ARTIFACT_VERSION",
        "MEDIA",
    ]
    source_id: UUID
    source_version_id: UUID | None = None
    role: str = Field(min_length=1, max_length=80)
    ordinal: int = Field(ge=0)


class ArtifactMediaSpec(GovernanceModel):
    media_id: UUID
    role: str = Field(default="REFERENCE", min_length=1, max_length=80)
    ordinal: int = Field(ge=0)


class ArtifactVersionCreate(CurrentVersionMutation):
    payload_type: str = Field(min_length=1, max_length=80)
    payload: dict[str, Any] = Field(default_factory=dict)
    payload_schema_version: int = Field(default=1, ge=1)
    summary: str = Field(default="", max_length=20_000)
    inputs: list[ArtifactInputSpec] = Field(default_factory=list, max_length=100)
    media: list[ArtifactMediaSpec] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_lists(self):
        if len(self.payload) > 16_384:
            raise ValueError("Artifact payload 过大")
        input_ordinals = [item.ordinal for item in self.inputs]
        media_ordinals = [item.ordinal for item in self.media]
        if len(input_ordinals) != len(set(input_ordinals)):
            raise ValueError("Artifact input ordinal 必须唯一")
        if len(media_ordinals) != len(set(media_ordinals)):
            raise ValueError("Artifact media ordinal 必须唯一")
        return self


class ArtifactInputRead(ArtifactInputSpec):
    source_content_digest: str


class ArtifactMediaRead(ArtifactMediaSpec):
    media_sha256: str


class ArtifactStableRead(GovernanceModel):
    id: UUID
    project_id: UUID
    name: str
    artifact_type: str
    target_type: str
    target_id: UUID
    current_version_id: UUID | None
    revision: int
    currency_status: str
    status: str
    created_at: datetime
    updated_at: datetime


class ArtifactVersionRead(GovernanceModel):
    id: UUID
    project_id: UUID
    artifact_id: UUID
    version_no: int
    payload_type: str
    payload: dict[str, Any]
    payload_schema_version: int
    summary: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    inputs: list[ArtifactInputRead]
    media: list[ArtifactMediaRead]


class ArtifactDependencyCreate(GovernanceModel):
    upstream_artifact_version_id: UUID | None = None
    upstream_business_type: (
        Literal[
            "ASSET_VERSION",
            "ASSET_VARIANT_VERSION",
            "CHARACTER_STATE_VERSION",
            "CHARACTER_OUTFIT_VERSION",
            "STRUCTURED_SCRIPT_VERSION",
            "SCENE_VERSION",
            "SHOT_VERSION",
            "STORYBOARD_VERSION",
            "PROMPT_VERSION",
            "PRODUCTION_ARTIFACT_VERSION",
            "MEDIA",
        ]
        | None
    ) = None
    upstream_business_id: UUID | None = None
    upstream_business_version_id: UUID | None = None
    downstream_artifact_version_id: UUID
    relation_type: str = Field(min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_upstream(self):
        artifact = self.upstream_artifact_version_id is not None
        business = (
            self.upstream_business_type is not None
            and self.upstream_business_id is not None
            and self.upstream_business_version_id is not None
        )
        if artifact == business:
            raise ValueError("upstream 必须且只能提供 ArtifactVersion 或业务版本")
        if self.upstream_artifact_version_id == self.downstream_artifact_version_id:
            raise ValueError("Artifact dependency 不得自环")
        return self


class ArtifactDependencyRead(GovernanceModel):
    id: UUID
    project_id: UUID
    upstream_artifact_version_id: UUID | None
    upstream_business_type: str | None
    upstream_business_id: UUID | None
    upstream_business_version_id: UUID | None
    downstream_artifact_version_id: UUID
    relation_type: str
    ordinal: int
    created_at: datetime


class StaleTrigger(GovernanceModel):
    trigger_type: Literal["BUSINESS_VERSION", "ARTIFACT_VERSION"]
    source_type: Literal[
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
    source_version_id: UUID
    actor_ref: str = Field(default="development-user", min_length=1, max_length=120)


class RecalculateArtifact(GovernanceModel):
    actor_ref: str = Field(default="development-user", min_length=1, max_length=120)
