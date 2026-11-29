from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import episodes
from app.schemas.studio import (
    EpisodeAssetLinkCreate,
    EpisodeAssetLinkRead,
    EpisodeCreate,
    EpisodeListRead,
    EpisodeMediaLinkCreate,
    EpisodeMediaLinkRead,
    EpisodeRead,
    EpisodeReorder,
    EpisodeUpdate,
)

router = APIRouter(tags=["episodes"])


@router.get("/projects/{project_id}/episodes", response_model=EpisodeListRead)
async def list_episodes(
    project_id: UUID, session: SessionDep, script_id: UUID | None = None
) -> EpisodeListRead:
    items, total = await episodes.list_episodes(session, project_id, script_id)
    return EpisodeListRead(items=items, total=total)


@router.post(
    "/projects/{project_id}/episodes",
    response_model=EpisodeRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_episode(
    project_id: UUID, payload: EpisodeCreate, session: SessionDep
) -> EpisodeRead:
    result = await episodes.create_episode(session, project_id, payload)
    await session.commit()
    return result


@router.get("/episodes/{episode_id}", response_model=EpisodeRead)
async def get_episode(episode_id: UUID, session: SessionDep) -> EpisodeRead:
    episode = await episodes.get_episode_or_404(session, episode_id)
    return episodes.episode_dto(episode)


@router.patch("/episodes/{episode_id}", response_model=EpisodeRead)
async def update_episode(
    episode_id: UUID, payload: EpisodeUpdate, session: SessionDep
) -> EpisodeRead:
    result = await episodes.update_episode(session, episode_id, payload)
    await session.commit()
    return result


@router.post(
    "/projects/{project_id}/episodes/reorder",
    response_model=list[EpisodeRead],
)
async def reorder_episodes(
    project_id: UUID, payload: EpisodeReorder, session: SessionDep
) -> list[EpisodeRead]:
    result = await episodes.reorder_episodes(session, project_id, payload)
    await session.commit()
    return result


@router.delete("/episodes/{episode_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_episode(episode_id: UUID, session: SessionDep) -> Response:
    await episodes.delete_episode(session, episode_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/episodes/{episode_id}/assets", response_model=list[EpisodeAssetLinkRead])
async def list_episode_assets(episode_id: UUID, session: SessionDep) -> list[EpisodeAssetLinkRead]:
    return await episodes.list_episode_assets(session, episode_id)


@router.post(
    "/episodes/{episode_id}/assets",
    response_model=EpisodeAssetLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def link_episode_asset(
    episode_id: UUID, payload: EpisodeAssetLinkCreate, session: SessionDep
) -> EpisodeAssetLinkRead:
    result = await episodes.link_episode_asset(session, episode_id, payload)
    await session.commit()
    return result


@router.delete(
    "/episodes/{episode_id}/assets/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_episode_asset(episode_id: UUID, asset_id: UUID, session: SessionDep) -> Response:
    await episodes.unlink_episode_asset(session, episode_id, asset_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/episodes/{episode_id}/media", response_model=list[EpisodeMediaLinkRead])
async def list_episode_media(episode_id: UUID, session: SessionDep) -> list[EpisodeMediaLinkRead]:
    return await episodes.list_episode_media(session, episode_id)


@router.post(
    "/episodes/{episode_id}/media",
    response_model=EpisodeMediaLinkRead,
    status_code=status.HTTP_201_CREATED,
)
async def link_episode_media(
    episode_id: UUID, payload: EpisodeMediaLinkCreate, session: SessionDep
) -> EpisodeMediaLinkRead:
    result = await episodes.link_episode_media(session, episode_id, payload)
    await session.commit()
    return result


@router.delete(
    "/episodes/{episode_id}/media/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_episode_media(
    episode_id: UUID,
    media_id: UUID,
    session: SessionDep,
    role: str = "reference",
) -> Response:
    await episodes.unlink_episode_media(session, episode_id, media_id, role)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
