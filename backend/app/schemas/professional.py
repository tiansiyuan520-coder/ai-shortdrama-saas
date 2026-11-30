from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ProfessionalModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True, extra="forbid")


class CurrentMutation(ProfessionalModel):
    make_current: bool = False
    base_revision: int | None = Field(default=None, ge=1)
    expected_current_version_id: UUID | None = None

    @model_validator(mode="after")
    def validate_current_mutation(self):
        if self.make_current and self.base_revision is None:
            raise ValueError("make_current=true 时必须提供 base_revision")
        return self


class ProfessionalMediaInput(ProfessionalModel):
    media_id: UUID
    role: str = Field(default="REFERENCE", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def normalize_role(self):
        self.role = self.role.strip().upper() or "REFERENCE"
        return self


class ProfessionalMediaRead(ProfessionalModel):
    id: UUID
    media_id: UUID
    display_name: str
    media_kind: str
    role: str
    ordinal: int
    media_sha256: str
    content_url: str


class StableRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    name: str
    character_asset_id: UUID | None = None
    scene_asset_id: UUID | None = None
    prop_asset_id: UUID | None = None
    design_id: UUID | None = None
    episode_id: UUID | None = None
    character_design_id: UUID | None = None
    panel_order: int | None = None
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class AnimeStyleBibleRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    status: str
    current_version_id: UUID | None
    revision: int
    created_at: datetime
    updated_at: datetime


class NamedStableCreate(ProfessionalModel):
    name: str = Field(min_length=1, max_length=160)


class AssetStableCreate(NamedStableCreate):
    asset_id: UUID


class LiveActionCharacterProfileCreate(AssetStableCreate):
    pass


class LiveActionCharacterProfileVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    variant_version_id: UUID | None = None
    outfit_version_id: UUID | None = None
    performer_description: str = Field(default="", max_length=20_000)
    performance_tone: str = Field(default="", max_length=20_000)
    speech_rhythm: str = Field(default="", max_length=20_000)
    accent: str = Field(default="", max_length=120)
    language: str = Field(default="", max_length=60)
    body_language: str = Field(default="", max_length=20_000)
    comedic_rhythm: str = Field(default="", max_length=20_000)
    emotion_rhythm: str = Field(default="", max_length=20_000)
    voice_description: str = Field(default="", max_length=20_000)
    makeup_hair_description: str = Field(default="", max_length=20_000)
    performance_direction: str = Field(default="", max_length=20_000)
    skin_tone_age_appearance: str = Field(default="", max_length=20_000)
    injury_effects: str = Field(default="", max_length=20_000)
    stunt_requirements: str = Field(default="", max_length=20_000)
    portrait_authorization_status: Literal[
        "UNKNOWN", "NOT_REQUIRED", "PENDING", "APPROVED", "EXPIRED"
    ] = "UNKNOWN"
    portrait_authorization_note: str = Field(default="", max_length=20_000)
    portrait_authorization_expires_on: date | None = None
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class LiveActionCharacterProfileVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    profile_id: UUID
    version_no: int
    character_asset_id: UUID
    source_asset_version_id: UUID
    variant_version_id: UUID | None
    outfit_version_id: UUID | None
    performer_description: str
    performance_tone: str
    speech_rhythm: str
    accent: str
    language: str
    body_language: str
    comedic_rhythm: str
    emotion_rhythm: str
    voice_description: str
    makeup_hair_description: str
    performance_direction: str
    skin_tone_age_appearance: str
    injury_effects: str
    stunt_requirements: str
    portrait_authorization_status: str
    portrait_authorization_note: str
    portrait_authorization_expires_on: date | None
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class LiveActionWardrobeCreate(AssetStableCreate):
    pass


class LiveActionWardrobeVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)
    continuity_note: str = Field(default="", max_length=20_000)
    change_conditions: str = Field(default="", max_length=20_000)
    damage_state: str = Field(default="", max_length=20_000)
    weather_state: str = Field(default="", max_length=20_000)
    special_constraints: str = Field(default="", max_length=20_000)
    outfit_version_ids: list[UUID] = Field(default_factory=list, max_length=50)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class LiveActionWardrobeVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    wardrobe_id: UUID
    version_no: int
    character_asset_id: UUID
    source_asset_version_id: UUID
    display_name: str
    description: str
    continuity_note: str
    change_conditions: str
    damage_state: str
    weather_state: str
    special_constraints: str
    outfit_version_ids: list[UUID]
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class LiveActionSceneProfileCreate(AssetStableCreate):
    pass


class LiveActionSceneProfileVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    production_mode: Literal["REAL_LOCATION", "STUDIO", "EXTERIOR", "VIRTUAL_PRODUCTION"] = (
        "REAL_LOCATION"
    )
    location: str = Field(default="", max_length=240)
    era: str = Field(default="", max_length=120)
    season: str = Field(default="", max_length=80)
    weather: str = Field(default="", max_length=120)
    time_of_day: str = Field(default="", max_length=80)
    art_direction: str = Field(default="", max_length=20_000)
    set_dressing: str = Field(default="", max_length=20_000)
    materials: str = Field(default="", max_length=20_000)
    colors: str = Field(default="", max_length=20_000)
    reflections: str = Field(default="", max_length=20_000)
    continuity_requirements: str = Field(default="", max_length=20_000)
    lighting_plan: str = Field(default="", max_length=20_000)
    light_source: str = Field(default="", max_length=80)
    color_temperature: str = Field(default="", max_length=80)
    light_softness: str = Field(default="", max_length=80)
    night_constraints: str = Field(default="", max_length=20_000)
    shooting_limitations: str = Field(default="", max_length=20_000)
    sound_limitations: str = Field(default="", max_length=20_000)
    safety_limitations: str = Field(default="", max_length=20_000)
    location_authorization_status: Literal[
        "UNKNOWN", "NOT_REQUIRED", "PENDING", "APPROVED", "EXPIRED"
    ] = "UNKNOWN"
    location_authorization_note: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class LiveActionSceneProfileVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    profile_id: UUID
    version_no: int
    scene_asset_id: UUID
    source_asset_version_id: UUID
    production_mode: str
    location: str
    era: str
    season: str
    weather: str
    time_of_day: str
    art_direction: str
    set_dressing: str
    materials: str
    colors: str
    reflections: str
    continuity_requirements: str
    lighting_plan: str
    light_source: str
    color_temperature: str
    light_softness: str
    night_constraints: str
    shooting_limitations: str
    sound_limitations: str
    safety_limitations: str
    location_authorization_status: str
    location_authorization_note: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class LiveActionCameraSetupCreate(AssetStableCreate):
    pass


class LiveActionCameraSetupVersionCreate(CurrentMutation):
    source_scene_asset_version_id: UUID
    shot_size: str = Field(default="", max_length=80)
    angle: str = Field(default="", max_length=80)
    camera_position: str = Field(default="", max_length=20_000)
    lens_range: str = Field(default="", max_length=80)
    movement: str = Field(default="", max_length=20_000)
    frame_rate: str = Field(default="", max_length=40)
    stabilization: str = Field(default="", max_length=80)
    composition: str = Field(default="", max_length=20_000)
    axis_line: str = Field(default="", max_length=20_000)
    lighting_coordination: str = Field(default="", max_length=20_000)
    audio_requirements: str = Field(default="", max_length=20_000)
    reusable: bool = True
    ordinal: int = Field(default=0, ge=0)
    purpose: str = Field(default="", max_length=160)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class LiveActionCameraSetupVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    setup_id: UUID
    version_no: int
    scene_asset_id: UUID
    source_scene_asset_version_id: UUID
    shot_size: str
    angle: str
    camera_position: str
    lens_range: str
    movement: str
    frame_rate: str
    stabilization: str
    composition: str
    axis_line: str
    lighting_coordination: str
    audio_requirements: str
    reusable: bool
    ordinal: int
    purpose: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class LiveActionPerformanceNoteCreate(AssetStableCreate):
    pass


class LiveActionPerformanceNoteVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    character_state_version_id: UUID | None = None
    valid_from_episode_id: UUID | None = None
    valid_to_episode_id: UUID | None = None
    action_beats: str = Field(default="", max_length=20_000)
    emotion: str = Field(default="", max_length=20_000)
    line_rhythm: str = Field(default="", max_length=20_000)
    gaze: str = Field(default="", max_length=20_000)
    blocking: str = Field(default="", max_length=20_000)
    context_before: str = Field(default="", max_length=20_000)
    context_after: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class LiveActionPerformanceNoteVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    note_id: UUID
    version_no: int
    character_asset_id: UUID
    source_asset_version_id: UUID
    character_state_version_id: UUID | None
    valid_from_episode_id: UUID | None
    valid_to_episode_id: UUID | None
    action_beats: str
    emotion: str
    line_rhythm: str
    gaze: str
    blocking: str
    context_before: str
    context_after: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class AnimeStyleBibleVersionCreate(CurrentMutation):
    schema_version: int = Field(default=1, ge=1, le=100)
    line_style: str = Field(default="", max_length=20_000)
    color_palette: str = Field(default="", max_length=20_000)
    shadow_style: str = Field(default="", max_length=20_000)
    material_rendering: str = Field(default="", max_length=20_000)
    background_style: str = Field(default="", max_length=20_000)
    camera_language: str = Field(default="", max_length=20_000)
    composition_rules: str = Field(default="", max_length=20_000)
    proportion_rules: str = Field(default="", max_length=20_000)
    character_silhouette_rules: str = Field(default="", max_length=20_000)
    eye_rules: str = Field(default="", max_length=20_000)
    hair_rules: str = Field(default="", max_length=20_000)
    costume_rules: str = Field(default="", max_length=20_000)
    discouraged_styles: str = Field(default="", max_length=20_000)
    reference_sources: str = Field(default="", max_length=20_000)
    consistency_rules: str = Field(default="", max_length=20_000)


class AnimeStyleBibleVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    style_bible_id: UUID
    version_no: int
    schema_version: int
    line_style: str
    color_palette: str
    shadow_style: str
    material_rendering: str
    background_style: str
    camera_language: str
    composition_rules: str
    proportion_rules: str
    character_silhouette_rules: str
    eye_rules: str
    hair_rules: str
    costume_rules: str
    discouraged_styles: str
    reference_sources: str
    consistency_rules: str
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class AnimeCharacterDesignCreate(AssetStableCreate):
    pass


class AnimeCharacterDesignVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    style_bible_version_id: UUID
    schema_version: int = Field(default=1, ge=1, le=100)
    concept: str = Field(default="", max_length=20_000)
    silhouette: str = Field(default="", max_length=20_000)
    proportions: str = Field(default="", max_length=20_000)
    line_language: str = Field(default="", max_length=20_000)
    color_notes: str = Field(default="", max_length=20_000)
    expression_notes: str = Field(default="", max_length=20_000)
    costume_notes: str = Field(default="", max_length=20_000)
    consistency_notes: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class AnimeCharacterDesignVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    design_id: UUID
    version_no: int
    character_asset_id: UUID
    source_asset_version_id: UUID
    style_bible_version_id: UUID
    schema_version: int
    concept: str
    silhouette: str
    proportions: str
    line_language: str
    color_notes: str
    expression_notes: str
    costume_notes: str
    consistency_notes: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    model_sheet_version_ids: list[UUID] = Field(default_factory=list)
    created_by: str
    created_at: datetime


class AnimeModelSheetViewInput(ProfessionalModel):
    view_type: Literal["FRONT", "THREE_QUARTER", "SIDE", "BACK", "DETAIL", "OTHER"]
    ordinal: int = Field(ge=0)
    illustration_note: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=20)


class AnimeModelSheetVersionCreate(ProfessionalModel):
    design_version_id: UUID
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)
    views: list[AnimeModelSheetViewInput] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_views(self):
        types = [item.view_type for item in self.views]
        ordinals = [item.ordinal for item in self.views]
        if len(types) != len(set(types)) or len(ordinals) != len(set(ordinals)):
            raise ValueError("ModelSheet view_type 和 ordinal 必须唯一")
        return self


class AnimeModelSheetViewRead(ProfessionalModel):
    id: UUID
    view_type: str
    ordinal: int
    illustration_note: str
    media: list[ProfessionalMediaRead]


class AnimeModelSheetVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    design_version_id: UUID
    version_no: int
    title: str
    description: str
    views: list[AnimeModelSheetViewRead]
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class AnimeExpressionCreate(ProfessionalModel):
    character_asset_id: UUID
    design_id: UUID
    name: str = Field(min_length=1, max_length=160)


class AnimeExpressionVersionCreate(CurrentMutation):
    character_design_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    expression_description: str = Field(default="", max_length=20_000)
    eye_change: str = Field(default="", max_length=20_000)
    mouth_change: str = Field(default="", max_length=20_000)
    brow_change: str = Field(default="", max_length=20_000)
    effect_notes: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=50)


class AnimeExpressionVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    expression_id: UUID
    version_no: int
    character_asset_id: UUID
    character_design_version_id: UUID
    display_name: str
    expression_description: str
    eye_change: str
    mouth_change: str
    brow_change: str
    effect_notes: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class AnimePoseCreate(ProfessionalModel):
    character_asset_id: UUID
    design_id: UUID
    name: str = Field(min_length=1, max_length=160)


class AnimePoseVersionCreate(CurrentMutation):
    character_design_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    pose_description: str = Field(default="", max_length=20_000)
    body_rotation: str = Field(default="", max_length=20_000)
    limb_position: str = Field(default="", max_length=20_000)
    hand_gesture: str = Field(default="", max_length=20_000)
    silhouette_notes: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=50)


class AnimePoseVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    pose_id: UUID
    version_no: int
    character_asset_id: UUID
    character_design_version_id: UUID
    display_name: str
    pose_description: str
    body_rotation: str
    limb_position: str
    hand_gesture: str
    silhouette_notes: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class AnimeActionKeyframeInput(ProfessionalModel):
    ordinal: int = Field(ge=0)
    relative_time_ms: int | None = Field(default=None, ge=0)
    pose_version_id: UUID | None = None
    expression_version_id: UUID | None = None
    action_note: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=20)


class AnimeActionCreate(ProfessionalModel):
    character_asset_id: UUID
    design_id: UUID
    name: str = Field(min_length=1, max_length=160)


class AnimeActionVersionCreate(CurrentMutation):
    character_design_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    action_description: str = Field(default="", max_length=20_000)
    duration_ms: int | None = Field(default=None, ge=1)
    loopable: bool = False
    keyframes: list[AnimeActionKeyframeInput] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_keyframes(self):
        ordinals = [item.ordinal for item in self.keyframes]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("Action keyframe ordinal 必须唯一")
        return self


class AnimeActionKeyframeRead(ProfessionalModel):
    id: UUID
    ordinal: int
    relative_time_ms: int | None
    pose_version_id: UUID | None
    expression_version_id: UUID | None
    action_note: str
    media: list[ProfessionalMediaRead]


class AnimeActionVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    action_id: UUID
    version_no: int
    character_asset_id: UUID
    character_design_version_id: UUID
    display_name: str
    action_description: str
    duration_ms: int | None
    loopable: bool
    keyframes: list[AnimeActionKeyframeRead]
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class AnimeCostumeDesignCreate(ProfessionalModel):
    character_asset_id: UUID
    name: str = Field(min_length=1, max_length=160)


class AnimeCostumeDesignVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    variant_version_id: UUID
    outfit_version_id: UUID | None = None
    style_bible_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=20_000)
    color_notes: str = Field(default="", max_length=20_000)
    material_notes: str = Field(default="", max_length=20_000)
    fold_notes: str = Field(default="", max_length=20_000)
    continuity_notes: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class AnimeCostumeDesignVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    costume_design_id: UUID
    version_no: int
    character_asset_id: UUID
    source_asset_version_id: UUID
    variant_version_id: UUID
    outfit_version_id: UUID | None
    style_bible_version_id: UUID
    display_name: str
    description: str
    color_notes: str
    material_notes: str
    fold_notes: str
    continuity_notes: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class AnimeSceneLayerInput(ProfessionalModel):
    layer_role: Literal[
        "BACKGROUND", "MIDGROUND", "FOREGROUND", "CHARACTER", "EFFECT", "TEXT", "OTHER"
    ]
    ordinal: int = Field(ge=0)
    description: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=20)


class AnimeSceneDesignCreate(AssetStableCreate):
    pass


class AnimeSceneDesignVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    style_bible_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    perspective: str = Field(default="", max_length=20_000)
    color_notes: str = Field(default="", max_length=20_000)
    material_notes: str = Field(default="", max_length=20_000)
    time_notes: str = Field(default="", max_length=20_000)
    composition_rules: str = Field(default="", max_length=20_000)
    continuity_notes: str = Field(default="", max_length=20_000)
    layers: list[AnimeSceneLayerInput] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_layers(self):
        ordinals = [item.ordinal for item in self.layers]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("Scene layer ordinal 必须唯一")
        return self


class AnimeSceneLayerRead(ProfessionalModel):
    id: UUID
    layer_role: str
    ordinal: int
    description: str
    media: list[ProfessionalMediaRead]


class AnimeSceneDesignVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    design_id: UUID
    version_no: int
    scene_asset_id: UUID
    source_asset_version_id: UUID
    style_bible_version_id: UUID
    display_name: str
    perspective: str
    color_notes: str
    material_notes: str
    time_notes: str
    composition_rules: str
    continuity_notes: str
    layers: list[AnimeSceneLayerRead]
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class AnimePropDesignCreate(AssetStableCreate):
    pass


class AnimePropDesignVersionCreate(CurrentMutation):
    source_asset_version_id: UUID
    style_bible_version_id: UUID
    display_name: str = Field(min_length=1, max_length=160)
    appearance: str = Field(default="", max_length=20_000)
    material_notes: str = Field(default="", max_length=20_000)
    color_notes: str = Field(default="", max_length=20_000)
    scale_notes: str = Field(default="", max_length=20_000)
    time_notes: str = Field(default="", max_length=20_000)
    continuity_notes: str = Field(default="", max_length=20_000)
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class AnimePropDesignVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    design_id: UUID
    version_no: int
    prop_asset_id: UUID
    source_asset_version_id: UUID
    style_bible_version_id: UUID
    display_name: str
    appearance: str
    material_notes: str
    color_notes: str
    scale_notes: str
    time_notes: str
    continuity_notes: str
    content_digest: str
    basis_digest: str
    media: list[ProfessionalMediaRead]
    created_by: str
    created_at: datetime


class AnimationEventInput(ProfessionalModel):
    event_type: str = Field(min_length=1, max_length=80)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    ordinal: int = Field(ge=0)
    character_action_version_id: UUID | None = None
    expression_version_id: UUID | None = None
    pose_version_id: UUID | None = None
    media_id: UUID | None = None
    description: str = Field(default="", max_length=20_000)

    @model_validator(mode="after")
    def validate_range(self):
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms 不能早于 start_ms")
        return self


class AnimationTrackInput(ProfessionalModel):
    track_type: Literal["CHARACTER", "CAMERA", "AUDIO", "EFFECT", "TEXT", "PROP", "OTHER"]
    name: str = Field(min_length=1, max_length=160)
    ordinal: int = Field(ge=0)
    notes: str = Field(default="", max_length=20_000)
    events: list[AnimationEventInput] = Field(default_factory=list, max_length=200)


class AnimationTimelineCreate(NamedStableCreate):
    episode_id: UUID | None = None
    character_design_id: UUID | None = None


class AnimationTimelineVersionCreate(CurrentMutation):
    episode_id: UUID | None = None
    character_design_id: UUID | None = None
    title: str = Field(min_length=1, max_length=160)
    duration_ms: int = Field(default=0, ge=0)
    frame_rate: str = Field(default="", max_length=40)
    notes: str = Field(default="", max_length=20_000)
    tracks: list[AnimationTrackInput] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_tracks(self):
        ordinals = [item.ordinal for item in self.tracks]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError("Animation track ordinal 必须唯一")
        return self


class AnimationEventRead(ProfessionalModel):
    id: UUID
    event_type: str
    start_ms: int
    end_ms: int
    ordinal: int
    character_action_version_id: UUID | None
    expression_version_id: UUID | None
    pose_version_id: UUID | None
    media_id: UUID | None
    description: str


class AnimationTrackRead(ProfessionalModel):
    id: UUID
    track_type: str
    name: str
    ordinal: int
    notes: str
    events: list[AnimationEventRead]


class AnimationTimelineVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    timeline_id: UUID
    version_no: int
    episode_id: UUID | None
    character_design_id: UUID | None
    title: str
    duration_ms: int
    frame_rate: str
    notes: str
    tracks: list[AnimationTrackRead]
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime


class MotionComicPanelCreate(NamedStableCreate):
    episode_id: UUID | None = None
    panel_order: int = Field(default=0, ge=0)


class MotionComicDialogueInput(ProfessionalModel):
    bubble_type: Literal["SPEECH", "THOUGHT", "NARRATION", "SOUND"] = "SPEECH"
    text: str = Field(min_length=1, max_length=5000)
    x: int = Field(default=0, ge=0, le=10000)
    y: int = Field(default=0, ge=0, le=10000)
    width: int = Field(default=100, gt=0, le=10000)
    height: int = Field(default=100, gt=0, le=10000)
    ordinal: int = Field(ge=0)


class MotionComicLayerInput(ProfessionalModel):
    layer_type: Literal["CHARACTER", "BACKGROUND", "FOREGROUND", "EFFECT"]
    asset_version_id: UUID | None = None
    media_id: UUID | None = None
    note: str = Field(default="", max_length=20_000)
    ordinal: int = Field(ge=0)


class MotionComicMotionInput(ProfessionalModel):
    motion_type: Literal["PAN", "ZOOM", "PUSH", "PULL", "SHAKE", "LOCAL_ACTION", "EXPRESSION"]
    target_ordinal: int | None = Field(default=None, ge=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(gt=0)
    amount: float = Field(default=0, ge=-100000, le=100000)
    direction: str = Field(default="", max_length=30)
    note: str = Field(default="", max_length=20_000)
    ordinal: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_time(self):
        if self.end_ms <= self.start_ms:
            raise ValueError("motion end_ms 必须大于 start_ms")
        return self


class MotionComicReferenceInput(ProfessionalModel):
    id: UUID
    role: str = Field(default="REFERENCE", max_length=80)
    ordinal: int = Field(default=0, ge=0)


class MotionComicPanelVersionCreate(CurrentMutation):
    composition: str = Field(default="", max_length=20_000)
    reading_rhythm: str = Field(default="", max_length=20_000)
    enter_direction: str = Field(default="", max_length=80)
    exit_direction: str = Field(default="", max_length=80)
    camera_hint: str = Field(default="", max_length=20_000)
    subtitle_hint: str = Field(default="", max_length=20_000)
    sound_hint: str = Field(default="", max_length=20_000)
    crop_x: int = Field(default=0, ge=0, le=100000)
    crop_y: int = Field(default=0, ge=0, le=100000)
    crop_width: int | None = Field(default=None, gt=0, le=100000)
    crop_height: int | None = Field(default=None, gt=0, le=100000)
    transition: str = Field(default="", max_length=80)
    dialogues: list[MotionComicDialogueInput] = Field(default_factory=list, max_length=50)
    layers: list[MotionComicLayerInput] = Field(default_factory=list, max_length=50)
    motions: list[MotionComicMotionInput] = Field(default_factory=list, max_length=100)
    character_design_versions: list[MotionComicReferenceInput] = Field(
        default_factory=list, max_length=50
    )
    scene_design_versions: list[MotionComicReferenceInput] = Field(
        default_factory=list, max_length=50
    )
    prop_design_versions: list[MotionComicReferenceInput] = Field(
        default_factory=list, max_length=50
    )
    media: list[ProfessionalMediaInput] = Field(default_factory=list, max_length=100)


class MotionComicPanelVersionRead(ProfessionalModel):
    id: UUID
    project_id: UUID
    panel_id: UUID
    version_no: int
    composition: str
    reading_rhythm: str
    enter_direction: str
    exit_direction: str
    camera_hint: str
    subtitle_hint: str
    sound_hint: str
    crop_x: int
    crop_y: int
    crop_width: int | None
    crop_height: int | None
    transition: str
    dialogues: list[MotionComicDialogueInput] = Field(default_factory=list)
    layers: list[MotionComicLayerInput] = Field(default_factory=list)
    motions: list[MotionComicMotionInput] = Field(default_factory=list)
    character_design_versions: list[MotionComicReferenceInput]
    scene_design_versions: list[MotionComicReferenceInput]
    prop_design_versions: list[MotionComicReferenceInput]
    media: list[ProfessionalMediaRead]
    content_digest: str
    basis_digest: str
    created_by: str
    created_at: datetime
