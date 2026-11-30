from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StoryModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True, extra="forbid")


class SourceDocumentCreate(StoryModel):
    title: str = Field(min_length=1, max_length=180)
    source_kind: str = Field(min_length=1, max_length=20)
    display_language: str = Field(default="zh-CN", min_length=2, max_length=20)
    text_content: str


class SourceDocumentRead(StoryModel):
    id: UUID
    project_id: UUID
    title: str
    source_kind: str
    display_language: str
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class SourceDocumentListRead(StoryModel):
    items: list[SourceDocumentRead]
    total: int


class SourceVersionCreate(StoryModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    text_content: str
    make_current: bool = True
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> SourceVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class SourceVersionRead(StoryModel):
    id: UUID
    project_id: UUID
    source_document_id: UUID
    version_no: int
    title: str
    source_kind: str
    format: str
    encoding: str
    normalizer_version: str
    parser_version: str
    text_content: str
    content_digest: str
    parse_outcome: str
    warning_summary: str
    error_summary: str
    created_by: str
    created_at: datetime


class SourceAnchorRead(StoryModel):
    id: UUID
    source_version_id: UUID
    paragraph_index: int
    paragraph_path: str
    start_codepoint: int
    end_codepoint: int
    snippet: str
    anchor_digest: str
    prefix_hash: str
    suffix_hash: str
    validation_status: str
    created_at: datetime


class VersionActivation(StoryModel):
    base_revision: int = Field(ge=1)
    expected_current_version_id: UUID | None


class StoryRuleInput(StoryModel):
    rule_type: str = Field(min_length=1, max_length=20)
    ordinal: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=2000)


class StoryRuleRead(StoryRuleInput):
    id: UUID


class StoryBibleRead(StoryModel):
    id: UUID
    project_id: UUID
    current_version_id: UUID | None
    revision: int
    status: str
    created_at: datetime
    updated_at: datetime


class StoryBibleVersionCreate(StoryModel):
    premise: str = Field(default="", max_length=20_000)
    theme: str = Field(default="", max_length=10_000)
    logline: str = Field(default="", max_length=10_000)
    worldview: str = Field(default="", max_length=30_000)
    core_conflict: str = Field(default="", max_length=10_000)
    narrative_voice: str = Field(default="", max_length=10_000)
    tone: str = Field(default="", max_length=10_000)
    visual_premise: str = Field(default="", max_length=20_000)
    source_version_id: UUID | None = None
    rules: list[StoryRuleInput] = Field(default_factory=list, max_length=100)
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> StoryBibleVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class StoryBibleVersionRead(StoryModel):
    id: UUID
    story_bible_id: UUID
    version_no: int
    premise: str
    theme: str
    logline: str
    worldview: str
    core_conflict: str
    narrative_voice: str
    tone: str
    visual_premise: str
    source_version_id: UUID | None
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    rules: list[StoryRuleRead] = Field(default_factory=list)


class CharacterBibleCreate(StoryModel):
    asset_id: UUID


class CharacterBibleRead(StoryModel):
    id: UUID
    project_id: UUID
    asset_id: UUID
    current_version_id: UUID | None
    revision: int
    status: str
    created_at: datetime
    updated_at: datetime


class CharacterBibleListRead(StoryModel):
    items: list[CharacterBibleRead]
    total: int


class CharacterBibleVersionCreate(StoryModel):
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
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> CharacterBibleVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class CharacterBibleVersionRead(StoryModel):
    id: UUID
    character_bible_id: UUID
    version_no: int
    role_function: str
    public_identity: str
    private_identity: str
    age_context: str
    goal: str
    motivation: str
    flaw: str
    growth_arc: str
    key_experience: str
    secret: str
    knowledge_rule: str
    restriction_rule: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class CharacterRelationshipCreate(StoryModel):
    from_character_asset_id: UUID
    to_character_asset_id: UUID
    relation_key: str = Field(min_length=1, max_length=80)
    direction_type: str = Field(default="DIRECTED", min_length=1, max_length=20)


class CharacterRelationshipRead(StoryModel):
    id: UUID
    project_id: UUID
    from_character_asset_id: UUID
    to_character_asset_id: UUID
    relation_key: str
    direction_type: str
    current_version_id: UUID | None
    revision: int
    status: str
    created_at: datetime
    updated_at: datetime


class CharacterRelationshipListRead(StoryModel):
    items: list[CharacterRelationshipRead]
    total: int


class CharacterRelationshipVersionCreate(StoryModel):
    relation_type: str = Field(min_length=1, max_length=120)
    summary: str = Field(default="", max_length=20_000)
    public_summary: str = Field(default="", max_length=20_000)
    private_truth: str = Field(default="", max_length=20_000)
    intensity: int = Field(default=50, ge=0, le=100)
    start_event_ref: str = Field(default="", max_length=10_000)
    end_event_ref: str = Field(default="", max_length=10_000)
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self) -> CharacterRelationshipVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class CharacterRelationshipVersionRead(StoryModel):
    id: UUID
    character_relationship_id: UUID
    version_no: int
    relation_type: str
    summary: str
    public_summary: str
    private_truth: str
    intensity: int
    start_event_ref: str
    end_event_ref: str
    content_digest: str
    created_by: str
    created_at: datetime


class OutlineCharacterInput(StoryModel):
    character_asset_id: UUID
    role_in_episode: str = Field(default="", max_length=120)
    ordinal: int = Field(ge=0)


class OutlineSourceInput(StoryModel):
    source_version_id: UUID
    start_codepoint: int = Field(ge=0)
    end_codepoint: int = Field(gt=0)
    anchor_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    ordinal: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_range(self) -> OutlineSourceInput:
        if self.end_codepoint <= self.start_codepoint:
            raise ValueError("end_codepoint 必须大于 start_codepoint")
        return self


class EpisodeOutlineRead(StoryModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    current_version_id: UUID | None
    revision: int
    status: str
    created_at: datetime
    updated_at: datetime


class EpisodeOutlineVersionCreate(StoryModel):
    title: str = Field(min_length=1, max_length=180)
    hook: str = Field(default="", max_length=10_000)
    summary: str = Field(default="", max_length=20_000)
    core_event: str = Field(default="", max_length=10_000)
    conflict: str = Field(default="", max_length=10_000)
    climax: str = Field(default="", max_length=10_000)
    ending_hook: str = Field(default="", max_length=10_000)
    target_duration_seconds: int | None = Field(default=None, ge=1, le=7200)
    characters: list[OutlineCharacterInput] = Field(default_factory=list, max_length=100)
    sources: list[OutlineSourceInput] = Field(default_factory=list, max_length=20)
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_sources_and_current(self) -> EpisodeOutlineVersionCreate:
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        source_versions = {source.source_version_id for source in self.sources}
        if len(source_versions) > 1:
            raise ValueError("本批 Outline 只能绑定一个 SourceVersion")
        return self


class EpisodeOutlineCharacterRead(StoryModel):
    character_asset_id: UUID
    role_in_episode: str
    ordinal: int


class EpisodeOutlineSourceRead(StoryModel):
    source_version_id: UUID
    start_codepoint: int
    end_codepoint: int
    anchor_digest: str
    ordinal: int


class EpisodeOutlineVersionRead(StoryModel):
    id: UUID
    episode_outline_id: UUID
    version_no: int
    title: str
    hook: str
    summary: str
    core_event: str
    conflict: str
    climax: str
    ending_hook: str
    target_duration_seconds: int | None
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    characters: list[EpisodeOutlineCharacterRead] = Field(default_factory=list)
    sources: list[EpisodeOutlineSourceRead] = Field(default_factory=list)
