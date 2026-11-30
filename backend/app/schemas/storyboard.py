from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StoryboardModel(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        extra="forbid",
    )


class CurrentVersionMutation(StoryboardModel):
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self):
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class StableRead(StoryboardModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    name: str
    item_order: int | None = None
    scene_id: UUID | None = None
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class ReorderRequest(StoryboardModel):
    ordered_ids: list[UUID] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def reject_duplicate_ids(self):
        if len(self.ordered_ids) != len(set(self.ordered_ids)):
            raise ValueError("ordered_ids 不得重复")
        return self


class SceneCreate(StoryboardModel):
    episode_id: UUID
    name: str = Field(min_length=1, max_length=160)
    scene_order: int = Field(default=0, ge=0)


class SceneAssetRefInput(StoryboardModel):
    scene_asset_id: UUID
    asset_version_id: UUID
    variant_version_id: UUID | None = None
    role: str = Field(default="PRIMARY", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class SceneCharacterRefInput(StoryboardModel):
    character_asset_id: UUID
    character_asset_version_id: UUID
    character_state_version_id: UUID | None = None
    role: str = Field(default="PARTICIPANT", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class ScenePropRefInput(StoryboardModel):
    prop_asset_id: UUID
    asset_version_id: UUID
    variant_version_id: UUID | None = None
    role: str = Field(default="PRIMARY", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class SceneScriptLinkInput(StoryboardModel):
    structured_script_version_id: UUID
    script_scene_id: UUID
    ordinal: int = Field(default=0, ge=0)


class SceneVersionCreate(CurrentVersionMutation):
    scene_order: int = Field(ge=0)
    title: str = Field(min_length=1, max_length=200)
    dramatic_purpose: str = Field(default="", max_length=20_000)
    summary: str = Field(default="", max_length=20_000)
    time_text: str = Field(default="", max_length=120)
    location_text: str = Field(default="", max_length=240)
    interior_exterior: Literal["INTERIOR", "EXTERIOR", "MIXED", "UNSPECIFIED"] = "UNSPECIFIED"
    conflict: str = Field(default="", max_length=20_000)
    turning_point: str = Field(default="", max_length=20_000)
    entrance_state: str = Field(default="", max_length=20_000)
    exit_state: str = Field(default="", max_length=20_000)
    scene_assets: list[SceneAssetRefInput] = Field(default_factory=list, max_length=50)
    characters: list[SceneCharacterRefInput] = Field(default_factory=list, max_length=100)
    props: list[ScenePropRefInput] = Field(default_factory=list, max_length=100)
    script_scenes: list[SceneScriptLinkInput] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def unique_ordinals(self):
        for name, rows in (
            ("scene_assets", self.scene_assets),
            ("characters", self.characters),
            ("props", self.props),
            ("script_scenes", self.script_scenes),
        ):
            ordinals = [row.ordinal for row in rows]
            if len(ordinals) != len(set(ordinals)):
                raise ValueError(f"{name} ordinal 必须唯一")
        return self


class SceneVersionRead(StoryboardModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    scene_id: UUID
    version_no: int
    scene_order: int
    title: str
    dramatic_purpose: str
    summary: str
    time_text: str
    location_text: str
    interior_exterior: str
    conflict: str
    turning_point: str
    entrance_state: str
    exit_state: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    scene_assets: list[SceneAssetRefInput] = Field(default_factory=list)
    characters: list[SceneCharacterRefInput] = Field(default_factory=list)
    props: list[ScenePropRefInput] = Field(default_factory=list)
    script_scenes: list[SceneScriptLinkInput] = Field(default_factory=list)


class StoryEventCreate(StoryboardModel):
    episode_id: UUID
    scene_id: UUID | None = None
    name: str = Field(min_length=1, max_length=160)
    event_order: int = Field(default=0, ge=0)


class StoryEventParticipantInput(StoryboardModel):
    character_asset_id: UUID
    character_asset_version_id: UUID
    character_state_version_id: UUID | None = None
    role: str = Field(default="PARTICIPANT", min_length=1, max_length=80)
    knowledge_before: str = Field(default="", max_length=20_000)
    knowledge_after: str = Field(default="", max_length=20_000)
    action_decision: str = Field(default="", max_length=20_000)
    prop_ownership_state: str = Field(default="", max_length=20_000)
    ordinal: int = Field(default=0, ge=0)


class StoryEventLineRefInput(StoryboardModel):
    structured_script_version_id: UUID
    script_line_id: UUID
    role: str = Field(default="SOURCE", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class StoryEventVersionCreate(CurrentVersionMutation):
    scene_id: UUID | None = None
    title: str = Field(min_length=1, max_length=200)
    event_type: str = Field(min_length=1, max_length=80)
    summary: str = Field(default="", max_length=20_000)
    trigger_reason: str = Field(default="", max_length=20_000)
    outcome: str = Field(default="", max_length=20_000)
    hook: str = Field(default="", max_length=20_000)
    state_before_digest: str = Field(default="", max_length=64)
    state_after_digest: str = Field(default="", max_length=64)
    participants: list[StoryEventParticipantInput] = Field(default_factory=list, max_length=100)
    script_lines: list[StoryEventLineRefInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def unique_ordinals(self):
        for name, rows in (
            ("participants", self.participants),
            ("script_lines", self.script_lines),
        ):
            ordinals = [row.ordinal for row in rows]
            if len(ordinals) != len(set(ordinals)):
                raise ValueError(f"{name} ordinal 必须唯一")
        return self


class StoryEventVersionRead(StoryboardModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    event_id: UUID
    version_no: int
    scene_id: UUID | None
    title: str
    event_type: str
    summary: str
    trigger_reason: str
    outcome: str
    hook: str
    state_before_digest: str
    state_after_digest: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    participants: list[StoryEventParticipantInput] = Field(default_factory=list)
    script_lines: list[StoryEventLineRefInput] = Field(default_factory=list)


class ShotCreate(StoryboardModel):
    episode_id: UUID
    scene_id: UUID
    name: str = Field(min_length=1, max_length=160)
    shot_order: int = Field(default=0, ge=0)


class ShotAssetRefInput(StoryboardModel):
    asset_id: UUID
    asset_version_id: UUID
    variant_version_id: UUID | None = None
    character_state_version_id: UUID | None = None
    role: str = Field(default="REFERENCE", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class ShotScriptLineRefInput(StoryboardModel):
    structured_script_version_id: UUID
    script_line_id: UUID
    role: str = Field(default="SOURCE", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class ShotContinuityRefInput(StoryboardModel):
    related_shot_id: UUID
    relation_type: Literal["PREVIOUS", "NEXT", "MATCH_ACTION", "REVERSE", "OTHER"]
    ordinal: int = Field(default=0, ge=0)
    note: str = Field(default="", max_length=20_000)


class ShotVersionCreate(CurrentVersionMutation):
    shot_size: str = Field(default="", max_length=80)
    angle: str = Field(default="", max_length=80)
    camera_position: str = Field(default="", max_length=20_000)
    movement: str = Field(default="", max_length=20_000)
    duration_ms: int | None = Field(default=None, ge=0)
    visual_action: str = Field(default="", max_length=20_000)
    dialogue_summary: str = Field(default="", max_length=20_000)
    sound_design: str = Field(default="", max_length=20_000)
    transition: str = Field(default="", max_length=20_000)
    production_notes: str = Field(default="", max_length=20_000)
    action_source_note: str = Field(default="", max_length=20_000)
    asset_refs: list[ShotAssetRefInput] = Field(default_factory=list, max_length=100)
    script_lines: list[ShotScriptLineRefInput] = Field(default_factory=list, max_length=100)
    continuity_refs: list[ShotContinuityRefInput] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_source_and_ordinals(self):
        if not self.script_lines and not self.action_source_note.strip():
            raise ValueError("Shot 必须引用 ScriptLine 或填写明确的动作来源说明")
        for name, rows in (
            ("asset_refs", self.asset_refs),
            ("script_lines", self.script_lines),
            ("continuity_refs", self.continuity_refs),
        ):
            ordinals = [row.ordinal for row in rows]
            if len(ordinals) != len(set(ordinals)):
                raise ValueError(f"{name} ordinal 必须唯一")
        return self


class ShotVersionRead(StoryboardModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    shot_id: UUID
    scene_id: UUID
    version_no: int
    production_type: str
    generation_route: str
    shot_size: str
    angle: str
    camera_position: str
    movement: str
    duration_ms: int | None
    visual_action: str
    dialogue_summary: str
    sound_design: str
    transition: str
    production_notes: str
    action_source_note: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    asset_refs: list[ShotAssetRefInput] = Field(default_factory=list)
    script_lines: list[ShotScriptLineRefInput] = Field(default_factory=list)
    continuity_refs: list[ShotContinuityRefInput] = Field(default_factory=list)


class StoryboardCreate(StoryboardModel):
    episode_id: UUID
    name: str = Field(min_length=1, max_length=160)


class StoryboardPanelMediaInput(StoryboardModel):
    media_id: UUID
    role: str = Field(default="REFERENCE", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class StoryboardPanelInput(StoryboardModel):
    panel_order: int = Field(ge=0)
    shot_version_id: UUID | None = None
    composition: str = Field(default="", max_length=20_000)
    action_description: str = Field(default="", max_length=20_000)
    dialogue_hint: str = Field(default="", max_length=20_000)
    sound_hint: str = Field(default="", max_length=20_000)
    transition_hint: str = Field(default="", max_length=20_000)
    duration_ms: int | None = Field(default=None, ge=0)
    rhythm_hint: str = Field(default="", max_length=120)
    media: list[StoryboardPanelMediaInput] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_media(self):
        targets = [(ref.media_id, ref.role) for ref in self.media]
        ordinals = [ref.ordinal for ref in self.media]
        if len(targets) != len(set(targets)):
            raise ValueError("同一 Panel 的媒体与 role 不得重复")
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("同一 Panel 的媒体 ordinal 必须唯一")
        return self


class StoryboardVersionCreate(CurrentVersionMutation):
    title: str = Field(min_length=1, max_length=200)
    aspect_ratio: str = Field(default="9:16", min_length=1, max_length=20)
    layout_template: str = Field(default="", max_length=80)
    range_start_ms: int = Field(default=0, ge=0)
    range_end_ms: int = Field(default=0, ge=0)
    summary: str = Field(default="", max_length=20_000)
    panels: list[StoryboardPanelInput] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_panels(self):
        if self.range_end_ms < self.range_start_ms:
            raise ValueError("range_end_ms 不能早于 range_start_ms")
        orders = [panel.panel_order for panel in self.panels]
        if len(orders) != len(set(orders)):
            raise ValueError("Storyboard panel_order 必须唯一")
        return self


class StoryboardPanelMediaRead(StoryboardPanelMediaInput):
    panel_id: UUID
    media_sha256: str


class StoryboardPanelRead(StoryboardPanelInput):
    id: UUID
    media: list[StoryboardPanelMediaRead] = Field(default_factory=list)


class StoryboardVersionRead(StoryboardModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    storyboard_id: UUID
    version_no: int
    title: str
    production_type: str
    aspect_ratio: str
    layout_template: str
    range_start_ms: int
    range_end_ms: int
    summary: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    panels: list[StoryboardPanelRead] = Field(default_factory=list)


class MotionComicSequenceCreate(StoryboardModel):
    episode_id: UUID
    name: str = Field(min_length=1, max_length=160)


class MotionComicSequencePanelInput(StoryboardModel):
    panel_id: UUID
    panel_version_id: UUID
    shot_version_id: UUID | None = None
    panel_order: int = Field(ge=0)
    reading_note: str = Field(default="", max_length=20_000)


class MotionComicSequenceVersionCreate(CurrentVersionMutation):
    title: str = Field(min_length=1, max_length=200)
    reading_order: Literal[
        "LEFT_TO_RIGHT", "RIGHT_TO_LEFT", "TOP_TO_BOTTOM", "BOTTOM_TO_TOP", "CUSTOM"
    ] = "LEFT_TO_RIGHT"
    section_summary: str = Field(default="", max_length=20_000)
    panels: list[MotionComicSequencePanelInput] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def validate_panels(self):
        orders = [panel.panel_order for panel in self.panels]
        if len(orders) != len(set(orders)):
            raise ValueError("MotionComicSequence panel_order 必须唯一")
        panel_ids = [panel.panel_id for panel in self.panels]
        if len(panel_ids) != len(set(panel_ids)):
            raise ValueError("MotionComicSequence 不得重复引用同一 Panel")
        return self


class MotionComicSequencePanelRead(MotionComicSequencePanelInput):
    id: UUID


class MotionComicSequenceVersionRead(StoryboardModel):
    id: UUID
    project_id: UUID
    episode_id: UUID
    sequence_id: UUID
    version_no: int
    title: str
    reading_order: str
    section_summary: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
    panels: list[MotionComicSequencePanelRead] = Field(default_factory=list)
