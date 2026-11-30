from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, TypeVar
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.asset_versions import MediaSnapshotItem, _media_digest_values
from app.application.common import get_media_or_404, get_project_or_404
from app.application.production_profiles import get_profile
from app.application.story_content_common import require_current_mutation
from app.core.errors import ApiError
from app.domain.version_contract import content_digest
from app.infrastructure.asset_models import (
    AssetVariantVersion,
    AssetVersion,
    CharacterOutfitVersion,
    CharacterStateVersion,
)
from app.infrastructure.completeness_models import (
    MotionComicPanelDialogue,
    MotionComicPanelLayer,
    MotionComicPanelMotion,
)
from app.infrastructure.database_models import Asset, Episode, MediaAsset
from app.infrastructure.professional_models import (
    AnimationEvent,
    AnimationTimeline,
    AnimationTimelineVersion,
    AnimationTrack,
    AnimeCharacterAction,
    AnimeCharacterActionKeyframe,
    AnimeCharacterActionVersion,
    AnimeCharacterCostumeDesign,
    AnimeCharacterCostumeDesignVersion,
    AnimeCharacterDesign,
    AnimeCharacterDesignVersion,
    AnimeCharacterExpression,
    AnimeCharacterExpressionVersion,
    AnimeCharacterModelSheetVersion,
    AnimeCharacterModelSheetView,
    AnimeCharacterPose,
    AnimeCharacterPoseVersion,
    AnimeMediaBinding,
    AnimePropDesign,
    AnimePropDesignVersion,
    AnimeSceneDesign,
    AnimeSceneDesignVersion,
    AnimeSceneLayer,
    AnimeStyleBible,
    AnimeStyleBibleVersion,
    LiveActionCameraSetup,
    LiveActionCameraSetupVersion,
    LiveActionCharacterProfile,
    LiveActionCharacterProfileVersion,
    LiveActionMediaBinding,
    LiveActionPerformanceNote,
    LiveActionPerformanceNoteVersion,
    LiveActionSceneProfile,
    LiveActionSceneProfileVersion,
    LiveActionWardrobe,
    LiveActionWardrobeVersion,
    LiveActionWardrobeVersionOutfit,
    MotionComicPanel,
    MotionComicPanelCharacterRef,
    MotionComicPanelPropRef,
    MotionComicPanelSceneRef,
    MotionComicPanelVersion,
)
from app.schemas.asset_content import VersionActivation
from app.schemas.professional import (
    AnimationEventRead,
    AnimationTimelineCreate,
    AnimationTimelineVersionCreate,
    AnimationTimelineVersionRead,
    AnimationTrackRead,
    AnimeActionCreate,
    AnimeActionKeyframeRead,
    AnimeActionVersionCreate,
    AnimeActionVersionRead,
    AnimeCharacterDesignCreate,
    AnimeCharacterDesignVersionCreate,
    AnimeCharacterDesignVersionRead,
    AnimeCostumeDesignCreate,
    AnimeCostumeDesignVersionCreate,
    AnimeCostumeDesignVersionRead,
    AnimeExpressionCreate,
    AnimeExpressionVersionCreate,
    AnimeExpressionVersionRead,
    AnimeModelSheetVersionCreate,
    AnimeModelSheetVersionRead,
    AnimeModelSheetViewRead,
    AnimePoseCreate,
    AnimePoseVersionCreate,
    AnimePoseVersionRead,
    AnimePropDesignCreate,
    AnimePropDesignVersionCreate,
    AnimePropDesignVersionRead,
    AnimeSceneDesignCreate,
    AnimeSceneDesignVersionCreate,
    AnimeSceneDesignVersionRead,
    AnimeSceneLayerRead,
    AnimeStyleBibleRead,
    AnimeStyleBibleVersionCreate,
    AnimeStyleBibleVersionRead,
    LiveActionCameraSetupCreate,
    LiveActionCameraSetupVersionCreate,
    LiveActionCameraSetupVersionRead,
    LiveActionCharacterProfileCreate,
    LiveActionCharacterProfileVersionCreate,
    LiveActionCharacterProfileVersionRead,
    LiveActionPerformanceNoteCreate,
    LiveActionPerformanceNoteVersionCreate,
    LiveActionPerformanceNoteVersionRead,
    LiveActionSceneProfileCreate,
    LiveActionSceneProfileVersionCreate,
    LiveActionSceneProfileVersionRead,
    LiveActionWardrobeCreate,
    LiveActionWardrobeVersionCreate,
    LiveActionWardrobeVersionRead,
    MotionComicPanelCreate,
    MotionComicPanelVersionCreate,
    MotionComicPanelVersionRead,
    ProfessionalMediaInput,
    ProfessionalMediaRead,
    StableRead,
)

T = TypeVar("T")
StableModel = type[Any]
VersionModel = type[Any]


async def require_production_type(
    session: AsyncSession,
    project_id: UUID,
    *allowed: str,
) -> None:
    await get_project_or_404(session, project_id)
    profile = await get_profile(session, project_id)
    if profile.production_type not in allowed:
        raise ApiError(
            409,
            "PRODUCTION_TYPE_MISMATCH",
            "当前项目的制作类型不支持该专业资料",
            {
                "production_type": profile.production_type,
                "allowed": list(allowed),
            },
        )


async def require_anime_type(session: AsyncSession, project_id: UUID) -> None:
    await require_production_type(session, project_id, "ANIME_2D")


async def require_live_type(session: AsyncSession, project_id: UUID) -> None:
    await require_production_type(session, project_id, "LIVE_ACTION")


async def require_motion_type(session: AsyncSession, project_id: UUID) -> None:
    await require_production_type(session, project_id, "MOTION_COMIC")


async def _get_asset_for_type(
    session: AsyncSession,
    project_id: UUID,
    asset_id: UUID,
    asset_type: str,
) -> Asset:
    asset = await session.scalar(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.project_id == project_id,
            Asset.deleted_at.is_(None),
        )
    )
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    if asset.asset_type != asset_type:
        raise ApiError(422, "ASSET_TYPE_MISMATCH", f"专业资料要求 {asset_type} Asset")
    if asset.current_version_id is None:
        raise ApiError(409, "ASSET_VERSION_REQUIRED", "资产缺少 current AssetVersion")
    return asset


async def _get_source_version(
    session: AsyncSession,
    project_id: UUID,
    asset: Asset,
    source_version_id: UUID,
) -> AssetVersion:
    version = await session.scalar(
        select(AssetVersion).where(
            AssetVersion.id == source_version_id,
            AssetVersion.project_id == project_id,
            AssetVersion.asset_id == asset.id,
        )
    )
    if version is None:
        raise ApiError(409, "ASSET_VERSION_MISMATCH", "来源 AssetVersion 不属于当前资产")
    return version


async def _get_variant_version(
    session: AsyncSession,
    project_id: UUID,
    asset: Asset,
    version_id: UUID,
) -> AssetVariantVersion:
    version = await session.scalar(
        select(AssetVariantVersion).where(
            AssetVariantVersion.id == version_id,
            AssetVariantVersion.project_id == project_id,
            AssetVariantVersion.asset_id == asset.id,
        )
    )
    if version is None:
        raise ApiError(409, "ASSET_VARIANT_VERSION_MISMATCH", "Variant 版本不属于当前角色")
    return version


async def _get_outfit_version(
    session: AsyncSession,
    project_id: UUID,
    asset: Asset,
    version_id: UUID,
) -> CharacterOutfitVersion:
    version = await session.scalar(
        select(CharacterOutfitVersion).where(
            CharacterOutfitVersion.id == version_id,
            CharacterOutfitVersion.project_id == project_id,
            CharacterOutfitVersion.character_asset_id == asset.id,
        )
    )
    if version is None:
        raise ApiError(
            409,
            "CHARACTER_OUTFIT_VERSION_MISMATCH",
            "Outfit 版本不属于当前角色",
        )
    return version


async def _get_state_version(
    session: AsyncSession,
    project_id: UUID,
    asset: Asset,
    version_id: UUID,
) -> CharacterStateVersion:
    version = await session.scalar(
        select(CharacterStateVersion).where(
            CharacterStateVersion.id == version_id,
            CharacterStateVersion.project_id == project_id,
            CharacterStateVersion.character_asset_id == asset.id,
        )
    )
    if version is None:
        raise ApiError(
            409,
            "CHARACTER_STATE_VERSION_MISMATCH",
            "角色状态版本不属于当前角色",
        )
    return version


async def _get_style_version(
    session: AsyncSession,
    project_id: UUID,
    version_id: UUID,
) -> AnimeStyleBibleVersion:
    version = await session.scalar(
        select(AnimeStyleBibleVersion).where(
            AnimeStyleBibleVersion.id == version_id,
            AnimeStyleBibleVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "ANIME_STYLE_VERSION_NOT_FOUND", "动漫风格版本不存在")
    parent = await session.scalar(
        select(AnimeStyleBible).where(
            AnimeStyleBible.id == version.style_bible_id,
            AnimeStyleBible.project_id == project_id,
            AnimeStyleBible.status != "ARCHIVED",
        )
    )
    if parent is None:
        raise ApiError(404, "ANIME_STYLE_BIBLE_NOT_FOUND", "动漫风格圣经不存在")
    return version


async def _get_design_version(
    session: AsyncSession,
    project_id: UUID,
    design_id: UUID,
    version_id: UUID,
) -> AnimeCharacterDesignVersion:
    version = await session.scalar(
        select(AnimeCharacterDesignVersion).where(
            AnimeCharacterDesignVersion.id == version_id,
            AnimeCharacterDesignVersion.project_id == project_id,
            AnimeCharacterDesignVersion.design_id == design_id,
        )
    )
    if version is None:
        raise ApiError(
            409,
            "ANIME_CHARACTER_DESIGN_VERSION_MISMATCH",
            "角色设计版本不属于当前角色设计",
        )
    return version


async def _validate_episode(
    session: AsyncSession,
    project_id: UUID,
    episode_id: UUID | None,
) -> Episode | None:
    if episode_id is None:
        return None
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


async def _validate_episode_pair(
    session: AsyncSession,
    project_id: UUID,
    from_id: UUID | None,
    to_id: UUID | None,
) -> None:
    rows: dict[UUID, Episode] = {}
    for episode_id in (from_id, to_id):
        episode = await _validate_episode(session, project_id, episode_id)
        if episode is not None:
            rows[episode_id] = episode
    if from_id and to_id and rows[from_id].order_index > rows[to_id].order_index:
        raise ApiError(422, "EPISODE_RANGE_INVALID", "起始分集不能晚于结束分集")


async def _media_items(
    session: AsyncSession,
    project_id: UUID,
    items: Sequence[ProfessionalMediaInput],
) -> list[MediaSnapshotItem]:
    result: list[MediaSnapshotItem] = []
    for item in items:
        media = await get_media_or_404(session, item.media_id, project_id)
        if any(existing.media_id == media.id and existing.role == item.role for existing in result):
            raise ApiError(409, "PROFESSIONAL_MEDIA_CONFLICT", "同一媒体用途重复")
        result.append(
            MediaSnapshotItem(
                media_id=media.id,
                role=item.role,
                ordinal=item.ordinal,
                sha256=media.sha256,
            )
        )
    return result


async def _professional_media_reads(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    target_column: str,
    target_id: UUID,
    anime: bool = False,
) -> list[ProfessionalMediaRead]:
    binding_model = AnimeMediaBinding if anime else LiveActionMediaBinding
    statement = (
        select(binding_model, MediaAsset)
        .join(MediaAsset, MediaAsset.id == binding_model.media_id)
        .where(
            binding_model.organization_id == organization_id,
            binding_model.project_id == project_id,
            getattr(binding_model, target_column) == target_id,
            MediaAsset.deleted_at.is_(None),
        )
        .order_by(binding_model.ordinal, binding_model.created_at)
    )
    rows = (await session.execute(statement)).all()
    return [
        ProfessionalMediaRead(
            id=binding.id,
            media_id=media.id,
            display_name=media.display_name,
            media_kind=media.media_kind,
            role=binding.role,
            ordinal=binding.ordinal,
            media_sha256=binding.media_sha256,
            content_url=f"/api/v1/media/{media.id}/content",
        )
        for binding, media in rows
    ]


def _insert_media_rows(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    target_column: str,
    target_id: UUID,
    media: Sequence[MediaSnapshotItem],
    anime: bool = False,
) -> None:
    for item in media:
        values = {
            "id": uuid4(),
            "organization_id": organization_id,
            "project_id": project_id,
            target_column: target_id,
            "media_id": item.media_id,
            "media_sha256": item.sha256,
            "role": item.role,
            "ordinal": item.ordinal,
        }
        session.add((AnimeMediaBinding if anime else LiveActionMediaBinding)(**values))


def _media_digest(media: Sequence[MediaSnapshotItem]) -> list[dict[str, object]]:
    return _media_digest_values(list(media))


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


def _json_digest(value: object) -> str:
    return content_digest(_jsonable(value))


def _digest(values: dict[str, Any], media: Sequence[MediaSnapshotItem]) -> str:
    return _json_digest({**values, "media": _media_digest(media)})


def _basis(**values: object) -> str:
    return content_digest(values)


async def _next_number(
    session: AsyncSession,
    model: VersionModel,
    parent_column: object,
    parent_id: UUID,
) -> int:
    return (
        int(
            await session.scalar(
                select(func.coalesce(func.max(model.version_no), 0)).where(
                    parent_column == parent_id
                )
            )
            or 0
        )
        + 1
    )


def _activate(parent: Any, version: Any) -> None:
    parent.current_version_id = version.id
    parent.revision += 1
    parent.status = "ACTIVE"


def _stable_read(row: Any) -> StableRead:
    return StableRead.model_validate(row)


def _style_bible_read(row: AnimeStyleBible) -> AnimeStyleBibleRead:
    return AnimeStyleBibleRead.model_validate(row)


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
            "专业资料不存在或无权访问",
        )
    return row


async def list_stables(
    session: AsyncSession,
    model: StableModel,
    project_id: UUID,
    *,
    parent_column: object | None = None,
    parent_id: UUID | None = None,
) -> list[Any]:
    await get_project_or_404(session, project_id)
    statement = select(model).where(
        model.project_id == project_id,
        model.status != "ARCHIVED",
    )
    if parent_column is not None and parent_id is not None:
        statement = statement.where(parent_column == parent_id)
    rows = list((await session.scalars(statement.order_by(model.created_at.asc()))).all())
    return [
        _style_bible_read(row) if model is AnimeStyleBible else _stable_read(row) for row in rows
    ]


async def archive_stable(
    session: AsyncSession,
    model: StableModel,
    stable_id: UUID,
    project_id: UUID,
    *,
    production_type: str,
) -> None:
    await require_production_type(session, project_id, production_type)
    row = await get_stable_or_404(session, model, stable_id, project_id, lock=True)
    row.status = "ARCHIVED"
    await session.flush()


async def create_asset_stable(
    session: AsyncSession,
    model: StableModel,
    project_id: UUID,
    payload: (
        LiveActionCharacterProfileCreate
        | LiveActionWardrobeCreate
        | LiveActionSceneProfileCreate
        | LiveActionCameraSetupCreate
        | LiveActionPerformanceNoteCreate
        | AnimeCharacterDesignCreate
        | AnimeCostumeDesignCreate
        | AnimeSceneDesignCreate
        | AnimePropDesignCreate
    ),
    *,
    production_type: str,
    asset_type: str,
    asset_field: str,
) -> StableRead:
    await require_production_type(session, project_id, production_type)
    project = await get_project_or_404(session, project_id)
    asset = await _get_asset_for_type(session, project_id, payload.asset_id, asset_type)
    values = payload.model_dump(exclude={"asset_id"})
    row = model(
        organization_id=project.organization_id,
        project_id=project.id,
        **{asset_field: asset.id},
        **values,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_design_child_stable(
    session: AsyncSession,
    model: StableModel,
    project_id: UUID,
    payload: AnimeExpressionCreate | AnimePoseCreate | AnimeActionCreate,
) -> StableRead:
    await require_anime_type(session, project_id)
    project = await get_project_or_404(session, project_id)
    asset = await _get_asset_for_type(session, project_id, payload.character_asset_id, "character")
    design = await get_stable_or_404(session, AnimeCharacterDesign, payload.design_id, project_id)
    if design.character_asset_id != asset.id:
        raise ApiError(
            409,
            "ANIME_DESIGN_CHARACTER_MISMATCH",
            "角色设计不属于当前角色",
        )
    row = model(
        organization_id=project.organization_id,
        project_id=project.id,
        character_asset_id=asset.id,
        design_id=design.id,
        name=payload.name,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_style_bible(
    session: AsyncSession,
    project_id: UUID,
) -> AnimeStyleBibleRead:
    await require_anime_type(session, project_id)
    project = await get_project_or_404(session, project_id)
    existing = await session.scalar(
        select(AnimeStyleBible).where(
            AnimeStyleBible.project_id == project_id,
            AnimeStyleBible.status != "ARCHIVED",
        )
    )
    if existing is not None:
        raise ApiError(409, "ANIME_STYLE_BIBLE_EXISTS", "项目已存在动漫风格圣经")
    row = AnimeStyleBible(
        organization_id=project.organization_id,
        project_id=project.id,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _style_bible_read(row)


async def get_style_bible(
    session: AsyncSession,
    project_id: UUID,
    *,
    lock: bool = False,
) -> AnimeStyleBible:
    await require_anime_type(session, project_id)
    statement = select(AnimeStyleBible).where(
        AnimeStyleBible.project_id == project_id,
        AnimeStyleBible.status != "ARCHIVED",
    )
    if lock:
        statement = statement.with_for_update()
    row = await session.scalar(statement)
    if row is None:
        raise ApiError(404, "ANIME_STYLE_BIBLE_NOT_FOUND", "项目尚未创建动漫风格圣经")
    return row


async def get_optional_style_bible(
    session: AsyncSession,
    project_id: UUID,
) -> AnimeStyleBible | None:
    await require_anime_type(session, project_id)
    return await session.scalar(
        select(AnimeStyleBible).where(
            AnimeStyleBible.project_id == project_id,
            AnimeStyleBible.status != "ARCHIVED",
        )
    )


async def create_timeline(
    session: AsyncSession,
    project_id: UUID,
    payload: AnimationTimelineCreate,
) -> StableRead:
    await require_anime_type(session, project_id)
    project = await get_project_or_404(session, project_id)
    await _validate_episode(session, project_id, payload.episode_id)
    if payload.character_design_id:
        await get_stable_or_404(
            session, AnimeCharacterDesign, payload.character_design_id, project_id
        )
    row = AnimationTimeline(
        organization_id=project.organization_id,
        project_id=project.id,
        name=payload.name,
        episode_id=payload.episode_id,
        character_design_id=payload.character_design_id,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def create_panel(
    session: AsyncSession,
    project_id: UUID,
    payload: MotionComicPanelCreate,
) -> StableRead:
    await require_motion_type(session, project_id)
    project = await get_project_or_404(session, project_id)
    await _validate_episode(session, project_id, payload.episode_id)
    row = MotionComicPanel(
        organization_id=project.organization_id,
        project_id=project.id,
        name=payload.name,
        episode_id=payload.episode_id,
        panel_order=payload.panel_order,
        status="DRAFT",
        revision=1,
    )
    session.add(row)
    await session.flush()
    return _stable_read(row)


async def get_version_or_404(
    session: AsyncSession,
    model: VersionModel,
    version_id: UUID,
    project_id: UUID,
) -> Any:
    row = await session.scalar(
        select(model).where(model.id == version_id, model.project_id == project_id)
    )
    if row is None:
        raise ApiError(404, "PROFESSIONAL_VERSION_NOT_FOUND", "专业资料版本不存在")
    return row


async def list_versions(
    session: AsyncSession,
    version_model: VersionModel,
    parent_column: object,
    parent_id: UUID,
    project_id: UUID,
) -> list[Any]:
    await get_project_or_404(session, project_id)
    return list(
        (
            await session.scalars(
                select(version_model)
                .where(parent_column == parent_id, version_model.project_id == project_id)
                .order_by(version_model.version_no.desc())
            )
        ).all()
    )


async def activate_version(
    session: AsyncSession,
    stable_model: StableModel,
    stable_id: UUID,
    version_model: VersionModel,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
    *,
    production_type: str,
    parent_column: str,
) -> Any:
    await require_production_type(session, project_id, production_type)
    version = await get_version_or_404(session, version_model, version_id, project_id)
    parent = await get_stable_or_404(session, stable_model, stable_id, project_id, lock=True)
    if getattr(version, parent_column) != parent.id:
        raise ApiError(404, "PROFESSIONAL_VERSION_NOT_FOUND", "专业资料版本不存在")
    require_current_mutation(
        parent,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    _activate(parent, version)
    await session.flush()
    return version


def _prepare_current_version(parent: Any, payload: Any) -> None:
    if payload.make_current:
        require_current_mutation(
            parent,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )


async def create_style_version(
    session: AsyncSession,
    project_id: UUID,
    payload: AnimeStyleBibleVersionCreate,
) -> AnimeStyleBibleVersionRead:
    bible = await get_style_bible(session, project_id, lock=True)
    _prepare_current_version(bible, payload)
    values = payload.model_dump(
        exclude={"make_current", "base_revision", "expected_current_version_id"}
    )
    version = AnimeStyleBibleVersion(
        id=uuid4(),
        organization_id=bible.organization_id,
        project_id=bible.project_id,
        style_bible_id=bible.id,
        version_no=await _next_number(
            session,
            AnimeStyleBibleVersion,
            AnimeStyleBibleVersion.style_bible_id,
            bible.id,
        ),
        **values,
        content_digest=_digest(values, []),
        basis_digest=_basis(
            style_bible_id=str(bible.id),
            schema_version=payload.schema_version,
        ),
    )
    session.add(version)
    await session.flush()
    if payload.make_current:
        _activate(bible, version)
    await session.flush()
    return AnimeStyleBibleVersionRead.model_validate(version)


async def create_live_character_profile_version(
    session: AsyncSession,
    profile_id: UUID,
    project_id: UUID,
    payload: LiveActionCharacterProfileVersionCreate,
) -> LiveActionCharacterProfileVersionRead:
    await require_live_type(session, project_id)
    profile = await get_stable_or_404(
        session, LiveActionCharacterProfile, profile_id, project_id, lock=True
    )
    _prepare_current_version(profile, payload)
    asset = await _get_asset_for_type(session, project_id, profile.character_asset_id, "character")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    if payload.variant_version_id:
        await _get_variant_version(session, project_id, asset, payload.variant_version_id)
    if payload.outfit_version_id:
        await _get_outfit_version(session, project_id, asset, payload.outfit_version_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = LiveActionCharacterProfileVersion(
        id=uuid4(),
        organization_id=profile.organization_id,
        project_id=project_id,
        profile_id=profile.id,
        character_asset_id=asset.id,
        version_no=await _next_number(
            session,
            LiveActionCharacterProfileVersion,
            LiveActionCharacterProfileVersion.profile_id,
            profile.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            source_content_digest=source.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=profile.organization_id,
        project_id=project_id,
        target_column="character_profile_version_id",
        target_id=version.id,
        media=media,
    )
    if payload.make_current:
        _activate(profile, version)
    await session.flush()
    return await live_character_profile_version_read(session, version)


async def live_character_profile_version_read(
    session: AsyncSession,
    version: LiveActionCharacterProfileVersion,
) -> LiveActionCharacterProfileVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="character_profile_version_id",
        target_id=version.id,
    )
    return LiveActionCharacterProfileVersionRead(
        **{
            field: getattr(version, field)
            for field in LiveActionCharacterProfileVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_live_wardrobe_version(
    session: AsyncSession,
    wardrobe_id: UUID,
    project_id: UUID,
    payload: LiveActionWardrobeVersionCreate,
) -> LiveActionWardrobeVersionRead:
    await require_live_type(session, project_id)
    wardrobe = await get_stable_or_404(
        session, LiveActionWardrobe, wardrobe_id, project_id, lock=True
    )
    _prepare_current_version(wardrobe, payload)
    asset = await _get_asset_for_type(session, project_id, wardrobe.character_asset_id, "character")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    outfits: list[CharacterOutfitVersion] = []
    for outfit_id in payload.outfit_version_ids:
        outfits.append(await _get_outfit_version(session, project_id, asset, outfit_id))
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
            "outfit_version_ids",
        }
    )
    version_values = {
        **values,
        "outfits": [
            {"outfit_version_id": str(outfit.id), "ordinal": index, "role": "PRIMARY"}
            for index, outfit in enumerate(outfits)
        ],
    }
    version = LiveActionWardrobeVersion(
        id=uuid4(),
        organization_id=wardrobe.organization_id,
        project_id=project_id,
        wardrobe_id=wardrobe.id,
        character_asset_id=asset.id,
        version_no=await _next_number(
            session,
            LiveActionWardrobeVersion,
            LiveActionWardrobeVersion.wardrobe_id,
            wardrobe.id,
        ),
        **values,
        content_digest=_digest(version_values, media),
        basis_digest=_basis(
            asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            source_content_digest=source.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    for index, outfit in enumerate(outfits):
        session.add(
            LiveActionWardrobeVersionOutfit(
                organization_id=wardrobe.organization_id,
                project_id=project_id,
                character_asset_id=asset.id,
                wardrobe_version_id=version.id,
                outfit_version_id=outfit.id,
                role="PRIMARY",
                ordinal=index,
            )
        )
    _insert_media_rows(
        session,
        organization_id=wardrobe.organization_id,
        project_id=project_id,
        target_column="wardrobe_version_id",
        target_id=version.id,
        media=media,
    )
    if payload.make_current:
        _activate(wardrobe, version)
    await session.flush()
    return await live_wardrobe_version_read(session, version)


async def live_wardrobe_version_read(
    session: AsyncSession,
    version: LiveActionWardrobeVersion,
) -> LiveActionWardrobeVersionRead:
    outfits = list(
        (
            await session.scalars(
                select(LiveActionWardrobeVersionOutfit)
                .where(LiveActionWardrobeVersionOutfit.wardrobe_version_id == version.id)
                .order_by(LiveActionWardrobeVersionOutfit.ordinal)
            )
        ).all()
    )
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="wardrobe_version_id",
        target_id=version.id,
    )
    return LiveActionWardrobeVersionRead(
        **{
            field: getattr(version, field)
            for field in LiveActionWardrobeVersionRead.model_fields
            if field not in {"media", "outfit_version_ids"}
        },
        outfit_version_ids=[item.outfit_version_id for item in outfits],
        media=media,
    )


async def create_live_scene_profile_version(
    session: AsyncSession,
    profile_id: UUID,
    project_id: UUID,
    payload: LiveActionSceneProfileVersionCreate,
) -> LiveActionSceneProfileVersionRead:
    await require_live_type(session, project_id)
    profile = await get_stable_or_404(
        session, LiveActionSceneProfile, profile_id, project_id, lock=True
    )
    _prepare_current_version(profile, payload)
    asset = await _get_asset_for_type(session, project_id, profile.scene_asset_id, "scene")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = LiveActionSceneProfileVersion(
        id=uuid4(),
        organization_id=profile.organization_id,
        project_id=project_id,
        profile_id=profile.id,
        scene_asset_id=asset.id,
        version_no=await _next_number(
            session,
            LiveActionSceneProfileVersion,
            LiveActionSceneProfileVersion.profile_id,
            profile.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            scene_asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            source_content_digest=source.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=profile.organization_id,
        project_id=project_id,
        target_column="scene_profile_version_id",
        target_id=version.id,
        media=media,
    )
    if payload.make_current:
        _activate(profile, version)
    await session.flush()
    return await live_scene_profile_version_read(session, version)


async def live_scene_profile_version_read(
    session: AsyncSession,
    version: LiveActionSceneProfileVersion,
) -> LiveActionSceneProfileVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="scene_profile_version_id",
        target_id=version.id,
    )
    return LiveActionSceneProfileVersionRead(
        **{
            field: getattr(version, field)
            for field in LiveActionSceneProfileVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_live_camera_version(
    session: AsyncSession,
    setup_id: UUID,
    project_id: UUID,
    payload: LiveActionCameraSetupVersionCreate,
) -> LiveActionCameraSetupVersionRead:
    await require_live_type(session, project_id)
    setup = await get_stable_or_404(session, LiveActionCameraSetup, setup_id, project_id, lock=True)
    _prepare_current_version(setup, payload)
    asset = await _get_asset_for_type(session, project_id, setup.scene_asset_id, "scene")
    source = await _get_source_version(
        session, project_id, asset, payload.source_scene_asset_version_id
    )
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = LiveActionCameraSetupVersion(
        id=uuid4(),
        organization_id=setup.organization_id,
        project_id=project_id,
        setup_id=setup.id,
        scene_asset_id=asset.id,
        version_no=await _next_number(
            session,
            LiveActionCameraSetupVersion,
            LiveActionCameraSetupVersion.setup_id,
            setup.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            scene_asset_id=str(asset.id),
            source_scene_asset_version_id=str(source.id),
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=setup.organization_id,
        project_id=project_id,
        target_column="camera_setup_version_id",
        target_id=version.id,
        media=media,
    )
    if payload.make_current:
        _activate(setup, version)
    await session.flush()
    return await live_camera_version_read(session, version)


async def live_camera_version_read(
    session: AsyncSession,
    version: LiveActionCameraSetupVersion,
) -> LiveActionCameraSetupVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="camera_setup_version_id",
        target_id=version.id,
    )
    return LiveActionCameraSetupVersionRead(
        **{
            field: getattr(version, field)
            for field in LiveActionCameraSetupVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_live_performance_version(
    session: AsyncSession,
    note_id: UUID,
    project_id: UUID,
    payload: LiveActionPerformanceNoteVersionCreate,
) -> LiveActionPerformanceNoteVersionRead:
    await require_live_type(session, project_id)
    note = await get_stable_or_404(
        session, LiveActionPerformanceNote, note_id, project_id, lock=True
    )
    _prepare_current_version(note, payload)
    asset = await _get_asset_for_type(session, project_id, note.character_asset_id, "character")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    await _validate_episode_pair(
        session, project_id, payload.valid_from_episode_id, payload.valid_to_episode_id
    )
    if payload.character_state_version_id:
        await _get_state_version(session, project_id, asset, payload.character_state_version_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = LiveActionPerformanceNoteVersion(
        id=uuid4(),
        organization_id=note.organization_id,
        project_id=project_id,
        note_id=note.id,
        character_asset_id=asset.id,
        version_no=await _next_number(
            session,
            LiveActionPerformanceNoteVersion,
            LiveActionPerformanceNoteVersion.note_id,
            note.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            character_asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            source_content_digest=source.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=note.organization_id,
        project_id=project_id,
        target_column="performance_note_version_id",
        target_id=version.id,
        media=media,
    )
    if payload.make_current:
        _activate(note, version)
    await session.flush()
    return await live_performance_version_read(session, version)


async def live_performance_version_read(
    session: AsyncSession,
    version: LiveActionPerformanceNoteVersion,
) -> LiveActionPerformanceNoteVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="performance_note_version_id",
        target_id=version.id,
    )
    return LiveActionPerformanceNoteVersionRead(
        **{
            field: getattr(version, field)
            for field in LiveActionPerformanceNoteVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_anime_character_design_version(
    session: AsyncSession,
    design_id: UUID,
    project_id: UUID,
    payload: AnimeCharacterDesignVersionCreate,
) -> AnimeCharacterDesignVersionRead:
    await require_anime_type(session, project_id)
    design = await get_stable_or_404(
        session, AnimeCharacterDesign, design_id, project_id, lock=True
    )
    _prepare_current_version(design, payload)
    asset = await _get_asset_for_type(session, project_id, design.character_asset_id, "character")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    await _get_style_version(session, project_id, payload.style_bible_version_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = AnimeCharacterDesignVersion(
        id=uuid4(),
        organization_id=design.organization_id,
        project_id=project_id,
        design_id=design.id,
        character_asset_id=asset.id,
        version_no=await _next_number(
            session,
            AnimeCharacterDesignVersion,
            AnimeCharacterDesignVersion.design_id,
            design.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            character_asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            source_content_digest=source.content_digest,
            style_bible_version_id=str(payload.style_bible_version_id),
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=design.organization_id,
        project_id=project_id,
        target_column="character_design_version_id",
        target_id=version.id,
        media=media,
        anime=True,
    )
    if payload.make_current:
        _activate(design, version)
    await session.flush()
    return await anime_character_design_version_read(session, version)


async def anime_character_design_version_read(
    session: AsyncSession,
    version: AnimeCharacterDesignVersion,
) -> AnimeCharacterDesignVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="character_design_version_id",
        target_id=version.id,
        anime=True,
    )
    model_sheet_ids = list(
        (
            await session.scalars(
                select(AnimeCharacterModelSheetVersion.id)
                .where(AnimeCharacterModelSheetVersion.design_version_id == version.id)
                .order_by(AnimeCharacterModelSheetVersion.version_no.desc())
            )
        ).all()
    )
    return AnimeCharacterDesignVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimeCharacterDesignVersionRead.model_fields
            if field not in {"media", "model_sheet_version_ids"}
        },
        media=media,
        model_sheet_version_ids=model_sheet_ids,
    )


async def create_model_sheet_version(
    session: AsyncSession,
    project_id: UUID,
    payload: AnimeModelSheetVersionCreate,
) -> AnimeModelSheetVersionRead:
    await require_anime_type(session, project_id)
    design_version = await get_version_or_404(
        session,
        AnimeCharacterDesignVersion,
        payload.design_version_id,
        project_id,
    )
    await get_stable_or_404(session, AnimeCharacterDesign, design_version.design_id, project_id)
    resolved_media: list[list[MediaSnapshotItem]] = []
    for view in payload.views:
        resolved_media.append(await _media_items(session, project_id, view.media))
    view_digest = [
        {
            "view_type": view.view_type,
            "ordinal": view.ordinal,
            "illustration_note": view.illustration_note,
            "media": _media_digest(resolved_media[index]),
        }
        for index, view in enumerate(payload.views)
    ]
    values = {
        "title": payload.title,
        "description": payload.description,
        "views": view_digest,
    }
    version = AnimeCharacterModelSheetVersion(
        id=uuid4(),
        organization_id=design_version.organization_id,
        project_id=project_id,
        design_version_id=design_version.id,
        version_no=await _next_number(
            session,
            AnimeCharacterModelSheetVersion,
            AnimeCharacterModelSheetVersion.design_version_id,
            design_version.id,
        ),
        title=payload.title,
        description=payload.description,
        content_digest=_json_digest(values),
        basis_digest=_basis(
            design_version_id=str(design_version.id),
            design_content_digest=design_version.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    for index, view_input in enumerate(payload.views):
        view = AnimeCharacterModelSheetView(
            id=uuid4(),
            organization_id=version.organization_id,
            project_id=project_id,
            model_sheet_version_id=version.id,
            view_type=view_input.view_type,
            ordinal=view_input.ordinal,
            illustration_note=view_input.illustration_note,
        )
        session.add(view)
        await session.flush()
        _insert_media_rows(
            session,
            organization_id=version.organization_id,
            project_id=project_id,
            target_column="model_sheet_view_id",
            target_id=view.id,
            media=resolved_media[index],
            anime=True,
        )
    await session.flush()
    return await model_sheet_version_read(session, version)


async def model_sheet_version_read(
    session: AsyncSession,
    version: AnimeCharacterModelSheetVersion,
) -> AnimeModelSheetVersionRead:
    views = list(
        (
            await session.scalars(
                select(AnimeCharacterModelSheetView)
                .where(AnimeCharacterModelSheetView.model_sheet_version_id == version.id)
                .order_by(AnimeCharacterModelSheetView.ordinal)
            )
        ).all()
    )
    view_reads = [
        AnimeModelSheetViewRead(
            id=view.id,
            view_type=view.view_type,
            ordinal=view.ordinal,
            illustration_note=view.illustration_note,
            media=await _professional_media_reads(
                session,
                organization_id=version.organization_id,
                project_id=version.project_id,
                target_column="model_sheet_view_id",
                target_id=view.id,
                anime=True,
            ),
        )
        for view in views
    ]
    return AnimeModelSheetVersionRead(
        id=version.id,
        project_id=version.project_id,
        design_version_id=version.design_version_id,
        version_no=version.version_no,
        title=version.title,
        description=version.description,
        views=view_reads,
        content_digest=version.content_digest,
        basis_digest=version.basis_digest,
        created_by=version.created_by,
        created_at=version.created_at,
    )


async def create_expression_version(
    session: AsyncSession,
    expression_id: UUID,
    project_id: UUID,
    payload: AnimeExpressionVersionCreate,
) -> AnimeExpressionVersionRead:
    await require_anime_type(session, project_id)
    expression = await get_stable_or_404(
        session, AnimeCharacterExpression, expression_id, project_id, lock=True
    )
    _prepare_current_version(expression, payload)
    design_version = await _get_design_version(
        session,
        project_id,
        expression.design_id,
        payload.character_design_version_id,
    )
    if design_version.character_asset_id != expression.character_asset_id:
        raise ApiError(409, "ANIME_DESIGN_CHARACTER_MISMATCH", "角色设计不属于当前角色")
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = AnimeCharacterExpressionVersion(
        id=uuid4(),
        organization_id=expression.organization_id,
        project_id=project_id,
        expression_id=expression.id,
        character_asset_id=expression.character_asset_id,
        version_no=await _next_number(
            session,
            AnimeCharacterExpressionVersion,
            AnimeCharacterExpressionVersion.expression_id,
            expression.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            character_asset_id=str(expression.character_asset_id),
            design_version_id=str(design_version.id),
            design_content_digest=design_version.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=expression.organization_id,
        project_id=project_id,
        target_column="expression_version_id",
        target_id=version.id,
        media=media,
        anime=True,
    )
    if payload.make_current:
        _activate(expression, version)
    await session.flush()
    return await expression_version_read(session, version)


async def expression_version_read(
    session: AsyncSession,
    version: AnimeCharacterExpressionVersion,
) -> AnimeExpressionVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="expression_version_id",
        target_id=version.id,
        anime=True,
    )
    return AnimeExpressionVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimeExpressionVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_pose_version(
    session: AsyncSession,
    pose_id: UUID,
    project_id: UUID,
    payload: AnimePoseVersionCreate,
) -> AnimePoseVersionRead:
    await require_anime_type(session, project_id)
    pose = await get_stable_or_404(session, AnimeCharacterPose, pose_id, project_id, lock=True)
    _prepare_current_version(pose, payload)
    design_version = await _get_design_version(
        session,
        project_id,
        pose.design_id,
        payload.character_design_version_id,
    )
    if design_version.character_asset_id != pose.character_asset_id:
        raise ApiError(409, "ANIME_DESIGN_CHARACTER_MISMATCH", "角色设计不属于当前角色")
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = AnimeCharacterPoseVersion(
        id=uuid4(),
        organization_id=pose.organization_id,
        project_id=project_id,
        pose_id=pose.id,
        character_asset_id=pose.character_asset_id,
        version_no=await _next_number(
            session,
            AnimeCharacterPoseVersion,
            AnimeCharacterPoseVersion.pose_id,
            pose.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            character_asset_id=str(pose.character_asset_id),
            design_version_id=str(design_version.id),
            design_content_digest=design_version.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=pose.organization_id,
        project_id=project_id,
        target_column="pose_version_id",
        target_id=version.id,
        media=media,
        anime=True,
    )
    if payload.make_current:
        _activate(pose, version)
    await session.flush()
    return await pose_version_read(session, version)


async def pose_version_read(
    session: AsyncSession,
    version: AnimeCharacterPoseVersion,
) -> AnimePoseVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="pose_version_id",
        target_id=version.id,
        anime=True,
    )
    return AnimePoseVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimePoseVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_action_version(
    session: AsyncSession,
    action_id: UUID,
    project_id: UUID,
    payload: AnimeActionVersionCreate,
) -> AnimeActionVersionRead:
    await require_anime_type(session, project_id)
    action = await get_stable_or_404(
        session, AnimeCharacterAction, action_id, project_id, lock=True
    )
    _prepare_current_version(action, payload)
    design_version = await _get_design_version(
        session, project_id, action.design_id, payload.character_design_version_id
    )
    if design_version.character_asset_id != action.character_asset_id:
        raise ApiError(409, "ANIME_DESIGN_CHARACTER_MISMATCH", "角色设计不属于当前角色")
    keyframe_media: list[list[MediaSnapshotItem]] = []
    for keyframe in payload.keyframes:
        if keyframe.pose_version_id:
            pose = await get_version_or_404(
                session, AnimeCharacterPoseVersion, keyframe.pose_version_id, project_id
            )
            if pose.character_asset_id != action.character_asset_id:
                raise ApiError(
                    409,
                    "ANIME_KEYFRAME_REFERENCE_MISMATCH",
                    "关键帧姿势不属于当前角色",
                )
        if keyframe.expression_version_id:
            expression = await get_version_or_404(
                session,
                AnimeCharacterExpressionVersion,
                keyframe.expression_version_id,
                project_id,
            )
            if expression.character_asset_id != action.character_asset_id:
                raise ApiError(
                    409,
                    "ANIME_KEYFRAME_REFERENCE_MISMATCH",
                    "关键帧表情不属于当前角色",
                )
        keyframe_media.append(await _media_items(session, project_id, keyframe.media))
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
        }
    )
    digest_keyframes = [
        {
            "ordinal": keyframe.ordinal,
            "relative_time_ms": keyframe.relative_time_ms,
            "pose_version_id": (
                str(keyframe.pose_version_id) if keyframe.pose_version_id else None
            ),
            "expression_version_id": (
                str(keyframe.expression_version_id) if keyframe.expression_version_id else None
            ),
            "action_note": keyframe.action_note,
            "media": _media_digest(keyframe_media[index]),
        }
        for index, keyframe in enumerate(payload.keyframes)
    ]
    version_values = {**values, "keyframes": digest_keyframes}
    version = AnimeCharacterActionVersion(
        id=uuid4(),
        organization_id=action.organization_id,
        project_id=project_id,
        action_id=action.id,
        character_asset_id=action.character_asset_id,
        character_design_version_id=design_version.id,
        version_no=await _next_number(
            session,
            AnimeCharacterActionVersion,
            AnimeCharacterActionVersion.action_id,
            action.id,
        ),
        display_name=payload.display_name,
        action_description=payload.action_description,
        duration_ms=payload.duration_ms,
        loopable=payload.loopable,
        content_digest=_json_digest(version_values),
        basis_digest=_basis(
            character_asset_id=str(action.character_asset_id),
            design_version_id=str(design_version.id),
            design_content_digest=design_version.content_digest,
        ),
    )
    session.add(version)
    await session.flush()
    for index, keyframe_input in enumerate(payload.keyframes):
        keyframe = AnimeCharacterActionKeyframe(
            id=uuid4(),
            organization_id=version.organization_id,
            project_id=project_id,
            character_asset_id=action.character_asset_id,
            action_version_id=version.id,
            ordinal=keyframe_input.ordinal,
            relative_time_ms=keyframe_input.relative_time_ms,
            pose_version_id=keyframe_input.pose_version_id,
            expression_version_id=keyframe_input.expression_version_id,
            action_note=keyframe_input.action_note,
        )
        session.add(keyframe)
        await session.flush()
        _insert_media_rows(
            session,
            organization_id=version.organization_id,
            project_id=project_id,
            target_column="action_keyframe_id",
            target_id=keyframe.id,
            media=keyframe_media[index],
            anime=True,
        )
    if payload.make_current:
        _activate(action, version)
    await session.flush()
    return await action_version_read(session, version)


async def action_version_read(
    session: AsyncSession,
    version: AnimeCharacterActionVersion,
) -> AnimeActionVersionRead:
    keyframes = list(
        (
            await session.scalars(
                select(AnimeCharacterActionKeyframe)
                .where(AnimeCharacterActionKeyframe.action_version_id == version.id)
                .order_by(AnimeCharacterActionKeyframe.ordinal)
            )
        ).all()
    )
    keyframe_reads = [
        AnimeActionKeyframeRead(
            id=keyframe.id,
            ordinal=keyframe.ordinal,
            relative_time_ms=keyframe.relative_time_ms,
            pose_version_id=keyframe.pose_version_id,
            expression_version_id=keyframe.expression_version_id,
            action_note=keyframe.action_note,
            media=await _professional_media_reads(
                session,
                organization_id=version.organization_id,
                project_id=version.project_id,
                target_column="action_keyframe_id",
                target_id=keyframe.id,
                anime=True,
            ),
        )
        for keyframe in keyframes
    ]
    return AnimeActionVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimeActionVersionRead.model_fields
            if field != "keyframes"
        },
        keyframes=keyframe_reads,
    )


async def create_costume_version(
    session: AsyncSession,
    costume_id: UUID,
    project_id: UUID,
    payload: AnimeCostumeDesignVersionCreate,
) -> AnimeCostumeDesignVersionRead:
    await require_anime_type(session, project_id)
    costume = await get_stable_or_404(
        session, AnimeCharacterCostumeDesign, costume_id, project_id, lock=True
    )
    _prepare_current_version(costume, payload)
    asset = await _get_asset_for_type(session, project_id, costume.character_asset_id, "character")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    await _get_variant_version(session, project_id, asset, payload.variant_version_id)
    if payload.outfit_version_id:
        await _get_outfit_version(session, project_id, asset, payload.outfit_version_id)
    await _get_style_version(session, project_id, payload.style_bible_version_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = AnimeCharacterCostumeDesignVersion(
        id=uuid4(),
        organization_id=costume.organization_id,
        project_id=project_id,
        costume_design_id=costume.id,
        character_asset_id=asset.id,
        version_no=await _next_number(
            session,
            AnimeCharacterCostumeDesignVersion,
            AnimeCharacterCostumeDesignVersion.costume_design_id,
            costume.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            character_asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            variant_version_id=str(payload.variant_version_id),
            style_bible_version_id=str(payload.style_bible_version_id),
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=costume.organization_id,
        project_id=project_id,
        target_column="costume_design_version_id",
        target_id=version.id,
        media=media,
        anime=True,
    )
    if payload.make_current:
        _activate(costume, version)
    await session.flush()
    return await costume_version_read(session, version)


async def costume_version_read(
    session: AsyncSession,
    version: AnimeCharacterCostumeDesignVersion,
) -> AnimeCostumeDesignVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="costume_design_version_id",
        target_id=version.id,
        anime=True,
    )
    return AnimeCostumeDesignVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimeCostumeDesignVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def create_scene_version(
    session: AsyncSession,
    design_id: UUID,
    project_id: UUID,
    payload: AnimeSceneDesignVersionCreate,
) -> AnimeSceneDesignVersionRead:
    await require_anime_type(session, project_id)
    design = await get_stable_or_404(session, AnimeSceneDesign, design_id, project_id, lock=True)
    _prepare_current_version(design, payload)
    asset = await _get_asset_for_type(session, project_id, design.scene_asset_id, "scene")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    await _get_style_version(session, project_id, payload.style_bible_version_id)
    layer_media: list[list[MediaSnapshotItem]] = []
    for layer in payload.layers:
        layer_media.append(await _media_items(session, project_id, layer.media))
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "layers",
        }
    )
    digest_layers = [
        {
            "layer_role": layer.layer_role,
            "ordinal": layer.ordinal,
            "description": layer.description,
            "media": _media_digest(layer_media[index]),
        }
        for index, layer in enumerate(payload.layers)
    ]
    version_values = {**values, "layers": digest_layers}
    version = AnimeSceneDesignVersion(
        id=uuid4(),
        organization_id=design.organization_id,
        project_id=project_id,
        design_id=design.id,
        scene_asset_id=asset.id,
        version_no=await _next_number(
            session,
            AnimeSceneDesignVersion,
            AnimeSceneDesignVersion.design_id,
            design.id,
        ),
        **values,
        content_digest=_json_digest(version_values),
        basis_digest=_basis(
            scene_asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            style_bible_version_id=str(payload.style_bible_version_id),
        ),
    )
    session.add(version)
    await session.flush()
    for index, layer_input in enumerate(payload.layers):
        layer = AnimeSceneLayer(
            id=uuid4(),
            organization_id=version.organization_id,
            project_id=project_id,
            scene_asset_id=asset.id,
            scene_design_version_id=version.id,
            layer_role=layer_input.layer_role,
            ordinal=layer_input.ordinal,
            description=layer_input.description,
        )
        session.add(layer)
        await session.flush()
        _insert_media_rows(
            session,
            organization_id=version.organization_id,
            project_id=project_id,
            target_column="scene_layer_id",
            target_id=layer.id,
            media=layer_media[index],
            anime=True,
        )
    if payload.make_current:
        _activate(design, version)
    await session.flush()
    return await scene_version_read(session, version)


async def scene_version_read(
    session: AsyncSession,
    version: AnimeSceneDesignVersion,
) -> AnimeSceneDesignVersionRead:
    layers = list(
        (
            await session.scalars(
                select(AnimeSceneLayer)
                .where(AnimeSceneLayer.scene_design_version_id == version.id)
                .order_by(AnimeSceneLayer.ordinal)
            )
        ).all()
    )
    layer_reads = [
        AnimeSceneLayerRead(
            id=layer.id,
            layer_role=layer.layer_role,
            ordinal=layer.ordinal,
            description=layer.description,
            media=await _professional_media_reads(
                session,
                organization_id=version.organization_id,
                project_id=version.project_id,
                target_column="scene_layer_id",
                target_id=layer.id,
                anime=True,
            ),
        )
        for layer in layers
    ]
    return AnimeSceneDesignVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimeSceneDesignVersionRead.model_fields
            if field != "layers"
        },
        layers=layer_reads,
    )


async def create_prop_version(
    session: AsyncSession,
    design_id: UUID,
    project_id: UUID,
    payload: AnimePropDesignVersionCreate,
) -> AnimePropDesignVersionRead:
    await require_anime_type(session, project_id)
    design = await get_stable_or_404(session, AnimePropDesign, design_id, project_id, lock=True)
    _prepare_current_version(design, payload)
    asset = await _get_asset_for_type(session, project_id, design.prop_asset_id, "prop")
    source = await _get_source_version(session, project_id, asset, payload.source_asset_version_id)
    await _get_style_version(session, project_id, payload.style_bible_version_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
        }
    )
    version = AnimePropDesignVersion(
        id=uuid4(),
        organization_id=design.organization_id,
        project_id=project_id,
        design_id=design.id,
        prop_asset_id=asset.id,
        version_no=await _next_number(
            session,
            AnimePropDesignVersion,
            AnimePropDesignVersion.design_id,
            design.id,
        ),
        **values,
        content_digest=_digest(values, media),
        basis_digest=_basis(
            prop_asset_id=str(asset.id),
            source_asset_version_id=str(source.id),
            style_bible_version_id=str(payload.style_bible_version_id),
        ),
    )
    session.add(version)
    await session.flush()
    _insert_media_rows(
        session,
        organization_id=design.organization_id,
        project_id=project_id,
        target_column="prop_design_version_id",
        target_id=version.id,
        media=media,
        anime=True,
    )
    if payload.make_current:
        _activate(design, version)
    await session.flush()
    return await prop_version_read(session, version)


async def prop_version_read(
    session: AsyncSession,
    version: AnimePropDesignVersion,
) -> AnimePropDesignVersionRead:
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="prop_design_version_id",
        target_id=version.id,
        anime=True,
    )
    return AnimePropDesignVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimePropDesignVersionRead.model_fields
            if field != "media"
        },
        media=media,
    )


async def _validate_timeline_reference_character(
    session: AsyncSession,
    project_id: UUID,
    character_asset_id: UUID | None,
    version_model: VersionModel,
    version_id: UUID,
) -> Any:
    version = await get_version_or_404(session, version_model, version_id, project_id)
    if character_asset_id is not None and version.character_asset_id != character_asset_id:
        raise ApiError(
            409,
            "ANIMATION_EVENT_REFERENCE_MISMATCH",
            "动画事件引用不属于当前时间线角色",
        )
    return version


async def create_timeline_version(
    session: AsyncSession,
    timeline_id: UUID,
    project_id: UUID,
    payload: AnimationTimelineVersionCreate,
) -> AnimationTimelineVersionRead:
    await require_anime_type(session, project_id)
    timeline = await get_stable_or_404(
        session, AnimationTimeline, timeline_id, project_id, lock=True
    )
    _prepare_current_version(timeline, payload)
    if payload.episode_id != timeline.episode_id:
        raise ApiError(409, "ANIMATION_TIMELINE_SCOPE_MISMATCH", "时间线分集与容器不一致")
    if payload.character_design_id != timeline.character_design_id:
        raise ApiError(409, "ANIMATION_TIMELINE_SCOPE_MISMATCH", "时间线角色设计与容器不一致")
    await _validate_episode(session, project_id, payload.episode_id)
    character_asset_id: UUID | None = None
    if payload.character_design_id:
        design = await get_stable_or_404(
            session, AnimeCharacterDesign, payload.character_design_id, project_id
        )
        character_asset_id = design.character_asset_id
    track_ordinals = [track.ordinal for track in payload.tracks]
    if len(track_ordinals) != len(set(track_ordinals)):
        raise ApiError(422, "ANIMATION_TRACK_ORDINAL_CONFLICT", "轨道顺序必须唯一")
    track_events: list[list[dict[str, Any]]] = []
    for track in payload.tracks:
        event_ordinals = [event.ordinal for event in track.events]
        if len(event_ordinals) != len(set(event_ordinals)):
            raise ApiError(422, "ANIMATION_EVENT_ORDINAL_CONFLICT", "事件顺序必须唯一")
        events: list[dict[str, Any]] = []
        for event in track.events:
            if event.end_ms > payload.duration_ms:
                raise ApiError(422, "ANIMATION_EVENT_RANGE_INVALID", "事件结束时间超出时间线")
            if event.character_action_version_id:
                await _validate_timeline_reference_character(
                    session,
                    project_id,
                    character_asset_id,
                    AnimeCharacterActionVersion,
                    event.character_action_version_id,
                )
            if event.expression_version_id:
                await _validate_timeline_reference_character(
                    session,
                    project_id,
                    character_asset_id,
                    AnimeCharacterExpressionVersion,
                    event.expression_version_id,
                )
            if event.pose_version_id:
                await _validate_timeline_reference_character(
                    session,
                    project_id,
                    character_asset_id,
                    AnimeCharacterPoseVersion,
                    event.pose_version_id,
                )
            if event.media_id:
                await get_media_or_404(session, event.media_id, project_id)
            events.append(event.model_dump(mode="json"))
        track_events.append(events)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "tracks",
        }
    )
    version_values = {
        **values,
        "tracks": [
            {
                "track_type": track.track_type,
                "name": track.name,
                "ordinal": track.ordinal,
                "notes": track.notes,
                "events": track_events[index],
            }
            for index, track in enumerate(payload.tracks)
        ],
    }
    version = AnimationTimelineVersion(
        id=uuid4(),
        organization_id=timeline.organization_id,
        project_id=project_id,
        timeline_id=timeline.id,
        episode_id=payload.episode_id,
        character_design_id=payload.character_design_id,
        version_no=await _next_number(
            session,
            AnimationTimelineVersion,
            AnimationTimelineVersion.timeline_id,
            timeline.id,
        ),
        title=payload.title,
        duration_ms=payload.duration_ms,
        frame_rate=payload.frame_rate,
        notes=payload.notes,
        content_digest=_json_digest(version_values),
        basis_digest=_basis(
            timeline_id=str(timeline.id),
            episode_id=str(payload.episode_id) if payload.episode_id else None,
            character_design_id=(
                str(payload.character_design_id) if payload.character_design_id else None
            ),
        ),
    )
    session.add(version)
    await session.flush()
    for track_input in payload.tracks:
        track = AnimationTrack(
            id=uuid4(),
            organization_id=version.organization_id,
            project_id=project_id,
            timeline_version_id=version.id,
            track_type=track_input.track_type,
            name=track_input.name,
            ordinal=track_input.ordinal,
            notes=track_input.notes,
        )
        session.add(track)
        await session.flush()
        for event_input in track_input.events:
            session.add(
                AnimationEvent(
                    id=uuid4(),
                    organization_id=version.organization_id,
                    project_id=project_id,
                    timeline_version_id=version.id,
                    track_id=track.id,
                    ordinal=event_input.ordinal,
                    event_type=event_input.event_type,
                    start_ms=event_input.start_ms,
                    end_ms=event_input.end_ms,
                    character_action_version_id=event_input.character_action_version_id,
                    expression_version_id=event_input.expression_version_id,
                    pose_version_id=event_input.pose_version_id,
                    media_id=event_input.media_id,
                    description=event_input.description,
                )
            )
    if payload.make_current:
        _activate(timeline, version)
    await session.flush()
    return await timeline_version_read(session, version)


async def timeline_version_read(
    session: AsyncSession,
    version: AnimationTimelineVersion,
) -> AnimationTimelineVersionRead:
    tracks = list(
        (
            await session.scalars(
                select(AnimationTrack)
                .where(AnimationTrack.timeline_version_id == version.id)
                .order_by(AnimationTrack.ordinal)
            )
        ).all()
    )
    track_reads: list[AnimationTrackRead] = []
    for track in tracks:
        events = list(
            (
                await session.scalars(
                    select(AnimationEvent)
                    .where(AnimationEvent.track_id == track.id)
                    .order_by(AnimationEvent.ordinal)
                )
            ).all()
        )
        track_reads.append(
            AnimationTrackRead(
                id=track.id,
                track_type=track.track_type,
                name=track.name,
                ordinal=track.ordinal,
                notes=track.notes,
                events=[
                    AnimationEventRead(
                        id=event.id,
                        event_type=event.event_type,
                        start_ms=event.start_ms,
                        end_ms=event.end_ms,
                        ordinal=event.ordinal,
                        character_action_version_id=event.character_action_version_id,
                        expression_version_id=event.expression_version_id,
                        pose_version_id=event.pose_version_id,
                        media_id=event.media_id,
                        description=event.description,
                    )
                    for event in events
                ],
            )
        )
    return AnimationTimelineVersionRead(
        **{
            field: getattr(version, field)
            for field in AnimationTimelineVersionRead.model_fields
            if field != "tracks"
        },
        tracks=track_reads,
    )


async def create_panel_version(
    session: AsyncSession,
    panel_id: UUID,
    project_id: UUID,
    payload: MotionComicPanelVersionCreate,
) -> MotionComicPanelVersionRead:
    await require_motion_type(session, project_id)
    panel = await get_stable_or_404(session, MotionComicPanel, panel_id, project_id, lock=True)
    _prepare_current_version(panel, payload)
    for reference in payload.character_design_versions:
        await get_version_or_404(session, AnimeCharacterDesignVersion, reference.id, project_id)
    for reference in payload.scene_design_versions:
        await get_version_or_404(session, AnimeSceneDesignVersion, reference.id, project_id)
    for reference in payload.prop_design_versions:
        await get_version_or_404(session, AnimePropDesignVersion, reference.id, project_id)
    media = await _media_items(session, project_id, payload.media)
    values = payload.model_dump(
        exclude={
            "make_current",
            "base_revision",
            "expected_current_version_id",
            "media",
            "character_design_versions",
            "scene_design_versions",
            "prop_design_versions",
            "dialogues",
            "layers",
            "motions",
        }
    )
    version_values = {
        **values,
        "character_design_versions": [
            item.model_dump(mode="json") for item in payload.character_design_versions
        ],
        "scene_design_versions": [
            item.model_dump(mode="json") for item in payload.scene_design_versions
        ],
        "prop_design_versions": [
            item.model_dump(mode="json") for item in payload.prop_design_versions
        ],
        "dialogues": [item.model_dump(mode="json") for item in payload.dialogues],
        "layers": [item.model_dump(mode="json") for item in payload.layers],
        "motions": [item.model_dump(mode="json") for item in payload.motions],
    }
    version = MotionComicPanelVersion(
        id=uuid4(),
        organization_id=panel.organization_id,
        project_id=project_id,
        panel_id=panel.id,
        version_no=await _next_number(
            session,
            MotionComicPanelVersion,
            MotionComicPanelVersion.panel_id,
            panel.id,
        ),
        **values,
        content_digest=_digest(version_values, media),
        basis_digest=_basis(
            panel_id=str(panel.id),
            episode_id=str(panel.episode_id),
        ),
    )
    session.add(version)
    await session.flush()
    ref_models = (
        (
            MotionComicPanelCharacterRef,
            "character_design_version_id",
            payload.character_design_versions,
        ),
        (
            MotionComicPanelSceneRef,
            "scene_design_version_id",
            payload.scene_design_versions,
        ),
        (
            MotionComicPanelPropRef,
            "prop_design_version_id",
            payload.prop_design_versions,
        ),
    )
    for model, target_field, references in ref_models:
        for reference in references:
            session.add(
                model(
                    organization_id=version.organization_id,
                    project_id=project_id,
                    panel_version_id=version.id,
                    **{target_field: reference.id},
                    role=reference.role.strip().upper() or "REFERENCE",
                    ordinal=reference.ordinal,
                )
            )
    _insert_media_rows(
        session,
        organization_id=version.organization_id,
        project_id=project_id,
        target_column="panel_version_id",
        target_id=version.id,
        media=media,
        anime=True,
    )
    for item in payload.dialogues:
        session.add(
            MotionComicPanelDialogue(
                organization_id=version.organization_id,
                project_id=project_id,
                panel_version_id=version.id,
                **item.model_dump(),
            )
        )
    for item in payload.layers:
        session.add(
            MotionComicPanelLayer(
                organization_id=version.organization_id,
                project_id=project_id,
                panel_version_id=version.id,
                **item.model_dump(),
            )
        )
    for item in payload.motions:
        session.add(
            MotionComicPanelMotion(
                organization_id=version.organization_id,
                project_id=project_id,
                panel_version_id=version.id,
                **item.model_dump(),
            )
        )
    if payload.make_current:
        _activate(panel, version)
    await session.flush()
    return await panel_version_read(session, version)


async def panel_version_read(
    session: AsyncSession,
    version: MotionComicPanelVersion,
) -> MotionComicPanelVersionRead:
    character_refs = list(
        (
            await session.scalars(
                select(MotionComicPanelCharacterRef)
                .where(MotionComicPanelCharacterRef.panel_version_id == version.id)
                .order_by(MotionComicPanelCharacterRef.ordinal)
            )
        ).all()
    )
    scene_refs = list(
        (
            await session.scalars(
                select(MotionComicPanelSceneRef)
                .where(MotionComicPanelSceneRef.panel_version_id == version.id)
                .order_by(MotionComicPanelSceneRef.ordinal)
            )
        ).all()
    )
    prop_refs = list(
        (
            await session.scalars(
                select(MotionComicPanelPropRef)
                .where(MotionComicPanelPropRef.panel_version_id == version.id)
                .order_by(MotionComicPanelPropRef.ordinal)
            )
        ).all()
    )
    media = await _professional_media_reads(
        session,
        organization_id=version.organization_id,
        project_id=version.project_id,
        target_column="panel_version_id",
        target_id=version.id,
        anime=True,
    )
    dialogues = list(
        (
            await session.scalars(
                select(MotionComicPanelDialogue)
                .where(MotionComicPanelDialogue.panel_version_id == version.id)
                .order_by(MotionComicPanelDialogue.ordinal)
            )
        ).all()
    )
    layers = list(
        (
            await session.scalars(
                select(MotionComicPanelLayer)
                .where(MotionComicPanelLayer.panel_version_id == version.id)
                .order_by(MotionComicPanelLayer.ordinal)
            )
        ).all()
    )
    motions = list(
        (
            await session.scalars(
                select(MotionComicPanelMotion)
                .where(MotionComicPanelMotion.panel_version_id == version.id)
                .order_by(MotionComicPanelMotion.ordinal)
            )
        ).all()
    )
    return MotionComicPanelVersionRead(
        id=version.id,
        project_id=version.project_id,
        panel_id=version.panel_id,
        version_no=version.version_no,
        composition=version.composition,
        reading_rhythm=version.reading_rhythm,
        enter_direction=version.enter_direction,
        exit_direction=version.exit_direction,
        camera_hint=version.camera_hint,
        subtitle_hint=version.subtitle_hint,
        sound_hint=version.sound_hint,
        crop_x=version.crop_x,
        crop_y=version.crop_y,
        crop_width=version.crop_width,
        crop_height=version.crop_height,
        transition=version.transition,
        dialogues=[
            {
                "bubble_type": item.bubble_type,
                "text": item.text,
                "x": item.x,
                "y": item.y,
                "width": item.width,
                "height": item.height,
                "ordinal": item.ordinal,
            }
            for item in dialogues
        ],
        layers=[
            {
                "layer_type": item.layer_type,
                "asset_version_id": item.asset_version_id,
                "media_id": item.media_id,
                "note": item.note,
                "ordinal": item.ordinal,
            }
            for item in layers
        ],
        motions=[
            {
                "motion_type": item.motion_type,
                "target_ordinal": item.target_ordinal,
                "start_ms": item.start_ms,
                "end_ms": item.end_ms,
                "amount": item.amount,
                "direction": item.direction,
                "note": item.note,
                "ordinal": item.ordinal,
            }
            for item in motions
        ],
        character_design_versions=[
            {
                "id": row.character_design_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in character_refs
        ],
        scene_design_versions=[
            {
                "id": row.scene_design_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in scene_refs
        ],
        prop_design_versions=[
            {
                "id": row.prop_design_version_id,
                "role": row.role,
                "ordinal": row.ordinal,
            }
            for row in prop_refs
        ],
        media=media,
        content_digest=version.content_digest,
        basis_digest=version.basis_digest,
        created_by=version.created_by,
        created_at=version.created_at,
    )
