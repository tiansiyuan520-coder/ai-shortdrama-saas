from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.domain.story_content import (
    SOURCE_KINDS,
    SOURCE_TEXT_MAX_BYTES,
    normalize_source_text,
    source_anchor_is_valid,
)
from app.domain.version_contract import content_digest
from app.infrastructure.database_models import Asset, Episode, Project, SourceAnchor, SourceVersion


class VersionParent(Protocol):
    status: str
    revision: int
    current_version_id: UUID | None


class VersionRow(Protocol):
    id: UUID


def normalize_source_kind(value: str) -> str:
    source_kind = value.strip().upper()
    if source_kind not in SOURCE_KINDS:
        raise ApiError(
            422,
            "SOURCE_FORMAT_UNSUPPORTED",
            "仅支持 IDEA、PLAIN_TEXT 和 MARKDOWN 源文",
        )
    return source_kind


def normalize_source_payload(text: str) -> str:
    normalized = normalize_source_text(text)
    if not normalized:
        raise ApiError(422, "SOURCE_CONTENT_EMPTY", "源文正文不能为空")
    if len(normalized.encode("utf-8")) > SOURCE_TEXT_MAX_BYTES:
        raise ApiError(422, "CONTENT_TOO_LARGE", "源文正文超过 10 MB 上限")
    return normalized


def require_current_mutation(
    parent: VersionParent,
    *,
    base_revision: int,
    expected_current_version_id: UUID | None,
) -> None:
    revision = parent.revision
    current_version_id = parent.current_version_id
    if revision != base_revision:
        raise ApiError(
            409,
            "REVISION_CONFLICT",
            "版本容器已被更新，请重新加载",
            {"current_revision": revision},
        )
    if current_version_id != expected_current_version_id:
        raise ApiError(
            409,
            "CURRENT_VERSION_CONFLICT",
            "当前版本指针已变化，请重新加载",
            {"current_version_id": str(current_version_id) if current_version_id else None},
        )


def activate_version(parent: VersionParent, version: VersionRow, version_id: UUID) -> None:
    if version.id != version_id:
        raise ValueError("version identity mismatch")
    parent.current_version_id = version_id
    parent.status = "ACTIVE"
    parent.revision += 1


async def get_source_version_or_404(
    session: AsyncSession,
    source_version_id: UUID,
    project_id: UUID,
) -> SourceVersion:
    await get_project_for_content(session, project_id)
    row = await session.scalar(
        select(SourceVersion).where(
            SourceVersion.id == source_version_id,
            SourceVersion.project_id == project_id,
        )
    )
    if row is None:
        raise ApiError(404, "SOURCE_VERSION_NOT_FOUND", "源文版本不存在或无权访问")
    return row


async def validate_source_anchor_binding(
    session: AsyncSession,
    *,
    project_id: UUID,
    source_version_id: UUID,
    start_codepoint: int,
    end_codepoint: int,
    anchor_digest: str,
) -> SourceAnchor:
    source_version = await get_source_version_or_404(session, source_version_id, project_id)
    anchor = await session.scalar(
        select(SourceAnchor).where(
            SourceAnchor.project_id == project_id,
            SourceAnchor.source_version_id == source_version_id,
            SourceAnchor.start_codepoint == start_codepoint,
            SourceAnchor.end_codepoint == end_codepoint,
            SourceAnchor.anchor_digest == anchor_digest,
            SourceAnchor.validation_status == "VALID",
        )
    )
    if anchor is None or not source_anchor_is_valid(
        source_version.text_content,
        start_codepoint=anchor.start_codepoint,
        end_codepoint=anchor.end_codepoint,
        snippet=anchor.snippet,
        anchor_digest=anchor.anchor_digest,
        prefix_hash=anchor.prefix_hash,
        suffix_hash=anchor.suffix_hash,
    ):
        raise ApiError(422, "SOURCE_ANCHOR_INVALID", "源文锚点校验失败")
    return anchor


async def get_character_asset_or_404(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
    *,
    error_code: str = "CHARACTER_BIBLE_ASSET_INVALID",
) -> Asset:
    await get_project_for_content(session, project_id)
    asset = await session.scalar(
        select(Asset).where(
            Asset.id == asset_id,
            Asset.project_id == project_id,
            Asset.deleted_at.is_(None),
        )
    )
    if asset is None:
        raise ApiError(404, "PROJECT_SCOPE_DENIED", "角色资产不存在或无权访问")
    if asset.asset_type != "character":
        raise ApiError(422, error_code, "资产不是角色类型")
    return asset


async def get_episode_or_404(
    session: AsyncSession,
    episode_id: UUID,
    project_id: UUID,
) -> Episode:
    await get_project_for_content(session, project_id)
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


def digest_payload(**values: object) -> str:
    def jsonable(value: object) -> object:
        if isinstance(value, UUID):
            return str(value)
        if isinstance(value, Mapping):
            return {str(key): jsonable(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [jsonable(item) for item in value]
        return value

    return content_digest(jsonable(values))


async def get_project_for_content(session: AsyncSession, project_id: UUID) -> Project:
    from app.application.common import get_project_or_404

    return await get_project_or_404(session, project_id)


async def lock_project_for_content(session: AsyncSession, project_id: UUID) -> Project:
    project = await get_project_for_content(session, project_id)
    await session.execute(select(Project.id).where(Project.id == project.id).with_for_update())
    return project
