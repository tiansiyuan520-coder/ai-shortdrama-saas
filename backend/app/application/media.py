import mimetypes
from uuid import UUID, uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404, utcnow
from app.core.errors import ApiError
from app.infrastructure.database_models import (
    AssetMediaBinding,
    AssetMediaLink,
    EpisodeMediaLink,
    MediaAsset,
    Project,
)
from app.infrastructure.media_generation_models import MediaGenerationOutput
from app.infrastructure.production_export_models import (
    ProductionExportItem,
    ProductionExportVersion,
)
from app.infrastructure.production_governance_models import ArtifactMediaRef
from app.infrastructure.production_storyboard_models import StoryboardPanelMediaRef
from app.infrastructure.professional_models import (
    AnimationEvent,
    AnimeMediaBinding,
    LiveActionMediaBinding,
)
from app.infrastructure.storage import MediaStoragePort
from app.schemas.studio import MediaKind, MediaRead, MediaUpdate

ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "video/mp4",
    "video/webm",
    "video/quicktime",
    "audio/mpeg",
    "audio/wav",
    "audio/x-wav",
    "audio/ogg",
    "audio/mp4",
    "application/pdf",
    "application/zip",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text/plain",
    "text/markdown",
}


def media_dto(media: MediaAsset) -> MediaRead:
    return MediaRead.model_validate(
        {
            **{
                field: getattr(media, field)
                for field in (
                    "id",
                    "project_id",
                    "original_filename",
                    "display_name",
                    "media_kind",
                    "mime_type",
                    "size_bytes",
                    "sha256",
                    "description",
                    "status",
                    "created_at",
                    "updated_at",
                )
            },
            "content_url": f"/api/v1/media/{media.id}/content",
        }
    )


def classify_media(mime_type: str) -> MediaKind:
    if mime_type.startswith("image/"):
        return "image"
    if mime_type.startswith("video/"):
        return "video"
    if mime_type.startswith("audio/"):
        return "audio"
    if mime_type.startswith("text/") or mime_type in {
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }:
        return "document"
    return "other"


async def list_media(
    session: AsyncSession, project_id: UUID, media_kind: MediaKind | None = None
) -> tuple[list[MediaRead], int]:
    await get_project_or_404(session, project_id)
    statement = select(MediaAsset).where(
        MediaAsset.project_id == project_id,
        MediaAsset.status == "active",
        MediaAsset.deleted_at.is_(None),
    )
    if media_kind is not None:
        statement = statement.where(MediaAsset.media_kind == media_kind)
    rows = list((await session.scalars(statement.order_by(MediaAsset.created_at.desc()))).all())
    return [media_dto(row) for row in rows], len(rows)


async def create_media_record(
    session: AsyncSession,
    storage: MediaStoragePort,
    project_id: UUID,
    original_filename: str,
    display_name: str | None,
    description: str,
    content_type: str | None,
    reader: object,
) -> tuple[MediaRead, str]:
    project = await get_project_or_404(session, project_id)
    safe_name = original_filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1][:255]
    mime_type = (content_type or mimetypes.guess_type(safe_name)[0] or "").lower()
    if not mime_type or mime_type not in ALLOWED_MIME_TYPES:
        raise ApiError(
            415,
            "UNSUPPORTED_MEDIA_TYPE",
            "不支持该文件类型，请上传图片、视频、音频、文档或 ZIP 素材",
        )
    if not safe_name:
        raise ApiError(400, "INVALID_FILENAME", "文件名无效")
    media_id = uuid4()
    try:
        stored = await storage.save(project.id, media_id, safe_name, reader)  # type: ignore[arg-type]
    except ValueError as exc:
        raise ApiError(
            413 if "too large" in str(exc) else 400,
            "MEDIA_UPLOAD_INVALID",
            "文件为空或超过上传大小限制",
        ) from exc
    media = MediaAsset(
        id=media_id,
        organization_id=project.organization_id,
        project_id=project.id,
        storage_key=stored.key,
        original_filename=safe_name,
        display_name=(display_name or safe_name.rsplit(".", 1)[0] or safe_name)[:240],
        media_kind=classify_media(mime_type),
        mime_type=mime_type,
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        description=description,
    )
    session.add(media)
    await session.flush()
    return media_dto(media), stored.key


async def get_media_record(
    session: AsyncSession, media_id: UUID, project_id: UUID | None = None
) -> MediaRead:
    media = await get_media_or_404(session, media_id, project_id)
    return media_dto(media)


async def update_media(session: AsyncSession, media_id: UUID, payload: MediaUpdate) -> MediaRead:
    media = await get_media_or_404(session, media_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(media, field, value)
    await session.flush()
    await session.refresh(media)
    return media_dto(media)


async def delete_media(session: AsyncSession, media_id: UUID) -> str:
    media = await get_media_or_404(session, media_id)
    await get_project_or_404(session, media.project_id)
    in_use_checks = (
        select(AssetMediaBinding.id).where(AssetMediaBinding.media_id == media.id).limit(1),
        select(LiveActionMediaBinding.id)
        .where(LiveActionMediaBinding.media_id == media.id)
        .limit(1),
        select(AnimeMediaBinding.id).where(AnimeMediaBinding.media_id == media.id).limit(1),
        select(AnimationEvent.id).where(AnimationEvent.media_id == media.id).limit(1),
        select(StoryboardPanelMediaRef.id)
        .where(StoryboardPanelMediaRef.media_id == media.id)
        .limit(1),
        select(ProductionExportItem.id).where(ProductionExportItem.media_id == media.id).limit(1),
        select(ProductionExportVersion.id)
        .where(ProductionExportVersion.zip_media_id == media.id)
        .limit(1),
        select(ArtifactMediaRef.id).where(ArtifactMediaRef.media_id == media.id).limit(1),
        select(MediaGenerationOutput.id).where(MediaGenerationOutput.media_id == media.id).limit(1),
    )
    if any([await session.scalar(statement) for statement in in_use_checks]):
        raise ApiError(
            409,
            "MEDIA_IN_USE",
            "素材已被不可变资产或专业制作版本引用，不能删除",
        )
    key = media.storage_key
    await session.execute(
        update(Project).where(Project.cover_media_id == media.id).values(cover_media_id=None)
    )
    await session.execute(delete(AssetMediaLink).where(AssetMediaLink.media_id == media.id))
    await session.execute(delete(EpisodeMediaLink).where(EpisodeMediaLink.media_id == media.id))
    media.status = "deleted"
    media.deleted_at = utcnow()
    await session.flush()
    return key
