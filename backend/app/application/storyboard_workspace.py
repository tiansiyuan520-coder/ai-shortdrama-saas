from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, TypeVar
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404
from app.application.production_profiles import get_profile
from app.application.story_content_common import require_current_mutation
from app.application.version_governance import enforce_current_unlocked, propagate_stale
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.asset_models import (
    AssetVariantVersion,
    AssetVersion,
    CharacterStateVersion,
)
from app.infrastructure.database_models import Asset, Episode, MediaAsset, Project
from app.infrastructure.production_storyboard_models import (
    MotionComicSequence,
    MotionComicSequencePanel,
    MotionComicSequenceVersion,
    Scene,
    SceneAssetRef,
    SceneCharacterRef,
    ScenePropRef,
    SceneScriptLink,
    SceneVersion,
    Shot,
    ShotAssetRef,
    ShotContinuityRef,
    ShotScriptLineRef,
    ShotVersion,
    Storyboard,
    StoryboardPanel,
    StoryboardPanelMediaRef,
    StoryboardVersion,
    StoryEvent,
    StoryEventParticipant,
    StoryEventScriptLineRef,
    StoryEventVersion,
)
from app.infrastructure.professional_models import (
    MotionComicPanel,
    MotionComicPanelVersion,
)
from app.infrastructure.story_models import (
    ScriptLine,
    ScriptScene,
    StructuredScriptVersion,
)
from app.schemas.asset_content import VersionActivation
from app.schemas.storyboard import (
    MotionComicSequenceCreate,
    MotionComicSequenceVersionCreate,
    MotionComicSequenceVersionRead,
    ReorderRequest,
    SceneCreate,
    SceneVersionCreate,
    SceneVersionRead,
    ShotCreate,
    ShotVersionCreate,
    ShotVersionRead,
    StableRead,
    StoryboardCreate,
    StoryboardVersionCreate,
    StoryboardVersionRead,
    StoryEventCreate,
    StoryEventVersionCreate,
    StoryEventVersionRead,
)

T = TypeVar("T")
StableModel = type[Any]
VersionModel = type[Any]
FORMAL_PRODUCTION_TYPES = ("LIVE_ACTION", "ANIME_2D", "MOTION_COMIC")


def _jsonable(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    return value


def _digest(value: object) -> str:
    return content_digest(_jsonable(value))


async def _production_context(
    session: AsyncSession,
    project_id: UUID,
    *,
    require_route: bool = False,
    motion_comic_only: bool = False,
) -> tuple[Project, Any]:
    project = await get_project_or_404(session, project_id)
    profile = await get_profile(session, project_id)
    if motion_comic_only and profile.production_type != "MOTION_COMIC":
        raise ApiError(
            409,
            "PRODUCTION_TYPE_MISMATCH",
            "该编排仅适用于 MOTION_COMIC 项目",
            {"production_type": profile.production_type, "allowed": ["MOTION_COMIC"]},
        )
    if profile.production_type not in FORMAL_PRODUCTION_TYPES:
        raise ApiError(
            409,
            "PRODUCTION_TYPE_MISMATCH",
            "项目尚未启用可创建正式场景、事件、镜头或分镜的制作类型",
            {
                "production_type": profile.production_type,
                "allowed": list(FORMAL_PRODUCTION_TYPES),
            },
        )
    if profile.capability_status != "READY":
        raise ApiError(
            409,
            "PRODUCTION_CAPABILITY_NOT_READY",
            "项目制作能力尚未就绪",
            {"capability_status": profile.capability_status},
        )
    if require_route and profile.generation_route not in {
        "STORYBOARD",
        "REFERENCE_VIDEO",
    }:
        raise ApiError(
            409,
            "GENERATION_ROUTE_REQUIRED",
            "创建正式镜头或分镜前必须明确生成路线",
            {"generation_route": profile.generation_route},
        )
    return project, profile


async def _episode_or_404(
    session: AsyncSession,
    project_id: UUID,
    episode_id: UUID,
) -> Episode:
    episode = await session.scalar(
        select(Episode).where(
            Episode.id == episode_id,
            Episode.project_id == project_id,
            Episode.deleted_at.is_(None),
        )
    )
    if episode is None:
        raise ApiError(404, "EPISODE_NOT_FOUND", "分集不存在或无权访问")
    return episode


async def get_stable_or_404(
    session: AsyncSession,
    model: StableModel,
    stable_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> Any:
    await get_project_or_404(session, project_id)
    statement = select(model).where(
        model.id == stable_id,
        model.project_id == project_id,
        model.status != "ARCHIVED",
    )
    if lock:
        statement = statement.with_for_update()
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(
            404,
            f"{model.__tablename__.upper()}_NOT_FOUND",
            "编排资料不存在或无权访问",
        )
    return row


async def get_version_or_404(
    session: AsyncSession,
    model: VersionModel,
    version_id: UUID,
    project_id: UUID,
) -> Any:
    await get_project_or_404(session, project_id)
    row = await session.scalar(
        select(model).where(model.id == version_id, model.project_id == project_id)
    )
    if row is None:
        raise ApiError(404, "VERSION_NOT_FOUND", "编排版本不存在或无权访问")
    return row


def _stable_read(row: Any) -> StableRead:
    return StableRead.model_validate(row)


def _next_number(
    model: VersionModel,
    parent_column: object,
    parent_id: UUID,
) -> Any:
    return select(func.coalesce(func.max(model.version_no), 0)).where(parent_column == parent_id)


async def _prepare_version(
    session: AsyncSession,
    project_id: UUID,
    parent: Any,
    payload: Any,
    target_type: str,
) -> None:
    if payload.make_current:
        require_current_mutation(
            parent,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session,
            project_id,
            target_type,
            parent.current_version_id,
        )


def _activate(parent: Any, version: Any) -> None:
    parent.current_version_id = version.id
    parent.revision += 1
    parent.status = "ACTIVE"


async def activate_version(
    session: AsyncSession,
    stable_model: StableModel,
    stable_id: UUID,
    version_model: VersionModel,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    *,
    parent_column: str,
) -> Any:
    await _production_context(session, project_id)
    version = await get_version_or_404(session, version_model, version_id, project_id)
    parent = await get_stable_or_404(
        session,
        stable_model,
        stable_id,
        project_id,
        lock=True,
    )
    if getattr(version, parent_column) != parent.id:
        raise ApiError(404, "VERSION_NOT_FOUND", "编排版本不存在或无权访问")
    require_current_mutation(
        parent,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    target_type = {
        SceneVersion: "SCENE_VERSION",
        StoryEventVersion: "STORY_EVENT_VERSION",
        ShotVersion: "SHOT_VERSION",
        StoryboardVersion: "STORYBOARD_VERSION",
        MotionComicSequenceVersion: "MOTION_COMIC_SEQUENCE_VERSION",
    }[version_model]
    await enforce_current_unlocked(
        session,
        project_id,
        target_type,
        parent.current_version_id,
    )
    _activate(parent, version)
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type=target_type,
        source_id=parent.id,
        source_version_id=version.id,
        actor_ref="storyboard-activation",
    )
    await session.flush()
    return version


async def list_stables(
    session: AsyncSession,
    model: StableModel,
    project_id: UUID,
    episode_id: UUID,
) -> list[Any]:
    await _production_context(session, project_id)
    await _episode_or_404(session, project_id, episode_id)
    order_column = getattr(model, "item_order", model.created_at)
    rows = list(
        (
            await session.scalars(
                select(model)
                .where(
                    model.project_id == project_id,
                    model.episode_id == episode_id,
                    model.status != "ARCHIVED",
                )
                .order_by(order_column, model.created_at)
            )
        ).all()
    )
    return [_stable_read(row) for row in rows]


async def reorder_stables(
    session: AsyncSession,
    model: StableModel,
    project_id: UUID,
    episode_id: UUID,
    payload: ReorderRequest,
) -> list[Any]:
    await _production_context(session, project_id)
    await _episode_or_404(session, project_id, episode_id)
    await session.execute(select(Project.id).where(Project.id == project_id).with_for_update())
    rows = list(
        (
            await session.scalars(
                select(model)
                .where(
                    model.project_id == project_id,
                    model.episode_id == episode_id,
                    model.status != "ARCHIVED",
                )
                .with_for_update()
            )
        ).all()
    )
    current_ids = {row.id for row in rows}
    if set(payload.ordered_ids) != current_ids:
        raise ApiError(
            422,
            "ORDER_SET_MISMATCH",
            "排序必须提交当前分集完整且不跨集的 ID 集合",
            {
                "expected_count": len(current_ids),
                "received_count": len(payload.ordered_ids),
            },
        )
    by_id = {row.id: row for row in rows}
    for index, stable_id in enumerate(payload.ordered_ids):
        by_id[stable_id].item_order = index
        by_id[stable_id].revision += 1
    await session.flush()
    for stable_id in payload.ordered_ids:
        await session.refresh(by_id[stable_id])
    return [_stable_read(by_id[stable_id]) for stable_id in payload.ordered_ids]


async def create_scene(
    session: AsyncSession,
    project_id: UUID,
    payload: SceneCreate,
) -> StableRead:
    await _production_context(session, project_id)
    project = await get_project_or_404(session, project_id)
    await _episode_or_404(session, project_id, payload.episode_id)
    row = Scene(
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        name=payload.name,
        item_order=payload.scene_order,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_story_event(
    session: AsyncSession,
    project_id: UUID,
    payload: StoryEventCreate,
) -> StableRead:
    await _production_context(session, project_id)
    project = await get_project_or_404(session, project_id)
    await _episode_or_404(session, project_id, payload.episode_id)
    if payload.scene_id:
        scene = await get_stable_or_404(session, Scene, payload.scene_id, project_id)
        if scene.episode_id != payload.episode_id:
            raise ApiError(422, "SCENE_EPISODE_MISMATCH", "事件场景不属于当前分集")
    row = StoryEvent(
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        scene_id=payload.scene_id,
        name=payload.name,
        item_order=payload.event_order,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_shot(
    session: AsyncSession,
    project_id: UUID,
    payload: ShotCreate,
) -> StableRead:
    await _production_context(session, project_id, require_route=True)
    project = await get_project_or_404(session, project_id)
    await _episode_or_404(session, project_id, payload.episode_id)
    scene = await get_stable_or_404(session, Scene, payload.scene_id, project_id)
    if scene.episode_id != payload.episode_id:
        raise ApiError(422, "SCENE_EPISODE_MISMATCH", "镜头场景不属于当前分集")
    row = Shot(
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        scene_id=payload.scene_id,
        name=payload.name,
        item_order=payload.shot_order,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_storyboard(
    session: AsyncSession,
    project_id: UUID,
    payload: StoryboardCreate,
) -> StableRead:
    await _production_context(session, project_id, require_route=True)
    project = await get_project_or_404(session, project_id)
    await _episode_or_404(session, project_id, payload.episode_id)
    row = Storyboard(
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        name=payload.name,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_motion_sequence(
    session: AsyncSession,
    project_id: UUID,
    payload: MotionComicSequenceCreate,
) -> StableRead:
    await _production_context(
        session,
        project_id,
        require_route=True,
        motion_comic_only=True,
    )
    project = await get_project_or_404(session, project_id)
    await _episode_or_404(session, project_id, payload.episode_id)
    row = MotionComicSequence(
        organization_id=project.organization_id,
        project_id=project_id,
        episode_id=payload.episode_id,
        name=payload.name,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def _asset_version_ref(
    session: AsyncSession,
    project_id: UUID,
    asset_id: UUID,
    version_id: UUID,
    *,
    allowed_types: Sequence[str] | None = None,
) -> tuple[Asset, AssetVersion]:
    asset = await session.scalar(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.project_id == project_id,
            Asset.deleted_at.is_(None),
        )
    )
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    if allowed_types and asset.asset_type not in allowed_types:
        raise ApiError(422, "ASSET_TYPE_MISMATCH", "资产类型不适用于当前引用")
    version = await session.scalar(
        select(AssetVersion).where(
            AssetVersion.id == version_id,
            AssetVersion.project_id == project_id,
            AssetVersion.asset_id == asset.id,
        )
    )
    if version is None:
        raise ApiError(409, "ASSET_VERSION_MISMATCH", "资产版本不属于当前资产")
    return asset, version


async def _variant_ref(
    session: AsyncSession,
    project_id: UUID,
    asset_id: UUID,
    version_id: UUID,
) -> AssetVariantVersion:
    version = await session.scalar(
        select(AssetVariantVersion).where(
            AssetVariantVersion.id == version_id,
            AssetVariantVersion.project_id == project_id,
            AssetVariantVersion.asset_id == asset_id,
        )
    )
    if version is None:
        raise ApiError(
            409,
            "ASSET_VARIANT_VERSION_MISMATCH",
            "Variant 版本不属于当前资产",
        )
    return version


async def _state_ref(
    session: AsyncSession,
    project_id: UUID,
    asset_id: UUID,
    version_id: UUID,
) -> CharacterStateVersion:
    version = await session.scalar(
        select(CharacterStateVersion).where(
            CharacterStateVersion.id == version_id,
            CharacterStateVersion.project_id == project_id,
            CharacterStateVersion.character_asset_id == asset_id,
        )
    )
    if version is None:
        raise ApiError(
            409,
            "CHARACTER_STATE_VERSION_MISMATCH",
            "角色状态版本不属于当前角色",
        )
    return version


async def _structured_version(
    session: AsyncSession,
    project_id: UUID,
    episode_id: UUID,
    version_id: UUID,
) -> StructuredScriptVersion:
    version = await session.scalar(
        select(StructuredScriptVersion).where(
            StructuredScriptVersion.id == version_id,
            StructuredScriptVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "STRUCTURED_SCRIPT_VERSION_NOT_FOUND", "结构化剧本版本不存在")
    if version.episode_id != episode_id:
        raise ApiError(
            422,
            "STRUCTURED_SCRIPT_EPISODE_MISMATCH",
            "结构化剧本版本不属于当前分集",
        )
    return version


async def _script_scene_ref(
    session: AsyncSession,
    project_id: UUID,
    episode_id: UUID,
    structured_version_id: UUID,
    script_scene_id: UUID,
) -> ScriptScene:
    await _structured_version(session, project_id, episode_id, structured_version_id)
    scene = await session.scalar(
        select(ScriptScene).where(
            ScriptScene.id == script_scene_id,
            ScriptScene.project_id == project_id,
            ScriptScene.structured_script_version_id == structured_version_id,
        )
    )
    if scene is None:
        raise ApiError(422, "SCRIPT_SCENE_MISMATCH", "剧本 Scene 引用无效")
    return scene


async def _script_line_ref(
    session: AsyncSession,
    project_id: UUID,
    episode_id: UUID,
    structured_version_id: UUID,
    script_line_id: UUID,
) -> ScriptLine:
    await _structured_version(session, project_id, episode_id, structured_version_id)
    line = await session.scalar(
        select(ScriptLine).where(
            ScriptLine.id == script_line_id,
            ScriptLine.project_id == project_id,
            ScriptLine.structured_script_version_id == structured_version_id,
        )
    )
    if line is None:
        raise ApiError(422, "SCRIPT_LINE_MISMATCH", "剧本 Line 引用无效")
    return line


async def _shot_or_404(
    session: AsyncSession,
    project_id: UUID,
    shot_id: UUID,
) -> Shot:
    return await get_stable_or_404(session, Shot, shot_id, project_id)


async def create_scene_version(
    session: AsyncSession,
    scene_id: UUID,
    project_id: UUID,
    payload: SceneVersionCreate,
) -> SceneVersionRead:
    await _production_context(session, project_id)
    scene = await get_stable_or_404(session, Scene, scene_id, project_id, lock=True)
    await _prepare_version(session, project_id, scene, payload, "SCENE_VERSION")
    for ref in payload.scene_assets:
        await _asset_version_ref(
            session,
            project_id,
            ref.scene_asset_id,
            ref.asset_version_id,
            allowed_types=("scene",),
        )
        if ref.variant_version_id:
            await _variant_ref(session, project_id, ref.scene_asset_id, ref.variant_version_id)
    for ref in payload.characters:
        await _asset_version_ref(
            session,
            project_id,
            ref.character_asset_id,
            ref.character_asset_version_id,
            allowed_types=("character",),
        )
        if ref.character_state_version_id:
            await _state_ref(
                session,
                project_id,
                ref.character_asset_id,
                ref.character_state_version_id,
            )
    for ref in payload.props:
        await _asset_version_ref(
            session,
            project_id,
            ref.prop_asset_id,
            ref.asset_version_id,
            allowed_types=("prop",),
        )
        if ref.variant_version_id:
            await _variant_ref(session, project_id, ref.prop_asset_id, ref.variant_version_id)
    for ref in payload.script_scenes:
        await _script_scene_ref(
            session,
            project_id,
            scene.episode_id,
            ref.structured_script_version_id,
            ref.script_scene_id,
        )
    values = payload.model_dump(
        mode="json",
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "scene_assets",
            "characters",
            "props",
            "script_scenes",
        },
    )
    digest_value = {
        **values,
        "scene_assets": [ref.model_dump(mode="json") for ref in payload.scene_assets],
        "characters": [ref.model_dump(mode="json") for ref in payload.characters],
        "props": [ref.model_dump(mode="json") for ref in payload.props],
        "script_scenes": [ref.model_dump(mode="json") for ref in payload.script_scenes],
    }
    next_no = (
        int(
            await session.scalar(
                _next_number(
                    SceneVersion,
                    SceneVersion.scene_id,
                    scene.id,
                )
            )
            or 0
        )
        + 1
    )
    version = SceneVersion(
        id=uuid4(),
        organization_id=scene.organization_id,
        project_id=project_id,
        episode_id=scene.episode_id,
        scene_id=scene.id,
        version_no=next_no,
        **values,
        content_digest=_digest(digest_value),
        basis_digest=_digest(
            {
                "scene_id": str(scene.id),
                "episode_id": str(scene.episode_id),
                "structured_script_version_ids": [
                    str(ref.structured_script_version_id) for ref in payload.script_scenes
                ],
            }
        ),
    )
    session.add(version)
    await session.flush()
    for ref in payload.scene_assets:
        session.add(
            SceneAssetRef(
                organization_id=scene.organization_id,
                project_id=project_id,
                scene_id=scene.id,
                scene_version_id=version.id,
                **ref.model_dump(),
            )
        )
    for ref in payload.characters:
        session.add(
            SceneCharacterRef(
                organization_id=scene.organization_id,
                project_id=project_id,
                scene_id=scene.id,
                scene_version_id=version.id,
                **ref.model_dump(),
            )
        )
    for ref in payload.props:
        session.add(
            ScenePropRef(
                organization_id=scene.organization_id,
                project_id=project_id,
                scene_id=scene.id,
                scene_version_id=version.id,
                **ref.model_dump(),
            )
        )
    for ref in payload.script_scenes:
        session.add(
            SceneScriptLink(
                organization_id=scene.organization_id,
                project_id=project_id,
                scene_id=scene.id,
                scene_version_id=version.id,
                **ref.model_dump(),
            )
        )
    if payload.make_current:
        _activate(scene, version)
        scene.item_order = payload.scene_order
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="SCENE_VERSION",
            source_id=scene.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await scene_version_read(session, version)


async def list_versions(
    session: AsyncSession,
    model: VersionModel,
    parent_column: object,
    parent_id: UUID,
    project_id: UUID,
) -> list[Any]:
    await _production_context(session, project_id)
    return list(
        (
            await session.scalars(
                select(model)
                .where(parent_column == parent_id, model.project_id == project_id)
                .order_by(model.version_no.desc())
            )
        ).all()
    )


async def scene_version_read(
    session: AsyncSession,
    version: SceneVersion,
) -> SceneVersionRead:
    scene_asset_rows = list(
        (
            await session.scalars(
                select(SceneAssetRef)
                .where(SceneAssetRef.scene_version_id == version.id)
                .order_by(SceneAssetRef.ordinal)
            )
        ).all()
    )
    character_rows = list(
        (
            await session.scalars(
                select(SceneCharacterRef)
                .where(SceneCharacterRef.scene_version_id == version.id)
                .order_by(SceneCharacterRef.ordinal)
            )
        ).all()
    )
    prop_rows = list(
        (
            await session.scalars(
                select(ScenePropRef)
                .where(ScenePropRef.scene_version_id == version.id)
                .order_by(ScenePropRef.ordinal)
            )
        ).all()
    )
    script_rows = list(
        (
            await session.scalars(
                select(SceneScriptLink)
                .where(SceneScriptLink.scene_version_id == version.id)
                .order_by(SceneScriptLink.ordinal)
            )
        ).all()
    )
    return SceneVersionRead(
        **{
            field: getattr(version, field)
            for field in SceneVersionRead.model_fields
            if field not in {"scene_assets", "characters", "props", "script_scenes"}
        },
        scene_assets=[
            {
                "scene_asset_id": row.scene_asset_id,
                "asset_version_id": row.asset_version_id,
                "variant_version_id": row.variant_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in scene_asset_rows
        ],
        characters=[
            {
                "character_asset_id": row.character_asset_id,
                "character_asset_version_id": row.character_asset_version_id,
                "character_state_version_id": row.character_state_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in character_rows
        ],
        props=[
            {
                "prop_asset_id": row.prop_asset_id,
                "asset_version_id": row.asset_version_id,
                "variant_version_id": row.variant_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in prop_rows
        ],
        script_scenes=[
            {
                "structured_script_version_id": row.structured_script_version_id,
                "script_scene_id": row.script_scene_id,
                "ordinal": row.ordinal,
            }
            for row in script_rows
        ],
    )


async def create_story_event_version(
    session: AsyncSession,
    event_id: UUID,
    project_id: UUID,
    payload: StoryEventVersionCreate,
) -> StoryEventVersionRead:
    await _production_context(session, project_id)
    event = await get_stable_or_404(session, StoryEvent, event_id, project_id, lock=True)
    await _prepare_version(session, project_id, event, payload, "STORY_EVENT_VERSION")
    if payload.scene_id != event.scene_id:
        raise ApiError(
            409,
            "STORY_EVENT_SCENE_MISMATCH",
            "事件版本的场景必须与稳定事件容器一致",
        )
    for ref in payload.participants:
        await _asset_version_ref(
            session,
            project_id,
            ref.character_asset_id,
            ref.character_asset_version_id,
            allowed_types=("character",),
        )
        if ref.character_state_version_id:
            await _state_ref(
                session,
                project_id,
                ref.character_asset_id,
                ref.character_state_version_id,
            )
    for ref in payload.script_lines:
        await _script_line_ref(
            session,
            project_id,
            event.episode_id,
            ref.structured_script_version_id,
            ref.script_line_id,
        )
    values = payload.model_dump(
        mode="json",
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "participants",
            "script_lines",
            "scene_id",
        },
    )
    digest_value = {
        **values,
        "participants": [ref.model_dump(mode="json") for ref in payload.participants],
        "script_lines": [ref.model_dump(mode="json") for ref in payload.script_lines],
    }
    next_no = (
        int(
            await session.scalar(
                _next_number(
                    StoryEventVersion,
                    StoryEventVersion.event_id,
                    event.id,
                )
            )
            or 0
        )
        + 1
    )
    version = StoryEventVersion(
        id=uuid4(),
        organization_id=event.organization_id,
        project_id=project_id,
        episode_id=event.episode_id,
        event_id=event.id,
        scene_id=event.scene_id,
        version_no=next_no,
        **values,
        content_digest=_digest(digest_value),
        basis_digest=_digest(
            {
                "event_id": str(event.id),
                "episode_id": str(event.episode_id),
                "scene_id": str(event.scene_id) if event.scene_id else None,
                "structured_script_version_ids": [
                    str(ref.structured_script_version_id) for ref in payload.script_lines
                ],
            }
        ),
    )
    session.add(version)
    await session.flush()
    for ref in payload.participants:
        session.add(
            StoryEventParticipant(
                organization_id=event.organization_id,
                project_id=project_id,
                episode_id=event.episode_id,
                event_id=event.id,
                event_version_id=version.id,
                **ref.model_dump(),
            )
        )
    for ref in payload.script_lines:
        session.add(
            StoryEventScriptLineRef(
                organization_id=event.organization_id,
                project_id=project_id,
                episode_id=event.episode_id,
                event_id=event.id,
                event_version_id=version.id,
                **ref.model_dump(),
            )
        )
    if payload.make_current:
        _activate(event, version)
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="STORY_EVENT_VERSION",
            source_id=event.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await story_event_version_read(session, version)


async def story_event_version_read(
    session: AsyncSession,
    version: StoryEventVersion,
) -> StoryEventVersionRead:
    participants = list(
        (
            await session.scalars(
                select(StoryEventParticipant)
                .where(StoryEventParticipant.event_version_id == version.id)
                .order_by(StoryEventParticipant.ordinal)
            )
        ).all()
    )
    lines = list(
        (
            await session.scalars(
                select(StoryEventScriptLineRef)
                .where(StoryEventScriptLineRef.event_version_id == version.id)
                .order_by(StoryEventScriptLineRef.ordinal)
            )
        ).all()
    )
    return StoryEventVersionRead(
        **{
            field: getattr(version, field)
            for field in StoryEventVersionRead.model_fields
            if field not in {"participants", "script_lines"}
        },
        participants=[
            {
                "character_asset_id": row.character_asset_id,
                "character_asset_version_id": row.character_asset_version_id,
                "character_state_version_id": row.character_state_version_id,
                "role": row.role,
                "knowledge_before": row.knowledge_before,
                "knowledge_after": row.knowledge_after,
                "action_decision": row.action_decision,
                "prop_ownership_state": row.prop_ownership_state,
                "ordinal": row.ordinal,
            }
            for row in participants
        ],
        script_lines=[
            {
                "structured_script_version_id": row.structured_script_version_id,
                "script_line_id": row.script_line_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in lines
        ],
    )


async def create_shot_version(
    session: AsyncSession,
    shot_id: UUID,
    project_id: UUID,
    payload: ShotVersionCreate,
) -> ShotVersionRead:
    _, profile = await _production_context(session, project_id, require_route=True)
    shot = await get_stable_or_404(session, Shot, shot_id, project_id, lock=True)
    await _prepare_version(session, project_id, shot, payload, "SHOT_VERSION")
    if shot.scene_id is None:
        raise ApiError(409, "SHOT_SCENE_REQUIRED", "Shot 必须绑定戏剧 Scene")
    scene = await get_stable_or_404(session, Scene, shot.scene_id, project_id)
    if scene.episode_id != shot.episode_id:
        raise ApiError(409, "SHOT_SCENE_EPISODE_MISMATCH", "Shot 场景与分集不一致")
    for ref in payload.asset_refs:
        asset, _ = await _asset_version_ref(
            session,
            project_id,
            ref.asset_id,
            ref.asset_version_id,
            allowed_types=("character", "scene", "prop"),
        )
        if ref.variant_version_id:
            await _variant_ref(session, project_id, asset.id, ref.variant_version_id)
        if ref.character_state_version_id:
            if asset.asset_type != "character":
                raise ApiError(
                    422,
                    "CHARACTER_STATE_ASSET_MISMATCH",
                    "角色状态只能引用 character Asset",
                )
            await _state_ref(
                session,
                project_id,
                asset.id,
                ref.character_state_version_id,
            )
    for ref in payload.script_lines:
        await _script_line_ref(
            session,
            project_id,
            shot.episode_id,
            ref.structured_script_version_id,
            ref.script_line_id,
        )
    for ref in payload.continuity_refs:
        related = await _shot_or_404(session, project_id, ref.related_shot_id)
        if related.episode_id != shot.episode_id:
            raise ApiError(422, "SHOT_CONTINUITY_EPISODE_MISMATCH", "连续性镜头不属于当前分集")
        if related.id == shot.id:
            raise ApiError(422, "SHOT_CONTINUITY_SELF_REFERENCE", "Shot 不得引用自身")
    values = payload.model_dump(
        mode="json",
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "asset_refs",
            "script_lines",
            "continuity_refs",
        },
    )
    digest_value = {
        **values,
        "production_type": profile.production_type,
        "generation_route": profile.generation_route,
        "asset_refs": [ref.model_dump(mode="json") for ref in payload.asset_refs],
        "script_lines": [ref.model_dump(mode="json") for ref in payload.script_lines],
        "continuity_refs": [ref.model_dump(mode="json") for ref in payload.continuity_refs],
    }
    next_no = (
        int(await session.scalar(_next_number(ShotVersion, ShotVersion.shot_id, shot.id)) or 0) + 1
    )
    version = ShotVersion(
        id=uuid4(),
        organization_id=shot.organization_id,
        project_id=project_id,
        episode_id=shot.episode_id,
        scene_id=shot.scene_id,
        shot_id=shot.id,
        version_no=next_no,
        production_type=profile.production_type,
        generation_route=profile.generation_route,
        script_line_ref_count=len(payload.script_lines),
        **values,
        content_digest=_digest(digest_value),
        basis_digest=_digest(
            {
                "shot_id": str(shot.id),
                "episode_id": str(shot.episode_id),
                "scene_id": str(shot.scene_id),
                "production_type": profile.production_type,
                "generation_route": profile.generation_route,
                "structured_script_version_ids": [
                    str(ref.structured_script_version_id) for ref in payload.script_lines
                ],
            }
        ),
    )
    session.add(version)
    await session.flush()
    for ref in payload.asset_refs:
        session.add(
            ShotAssetRef(
                organization_id=shot.organization_id,
                project_id=project_id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                shot_version_id=version.id,
                **ref.model_dump(),
            )
        )
    for ref in payload.script_lines:
        session.add(
            ShotScriptLineRef(
                organization_id=shot.organization_id,
                project_id=project_id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                shot_version_id=version.id,
                **ref.model_dump(),
            )
        )
    for ref in payload.continuity_refs:
        session.add(
            ShotContinuityRef(
                organization_id=shot.organization_id,
                project_id=project_id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                shot_version_id=version.id,
                **ref.model_dump(),
            )
        )
    if payload.make_current:
        _activate(shot, version)
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="SHOT_VERSION",
            source_id=shot.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await shot_version_read(session, version)


async def shot_version_read(
    session: AsyncSession,
    version: ShotVersion,
) -> ShotVersionRead:
    asset_rows = list(
        (
            await session.scalars(
                select(ShotAssetRef)
                .where(ShotAssetRef.shot_version_id == version.id)
                .order_by(ShotAssetRef.ordinal)
            )
        ).all()
    )
    line_rows = list(
        (
            await session.scalars(
                select(ShotScriptLineRef)
                .where(ShotScriptLineRef.shot_version_id == version.id)
                .order_by(ShotScriptLineRef.ordinal)
            )
        ).all()
    )
    continuity_rows = list(
        (
            await session.scalars(
                select(ShotContinuityRef)
                .where(ShotContinuityRef.shot_version_id == version.id)
                .order_by(ShotContinuityRef.ordinal)
            )
        ).all()
    )
    return ShotVersionRead(
        **{
            field: getattr(version, field)
            for field in ShotVersionRead.model_fields
            if field not in {"asset_refs", "script_lines", "continuity_refs"}
        },
        asset_refs=[
            {
                "asset_id": row.asset_id,
                "asset_version_id": row.asset_version_id,
                "variant_version_id": row.variant_version_id,
                "character_state_version_id": row.character_state_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in asset_rows
        ],
        script_lines=[
            {
                "structured_script_version_id": row.structured_script_version_id,
                "script_line_id": row.script_line_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in line_rows
        ],
        continuity_refs=[
            {
                "related_shot_id": row.related_shot_id,
                "relation_type": row.relation_type,
                "ordinal": row.ordinal,
                "note": row.note,
            }
            for row in continuity_rows
        ],
    )


async def create_storyboard_version(
    session: AsyncSession,
    storyboard_id: UUID,
    project_id: UUID,
    payload: StoryboardVersionCreate,
) -> StoryboardVersionRead:
    _, profile = await _production_context(session, project_id, require_route=True)
    storyboard = await get_stable_or_404(session, Storyboard, storyboard_id, project_id, lock=True)
    await _prepare_version(session, project_id, storyboard, payload, "STORYBOARD_VERSION")
    validated_media: dict[tuple[UUID, UUID, str], MediaAsset] = {}
    for panel in payload.panels:
        if panel.shot_version_id:
            shot_version = await get_version_or_404(
                session, ShotVersion, panel.shot_version_id, project_id
            )
            if shot_version.episode_id != storyboard.episode_id:
                raise ApiError(
                    422,
                    "STORYBOARD_SHOT_EPISODE_MISMATCH",
                    "Storyboard Panel 的 Shot 不属于当前分集",
                )
        for media_ref in panel.media:
            media = await get_media_or_404(session, media_ref.media_id, project_id)
            validated_media[(panel.panel_order, media.id, media_ref.role)] = media
    values = payload.model_dump(
        mode="json",
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "panels",
        },
    )
    digest_panels = [
        {
            **panel.model_dump(
                mode="json",
                exclude={"media"},
            ),
            "media": [
                {
                    "media_id": str(ref.media_id),
                    "role": ref.role,
                    "ordinal": ref.ordinal,
                    "sha256": validated_media[(panel.panel_order, ref.media_id, ref.role)].sha256,
                }
                for ref in panel.media
            ],
        }
        for panel in payload.panels
    ]
    digest_value = {
        **values,
        "production_type": profile.production_type,
        "panels": digest_panels,
    }
    next_no = (
        int(
            await session.scalar(
                _next_number(
                    StoryboardVersion,
                    StoryboardVersion.storyboard_id,
                    storyboard.id,
                )
            )
            or 0
        )
        + 1
    )
    version = StoryboardVersion(
        id=uuid4(),
        organization_id=storyboard.organization_id,
        project_id=project_id,
        episode_id=storyboard.episode_id,
        storyboard_id=storyboard.id,
        version_no=next_no,
        production_type=profile.production_type,
        **values,
        content_digest=_digest(digest_value),
        basis_digest=_digest(
            {
                "storyboard_id": str(storyboard.id),
                "episode_id": str(storyboard.episode_id),
                "production_type": profile.production_type,
                "generation_route": profile.generation_route,
            }
        ),
    )
    session.add(version)
    await session.flush()
    for panel_input in payload.panels:
        panel = StoryboardPanel(
            id=uuid4(),
            organization_id=storyboard.organization_id,
            project_id=project_id,
            episode_id=storyboard.episode_id,
            storyboard_id=storyboard.id,
            storyboard_version_id=version.id,
            panel_order=panel_input.panel_order,
            shot_version_id=panel_input.shot_version_id,
            composition=panel_input.composition,
            action_description=panel_input.action_description,
            dialogue_hint=panel_input.dialogue_hint,
            sound_hint=panel_input.sound_hint,
            transition_hint=panel_input.transition_hint,
            duration_ms=panel_input.duration_ms,
            rhythm_hint=panel_input.rhythm_hint,
        )
        session.add(panel)
        await session.flush()
        for media_ref in panel_input.media:
            media = validated_media[(panel_input.panel_order, media_ref.media_id, media_ref.role)]
            session.add(
                StoryboardPanelMediaRef(
                    organization_id=storyboard.organization_id,
                    project_id=project_id,
                    episode_id=storyboard.episode_id,
                    storyboard_version_id=version.id,
                    panel_id=panel.id,
                    media_id=media.id,
                    media_sha256=media.sha256,
                    role=media_ref.role,
                    ordinal=media_ref.ordinal,
                )
            )
    if payload.make_current:
        _activate(storyboard, version)
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="STORYBOARD_VERSION",
            source_id=storyboard.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await storyboard_version_read(session, version)


async def storyboard_version_read(
    session: AsyncSession,
    version: StoryboardVersion,
) -> StoryboardVersionRead:
    panel_rows = list(
        (
            await session.scalars(
                select(StoryboardPanel)
                .where(StoryboardPanel.storyboard_version_id == version.id)
                .order_by(StoryboardPanel.panel_order)
            )
        ).all()
    )
    panels: list[dict[str, Any]] = []
    for panel in panel_rows:
        media_rows = list(
            (
                await session.scalars(
                    select(StoryboardPanelMediaRef)
                    .where(StoryboardPanelMediaRef.panel_id == panel.id)
                    .order_by(StoryboardPanelMediaRef.ordinal)
                )
            ).all()
        )
        panels.append(
            {
                "id": panel.id,
                "panel_order": panel.panel_order,
                "shot_version_id": panel.shot_version_id,
                "composition": panel.composition,
                "action_description": panel.action_description,
                "dialogue_hint": panel.dialogue_hint,
                "sound_hint": panel.sound_hint,
                "transition_hint": panel.transition_hint,
                "duration_ms": panel.duration_ms,
                "rhythm_hint": panel.rhythm_hint,
                "media": [
                    {
                        "panel_id": row.panel_id,
                        "media_id": row.media_id,
                        "role": row.role,
                        "ordinal": row.ordinal,
                        "media_sha256": row.media_sha256,
                    }
                    for row in media_rows
                ],
            }
        )
    return StoryboardVersionRead(
        **{
            field: getattr(version, field)
            for field in StoryboardVersionRead.model_fields
            if field != "panels"
        },
        panels=panels,
    )


async def create_motion_sequence_version(
    session: AsyncSession,
    sequence_id: UUID,
    project_id: UUID,
    payload: MotionComicSequenceVersionCreate,
) -> MotionComicSequenceVersionRead:
    _, profile = await _production_context(
        session,
        project_id,
        require_route=True,
        motion_comic_only=True,
    )
    sequence = await get_stable_or_404(
        session, MotionComicSequence, sequence_id, project_id, lock=True
    )
    await _prepare_version(
        session,
        project_id,
        sequence,
        payload,
        "MOTION_COMIC_SEQUENCE_VERSION",
    )
    for ref in payload.panels:
        panel = await get_stable_or_404(session, MotionComicPanel, ref.panel_id, project_id)
        if panel.episode_id != sequence.episode_id:
            raise ApiError(
                422,
                "MOTION_PANEL_EPISODE_MISMATCH",
                "动态漫 Panel 不属于当前 Sequence 分集",
            )
        panel_version = await get_version_or_404(
            session, MotionComicPanelVersion, ref.panel_version_id, project_id
        )
        if panel_version.panel_id != panel.id:
            raise ApiError(
                422,
                "MOTION_PANEL_VERSION_MISMATCH",
                "动态漫 PanelVersion 不属于引用 Panel",
            )
        if ref.shot_version_id:
            shot_version = await get_version_or_404(
                session, ShotVersion, ref.shot_version_id, project_id
            )
            if shot_version.episode_id != sequence.episode_id:
                raise ApiError(
                    422,
                    "MOTION_SEQUENCE_SHOT_EPISODE_MISMATCH",
                    "Sequence Shot 不属于当前分集",
                )
    values = payload.model_dump(
        mode="json",
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "panels",
        },
    )
    digest_value = {
        **values,
        "panels": [ref.model_dump(mode="json") for ref in payload.panels],
    }
    next_no = (
        int(
            await session.scalar(
                _next_number(
                    MotionComicSequenceVersion,
                    MotionComicSequenceVersion.sequence_id,
                    sequence.id,
                )
            )
            or 0
        )
        + 1
    )
    version = MotionComicSequenceVersion(
        id=uuid4(),
        organization_id=sequence.organization_id,
        project_id=project_id,
        episode_id=sequence.episode_id,
        sequence_id=sequence.id,
        version_no=next_no,
        **values,
        content_digest=_digest(digest_value),
        basis_digest=_digest(
            {
                "sequence_id": str(sequence.id),
                "episode_id": str(sequence.episode_id),
                "production_type": profile.production_type,
                "generation_route": profile.generation_route,
            }
        ),
    )
    session.add(version)
    await session.flush()
    for ref in payload.panels:
        session.add(
            MotionComicSequencePanel(
                organization_id=sequence.organization_id,
                project_id=project_id,
                episode_id=sequence.episode_id,
                sequence_id=sequence.id,
                sequence_version_id=version.id,
                **ref.model_dump(),
            )
        )
    if payload.make_current:
        _activate(sequence, version)
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="MOTION_COMIC_SEQUENCE_VERSION",
            source_id=sequence.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return await motion_sequence_version_read(session, version)


async def motion_sequence_version_read(
    session: AsyncSession,
    version: MotionComicSequenceVersion,
) -> MotionComicSequenceVersionRead:
    rows = list(
        (
            await session.scalars(
                select(MotionComicSequencePanel)
                .where(MotionComicSequencePanel.sequence_version_id == version.id)
                .order_by(MotionComicSequencePanel.panel_order)
            )
        ).all()
    )
    return MotionComicSequenceVersionRead(
        **{
            field: getattr(version, field)
            for field in MotionComicSequenceVersionRead.model_fields
            if field != "panels"
        },
        panels=[
            {
                "id": row.id,
                "panel_id": row.panel_id,
                "panel_version_id": row.panel_version_id,
                "shot_version_id": row.shot_version_id,
                "panel_order": row.panel_order,
                "reading_note": row.reading_note,
            }
            for row in rows
        ],
    )


async def archive_scene(
    session: AsyncSession,
    scene_id: UUID,
    project_id: UUID,
) -> None:
    await _production_context(session, project_id)
    scene = await get_stable_or_404(session, Scene, scene_id, project_id, lock=True)
    shot_count = int(
        await session.scalar(
            select(func.count())
            .select_from(Shot)
            .where(Shot.scene_id == scene.id, Shot.status != "ARCHIVED")
        )
        or 0
    )
    if shot_count:
        raise ApiError(
            409,
            "SCENE_IN_USE",
            "Scene 仍被 Shot 引用，不能归档",
            {"shot_count": shot_count},
        )
    scene.status = "ARCHIVED"
    await session.flush()


async def archive_shot(
    session: AsyncSession,
    shot_id: UUID,
    project_id: UUID,
) -> None:
    await _production_context(session, project_id, require_route=True)
    shot = await get_stable_or_404(session, Shot, shot_id, project_id, lock=True)
    version_ids = list(
        (await session.scalars(select(ShotVersion.id).where(ShotVersion.shot_id == shot.id))).all()
    )
    panel_count = (
        int(
            await session.scalar(
                select(func.count())
                .select_from(StoryboardPanel)
                .where(StoryboardPanel.shot_version_id.in_(version_ids) if version_ids else False)
            )
            or 0
        )
        if version_ids
        else 0
    )
    if panel_count:
        raise ApiError(
            409,
            "SHOT_IN_USE",
            "Shot 仍被 Storyboard Panel 引用，不能归档",
            {"storyboard_panel_count": panel_count},
        )
    shot.status = "ARCHIVED"
    await session.flush()


async def archive_stable(
    session: AsyncSession,
    model: StableModel,
    stable_id: UUID,
    project_id: UUID,
    *,
    motion_comic_only: bool = False,
) -> None:
    await _production_context(
        session,
        project_id,
        motion_comic_only=motion_comic_only,
    )
    row = await get_stable_or_404(session, model, stable_id, project_id, lock=True)
    row.status = "ARCHIVED"
    await session.flush()
