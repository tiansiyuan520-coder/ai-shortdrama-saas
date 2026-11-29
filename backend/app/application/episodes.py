from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.application.scripts import get_script_or_404
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    Asset,
    Episode,
    EpisodeAssetLink,
    EpisodeMediaLink,
    MediaAsset,
)
from app.schemas.studio import (
    EpisodeAssetLinkCreate,
    EpisodeAssetLinkRead,
    EpisodeCreate,
    EpisodeMediaLinkCreate,
    EpisodeMediaLinkRead,
    EpisodeRead,
    EpisodeReorder,
    EpisodeUpdate,
)


def episode_dto(episode: Episode) -> EpisodeRead:
    return EpisodeRead.model_validate(episode)


async def get_episode_or_404(session: AsyncSession, episode_id: UUID) -> Episode:
    episode = await session.scalar(
        select(Episode).where(Episode.id == episode_id, Episode.deleted_at.is_(None))
    )
    if episode is None:
        raise ApiError(404, "EPISODE_NOT_FOUND", "分集不存在或无权访问")
    await get_project_or_404(session, episode.project_id)
    return episode


async def list_episodes(
    session: AsyncSession, project_id: UUID, script_id: UUID | None = None
) -> tuple[list[EpisodeRead], int]:
    await get_project_or_404(session, project_id)
    statement = select(Episode).where(
        Episode.project_id == project_id, Episode.deleted_at.is_(None)
    )
    if script_id is not None:
        statement = statement.where(Episode.script_id == script_id)
    rows = list((await session.scalars(statement.order_by(Episode.order_index.asc()))).all())
    return [episode_dto(row) for row in rows], len(rows)


async def create_episode(
    session: AsyncSession, project_id: UUID, payload: EpisodeCreate
) -> EpisodeRead:
    project = await get_project_or_404(session, project_id)
    script = await get_script_or_404(session, payload.script_id)
    if script.project_id != project_id:
        raise ApiError(400, "SCRIPT_PROJECT_MISMATCH", "剧本不属于当前项目")
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(Episode.episode_no), 0)).where(
                    Episode.project_id == project_id, Episode.deleted_at.is_(None)
                )
            )
            or 0
        )
        + 1
    )
    next_order = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(Episode.order_index), -1)).where(
                    Episode.project_id == project_id, Episode.deleted_at.is_(None)
                )
            )
        )
        + 1
    )
    episode = Episode(
        organization_id=project.organization_id,
        project_id=project.id,
        episode_no=next_no,
        order_index=next_order,
        **payload.model_dump(),
    )
    session.add(episode)
    await session.flush()
    return episode_dto(episode)


async def update_episode(
    session: AsyncSession, episode_id: UUID, payload: EpisodeUpdate
) -> EpisodeRead:
    episode = await get_episode_or_404(session, episode_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("script_id") is not None:
        script = await get_script_or_404(session, changes["script_id"])
        if script.project_id != episode.project_id:
            raise ApiError(400, "SCRIPT_PROJECT_MISMATCH", "剧本不属于当前项目")
    for field, value in changes.items():
        setattr(episode, field, value)
    await session.flush()
    await session.refresh(episode)
    return episode_dto(episode)


async def reorder_episodes(
    session: AsyncSession, project_id: UUID, payload: EpisodeReorder
) -> list[EpisodeRead]:
    await get_project_or_404(session, project_id)
    active = list(
        (
            await session.scalars(
                select(Episode).where(
                    Episode.project_id == project_id, Episode.deleted_at.is_(None)
                )
            )
        ).all()
    )
    active_ids = {row.id for row in active}
    ordered_ids = payload.ordered_ids
    if len(ordered_ids) != len(set(ordered_ids)) or set(ordered_ids) != active_ids:
        raise ApiError(
            400,
            "EPISODE_ORDER_INVALID",
            "分集顺序必须包含当前项目的全部有效分集，且不能重复",
        )
    by_id = {row.id: row for row in active}
    for index, episode_id in enumerate(ordered_ids):
        by_id[episode_id].order_index = index
    await session.flush()
    for episode in by_id.values():
        await session.refresh(episode)
    return [episode_dto(by_id[episode_id]) for episode_id in ordered_ids]


async def delete_episode(session: AsyncSession, episode_id: UUID) -> None:
    episode = await get_episode_or_404(session, episode_id)
    episode.deleted_at = utcnow()
    episode.status = "archived"
    await session.flush()


async def link_episode_asset(
    session: AsyncSession, episode_id: UUID, payload: EpisodeAssetLinkCreate
) -> EpisodeAssetLinkRead:
    episode = await get_episode_or_404(session, episode_id)
    asset = await session.scalar(
        select(Asset).where(
            Asset.id == payload.asset_id,
            Asset.project_id == episode.project_id,
            Asset.deleted_at.is_(None),
        )
    )
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    existing = await session.scalar(
        select(EpisodeAssetLink).where(
            EpisodeAssetLink.episode_id == episode_id,
            EpisodeAssetLink.asset_id == asset.id,
        )
    )
    if existing is None:
        existing = EpisodeAssetLink(
            organization_id=episode.organization_id,
            project_id=episode.project_id,
            episode_id=episode.id,
            asset_id=asset.id,
        )
        session.add(existing)
    existing.role = payload.role
    existing.note = payload.note
    await session.flush()
    return EpisodeAssetLinkRead(
        asset_id=asset.id,
        asset_type=asset.asset_type,
        name=asset.name,
        role=existing.role,
        note=existing.note,
    )


async def list_episode_assets(
    session: AsyncSession, episode_id: UUID
) -> list[EpisodeAssetLinkRead]:
    await get_episode_or_404(session, episode_id)
    rows = (
        await session.execute(
            select(Asset, EpisodeAssetLink)
            .join(EpisodeAssetLink, EpisodeAssetLink.asset_id == Asset.id)
            .where(
                EpisodeAssetLink.episode_id == episode_id,
                Asset.deleted_at.is_(None),
            )
            .order_by(Asset.asset_type, Asset.name)
        )
    ).all()
    return [
        EpisodeAssetLinkRead(
            asset_id=asset.id,
            asset_type=asset.asset_type,
            name=asset.name,
            role=link.role,
            note=link.note,
        )
        for asset, link in rows
    ]


async def unlink_episode_asset(session: AsyncSession, episode_id: UUID, asset_id: UUID) -> None:
    await get_episode_or_404(session, episode_id)
    result = await session.execute(
        delete(EpisodeAssetLink).where(
            EpisodeAssetLink.episode_id == episode_id,
            EpisodeAssetLink.asset_id == asset_id,
        )
    )
    if not result.rowcount:
        raise ApiError(404, "ASSET_LINK_NOT_FOUND", "分集与资产关联不存在")


async def link_episode_media(
    session: AsyncSession, episode_id: UUID, payload: EpisodeMediaLinkCreate
) -> EpisodeMediaLinkRead:
    episode = await get_episode_or_404(session, episode_id)
    media = await get_media_or_404(session, payload.media_id, episode.project_id)
    existing = await session.scalar(
        select(EpisodeMediaLink).where(
            EpisodeMediaLink.episode_id == episode_id,
            EpisodeMediaLink.media_id == media.id,
            EpisodeMediaLink.role == payload.role,
        )
    )
    if existing is None:
        existing = EpisodeMediaLink(
            organization_id=episode.organization_id,
            project_id=episode.project_id,
            episode_id=episode.id,
            media_id=media.id,
            role=payload.role,
        )
        session.add(existing)
    await session.flush()
    return EpisodeMediaLinkRead(
        media_id=media.id,
        display_name=media.display_name,
        media_kind=media.media_kind,
        role=existing.role,
        content_url=f"/api/v1/media/{media.id}/content",
    )


async def list_episode_media(session: AsyncSession, episode_id: UUID) -> list[EpisodeMediaLinkRead]:
    await get_episode_or_404(session, episode_id)
    rows = (
        await session.execute(
            select(MediaAsset, EpisodeMediaLink)
            .join(EpisodeMediaLink, EpisodeMediaLink.media_id == MediaAsset.id)
            .where(
                EpisodeMediaLink.episode_id == episode_id,
                MediaAsset.status == "active",
                MediaAsset.deleted_at.is_(None),
            )
            .order_by(MediaAsset.created_at.desc())
        )
    ).all()
    return [
        EpisodeMediaLinkRead(
            media_id=media.id,
            display_name=media.display_name,
            media_kind=media.media_kind,
            role=link.role,
            content_url=f"/api/v1/media/{media.id}/content",
        )
        for media, link in rows
    ]


async def unlink_episode_media(
    session: AsyncSession, episode_id: UUID, media_id: UUID, role: str
) -> None:
    await get_episode_or_404(session, episode_id)
    result = await session.execute(
        delete(EpisodeMediaLink).where(
            EpisodeMediaLink.episode_id == episode_id,
            EpisodeMediaLink.media_id == media_id,
            EpisodeMediaLink.role == role,
        )
    )
    if not result.rowcount:
        raise ApiError(404, "MEDIA_LINK_NOT_FOUND", "分集与素材关联不存在")
