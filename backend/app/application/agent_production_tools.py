from __future__ import annotations

import asyncio
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.application import (
    artifacts,
    production_tasks,
    professional_assets,
    prompts,
    reviews,
    storyboard_workspace,
)
from app.application.agent_tools import (
    RegisteredTool,
    ToolContext,
    ToolExecutionError,
    _manifest,
)
from app.application.common import get_project_or_404
from app.application.production_profiles import get_profile
from app.domain.production import (
    AgentTaskRelation,
    DataOrigin,
    ProductionTaskStatus,
    TaskDependencyType,
)
from app.domain.version_contract import content_digest
from app.infrastructure.asset_models import AssetVersion
from app.infrastructure.database_models import (
    AgentRun,
    Asset,
    Episode,
    ProductionTask,
    Workflow,
)
from app.infrastructure.production_governance_models import (
    ProductionArtifact,
    Prompt,
    ReviewDecision,
)
from app.infrastructure.production_storyboard_models import (
    MotionComicSequence,
    Scene,
    SceneVersion,
    Shot,
    ShotVersion,
    Storyboard,
    StoryboardVersion,
)
from app.infrastructure.professional_models import (
    AnimeCharacterDesign,
    AnimeStyleBibleVersion,
    MotionComicPanel,
)
from app.infrastructure.story_models import (
    ScriptLine,
    ScriptScene,
    StructuredScript,
    StructuredScriptVersion,
)
from app.schemas.governance import (
    ArtifactCreate,
    ArtifactDependencyCreate,
    ArtifactInputSpec,
    ArtifactVersionCreate,
    LockRequest,
    PromptConstraintInput,
    PromptCreate,
    PromptReferenceInput,
    PromptVersionCreate,
    ReviewDecisionCreate,
    ReviewEvidenceInput,
)
from app.schemas.production import ProductionTaskCreate
from app.schemas.professional import (
    AnimeCharacterDesignCreate,
    AnimeCharacterDesignVersionCreate,
    AnimeModelSheetVersionCreate,
    AnimeModelSheetViewInput,
    AnimeStyleBibleVersionCreate,
    MotionComicPanelCreate,
    MotionComicPanelVersionCreate,
)
from app.schemas.storyboard import (
    MotionComicSequenceCreate,
    MotionComicSequencePanelInput,
    MotionComicSequenceVersionCreate,
    SceneCharacterRefInput,
    SceneCreate,
    SceneVersionCreate,
    ShotAssetRefInput,
    ShotCreate,
    ShotVersionCreate,
    StoryboardCreate,
    StoryboardPanelInput,
    StoryboardVersionCreate,
    StoryEventCreate,
    StoryEventParticipantInput,
    StoryEventVersionCreate,
)

PRODUCTION_TYPES = frozenset({"LIVE_ACTION", "ANIME_2D", "MOTION_COMIC"})


class ProductionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProductionContextInput(ProductionInput):
    episode_id: UUID


class CharacterPlanInput(ProductionInput):
    character_asset_id: UUID
    character_asset_version_id: UUID
    character_state_version_id: UUID | None = None


class ShotPlanInput(ProductionInput):
    name: str = Field(min_length=1, max_length=160)
    shot_size: str = Field(default="", max_length=80)
    angle: str = Field(default="", max_length=80)
    camera_position: str = Field(default="", max_length=20_000)
    movement: str = Field(default="", max_length=20_000)
    duration_ms: int | None = Field(default=2_500, ge=100, le=120_000)
    visual_action: str = Field(min_length=1, max_length=20_000)
    dialogue_summary: str = Field(default="", max_length=20_000)
    sound_design: str = Field(default="", max_length=20_000)
    transition: str = Field(default="", max_length=20_000)
    production_notes: str = Field(default="", max_length=20_000)
    action_source_note: str = Field(min_length=1, max_length=20_000)


class PanelPlanInput(ProductionInput):
    composition: str = Field(min_length=1, max_length=20_000)
    action_description: str = Field(default="", max_length=20_000)
    dialogue_hint: str = Field(default="", max_length=20_000)
    sound_hint: str = Field(default="", max_length=20_000)
    transition_hint: str = Field(default="", max_length=20_000)
    duration_ms: int | None = Field(default=2_500, ge=100, le=120_000)


class StoryboardBundleInput(ProductionInput):
    episode_id: UUID
    scene_title: str = Field(min_length=1, max_length=200)
    scene_summary: str = Field(min_length=1, max_length=20_000)
    dramatic_purpose: str = Field(default="", max_length=20_000)
    time_text: str = Field(default="", max_length=120)
    location_text: str = Field(default="", max_length=240)
    interior_exterior: Literal["INTERIOR", "EXTERIOR", "MIXED", "UNSPECIFIED"] = "UNSPECIFIED"
    conflict: str = Field(default="", max_length=20_000)
    turning_point: str = Field(default="", max_length=20_000)
    entrance_state: str = Field(default="", max_length=20_000)
    exit_state: str = Field(default="", max_length=20_000)
    characters: list[CharacterPlanInput] = Field(min_length=1, max_length=20)
    event_title: str = Field(min_length=1, max_length=200)
    event_type: str = Field(default="PLOT", min_length=1, max_length=80)
    event_summary: str = Field(min_length=1, max_length=20_000)
    trigger_reason: str = Field(default="", max_length=20_000)
    outcome: str = Field(default="", max_length=20_000)
    hook: str = Field(default="", max_length=20_000)
    shots: list[ShotPlanInput] = Field(min_length=1, max_length=8)
    storyboard_title: str = Field(min_length=1, max_length=200)
    storyboard_summary: str = Field(default="", max_length=20_000)
    aspect_ratio: str = Field(default="9:16", min_length=1, max_length=20)
    panels: list[PanelPlanInput] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def validate_lengths(self):
        if len(self.panels) > len(self.shots):
            raise ValueError("panels 数量不能超过 shots 数量")
        return self


class ModelSheetViewPlanInput(ProductionInput):
    view_type: Literal["FRONT", "THREE_QUARTER", "SIDE", "BACK", "DETAIL", "OTHER"]
    ordinal: int = Field(ge=0)
    illustration_note: str = Field(default="", max_length=20_000)


class AnimeDesignInput(ProductionInput):
    character_asset_id: UUID
    source_asset_version_id: UUID
    design_name: str = Field(min_length=1, max_length=160)
    line_style: str = Field(default="", max_length=20_000)
    color_palette: str = Field(default="", max_length=20_000)
    proportion_rules: str = Field(default="", max_length=20_000)
    concept: str = Field(min_length=1, max_length=20_000)
    silhouette: str = Field(default="", max_length=20_000)
    proportions: str = Field(default="", max_length=20_000)
    line_language: str = Field(default="", max_length=20_000)
    color_notes: str = Field(default="", max_length=20_000)
    expression_notes: str = Field(default="", max_length=20_000)
    costume_notes: str = Field(default="", max_length=20_000)
    consistency_notes: str = Field(default="", max_length=20_000)
    model_sheet_title: str = Field(default="角色三视图", min_length=1, max_length=160)
    views: list[ModelSheetViewPlanInput] = Field(min_length=1, max_length=8)


class MotionPanelInput(ProductionInput):
    episode_id: UUID
    name: str = Field(min_length=1, max_length=160)
    panel_order: int = Field(default=0, ge=0)
    composition: str = Field(min_length=1, max_length=20_000)
    reading_rhythm: str = Field(default="", max_length=20_000)
    enter_direction: str = Field(default="", max_length=80)
    exit_direction: str = Field(default="", max_length=80)
    camera_hint: str = Field(default="", max_length=20_000)
    subtitle_hint: str = Field(default="", max_length=20_000)
    sound_hint: str = Field(default="", max_length=20_000)


class MotionSequencePanelInput(ProductionInput):
    panel_id: UUID
    panel_version_id: UUID
    shot_version_id: UUID | None = None
    panel_order: int = Field(ge=0)
    reading_note: str = Field(default="", max_length=20_000)


class MotionSequenceInput(ProductionInput):
    episode_id: UUID
    name: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    reading_order: Literal[
        "LEFT_TO_RIGHT", "RIGHT_TO_LEFT", "TOP_TO_BOTTOM", "BOTTOM_TO_TOP", "CUSTOM"
    ] = "LEFT_TO_RIGHT"
    section_summary: str = Field(default="", max_length=20_000)
    panels: list[MotionSequencePanelInput] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def validate_panels(self):
        orders = [item.panel_order for item in self.panels]
        if len(orders) != len(set(orders)):
            raise ValueError("panels.panel_order 必须唯一")
        panel_ids = [item.panel_id for item in self.panels]
        if len(panel_ids) != len(set(panel_ids)):
            raise ValueError("panels 不得重复引用同一 Panel")
        return self


class PromptReferencePlan(ProductionInput):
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


class PromptConstraintPlan(ProductionInput):
    constraint_type: Literal["NEGATIVE", "CONTINUITY", "CONTENT", "PLATFORM"]
    text: str = Field(min_length=1, max_length=20_000)
    ordinal: int = Field(ge=0)


class PromptVersionInput(ProductionInput):
    prompt_id: UUID | None = None
    prompt_name: str = Field(default="单集镜头提示词", min_length=1, max_length=160)
    purpose: str = Field(default="SHOT_IMAGE", min_length=1, max_length=80)
    target_type: Literal["SCENE", "SHOT", "STORYBOARD", "EPISODE"] | None = None
    target_id: UUID | None = None
    instruction: str = Field(min_length=1, max_length=50_000)
    negative_prompt: str = Field(default="", max_length=20_000)
    references: list[PromptReferencePlan] = Field(min_length=1, max_length=20)
    constraints: list[PromptConstraintPlan] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_prompt_target(self):
        if self.prompt_id is None and (self.target_type is None or self.target_id is None):
            raise ValueError("新建 Prompt 时必须提供 target_type 和 target_id")
        return self


class ReviewEvidencePlan(ProductionInput):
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
    role: str = Field(default="EVIDENCE", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class ReviewLinkInput(ProductionInput):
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
    note: str = Field(default="非媒体单集制作审核通过", max_length=20_000)
    evidence: list[ReviewEvidencePlan] = Field(default_factory=list, max_length=20)


class ArtifactInputPlan(ProductionInput):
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
    role: str = Field(default="INPUT", min_length=1, max_length=80)
    ordinal: int = Field(default=0, ge=0)


class ArtifactVersionInput(ProductionInput):
    artifact_id: UUID | None = None
    name: str = Field(default="单集非媒体制作清单", min_length=1, max_length=160)
    artifact_type: str = Field(default="MANIFEST", min_length=1, max_length=80)
    episode_id: UUID
    summary: str = Field(min_length=1, max_length=20_000)
    payload_type: str = Field(default="EPISODE_MANIFEST", min_length=1, max_length=80)
    payload: dict[str, object] = Field(default_factory=dict)
    inputs: list[ArtifactInputPlan] = Field(min_length=1, max_length=20)


class ScheduleChecksInput(ProductionInput):
    prompt_id: UUID
    prompt_version_id: UUID
    lock_id: UUID
    artifact_id: UUID
    max_attempts: int = Field(default=2, ge=1, le=5)
    timeout_seconds: int = Field(default=60, ge=1, le=600)


class TaskStatusInput(ProductionInput):
    task_ids: list[UUID] = Field(min_length=1, max_length=5)


def _require_production(ctx: ToolContext, *, allowed: frozenset[str] = PRODUCTION_TYPES) -> None:
    if ctx.production_type == "ANIME_3D":
        raise ToolExecutionError(
            "CAPABILITY_UNAVAILABLE",
            "ANIME_3D 当前仅为 SCHEMA_ONLY，未启用生产 Tool。",
        )
    if ctx.production_type not in allowed:
        raise ToolExecutionError(
            "PRODUCTION_TYPE_MISMATCH",
            "当前制作类型不支持该生产 Tool。",
        )
    if ctx.capability_status != "READY":
        raise ToolExecutionError(
            "PRODUCTION_CAPABILITY_NOT_READY",
            "当前项目制作能力尚未就绪。",
        )
    if ctx.generation_route not in {"STORYBOARD", "REFERENCE_VIDEO"}:
        raise ToolExecutionError(
            "GENERATION_ROUTE_REQUIRED",
            "创建正式镜头前必须明确生成路线。",
        )


def _link(kind: str, target_id: UUID, label: str, route: str, *, version_id: UUID | None = None):
    return {
        "target_type": kind,
        "target_id": str(target_id),
        "target_version_id": str(version_id) if version_id else None,
        "action": "CREATED",
        "label": label[:240],
        "route": route[:500],
    }


async def _production_get_context(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = ProductionContextInput.model_validate(raw)
    project = await get_project_or_404(ctx.session, ctx.project_id)
    profile = await get_profile(ctx.session, ctx.project_id)
    episode = await ctx.session.scalar(
        select(Episode).where(
            Episode.id == payload.episode_id,
            Episode.project_id == ctx.project_id,
            Episode.deleted_at.is_(None),
        )
    )
    if episode is None:
        raise ToolExecutionError("EPISODE_NOT_FOUND", "分集不存在或无权访问")

    assets = list(
        (
            await ctx.session.scalars(
                select(Asset)
                .where(
                    Asset.project_id == ctx.project_id,
                    Asset.deleted_at.is_(None),
                    Asset.current_version_id.is_not(None),
                )
                .order_by(Asset.asset_type, Asset.name)
                .limit(40)
            )
        ).all()
    )
    asset_items = []
    for item in assets:
        version = await ctx.session.get(AssetVersion, item.current_version_id)
        asset_items.append(
            {
                "asset_id": str(item.id),
                "asset_version_id": str(version.id) if version else None,
                "asset_type": item.asset_type,
                "name": item.name,
                "summary": item.summary[:800],
            }
        )

    structured = await ctx.session.scalar(
        select(StructuredScript).where(
            StructuredScript.project_id == ctx.project_id,
            StructuredScript.episode_id == episode.id,
        )
    )
    structured_payload = None
    if structured and structured.current_version_id:
        structured_version = await ctx.session.get(
            StructuredScriptVersion, structured.current_version_id
        )
        script_scenes = []
        if structured_version:
            scenes = list(
                (
                    await ctx.session.scalars(
                        select(ScriptScene)
                        .where(ScriptScene.structured_script_version_id == structured_version.id)
                        .order_by(ScriptScene.scene_order)
                        .limit(8)
                    )
                ).all()
            )
            for scene in scenes:
                lines = list(
                    (
                        await ctx.session.scalars(
                            select(ScriptLine)
                            .where(ScriptLine.scene_id == scene.id)
                            .order_by(ScriptLine.line_order)
                            .limit(20)
                        )
                    ).all()
                )
                script_scenes.append(
                    {
                        "script_scene_id": str(scene.id),
                        "scene_order": scene.scene_order,
                        "heading": scene.heading,
                        "lines": [
                            {
                                "script_line_id": str(line.id),
                                "text": line.text[:500],
                                "speaker_asset_id": (
                                    str(line.speaker_asset_id) if line.speaker_asset_id else None
                                ),
                            }
                            for line in lines
                        ],
                    }
                )
        structured_payload = {
            "structured_script_id": str(structured.id),
            "structured_script_version_id": str(structured_version.id),
            "content_digest": structured_version.content_digest,
            "scenes": script_scenes,
        }

    scenes = list(
        (
            await ctx.session.scalars(
                select(Scene)
                .where(
                    Scene.episode_id == episode.id,
                    Scene.project_id == ctx.project_id,
                    Scene.current_version_id.is_not(None),
                )
                .order_by(Scene.item_order)
                .limit(10)
            )
        ).all()
    )
    scene_items = []
    for item in scenes:
        if item.current_version_id:
            version = await ctx.session.get(SceneVersion, item.current_version_id)
            scene_items.append(
                {
                    "scene_id": str(item.id),
                    "scene_version_id": str(version.id) if version else None,
                    "title": version.title if version else item.name,
                }
            )

    shots = list(
        (
            await ctx.session.scalars(
                select(Shot)
                .where(
                    Shot.episode_id == episode.id,
                    Shot.project_id == ctx.project_id,
                    Shot.current_version_id.is_not(None),
                )
                .order_by(Shot.item_order)
                .limit(20)
            )
        ).all()
    )
    shot_items = []
    for item in shots:
        if item.current_version_id:
            version = await ctx.session.get(ShotVersion, item.current_version_id)
            shot_items.append(
                {
                    "shot_id": str(item.id),
                    "shot_version_id": str(version.id) if version else None,
                    "scene_id": str(item.scene_id),
                    "name": item.name,
                }
            )

    storyboards = list(
        (
            await ctx.session.scalars(
                select(Storyboard)
                .where(
                    Storyboard.episode_id == episode.id,
                    Storyboard.project_id == ctx.project_id,
                    Storyboard.current_version_id.is_not(None),
                )
                .order_by(Storyboard.created_at)
                .limit(10)
            )
        ).all()
    )
    storyboard_items = []
    for item in storyboards:
        if item.current_version_id:
            version = await ctx.session.get(StoryboardVersion, item.current_version_id)
            storyboard_items.append(
                {
                    "storyboard_id": str(item.id),
                    "storyboard_version_id": str(version.id) if version else None,
                    "title": version.title if version else item.name,
                }
            )

    prompts_rows = list(
        (
            await ctx.session.scalars(
                select(Prompt)
                .where(Prompt.project_id == ctx.project_id, Prompt.status != "ARCHIVED")
                .order_by(Prompt.created_at.desc())
                .limit(10)
            )
        ).all()
    )
    prompt_items = [
        {
            "prompt_id": str(item.id),
            "prompt_version_id": (
                str(item.current_version_id) if item.current_version_id else None
            ),
            "name": item.name,
            "target_type": item.target_type,
            "target_id": str(item.target_id),
            "revision": item.revision,
        }
        for item in prompts_rows
    ]
    review_rows = list(
        (
            await ctx.session.scalars(
                select(ReviewDecision)
                .where(ReviewDecision.project_id == ctx.project_id)
                .order_by(ReviewDecision.decided_at.desc())
                .limit(10)
            )
        ).all()
    )
    review_items = [
        {
            "review_id": str(item.id),
            "target_type": item.target_type,
            "target_id": str(item.target_id),
            "target_version_id": str(item.target_version_id),
            "decision": item.decision,
        }
        for item in review_rows
    ]
    artifact_rows = list(
        (
            await ctx.session.scalars(
                select(ProductionArtifact)
                .where(
                    ProductionArtifact.project_id == ctx.project_id,
                    ProductionArtifact.status != "ARCHIVED",
                )
                .order_by(ProductionArtifact.updated_at.desc())
                .limit(10)
            )
        ).all()
    )
    artifacts_payload = [
        {
            "artifact_id": str(item.id),
            "artifact_version_id": (
                str(item.current_version_id) if item.current_version_id else None
            ),
            "name": item.name,
            "currency_status": item.currency_status,
            "revision": item.revision,
        }
        for item in artifact_rows
    ]
    task_rows = list(
        (
            await ctx.session.scalars(
                select(ProductionTask)
                .where(ProductionTask.project_id == ctx.project_id)
                .order_by(ProductionTask.created_at.desc())
                .limit(10)
            )
        ).all()
    )
    tasks_payload = [
        {
            "task_id": str(item.id),
            "task_type": item.task_type,
            "status": item.status,
            "title": item.title,
        }
        for item in task_rows
    ]
    workflows = list(
        (
            await ctx.session.scalars(
                select(Workflow)
                .where(
                    Workflow.project_id == ctx.project_id,
                    Workflow.deleted_at.is_(None),
                )
                .order_by(Workflow.created_at)
                .limit(10)
            )
        ).all()
    )
    design_rows = list(
        (
            await ctx.session.scalars(
                select(AnimeCharacterDesign)
                .where(
                    AnimeCharacterDesign.project_id == ctx.project_id,
                    AnimeCharacterDesign.status != "ARCHIVED",
                )
                .order_by(AnimeCharacterDesign.created_at)
                .limit(10)
            )
        ).all()
    )
    designs_payload = [
        {
            "design_id": str(item.id),
            "character_asset_id": str(item.character_asset_id),
            "design_version_id": (
                str(item.current_version_id) if item.current_version_id else None
            ),
            "name": item.name,
        }
        for item in design_rows
    ]
    panel_rows = list(
        (
            await ctx.session.scalars(
                select(MotionComicPanel)
                .where(
                    MotionComicPanel.project_id == ctx.project_id,
                    MotionComicPanel.status != "ARCHIVED",
                )
                .order_by(MotionComicPanel.panel_order)
                .limit(10)
            )
        ).all()
    )
    panels_payload = [
        {
            "panel_id": str(item.id),
            "panel_version_id": (str(item.current_version_id) if item.current_version_id else None),
            "name": item.name,
        }
        for item in panel_rows
    ]
    return {
        "project": {"id": str(project.id), "name": project.name},
        "episode": {
            "episode_id": str(episode.id),
            "episode_no": episode.episode_no,
            "title": episode.title,
            "summary": episode.summary[:2_000],
        },
        "production": {
            "production_type": profile.production_type,
            "generation_route": profile.generation_route,
            "capability_status": profile.capability_status,
        },
        "assets": asset_items,
        "structured_script": structured_payload,
        "scenes": scene_items,
        "shots": shot_items,
        "storyboards": storyboard_items,
        "prompts": prompt_items,
        "reviews": review_items,
        "artifacts": artifacts_payload,
        "tasks": tasks_payload,
        "workflows": [{"workflow_id": str(item.id), "name": item.name} for item in workflows],
        "anime_designs": designs_payload,
        "motion_panels": panels_payload,
    }


async def _create_storyboard_bundle(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = StoryboardBundleInput.model_validate(raw)
    _require_production(ctx)
    scene = await storyboard_workspace.create_scene(
        ctx.session,
        ctx.project_id,
        SceneCreate(episode_id=payload.episode_id, name=payload.scene_title, scene_order=0),
    )
    character_refs = [
        SceneCharacterRefInput(
            character_asset_id=item.character_asset_id,
            character_asset_version_id=item.character_asset_version_id,
            character_state_version_id=item.character_state_version_id,
            ordinal=index,
        )
        for index, item in enumerate(payload.characters)
    ]
    scene_version = await storyboard_workspace.create_scene_version(
        ctx.session,
        scene.id,
        ctx.project_id,
        SceneVersionCreate(
            scene_order=0,
            title=payload.scene_title,
            dramatic_purpose=payload.dramatic_purpose,
            summary=payload.scene_summary,
            time_text=payload.time_text,
            location_text=payload.location_text,
            interior_exterior=payload.interior_exterior,
            conflict=payload.conflict,
            turning_point=payload.turning_point,
            entrance_state=payload.entrance_state,
            exit_state=payload.exit_state,
            characters=character_refs,
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        ),
    )
    event = await storyboard_workspace.create_story_event(
        ctx.session,
        ctx.project_id,
        StoryEventCreate(
            episode_id=payload.episode_id,
            scene_id=scene.id,
            name=payload.event_title,
            event_order=0,
        ),
    )
    participants = [
        StoryEventParticipantInput(
            character_asset_id=item.character_asset_id,
            character_asset_version_id=item.character_asset_version_id,
            character_state_version_id=item.character_state_version_id,
            ordinal=index,
            knowledge_before="",
            knowledge_after="",
            action_decision="",
        )
        for index, item in enumerate(payload.characters)
    ]
    event_version = await storyboard_workspace.create_story_event_version(
        ctx.session,
        event.id,
        ctx.project_id,
        StoryEventVersionCreate(
            scene_id=scene.id,
            title=payload.event_title,
            event_type=payload.event_type,
            summary=payload.event_summary,
            trigger_reason=payload.trigger_reason,
            outcome=payload.outcome,
            hook=payload.hook,
            participants=participants,
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        ),
    )
    shots = []
    shot_versions = []
    for index, shot_plan in enumerate(payload.shots):
        stable = await storyboard_workspace.create_shot(
            ctx.session,
            ctx.project_id,
            ShotCreate(
                episode_id=payload.episode_id,
                scene_id=scene.id,
                name=shot_plan.name,
                shot_order=index,
            ),
        )
        asset_refs = [
            ShotAssetRefInput(
                asset_id=item.character_asset_id,
                asset_version_id=item.character_asset_version_id,
                character_state_version_id=item.character_state_version_id,
                role="CHARACTER",
                ordinal=item_index,
            )
            for item_index, item in enumerate(payload.characters)
        ]
        version = await storyboard_workspace.create_shot_version(
            ctx.session,
            stable.id,
            ctx.project_id,
            ShotVersionCreate(
                shot_size=shot_plan.shot_size,
                angle=shot_plan.angle,
                camera_position=shot_plan.camera_position,
                movement=shot_plan.movement,
                duration_ms=shot_plan.duration_ms,
                visual_action=shot_plan.visual_action,
                dialogue_summary=shot_plan.dialogue_summary,
                sound_design=shot_plan.sound_design,
                transition=shot_plan.transition,
                production_notes=shot_plan.production_notes,
                action_source_note=shot_plan.action_source_note,
                asset_refs=asset_refs,
                make_current=True,
                base_revision=1,
                expected_current_version_id=None,
            ),
        )
        shots.append(stable)
        shot_versions.append(version)
    storyboard = await storyboard_workspace.create_storyboard(
        ctx.session,
        ctx.project_id,
        StoryboardCreate(episode_id=payload.episode_id, name=payload.storyboard_title),
    )
    panels = [
        StoryboardPanelInput(
            panel_order=index,
            shot_version_id=shot_versions[index].id,
            composition=panel.composition,
            action_description=panel.action_description,
            dialogue_hint=panel.dialogue_hint,
            sound_hint=panel.sound_hint,
            transition_hint=panel.transition_hint,
            duration_ms=panel.duration_ms,
        )
        for index, panel in enumerate(payload.panels)
    ]
    storyboard_version = await storyboard_workspace.create_storyboard_version(
        ctx.session,
        storyboard.id,
        ctx.project_id,
        StoryboardVersionCreate(
            title=payload.storyboard_title,
            aspect_ratio=payload.aspect_ratio,
            summary=payload.storyboard_summary,
            range_start_ms=0,
            range_end_ms=sum(shot.duration_ms or 0 for shot in shot_versions),
            panels=panels,
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        ),
    )
    base = f"/projects/{ctx.project_id}"
    return {
        "scene_id": str(scene.id),
        "scene_version_id": str(scene_version.id),
        "event_id": str(event.id),
        "event_version_id": str(event_version.id),
        "shots": [
            {
                "shot_id": str(shots[index].id),
                "shot_version_id": str(version.id),
                "name": version.title if hasattr(version, "title") else payload.shots[index].name,
            }
            for index, version in enumerate(shot_versions)
        ],
        "storyboard_id": str(storyboard.id),
        "storyboard_version_id": str(storyboard_version.id),
        "_business_links": (
            [
                _link(
                    "SCENE",
                    scene.id,
                    payload.scene_title,
                    f"{base}/storyboard",
                    version_id=scene_version.id,
                )
            ]
            + [
                _link(
                    "SHOT",
                    shot.id,
                    payload.shots[index].name,
                    f"{base}/storyboard",
                    version_id=shot_versions[index].id,
                )
                for index, shot in enumerate(shots)
            ]
            + [
                _link(
                    "STORYBOARD",
                    storyboard.id,
                    payload.storyboard_title,
                    f"{base}/storyboard",
                    version_id=storyboard_version.id,
                )
            ]
        ),
    }


async def _create_anime_design(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = AnimeDesignInput.model_validate(raw)
    _require_production(ctx, allowed=frozenset({"ANIME_2D"}))
    style_bible = await professional_assets.get_optional_style_bible(ctx.session, ctx.project_id)
    if style_bible is None:
        await professional_assets.create_style_bible(ctx.session, ctx.project_id)
        style_bible = await professional_assets.get_style_bible(ctx.session, ctx.project_id)
    style_version = None
    if style_bible.current_version_id:
        style_version = await ctx.session.get(
            AnimeStyleBibleVersion, style_bible.current_version_id
        )
    if style_version is None:
        style_version_read = await professional_assets.create_style_version(
            ctx.session,
            ctx.project_id,
            AnimeStyleBibleVersionCreate(
                line_style=payload.line_style,
                color_palette=payload.color_palette,
                proportion_rules=payload.proportion_rules,
                make_current=True,
                base_revision=style_bible.revision,
                expected_current_version_id=style_bible.current_version_id,
            ),
        )
        style_version = await ctx.session.get(AnimeStyleBibleVersion, style_version_read.id)
    if style_version is None:
        raise ToolExecutionError(
            "ANIME_STYLE_VERSION_REQUIRED",
            "Anime Style Bible 缺少 current 版本",
        )

    design = await professional_assets.create_asset_stable(
        ctx.session,
        AnimeCharacterDesign,
        ctx.project_id,
        AnimeCharacterDesignCreate(name=payload.design_name, asset_id=payload.character_asset_id),
        production_type="ANIME_2D",
        asset_type="character",
        asset_field="character_asset_id",
    )
    design_version = await professional_assets.create_anime_character_design_version(
        ctx.session,
        design.id,
        ctx.project_id,
        AnimeCharacterDesignVersionCreate(
            source_asset_version_id=payload.source_asset_version_id,
            style_bible_version_id=style_version.id,
            concept=payload.concept,
            silhouette=payload.silhouette,
            proportions=payload.proportions,
            line_language=payload.line_language,
            color_notes=payload.color_notes,
            expression_notes=payload.expression_notes,
            costume_notes=payload.costume_notes,
            consistency_notes=payload.consistency_notes,
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        ),
    )
    model_sheet = await professional_assets.create_model_sheet_version(
        ctx.session,
        ctx.project_id,
        AnimeModelSheetVersionCreate(
            design_version_id=design_version.id,
            title=payload.model_sheet_title,
            description="由真实 Agent 生成的 2D 非媒体角色设计三视图资料。",
            views=[
                AnimeModelSheetViewInput(
                    view_type=view.view_type,
                    ordinal=view.ordinal,
                    illustration_note=view.illustration_note,
                )
                for view in payload.views
            ],
        ),
    )
    return {
        "style_bible_version_id": str(style_version.id),
        "design_id": str(design.id),
        "design_version_id": str(design_version.id),
        "model_sheet_version_id": str(model_sheet.id),
        "_business_links": [
            _link(
                "ANIME_STYLE_BIBLE",
                style_bible.id,
                "2D 动漫风格圣经",
                f"/projects/{ctx.project_id}/professional-assets",
                version_id=style_version.id,
            ),
            _link(
                "ANIME_DESIGN",
                design.id,
                payload.design_name,
                f"/projects/{ctx.project_id}/professional-assets",
                version_id=design_version.id,
            ),
            _link(
                "ANIME_MODEL_SHEET",
                model_sheet.id,
                model_sheet.title,
                f"/projects/{ctx.project_id}/professional-assets",
                version_id=model_sheet.id,
            ),
            _link(
                "ASSET",
                payload.character_asset_id,
                payload.design_name,
                f"/projects/{ctx.project_id}/assets/{payload.character_asset_id}",
                version_id=payload.source_asset_version_id,
            ),
        ],
    }


async def _create_motion_panel(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = MotionPanelInput.model_validate(raw)
    _require_production(ctx, allowed=frozenset({"MOTION_COMIC"}))
    panel = await professional_assets.create_panel(
        ctx.session,
        ctx.project_id,
        MotionComicPanelCreate(
            name=payload.name,
            episode_id=payload.episode_id,
            panel_order=payload.panel_order,
        ),
    )
    version = await professional_assets.create_panel_version(
        ctx.session,
        panel.id,
        ctx.project_id,
        MotionComicPanelVersionCreate(
            composition=payload.composition,
            reading_rhythm=payload.reading_rhythm,
            enter_direction=payload.enter_direction,
            exit_direction=payload.exit_direction,
            camera_hint=payload.camera_hint,
            subtitle_hint=payload.subtitle_hint,
            sound_hint=payload.sound_hint,
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        ),
    )
    return {
        "panel_id": str(panel.id),
        "panel_version_id": str(version.id),
        "_business_links": [
            _link(
                "MOTION_PANEL",
                panel.id,
                payload.name,
                f"/projects/{ctx.project_id}/professional-assets",
                version_id=version.id,
            )
        ],
    }


async def _create_motion_sequence(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = MotionSequenceInput.model_validate(raw)
    _require_production(ctx, allowed=frozenset({"MOTION_COMIC"}))
    sequence = await storyboard_workspace.create_motion_sequence(
        ctx.session,
        ctx.project_id,
        MotionComicSequenceCreate(
            episode_id=payload.episode_id,
            name=payload.name,
        ),
    )
    stable = await ctx.session.get(MotionComicSequence, sequence.id)
    if stable is None:
        raise ToolExecutionError("MOTION_SEQUENCE_NOT_FOUND", "动态漫 Sequence 创建失败")
    version = await storyboard_workspace.create_motion_sequence_version(
        ctx.session,
        stable.id,
        ctx.project_id,
        MotionComicSequenceVersionCreate(
            title=payload.title,
            reading_order=payload.reading_order,
            section_summary=payload.section_summary,
            panels=[
                MotionComicSequencePanelInput(
                    panel_id=item.panel_id,
                    panel_version_id=item.panel_version_id,
                    shot_version_id=item.shot_version_id,
                    panel_order=item.panel_order,
                    reading_note=item.reading_note,
                )
                for item in payload.panels
            ],
            make_current=True,
            base_revision=1,
            expected_current_version_id=None,
        ),
    )
    return {
        "sequence_id": str(stable.id),
        "sequence_version_id": str(version.id),
        "version_no": version.version_no,
        "content_digest": version.content_digest,
        "basis_digest": version.basis_digest,
        "_business_links": [
            _link(
                "MOTION_SEQUENCE",
                stable.id,
                payload.name,
                f"/projects/{ctx.project_id}/storyboard",
                version_id=version.id,
            )
        ],
    }


async def _create_prompt_version(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = PromptVersionInput.model_validate(raw)
    _require_production(ctx)
    prompt = None
    if payload.prompt_id is not None:
        prompt = await prompts.get_prompt_or_404(
            ctx.session, payload.prompt_id, ctx.project_id, lock=True
        )
    else:
        stable = await prompts.create_prompt(
            ctx.session,
            ctx.project_id,
            PromptCreate(
                name=payload.prompt_name,
                purpose=payload.purpose,
                target_type=payload.target_type,  # type: ignore[arg-type]
                target_id=payload.target_id,  # type: ignore[arg-type]
            ),
        )
        prompt = await prompts.get_prompt_or_404(ctx.session, stable.id, ctx.project_id, lock=True)
    if prompt is None:
        raise ToolExecutionError("PROMPT_NOT_FOUND", "Prompt 创建失败")
    references = [
        PromptReferenceInput(
            slot_key=item.slot_key,
            role=item.role,
            source_type=item.source_type,
            source_id=item.source_id,
            source_version_id=item.source_version_id,
            required=item.required,
            ordinal=item.ordinal,
        )
        for item in payload.references
    ]
    constraints = [
        PromptConstraintInput(
            constraint_type=item.constraint_type,
            text=item.text,
            ordinal=item.ordinal,
        )
        for item in payload.constraints
    ]
    version = await prompts.create_prompt_version(
        ctx.session,
        prompt.id,
        ctx.project_id,
        PromptVersionCreate(
            instruction=payload.instruction,
            negative_prompt=payload.negative_prompt,
            references=references,
            constraints=constraints,
            make_current=True,
            base_revision=prompt.revision,
            expected_current_version_id=prompt.current_version_id,
        ),
    )
    return {
        "prompt_id": str(prompt.id),
        "prompt_version_id": str(version.id),
        "version_no": version.version_no,
        "content_digest": version.content_digest,
        "basis_digest": version.basis_digest,
        "_business_links": [
            _link(
                "PROMPT",
                prompt.id,
                prompt.name,
                f"/projects/{ctx.project_id}/production-review",
                version_id=version.id,
            )
        ],
    }


async def _review_and_lock(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = ReviewLinkInput.model_validate(raw)
    _require_production(ctx)
    evidence = [
        ReviewEvidenceInput(
            source_type=item.source_type,
            source_id=item.source_id,
            source_version_id=item.source_version_id,
            role=item.role,
            ordinal=item.ordinal,
        )
        for item in payload.evidence
    ]
    review = await reviews.create_review_decision(
        ctx.session,
        ctx.project_id,
        ReviewDecisionCreate(
            target_type=payload.target_type,
            target_id=payload.target_id,
            target_version_id=payload.target_version_id,
            review_type="NON_MEDIA_PRODUCTION",
            decision="APPROVED",
            reviewer_ref=ctx.user_ref,
            reviewer_role=f"agent:{ctx.profile_slug}",
            note=payload.note,
            evidence=evidence,
        ),
    )
    lock = await reviews.lock_review(
        ctx.session,
        review.id,
        ctx.project_id,
        LockRequest(locked_by=f"agent:{ctx.profile_slug}", reason=payload.note),
    )
    return {
        "review_id": str(review.id),
        "lock_id": str(lock.id),
        "target_type": review.target_type,
        "target_id": str(review.target_id),
        "target_version_id": str(review.target_version_id),
        "_business_links": [
            _link(
                "REVIEW_DECISION",
                review.id,
                "制作审核决定",
                f"/projects/{ctx.project_id}/production-review",
            ),
            _link(
                "VERSION_LOCK",
                lock.id,
                "版本锁",
                f"/projects/{ctx.project_id}/production-review",
            ),
        ],
    }


async def _record_artifact_version(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = ArtifactVersionInput.model_validate(raw)
    _require_production(ctx)
    if payload.artifact_id:
        artifact = await artifacts.get_artifact_or_404(
            ctx.session, payload.artifact_id, ctx.project_id, lock=True
        )
    else:
        stable = await artifacts.create_artifact(
            ctx.session,
            ctx.project_id,
            ArtifactCreate(
                name=payload.name,
                artifact_type=payload.artifact_type,
                target_type="EPISODE",
                target_id=payload.episode_id,
            ),
        )
        artifact = await artifacts.get_artifact_or_404(
            ctx.session, stable.id, ctx.project_id, lock=True
        )
    if artifact is None:
        raise ToolExecutionError("ARTIFACT_NOT_FOUND", "Artifact 创建失败")
    inputs = [
        ArtifactInputSpec(
            source_type=item.source_type,
            source_id=item.source_id,
            source_version_id=item.source_version_id,
            role=item.role,
            ordinal=item.ordinal,
        )
        for item in payload.inputs
    ]
    version = await artifacts.create_artifact_version(
        ctx.session,
        artifact.id,
        ctx.project_id,
        ArtifactVersionCreate(
            payload_type=payload.payload_type,
            payload=payload.payload,
            summary=payload.summary,
            inputs=inputs,
            make_current=True,
            base_revision=artifact.revision,
            expected_current_version_id=artifact.current_version_id,
        ),
    )
    for item in payload.inputs:
        await artifacts.add_dependency(
            ctx.session,
            ctx.project_id,
            ArtifactDependencyCreate(
                upstream_business_type=item.source_type,
                upstream_business_id=item.source_id,
                upstream_business_version_id=item.source_version_id,
                downstream_artifact_version_id=version.id,
                relation_type="INPUT",
                ordinal=item.ordinal,
            ),
        )
    return {
        "artifact_id": str(artifact.id),
        "artifact_version_id": str(version.id),
        "content_digest": version.content_digest,
        "basis_digest": version.basis_digest,
        "_business_links": [
            _link(
                "ARTIFACT",
                artifact.id,
                artifact.name,
                f"/projects/{ctx.project_id}/production-review",
                version_id=version.id,
            )
        ],
    }


async def _schedule_checks(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = ScheduleChecksInput.model_validate(raw)
    _require_production(ctx)
    idem_base = content_digest(
        {
            "run_id": str(ctx.run_id),
            "prompt_version_id": str(payload.prompt_version_id),
            "lock_id": str(payload.lock_id),
            "artifact_id": str(payload.artifact_id),
        }
    )
    prompt_task, _ = await production_tasks.create_task(
        ctx.session,
        ctx.project_id,
        ProductionTaskCreate(
            task_type="PROMPT_VALIDATE",
            title="校验单集 Prompt 与合格引用",
            description="由真实 Agent 创建的非媒体 Prompt 一致性任务。",
            target_type="PROMPT_VERSION",
            target_id=payload.prompt_id,
            target_version_id=payload.prompt_version_id,
            priority=80,
            max_attempts=payload.max_attempts,
            timeout_seconds=payload.timeout_seconds,
        ),
        idempotency_key=f"agent-check-prompt-{idem_base[:32]}",
        actor_ref=f"agent:{ctx.user_ref}",
        data_origin=DataOrigin.AGENT,
    )
    governance_task, _ = await production_tasks.create_task(
        ctx.session,
        ctx.project_id,
        ProductionTaskCreate(
            task_type="GOVERNANCE_VALIDATE",
            title="校验单集 Review 与 VersionLock",
            description="复核 APPROVED ReviewDecision 和目标版本摘要。",
            target_type="VERSION_LOCK",
            target_id=payload.lock_id,
            priority=70,
            max_attempts=payload.max_attempts,
            timeout_seconds=payload.timeout_seconds,
        ),
        idempotency_key=f"agent-check-governance-{idem_base[:32]}",
        actor_ref=f"agent:{ctx.user_ref}",
        data_origin=DataOrigin.AGENT,
    )
    artifact_task, _ = await production_tasks.create_task(
        ctx.session,
        ctx.project_id,
        ProductionTaskCreate(
            task_type="ARTIFACT_RECURRENCY_CHECK",
            title="重算单集非媒体制作清单",
            description="按真实 Basis 与依赖边重算 Artifact CURRENT。",
            target_type="ARTIFACT",
            target_id=payload.artifact_id,
            priority=60,
            max_attempts=payload.max_attempts,
            timeout_seconds=payload.timeout_seconds,
        ),
        idempotency_key=f"agent-check-artifact-{idem_base[:32]}",
        actor_ref=f"agent:{ctx.user_ref}",
        data_origin=DataOrigin.AGENT,
    )
    await production_tasks.add_task_dependency(
        ctx.session,
        project_id=ctx.project_id,
        task_id=governance_task.id,
        depends_on_task_id=prompt_task.id,
        dependency_type=TaskDependencyType.FINISH_TO_START,
    )
    await production_tasks.add_task_dependency(
        ctx.session,
        project_id=ctx.project_id,
        task_id=artifact_task.id,
        depends_on_task_id=governance_task.id,
        dependency_type=TaskDependencyType.FINISH_TO_START,
    )
    run = await ctx.session.get(AgentRun, ctx.run_id)
    if run is not None:
        for task in (prompt_task, governance_task, artifact_task):
            await production_tasks.link_agent_run_task(
                ctx.session,
                project_id=ctx.project_id,
                agent_run_id=run.id,
                task_id=task.id,
                relation_type=AgentTaskRelation.CREATED,
            )
    return {
        "tasks": [
            {"task_id": str(item.id), "task_type": item.task_type, "status": item.status}
            for item in (prompt_task, governance_task, artifact_task)
        ],
        "_business_links": [
            _link(
                "PRODUCTION_TASK",
                item.id,
                item.title,
                f"/projects/{ctx.project_id}/tasks?taskId={item.id}",
            )
            for item in (prompt_task, governance_task, artifact_task)
        ],
    }


async def _get_task_status(ctx: ToolContext, raw: BaseModel) -> dict[str, object]:
    payload = TaskStatusInput.model_validate(raw)
    deadline = asyncio.get_running_loop().time() + 30
    while True:
        tasks = list(
            (
                await ctx.session.scalars(
                    select(ProductionTask).where(
                        ProductionTask.project_id == ctx.project_id,
                        ProductionTask.id.in_(payload.task_ids),
                    )
                )
            ).all()
        )
        if len(tasks) != len(payload.task_ids):
            raise ToolExecutionError("PRODUCTION_TASK_NOT_FOUND", "部分 ProductionTask 不存在")
        items = [
            {
                "task_id": str(item.id),
                "task_type": item.task_type,
                "status": item.status,
                "error_code": item.error_code,
                "output_digest": item.output_digest,
            }
            for item in tasks
        ]
        terminal = all(
            item.status
            in {
                ProductionTaskStatus.SUCCEEDED.value,
                ProductionTaskStatus.FAILED.value,
                ProductionTaskStatus.CANCELLED.value,
            }
            for item in tasks
        )
        if terminal:
            return {
                "terminal": True,
                "tasks": items,
                "_business_links": [
                    _link(
                        "PRODUCTION_TASK",
                        UUID(item["task_id"]),
                        f"{item['task_type']} {item['status']}",
                        f"/projects/{ctx.project_id}/tasks?taskId={item['task_id']}",
                    )
                    for item in items
                ],
            }
        if asyncio.get_running_loop().time() >= deadline:
            return {"terminal": False, "tasks": items}
        await asyncio.sleep(0.5)


def register_production_tools(
    tools: dict[str, RegisteredTool],
    settings: object,
) -> None:
    del settings
    tools.update(
        {
            "production.get_context": RegisteredTool(
                _manifest(
                    "production.get_context",
                    "读取生产上下文",
                    "读取制作类型、分集、结构化剧本、资产版本、既有 Scene/Shot/"
                    "Storyboard、Prompt、审核、Artifact、Task 和工作流 ID。",
                    "read",
                    ProductionContextInput,
                    required_scopes=["production:read", "project:read"],
                    timeout_seconds=30,
                    audit_level="full",
                ),
                ProductionContextInput,
                _production_get_context,
            ),
            "production.create_storyboard_bundle": RegisteredTool(
                _manifest(
                    "production.create_storyboard_bundle",
                    "创建单集场景事件镜头分镜",
                    "通过既有 Scene、StoryEvent、Shot、Storyboard Use Case "
                    "创建真实不可变版本并设为 current。",
                    "write",
                    StoryboardBundleInput,
                    required_scopes=["production:write", "scene:write", "shot:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                StoryboardBundleInput,
                _create_storyboard_bundle,
            ),
            "anime.create_character_design": RegisteredTool(
                _manifest(
                    "anime.create_character_design",
                    "创建 2D 角色设计与三视图",
                    "创建 ANIME_2D Style Bible、CharacterDesign、不可变设计版本和 ModelSheet。",
                    "write",
                    AnimeDesignInput,
                    required_scopes=["anime:write", "asset:read"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                AnimeDesignInput,
                _create_anime_design,
            ),
            "motion_comic.create_panel": RegisteredTool(
                _manifest(
                    "motion_comic.create_panel",
                    "创建动态漫 Panel",
                    "为 MOTION_COMIC 项目创建最小 Panel 与不可变版本，不生成媒体。",
                    "write",
                    MotionPanelInput,
                    required_scopes=["motion_comic:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=20,
                    idempotency="required",
                    audit_level="full",
                ),
                MotionPanelInput,
                _create_motion_panel,
            ),
            "motion_comic.create_sequence": RegisteredTool(
                _manifest(
                    "motion_comic.create_sequence",
                    "创建动态漫 Sequence",
                    "为 MOTION_COMIC 项目创建最小 Sequence 与不可变版本，"
                    "只引用真实 Panel/Shot 版本，不生成媒体。",
                    "write",
                    MotionSequenceInput,
                    required_scopes=["motion_comic:write", "shot:read"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=20,
                    idempotency="required",
                    audit_level="full",
                ),
                MotionSequenceInput,
                _create_motion_sequence,
            ),
            "prompt.create_version": RegisteredTool(
                _manifest(
                    "prompt.create_version",
                    "创建 Prompt 新版本",
                    "创建或更新 Prompt 稳定对象，并通过真实引用版本生成新的不可变 PromptVersion。",
                    "write",
                    PromptVersionInput,
                    required_scopes=["prompt:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=20,
                    idempotency="required",
                    audit_level="full",
                ),
                PromptVersionInput,
                _create_prompt_version,
            ),
            "review.approve_and_lock": RegisteredTool(
                _manifest(
                    "review.approve_and_lock",
                    "提交制作审核并锁定版本",
                    "服务端读取目标 content/basis digest，创建 APPROVED "
                    "ReviewDecision 和受控 VersionLock。",
                    "write",
                    ReviewLinkInput,
                    required_scopes=["review:write", "lock:write"],
                    risk_level="high",
                    approval_policy="always",
                    timeout_seconds=20,
                    idempotency="required",
                    audit_level="full",
                ),
                ReviewLinkInput,
                _review_and_lock,
            ),
            "artifact.record_version": RegisteredTool(
                _manifest(
                    "artifact.record_version",
                    "创建 Artifact 与 Basis",
                    "通过服务端真实输入版本创建不可变 ArtifactVersion、Basis "
                    "和依赖边，不生成媒体。",
                    "write",
                    ArtifactVersionInput,
                    required_scopes=["artifact:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=30,
                    idempotency="required",
                    audit_level="full",
                ),
                ArtifactVersionInput,
                _record_artifact_version,
            ),
            "production.schedule_checks": RegisteredTool(
                _manifest(
                    "production.schedule_checks",
                    "调度单集生产校验",
                    "创建 Prompt、治理和 Artifact 三个真实 ProductionTask，"
                    "并建立依赖与 Agent Run 关联。",
                    "write",
                    ScheduleChecksInput,
                    required_scopes=["production:write", "task:write"],
                    risk_level="medium",
                    approval_policy="always",
                    timeout_seconds=20,
                    idempotency="required",
                    audit_level="full",
                ),
                ScheduleChecksInput,
                _schedule_checks,
            ),
            "production.get_task_status": RegisteredTool(
                _manifest(
                    "production.get_task_status",
                    "读取生产任务状态",
                    "轮询当前项目的真实 ProductionTask、Attempt 结果和输出摘要，最多等待 30 秒。",
                    "read",
                    TaskStatusInput,
                    required_scopes=["production:read", "task:read"],
                    timeout_seconds=40,
                    audit_level="full",
                ),
                TaskStatusInput,
                _get_task_status,
            ),
        }
    )
