from uuid import UUID

from fastapi import APIRouter, Response, status

from app.api.v1.dependencies import SessionDep
from app.application import assets
from app.schemas.studio import (
    AssetCreate,
    AssetListRead,
    AssetRead,
    AssetType,
    AssetUpdate,
    MediaLinkCreate,
    MediaReferenceRead,
)

router = APIRouter(tags=["assets"])


@router.get("/projects/{project_id}/assets", response_model=AssetListRead)
async def list_assets(
    project_id: UUID,
    session: SessionDep,
    asset_type: AssetType | None = None,
) -> AssetListRead:
    items, total = await assets.list_assets(session, project_id, asset_type)
    return AssetListRead(items=items, total=total)


@router.post(
    "/projects/{project_id}/assets",
    response_model=AssetRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_asset(project_id: UUID, payload: AssetCreate, session: SessionDep) -> AssetRead:
    result = await assets.create_asset(session, project_id, payload)
    await session.commit()
    return result


@router.get("/assets/{asset_id}", response_model=AssetRead)
async def get_asset(asset_id: UUID, session: SessionDep) -> AssetRead:
    asset = await assets.get_asset_or_404(session, asset_id)
    return await assets.asset_dto(session, asset)


@router.patch("/assets/{asset_id}", response_model=AssetRead)
async def update_asset(asset_id: UUID, payload: AssetUpdate, session: SessionDep) -> AssetRead:
    result = await assets.update_asset(session, asset_id, payload)
    await session.commit()
    return result


@router.delete("/assets/{asset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_asset(asset_id: UUID, session: SessionDep) -> Response:
    await assets.delete_asset(session, asset_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/assets/{asset_id}/media",
    response_model=MediaReferenceRead,
    status_code=status.HTTP_201_CREATED,
)
async def link_asset_media(
    asset_id: UUID, payload: MediaLinkCreate, session: SessionDep
) -> MediaReferenceRead:
    result = await assets.link_asset_media(session, asset_id, payload)
    await session.commit()
    return result


@router.delete(
    "/assets/{asset_id}/media/{media_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unlink_asset_media(
    asset_id: UUID,
    media_id: UUID,
    session: SessionDep,
    role: str = "reference",
) -> Response:
    await assets.unlink_asset_media(session, asset_id, media_id, role)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
