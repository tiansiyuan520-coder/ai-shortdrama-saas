import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.v1.dependencies import SessionDep, StorageDep
from app.application import media as media_service
from app.core.errors import ApiError
from app.infrastructure.storage import StorageObjectNotFoundError
from app.schemas.studio import (
    MediaKind,
    MediaListRead,
    MediaRead,
    MediaUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["media"])


@router.get("/projects/{project_id}/media", response_model=MediaListRead)
async def list_media(
    project_id: UUID, session: SessionDep, media_kind: MediaKind | None = None
) -> MediaListRead:
    items, total = await media_service.list_media(session, project_id, media_kind)
    return MediaListRead(items=items, total=total)


@router.post(
    "/projects/{project_id}/media",
    response_model=MediaRead,
    status_code=status.HTTP_201_CREATED,
)
async def upload_media(
    project_id: UUID,
    session: SessionDep,
    storage: StorageDep,
    file: Annotated[UploadFile, File()],
    display_name: Annotated[str | None, Form()] = None,
    description: Annotated[str, Form()] = "",
) -> MediaRead:
    result, storage_key = await media_service.create_media_record(
        session,
        storage,
        project_id,
        file.filename or "",
        display_name,
        description,
        file.content_type,
        file,
    )
    try:
        await session.commit()
    except Exception:
        await storage.archive(storage_key)
        raise
    return result


@router.get("/media/{media_id}", response_model=MediaRead)
async def get_media(media_id: UUID, session: SessionDep) -> MediaRead:
    return await media_service.get_media_record(session, media_id)


@router.patch("/media/{media_id}", response_model=MediaRead)
async def update_media(media_id: UUID, payload: MediaUpdate, session: SessionDep) -> MediaRead:
    result = await media_service.update_media(session, media_id, payload)
    await session.commit()
    return result


@router.delete("/media/{media_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_media(media_id: UUID, session: SessionDep, storage: StorageDep) -> Response:
    storage_key = await media_service.delete_media(session, media_id)
    await session.commit()
    try:
        await storage.archive(storage_key)
    except StorageObjectNotFoundError:
        logger.warning("media object was already absent", extra={"media_id": str(media_id)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/media/{media_id}/content",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def read_media_content(
    media_id: UUID, session: SessionDep, storage: StorageDep
) -> FileResponse:
    media = await media_service.get_media_or_404(session, media_id)
    try:
        path = storage.path_for(media.storage_key)
    except StorageObjectNotFoundError as exc:
        raise ApiError(404, "MEDIA_FILE_MISSING", "素材文件不存在") from exc
    previewable = media.media_kind in {"image", "video", "audio"}
    return FileResponse(
        path,
        media_type=media.mime_type,
        filename=None if previewable else media.original_filename,
        content_disposition_type="inline" if previewable else "attachment",
        headers={"X-Content-Type-Options": "nosniff"},
    )
