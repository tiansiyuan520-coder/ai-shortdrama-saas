from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    Asset,
    AssetMediaLink,
    CharacterDetail,
    Episode,
    EpisodeAssetLink,
    MediaAsset,
    PropDetail,
    SceneDetail,
)
from app.schemas.studio import (
    AssetCreate,
    AssetRead,
    AssetType,
    AssetUpdate,
    EpisodeReferenceRead,
    MediaLinkCreate,
    MediaReferenceRead,
)

CHARACTER_FIELDS = (
    "gender",
    "age_description",
    "personality",
    "appearance",
    "background",
    "role",
)
SCENE_FIELDS = (
    "scene_type",
    "location",
    "time_atmosphere",
    "lighting_atmosphere",
    "style_description",
)
PROP_FIELDS = ("prop_type", "prop_appearance", "usage_status")


async def get_asset_or_404(session: AsyncSession, asset_id: UUID) -> Asset:
    asset = await session.scalar(
        select(Asset).where(Asset.id == asset_id, Asset.deleted_at.is_(None))
    )
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    await get_project_or_404(session, asset.project_id)
    return asset


async def _detail_for_asset(session: AsyncSession, asset: Asset) -> object | None:
    if asset.asset_type == "character":
        return await session.get(CharacterDetail, asset.id)
    if asset.asset_type == "scene":
        return await session.get(SceneDetail, asset.id)
    return await session.get(PropDetail, asset.id)


async def asset_dto(session: AsyncSession, asset: Asset) -> AssetRead:
    detail = await _detail_for_asset(session, asset)
    media_rows = (
        await session.execute(
            select(MediaAsset, AssetMediaLink)
            .join(AssetMediaLink, AssetMediaLink.media_id == MediaAsset.id)
            .where(
                AssetMediaLink.asset_id == asset.id,
                MediaAsset.status == "active",
                MediaAsset.deleted_at.is_(None),
            )
            .order_by(AssetMediaLink.created_at.asc())
        )
    ).all()
    episode_rows = (
        await session.execute(
            select(Episode, EpisodeAssetLink)
            .join(EpisodeAssetLink, EpisodeAssetLink.episode_id == Episode.id)
            .where(
                EpisodeAssetLink.asset_id == asset.id,
                Episode.deleted_at.is_(None),
            )
            .order_by(Episode.order_index.asc())
        )
    ).all()
    reference_media = [
        MediaReferenceRead(
            media_id=media.id,
            display_name=media.display_name,
            media_kind=media.media_kind,
            role=link.role,
            content_url=f"/api/v1/media/{media.id}/content",
        )
        for media, link in media_rows
    ]
    episodes = [
        EpisodeReferenceRead(
            episode_id=episode.id,
            title=episode.title,
            episode_no=episode.episode_no,
            role=link.role,
        )
        for episode, link in episode_rows
    ]
    data: dict[str, object] = {
        "id": asset.id,
        "project_id": asset.project_id,
        "asset_type": asset.asset_type,
        "name": asset.name,
        "aliases": asset.aliases,
        "summary": asset.summary,
        "description": asset.description,
        "status": asset.status,
        "created_at": asset.created_at,
        "updated_at": asset.updated_at,
        "reference_media": reference_media,
        "episodes": episodes,
    }
    if asset.asset_type == "character" and isinstance(detail, CharacterDetail):
        for field in CHARACTER_FIELDS:
            data[field] = getattr(detail, field)
    elif asset.asset_type == "scene" and isinstance(detail, SceneDetail):
        for field in SCENE_FIELDS:
            data[field] = getattr(detail, field)
    elif asset.asset_type == "prop" and isinstance(detail, PropDetail):
        data["prop_type"] = detail.prop_type
        data["prop_appearance"] = detail.appearance
        data["usage_status"] = detail.usage_status
    return AssetRead.model_validate(data)


async def list_assets(
    session: AsyncSession, project_id: UUID, asset_type: AssetType | None = None
) -> tuple[list[AssetRead], int]:
    await get_project_or_404(session, project_id)
    statement = select(Asset).where(Asset.project_id == project_id, Asset.deleted_at.is_(None))
    if asset_type is not None:
        statement = statement.where(Asset.asset_type == asset_type)
    rows = list((await session.scalars(statement.order_by(Asset.updated_at.desc()))).all())
    return [await asset_dto(session, row) for row in rows], len(rows)


async def _add_detail(
    session: AsyncSession, asset: Asset, payload: AssetCreate | AssetUpdate
) -> None:
    values = payload.model_dump(exclude_unset=True)
    if asset.asset_type == "character":
        session.add(
            CharacterDetail(
                asset_id=asset.id,
                **{field: values.get(field, "") for field in CHARACTER_FIELDS},
            )
        )
    elif asset.asset_type == "scene":
        session.add(
            SceneDetail(
                asset_id=asset.id,
                **{field: values.get(field, "") for field in SCENE_FIELDS},
            )
        )
    else:
        session.add(
            PropDetail(
                asset_id=asset.id,
                prop_type=values.get("prop_type", ""),
                appearance=values.get("prop_appearance", ""),
                usage_status=values.get("usage_status", ""),
            )
        )


async def _update_detail(session: AsyncSession, asset: Asset, payload: AssetUpdate) -> None:
    values = payload.model_dump(exclude_unset=True)
    fields: tuple[str, ...]
    if asset.asset_type == "character":
        fields = CHARACTER_FIELDS
    elif asset.asset_type == "scene":
        fields = SCENE_FIELDS
    else:
        fields = ("prop_type", "usage_status")
    detail = await _detail_for_asset(session, asset)
    if detail is None:
        return
    for field in fields:
        if field in values:
            setattr(detail, field, values[field])
    if asset.asset_type == "prop" and "prop_appearance" in values:
        detail.appearance = values["prop_appearance"]


async def create_asset(session: AsyncSession, project_id: UUID, payload: AssetCreate) -> AssetRead:
    project = await get_project_or_404(session, project_id)
    if payload.reference_media_id is not None:
        await get_media_or_404(session, payload.reference_media_id, project_id)
    data = payload.model_dump(
        exclude={
            "gender",
            "age_description",
            "personality",
            "appearance",
            "background",
            "role",
            "scene_type",
            "location",
            "time_atmosphere",
            "lighting_atmosphere",
            "style_description",
            "prop_type",
            "prop_appearance",
            "usage_status",
            "reference_media_id",
        }
    )
    asset = Asset(
        organization_id=project.organization_id,
        project_id=project.id,
        **data,
    )
    session.add(asset)
    await session.flush()
    await _add_detail(session, asset, payload)
    if payload.reference_media_id is not None:
        session.add(
            AssetMediaLink(
                organization_id=project.organization_id,
                project_id=project.id,
                asset_id=asset.id,
                media_id=payload.reference_media_id,
                role="reference",
            )
        )
    await session.flush()
    return await asset_dto(session, asset)


async def update_asset(session: AsyncSession, asset_id: UUID, payload: AssetUpdate) -> AssetRead:
    asset = await get_asset_or_404(session, asset_id)
    values = payload.model_dump(exclude_unset=True)
    if values.get("reference_media_id") is not None:
        await get_media_or_404(session, values["reference_media_id"], asset.project_id)
    common_fields = {"name", "aliases", "summary", "description", "status"}
    for field in common_fields:
        if field in values:
            setattr(asset, field, values[field])
    await _update_detail(session, asset, payload)
    if values.get("reference_media_id") is not None:
        exists = await session.scalar(
            select(AssetMediaLink).where(
                AssetMediaLink.asset_id == asset.id,
                AssetMediaLink.media_id == values["reference_media_id"],
                AssetMediaLink.role == "reference",
            )
        )
        if exists is None:
            session.add(
                AssetMediaLink(
                    organization_id=asset.organization_id,
                    project_id=asset.project_id,
                    asset_id=asset.id,
                    media_id=values["reference_media_id"],
                    role="reference",
                )
            )
    await session.flush()
    await session.refresh(asset)
    return await asset_dto(session, asset)


async def delete_asset(session: AsyncSession, asset_id: UUID) -> None:
    asset = await get_asset_or_404(session, asset_id)
    asset.deleted_at = utcnow()
    asset.status = "archived"
    await session.flush()


async def link_asset_media(
    session: AsyncSession, asset_id: UUID, payload: MediaLinkCreate
) -> MediaReferenceRead:
    asset = await get_asset_or_404(session, asset_id)
    media = await get_media_or_404(session, payload.media_id, asset.project_id)
    exists = await session.scalar(
        select(AssetMediaLink).where(
            AssetMediaLink.asset_id == asset.id,
            AssetMediaLink.media_id == media.id,
            AssetMediaLink.role == payload.role,
        )
    )
    if exists is None:
        session.add(
            AssetMediaLink(
                organization_id=asset.organization_id,
                project_id=asset.project_id,
                asset_id=asset.id,
                media_id=media.id,
                role=payload.role,
            )
        )
    await session.flush()
    return MediaReferenceRead(
        media_id=media.id,
        display_name=media.display_name,
        media_kind=media.media_kind,
        role=payload.role,
        content_url=f"/api/v1/media/{media.id}/content",
    )


async def unlink_asset_media(
    session: AsyncSession, asset_id: UUID, media_id: UUID, role: str
) -> None:
    await get_asset_or_404(session, asset_id)
    result = await session.execute(
        delete(AssetMediaLink).where(
            AssetMediaLink.asset_id == asset_id,
            AssetMediaLink.media_id == media_id,
            AssetMediaLink.role == role,
        )
    )
    if not result.rowcount:
        raise ApiError(404, "MEDIA_LINK_NOT_FOUND", "资产与素材关联不存在")
