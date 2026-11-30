from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.common import get_media_or_404, get_project_or_404
from app.application.story_content_common import digest_payload, require_current_mutation
from app.application.version_governance import enforce_current_unlocked, propagate_stale
from app.core.errors import ApiError
from app.domain.version_contract import canonical_json, content_digest
from app.infrastructure.asset_models import (
    AssetAlias,
    AssetMediaBinding,
    AssetVariant,
    AssetVariantVersion,
    AssetVersion,
    CharacterAssetVersionDetail,
    PropAssetVersionDetail,
    SceneAssetVersionDetail,
)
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
from app.schemas.asset_content import (
    AssetAliasCreate,
    AssetAliasImportPreview,
    AssetAliasRead,
    AssetMediaBindingRead,
    AssetVariantCreate,
    AssetVariantRead,
    AssetVariantVersionCreate,
    AssetVariantVersionRead,
    AssetVersionCreate,
    AssetVersionDetailRead,
    AssetVersionRead,
    MediaBindingCreate,
    VersionActivation,
)
from app.schemas.studio import (
    AssetRead,
    EpisodeReferenceRead,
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
PROP_FIELDS = ("prop_type", "appearance", "usage_status")
VARIANT_TYPES = {
    "COSTUME",
    "AGE",
    "INJURY",
    "WEATHER",
    "STATE",
    "PRODUCT_CONFIGURATION",
}


@dataclass(frozen=True)
class MediaSnapshotItem:
    media_id: UUID
    role: str
    ordinal: int
    sha256: str

    def digest_value(self) -> dict[str, object]:
        return {
            "media_id": str(self.media_id),
            "role": self.role,
            "ordinal": self.ordinal,
            "sha256": self.sha256,
        }


def _normalize_media_item(
    *,
    media_id: UUID,
    role: str,
    ordinal: int,
    sha256: str,
) -> MediaSnapshotItem:
    return MediaSnapshotItem(
        media_id=media_id,
        role=role.strip().upper() or "REFERENCE",
        ordinal=ordinal,
        sha256=sha256,
    )


def _media_digest_values(items: list[MediaSnapshotItem]) -> list[dict[str, object]]:
    return [
        item.digest_value()
        for item in sorted(
            items,
            key=lambda item: (item.ordinal, str(item.media_id), item.role),
        )
    ]


def _canonical_digest_detail(
    asset_type: str,
    detail: dict[str, object],
) -> dict[str, object]:
    if asset_type == "character":
        return {field: str(detail.get(field, "")) for field in CHARACTER_FIELDS}
    if asset_type == "scene":
        return {field: str(detail.get(field, "")) for field in SCENE_FIELDS}
    return {
        "prop_type": str(detail.get("prop_type", "")),
        "appearance": str(detail.get("prop_appearance", detail.get("appearance", ""))),
        "usage_status": str(detail.get("usage_status", "")),
    }


def _asset_content_digest(
    *,
    common: dict[str, object],
    asset_type: str,
    detail: dict[str, object],
    media: list[MediaSnapshotItem],
) -> str:
    return content_digest(
        {
            **common,
            "detail": _canonical_digest_detail(asset_type, detail),
            "media": _media_digest_values(media),
        }
    )


def _variant_content_digest(
    *,
    asset_id: UUID,
    variant_type: str,
    display_name: str,
    description: str,
    attributes: dict[str, object],
    attributes_schema_version: int,
    source_asset_version: AssetVersion,
    media: list[MediaSnapshotItem],
) -> str:
    return content_digest(
        {
            "asset_id": str(asset_id),
            "variant_type": variant_type,
            "display_name": display_name,
            "description": description,
            "attributes": attributes,
            "attributes_schema_version": attributes_schema_version,
            "source_asset_version_id": str(source_asset_version.id),
            "source_asset_version_content_digest": source_asset_version.content_digest,
            "media": _media_digest_values(media),
        }
    )


def _variant_basis_digest(
    *,
    asset_id: UUID,
    variant_id: UUID,
    variant_type: str,
    source_asset_version: AssetVersion,
) -> str:
    return content_digest(
        {
            "asset_id": str(asset_id),
            "variant_id": str(variant_id),
            "variant_type": variant_type,
            "source_asset_version_id": str(source_asset_version.id),
            "source_asset_version_content_digest": source_asset_version.content_digest,
        }
    )


async def get_asset_or_404(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> Asset:
    await get_project_or_404(session, project_id)
    statement = select(Asset).where(
        Asset.id == asset_id,
        Asset.project_id == project_id,
        Asset.deleted_at.is_(None),
    )
    if lock:
        statement = statement.with_for_update()
    asset = await session.scalar(statement)
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    return asset


async def get_asset_version_or_404(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> AssetVersion:
    await get_project_or_404(session, project_id)
    statement = select(AssetVersion).where(
        AssetVersion.id == version_id,
        AssetVersion.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    version = await session.scalar(statement)
    if version is None:
        raise ApiError(404, "ASSET_VERSION_NOT_FOUND", "资产版本不存在或无权访问")
    await get_asset_or_404(session, version.asset_id, project_id)
    return version


async def get_asset_variant_or_404(
    session: AsyncSession,
    variant_id: UUID,
    project_id: UUID,
    *,
    lock: bool = False,
) -> AssetVariant:
    await get_project_or_404(session, project_id)
    statement = select(AssetVariant).where(
        AssetVariant.id == variant_id,
        AssetVariant.project_id == project_id,
    )
    if lock:
        statement = statement.with_for_update()
    variant = await session.scalar(statement)
    if variant is None:
        raise ApiError(404, "ASSET_VARIANT_NOT_FOUND", "资产 Variant 不存在或无权访问")
    await get_asset_or_404(session, variant.asset_id, project_id)
    return variant


async def get_asset_variant_version_or_404(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> AssetVariantVersion:
    await get_project_or_404(session, project_id)
    version = await session.scalar(
        select(AssetVariantVersion).where(
            AssetVariantVersion.id == version_id,
            AssetVariantVersion.project_id == project_id,
        )
    )
    if version is None:
        raise ApiError(404, "ASSET_VARIANT_VERSION_NOT_FOUND", "Variant 版本不存在或无权访问")
    await get_asset_or_404(session, version.asset_id, project_id)
    return version


async def _legacy_detail(session: AsyncSession, asset: Asset) -> dict[str, object]:
    detail: CharacterDetail | SceneDetail | PropDetail | None
    if asset.asset_type == "character":
        detail = await session.get(CharacterDetail, asset.id)
        values = {field: getattr(detail, field, "") for field in CHARACTER_FIELDS}
    elif asset.asset_type == "scene":
        detail = await session.get(SceneDetail, asset.id)
        values = {field: getattr(detail, field, "") for field in SCENE_FIELDS}
    else:
        detail = await session.get(PropDetail, asset.id)
        values = {field: getattr(detail, field, "") for field in PROP_FIELDS}
    return _normalize_detail(asset.asset_type, values)


async def _version_detail(session: AsyncSession, version: AssetVersion) -> dict[str, object]:
    asset = await session.get(Asset, version.asset_id)
    if asset is None:
        raise ApiError(404, "ASSET_NOT_FOUND", "资产不存在或无权访问")
    if asset.asset_type == "character":
        detail = await session.get(CharacterAssetVersionDetail, version.id)
        fields = CHARACTER_FIELDS
    elif asset.asset_type == "scene":
        detail = await session.get(SceneAssetVersionDetail, version.id)
        fields = SCENE_FIELDS
    else:
        detail = await session.get(PropAssetVersionDetail, version.id)
        fields = PROP_FIELDS
    if detail is None:
        return _normalize_detail(asset.asset_type, {})
    return _normalize_detail(
        asset.asset_type,
        {field: getattr(detail, field, "") for field in fields},
    )


def _normalize_detail(asset_type: str, values: dict[str, object]) -> dict[str, object]:
    if asset_type == "character":
        return {
            "gender": str(values.get("gender", "")),
            "age_description": str(values.get("age_description", "")),
            "personality": str(values.get("personality", "")),
            "appearance": str(values.get("appearance", "")),
            "background": str(values.get("background", "")),
            "role": str(values.get("role", "")),
        }
    if asset_type == "scene":
        return {
            "scene_type": str(values.get("scene_type", "")),
            "location": str(values.get("location", "")),
            "time_atmosphere": str(values.get("time_atmosphere", "")),
            "lighting_atmosphere": str(values.get("lighting_atmosphere", "")),
            "style_description": str(values.get("style_description", "")),
        }
    return {
        "prop_type": str(values.get("prop_type", "")),
        "prop_appearance": str(values.get("prop_appearance", values.get("appearance", ""))),
        "appearance": str(values.get("appearance", values.get("prop_appearance", ""))),
        "usage_status": str(values.get("usage_status", "")),
    }


def _apply_detail_override(
    asset_type: str,
    current: dict[str, object],
    payload: AssetVersionCreate,
) -> dict[str, object]:
    if asset_type == "character" and payload.character is not None:
        current.update(payload.character.model_dump(exclude_unset=True))
    elif asset_type == "scene" and payload.scene is not None:
        current.update(payload.scene.model_dump(exclude_unset=True))
    elif asset_type == "prop" and payload.prop is not None:
        current.update(payload.prop.model_dump(exclude_unset=True))
        current["appearance"] = current["prop_appearance"]
    return _normalize_detail(asset_type, current)


async def _snapshot_source(
    session: AsyncSession,
    asset: Asset,
) -> tuple[dict[str, object], dict[str, object], AssetVersion | None]:
    current = (
        await session.get(AssetVersion, asset.current_version_id)
        if asset.current_version_id
        else None
    )
    if current is None:
        detail = await _legacy_detail(session, asset)
        return (
            {
                "display_name": asset.name,
                "summary": asset.summary,
                "description": asset.description,
                "alias_summary": asset.aliases,
                "status": asset.status,
            },
            detail,
            None,
        )
    return (
        {
            "display_name": current.display_name,
            "summary": current.summary,
            "description": current.description,
            "alias_summary": current.alias_summary,
            "status": current.status,
        },
        await _version_detail(session, current),
        current,
    )


async def _media_snapshot(
    session: AsyncSession,
    *,
    asset_version_id: UUID | None = None,
    variant_version_id: UUID | None = None,
) -> list[MediaSnapshotItem]:
    statement = select(AssetMediaBinding, MediaAsset).join(
        MediaAsset, MediaAsset.id == AssetMediaBinding.media_id
    )
    if asset_version_id is not None:
        statement = statement.where(AssetMediaBinding.asset_version_id == asset_version_id)
    elif variant_version_id is not None:
        statement = statement.where(
            AssetMediaBinding.asset_variant_version_id == variant_version_id
        )
    else:
        return []
    rows = list(
        (
            await session.execute(
                statement.order_by(AssetMediaBinding.ordinal, AssetMediaBinding.created_at)
            )
        ).all()
    )
    return [
        _normalize_media_item(
            media_id=binding.media_id,
            role=binding.role,
            ordinal=binding.ordinal,
            sha256=media.sha256,
        )
        for binding, media in rows
    ]


async def _resolve_media_item(
    session: AsyncSession,
    *,
    project_id: UUID,
    media_id: UUID,
    role: str,
    ordinal: int,
) -> MediaSnapshotItem:
    media = await get_media_or_404(session, media_id, project_id)
    return _normalize_media_item(
        media_id=media.id,
        role=role,
        ordinal=ordinal,
        sha256=media.sha256,
    )


def _insert_media_bindings(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    version_id: UUID,
    media: list[MediaSnapshotItem],
    variant: bool,
) -> None:
    for item in media:
        session.add(
            AssetMediaBinding(
                organization_id=organization_id,
                project_id=project_id,
                asset_version_id=None if variant else version_id,
                asset_variant_version_id=version_id if variant else None,
                media_id=item.media_id,
                role=item.role,
                ordinal=item.ordinal,
            )
        )


async def _insert_version_detail(
    session: AsyncSession,
    *,
    organization_id: UUID,
    project_id: UUID,
    asset_type: str,
    version_id: UUID,
    detail: dict[str, object],
) -> None:
    if asset_type == "character":
        session.add(
            CharacterAssetVersionDetail(
                organization_id=organization_id,
                project_id=project_id,
                asset_version_id=version_id,
                **{field: str(detail.get(field, "")) for field in CHARACTER_FIELDS},
            )
        )
    elif asset_type == "scene":
        session.add(
            SceneAssetVersionDetail(
                organization_id=organization_id,
                project_id=project_id,
                asset_version_id=version_id,
                **{field: str(detail.get(field, "")) for field in SCENE_FIELDS},
            )
        )
    else:
        session.add(
            PropAssetVersionDetail(
                organization_id=organization_id,
                project_id=project_id,
                asset_version_id=version_id,
                prop_type=str(detail.get("prop_type", "")),
                appearance=str(detail.get("prop_appearance", detail.get("appearance", ""))),
                usage_status=str(detail.get("usage_status", "")),
            )
        )


def _sync_asset_projection(asset: Asset, version: AssetVersion) -> None:
    asset.name = version.display_name
    asset.aliases = version.alias_summary
    asset.summary = version.summary
    asset.description = version.description
    asset.status = version.status


async def create_asset_version(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
    payload: AssetVersionCreate,
    *,
    actor_ref: str = "development-user",
    media: list[MediaSnapshotItem] | None = None,
) -> AssetVersion:
    asset = await get_asset_or_404(session, asset_id, project_id, lock=True)
    if payload.make_current:
        require_current_mutation(
            asset,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session, project_id, "ASSET_VERSION", asset.current_version_id
        )
    common, detail, source = await _snapshot_source(session, asset)
    for field, value in payload.model_dump(
        include={
            "display_name",
            "summary",
            "description",
            "alias_summary",
            "status",
        }
    ).items():
        if value is not None:
            common[field] = value
    detail = _apply_detail_override(asset.asset_type, detail, payload)
    if media is None:
        media = await _media_snapshot(
            session,
            asset_version_id=source.id if source is not None else None,
        )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(AssetVersion.version_no), 0)).where(
                    AssetVersion.asset_id == asset.id
                )
            )
            or 0
        )
        + 1
    )
    basis_input = str(source.id) if source is not None else str(asset.id)
    version_id = uuid4()
    version = AssetVersion(
        id=version_id,
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        asset_id=asset.id,
        version_no=next_no,
        display_name=str(common["display_name"]),
        summary=str(common["summary"]),
        description=str(common["description"]),
        alias_summary=str(common["alias_summary"]),
        status=str(common["status"]),
        content_digest=_asset_content_digest(
            common=common,
            asset_type=asset.asset_type,
            detail=detail,
            media=media,
        ),
        basis_digest=digest_payload(
            asset_id=str(asset.id),
            asset_type=asset.asset_type,
            source_version_id=basis_input,
        ),
        created_by=actor_ref[:120],
    )
    session.add(version)
    # The parent version row must exist before immutable media bindings can
    # reference it. The flush remains inside the same transaction and occurs
    # only after the complete media-inclusive digest has been computed.
    await session.flush()
    await _insert_version_detail(
        session,
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        asset_type=asset.asset_type,
        version_id=version_id,
        detail=detail,
    )
    _insert_media_bindings(
        session,
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        version_id=version_id,
        media=media,
        variant=False,
    )
    if payload.make_current:
        asset.current_version_id = version.id
        asset.status = version.status
        asset.revision += 1
        _sync_asset_projection(asset, version)
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="ASSET_VERSION",
            source_id=asset.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return version


async def activate_asset_version(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> AssetVersion:
    version = await get_asset_version_or_404(session, version_id, project_id)
    asset = await get_asset_or_404(session, version.asset_id, project_id, lock=True)
    require_current_mutation(
        asset,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(session, project_id, "ASSET_VERSION", asset.current_version_id)
    asset.current_version_id = version.id
    asset.revision += 1
    asset.status = version.status
    _sync_asset_projection(asset, version)
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type="ASSET_VERSION",
        source_id=asset.id,
        source_version_id=version.id,
        actor_ref="asset-activation",
    )
    await session.flush()
    return version


async def list_asset_versions(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
) -> list[AssetVersion]:
    asset = await get_asset_or_404(session, asset_id, project_id)
    return list(
        (
            await session.scalars(
                select(AssetVersion)
                .where(AssetVersion.asset_id == asset.id)
                .order_by(AssetVersion.version_no.desc())
            )
        ).all()
    )


async def _media_bindings(
    session: AsyncSession,
    *,
    asset_version_id: UUID | None = None,
    variant_version_id: UUID | None = None,
) -> list[AssetMediaBindingRead]:
    statement = (
        select(AssetMediaBinding, MediaAsset)
        .join(MediaAsset, MediaAsset.id == AssetMediaBinding.media_id)
        .where(
            MediaAsset.status == "active",
            MediaAsset.deleted_at.is_(None),
        )
    )
    if asset_version_id is not None:
        statement = statement.where(AssetMediaBinding.asset_version_id == asset_version_id)
    elif variant_version_id is not None:
        statement = statement.where(
            AssetMediaBinding.asset_variant_version_id == variant_version_id
        )
    rows = (
        await session.execute(
            statement.order_by(AssetMediaBinding.ordinal, AssetMediaBinding.created_at)
        )
    ).all()
    return [
        AssetMediaBindingRead(
            id=binding.id,
            asset_version_id=binding.asset_version_id,
            asset_variant_version_id=binding.asset_variant_version_id,
            media_id=media.id,
            display_name=media.display_name,
            media_kind=media.media_kind,
            role=binding.role,
            ordinal=binding.ordinal,
            content_url=f"/api/v1/media/{media.id}/content",
            created_at=binding.created_at,
        )
        for binding, media in rows
    ]


async def asset_version_read(
    session: AsyncSession,
    version: AssetVersion,
    asset_type: str,
    *,
    include_media: bool = True,
) -> AssetVersionRead:
    return AssetVersionRead(
        id=version.id,
        project_id=version.project_id,
        asset_id=version.asset_id,
        asset_type=asset_type,  # type: ignore[arg-type]
        version_no=version.version_no,
        display_name=version.display_name,
        summary=version.summary,
        description=version.description,
        alias_summary=version.alias_summary,
        status=version.status,  # type: ignore[arg-type]
        content_digest=version.content_digest,
        basis_digest=version.basis_digest,
        detail=AssetVersionDetailRead.model_validate(await _version_detail(session, version)),
        media_bindings=(
            await _media_bindings(session, asset_version_id=version.id) if include_media else []
        ),
        created_by=version.created_by,
        created_at=version.created_at,
    )


async def _legacy_media_references(session: AsyncSession, asset: Asset) -> list[MediaReferenceRead]:
    rows = (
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
    return [
        MediaReferenceRead(
            media_id=media.id,
            display_name=media.display_name,
            media_kind=media.media_kind,
            role=link.role,
            content_url=f"/api/v1/media/{media.id}/content",
        )
        for media, link in rows
    ]


async def asset_episodes(session: AsyncSession, asset: Asset) -> list[EpisodeReferenceRead]:
    rows = (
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
    return [
        EpisodeReferenceRead(
            episode_id=episode.id,
            title=episode.title,
            episode_no=episode.episode_no,
            role=link.role,
        )
        for episode, link in rows
    ]


async def asset_read(session: AsyncSession, asset: Asset) -> AssetRead:
    current = (
        await session.get(AssetVersion, asset.current_version_id)
        if asset.current_version_id
        else None
    )
    episodes = await asset_episodes(session, asset)
    if current is None:
        detail = await _legacy_detail(session, asset)
        return AssetRead.model_validate(
            {
                "id": asset.id,
                "project_id": asset.project_id,
                "asset_type": asset.asset_type,
                "name": asset.name,
                "aliases": asset.aliases,
                "summary": asset.summary,
                "description": asset.description,
                "status": asset.status,
                **detail,
                "reference_media": await _legacy_media_references(session, asset),
                "episodes": episodes,
                "current_version_id": None,
                "current_version_no": None,
                "revision": asset.revision,
                "legacy": True,
                "content_digest": None,
                "basis_digest": None,
                "created_at": asset.created_at,
                "updated_at": asset.updated_at,
            }
        )
    detail = await _version_detail(session, current)
    media = await _media_bindings(session, asset_version_id=current.id)
    references = [
        MediaReferenceRead(
            media_id=item.media_id,
            display_name=item.display_name,
            media_kind=item.media_kind,  # type: ignore[arg-type]
            role=item.role,
            content_url=item.content_url,
        )
        for item in media
    ]
    return AssetRead.model_validate(
        {
            "id": asset.id,
            "project_id": asset.project_id,
            "asset_type": asset.asset_type,
            "name": current.display_name,
            "aliases": current.alias_summary,
            "summary": current.summary,
            "description": current.description,
            "status": current.status,
            **detail,
            "reference_media": references,
            "episodes": episodes,
            "current_version_id": current.id,
            "current_version_no": current.version_no,
            "revision": asset.revision,
            "legacy": False,
            "content_digest": current.content_digest,
            "basis_digest": current.basis_digest,
            "created_at": asset.created_at,
            "updated_at": asset.updated_at,
        }
    )


def normalize_alias(alias: str) -> str:
    normalized = unicodedata.normalize("NFC", alias).strip().casefold()
    if not normalized:
        raise ApiError(422, "ASSET_ALIAS_INVALID", "别名不能为空")
    return normalized


def normalize_locale(locale: str) -> str:
    return unicodedata.normalize("NFC", locale).strip().lower()


async def list_aliases(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
) -> list[AssetAliasRead]:
    asset = await get_asset_or_404(session, asset_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(AssetAlias)
                .where(AssetAlias.asset_id == asset.id)
                .order_by(AssetAlias.created_at.asc())
            )
        ).all()
    )
    return [AssetAliasRead.model_validate(row) for row in rows]


async def create_alias(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
    payload: AssetAliasCreate,
) -> AssetAliasRead:
    asset = await get_asset_or_404(session, asset_id, project_id)
    normalized = normalize_alias(payload.alias)
    locale = normalize_locale(payload.locale)
    duplicate = await session.scalar(
        select(AssetAlias).where(
            AssetAlias.asset_id == asset.id,
            AssetAlias.normalized_alias == normalized,
            AssetAlias.locale == locale,
        )
    )
    if duplicate is not None:
        raise ApiError(409, "ASSET_ALIAS_CONFLICT", "同一语言下的规范化别名已存在")
    row = AssetAlias(
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        asset_id=asset.id,
        alias=payload.alias.strip(),
        normalized_alias=normalized,
        locale=locale,
        source=payload.source.strip().upper(),
    )
    session.add(row)
    await session.flush()
    return AssetAliasRead.model_validate(row)


async def delete_alias(
    session: AsyncSession,
    asset_id: UUID,
    alias_id: UUID,
    project_id: UUID,
) -> None:
    await get_asset_or_404(session, asset_id, project_id)
    result = await session.execute(
        delete(AssetAlias).where(
            AssetAlias.id == alias_id,
            AssetAlias.asset_id == asset_id,
            AssetAlias.project_id == project_id,
        )
    )
    if not result.rowcount:
        raise ApiError(404, "ASSET_ALIAS_NOT_FOUND", "资产别名不存在")


def alias_import_preview(asset: Asset) -> AssetAliasImportPreview:
    candidates = [
        item.strip()
        for item in asset.aliases.replace("、", ",")
        .replace("；", ",")
        .replace("\n", ",")
        .split(",")
        if item.strip()
    ]
    return AssetAliasImportPreview(
        legacy_aliases=asset.aliases,
        candidates=candidates,
        note="仅为预览，不会自动拆分或覆盖旧 aliases 文本；请逐项确认后创建。",
    )


async def add_media_binding(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    payload: MediaBindingCreate,
) -> AssetMediaBindingRead:
    version = await get_asset_version_or_404(session, version_id, project_id)
    asset = await get_asset_or_404(session, version.asset_id, project_id, lock=True)
    if asset.current_version_id != version.id:
        raise ApiError(
            409,
            "ASSET_VERSION_IMMUTABLE",
            "历史版本不可修改；请基于当前版本创建新版本",
        )
    media = await get_media_or_404(session, payload.media_id, project_id)
    target_media = await _media_snapshot(session, asset_version_id=version.id)
    if any(item.media_id == media.id and item.role == payload.role for item in target_media):
        raise ApiError(409, "ASSET_MEDIA_BINDING_CONFLICT", "该媒体版本关联已存在")
    target_media.append(
        _normalize_media_item(
            media_id=media.id,
            role=payload.role,
            ordinal=payload.ordinal,
            sha256=media.sha256,
        )
    )
    snapshot = await create_asset_version(
        session,
        asset.id,
        project_id,
        AssetVersionCreate(
            make_current=True,
            base_revision=asset.revision,
            expected_current_version_id=asset.current_version_id,
        ),
        actor_ref="asset-media-snapshot",
        media=target_media,
    )
    await session.flush()
    items = await _media_bindings(session, asset_version_id=snapshot.id)
    return next(item for item in items if item.media_id == media.id and item.role == payload.role)


async def remove_media_binding(
    session: AsyncSession,
    version_id: UUID,
    binding_id: UUID,
    project_id: UUID,
) -> None:
    version = await get_asset_version_or_404(session, version_id, project_id)
    asset = await get_asset_or_404(session, version.asset_id, project_id, lock=True)
    if asset.current_version_id != version.id:
        raise ApiError(
            409,
            "ASSET_VERSION_IMMUTABLE",
            "历史版本不可修改；请基于当前版本创建新版本",
        )
    source_binding = await session.scalar(
        select(AssetMediaBinding).where(
            AssetMediaBinding.id == binding_id,
            AssetMediaBinding.asset_version_id == version.id,
            AssetMediaBinding.project_id == project_id,
        )
    )
    if source_binding is None:
        raise ApiError(404, "ASSET_MEDIA_BINDING_NOT_FOUND", "资产版本媒体关联不存在")
    target_media = [
        item
        for item in await _media_snapshot(session, asset_version_id=version.id)
        if not (
            item.media_id == source_binding.media_id
            and item.role == source_binding.role
            and item.ordinal == source_binding.ordinal
        )
    ]
    await create_asset_version(
        session,
        asset.id,
        project_id,
        AssetVersionCreate(
            make_current=True,
            base_revision=asset.revision,
            expected_current_version_id=asset.current_version_id,
        ),
        actor_ref="asset-media-snapshot",
        media=target_media,
    )
    await session.flush()


async def list_version_media(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> list[AssetMediaBindingRead]:
    await get_asset_version_or_404(session, version_id, project_id)
    return await _media_bindings(session, asset_version_id=version_id)


async def create_variant(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
    payload: AssetVariantCreate,
) -> AssetVariantRead:
    asset = await get_asset_or_404(session, asset_id, project_id)
    variant = AssetVariant(
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        asset_id=asset.id,
        variant_type=str(payload.variant_type),
        name=payload.name,
        status=payload.status,
        revision=1,
    )
    session.add(variant)
    await session.flush()
    return AssetVariantRead.model_validate(variant)


async def list_variants(
    session: AsyncSession,
    asset_id: UUID,
    project_id: UUID,
) -> list[AssetVariantRead]:
    await get_asset_or_404(session, asset_id, project_id)
    rows = list(
        (
            await session.scalars(
                select(AssetVariant)
                .where(AssetVariant.asset_id == asset_id, AssetVariant.project_id == project_id)
                .order_by(AssetVariant.created_at.asc())
            )
        ).all()
    )
    return [AssetVariantRead.model_validate(row) for row in rows]


async def create_variant_version(
    session: AsyncSession,
    variant_id: UUID,
    project_id: UUID,
    payload: AssetVariantVersionCreate,
    *,
    actor_ref: str = "development-user",
    media: list[MediaSnapshotItem] | None = None,
) -> AssetVariantVersion:
    variant = await get_asset_variant_or_404(session, variant_id, project_id, lock=True)
    asset = await get_asset_or_404(session, variant.asset_id, project_id)
    if payload.make_current:
        require_current_mutation(
            variant,
            base_revision=payload.base_revision or 0,
            expected_current_version_id=payload.expected_current_version_id,
        )
        await enforce_current_unlocked(
            session, project_id, "ASSET_VARIANT_VERSION", variant.current_version_id
        )
    attributes = payload.attributes
    if len(canonical_json(attributes).encode("utf-8")) > 16_384:
        raise ApiError(422, "ASSET_VARIANT_ATTRIBUTES_TOO_LARGE", "Variant attributes 超过 16 KB")
    source_asset_version_id = payload.source_asset_version_id or asset.current_version_id
    if source_asset_version_id is None:
        raise ApiError(
            409,
            "ASSET_VERSION_REQUIRED",
            "Variant 必须基于一个可用的 AssetVersion",
        )
    source_asset_version = await get_asset_version_or_404(
        session,
        source_asset_version_id,
        project_id,
    )
    if source_asset_version.asset_id != variant.asset_id:
        raise ApiError(
            422,
            "ASSET_VARIANT_SOURCE_MISMATCH",
            "来源 AssetVersion 不属于该 Variant 的 Asset",
        )
    if media is None:
        media = await _media_snapshot(
            session,
            variant_version_id=variant.current_version_id,
        )
    next_no = (
        int(
            await session.scalar(
                select(func.coalesce(func.max(AssetVariantVersion.version_no), 0)).where(
                    AssetVariantVersion.variant_id == variant.id
                )
            )
            or 0
        )
        + 1
    )
    version_id = uuid4()
    version = AssetVariantVersion(
        id=version_id,
        organization_id=variant.organization_id,
        project_id=variant.project_id,
        variant_id=variant.id,
        asset_id=variant.asset_id,
        version_no=next_no,
        display_name=payload.display_name,
        description=payload.description,
        attributes=attributes,
        attributes_schema_version=payload.attributes_schema_version,
        source_asset_version_id=source_asset_version.id,
        content_digest=_variant_content_digest(
            asset_id=variant.asset_id,
            variant_type=variant.variant_type,
            display_name=payload.display_name,
            description=payload.description,
            attributes=attributes,
            attributes_schema_version=payload.attributes_schema_version,
            source_asset_version=source_asset_version,
            media=media,
        ),
        basis_digest=_variant_basis_digest(
            asset_id=variant.asset_id,
            variant_id=variant.id,
            variant_type=variant.variant_type,
            source_asset_version=source_asset_version,
        ),
        created_by=actor_ref[:120],
    )
    session.add(version)
    await session.flush()
    _insert_media_bindings(
        session,
        organization_id=variant.organization_id,
        project_id=variant.project_id,
        version_id=version_id,
        media=media,
        variant=True,
    )
    if payload.make_current:
        variant.current_version_id = version.id
        variant.revision += 1
        variant.status = "ACTIVE"
        await propagate_stale(
            session,
            project_id,
            trigger_type="BUSINESS_VERSION",
            source_type="ASSET_VARIANT_VERSION",
            source_id=variant.id,
            source_version_id=version.id,
            actor_ref=version.created_by,
        )
    await session.flush()
    return version


async def list_variant_versions(
    session: AsyncSession,
    variant_id: UUID,
    project_id: UUID,
) -> list[AssetVariantVersion]:
    await get_asset_variant_or_404(session, variant_id, project_id)
    return list(
        (
            await session.scalars(
                select(AssetVariantVersion)
                .where(AssetVariantVersion.variant_id == variant_id)
                .order_by(AssetVariantVersion.version_no.desc())
            )
        ).all()
    )


async def list_variant_version_media(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
) -> list[AssetMediaBindingRead]:
    await get_asset_variant_version_or_404(session, version_id, project_id)
    return await _media_bindings(session, variant_version_id=version_id)


async def add_variant_media_binding(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    payload: MediaBindingCreate,
) -> AssetMediaBindingRead:
    version = await get_asset_variant_version_or_404(session, version_id, project_id)
    variant = await get_asset_variant_or_404(session, version.variant_id, project_id, lock=True)
    if variant.current_version_id != version.id:
        raise ApiError(
            409,
            "ASSET_VERSION_IMMUTABLE",
            "历史 Variant 版本不可修改；请基于当前版本创建新版本",
        )
    media = await get_media_or_404(session, payload.media_id, project_id)
    target_media = await _media_snapshot(session, variant_version_id=version.id)
    if any(item.media_id == media.id and item.role == payload.role for item in target_media):
        raise ApiError(409, "ASSET_MEDIA_BINDING_CONFLICT", "该 Variant 媒体关联已存在")
    target_media.append(
        _normalize_media_item(
            media_id=media.id,
            role=payload.role,
            ordinal=payload.ordinal,
            sha256=media.sha256,
        )
    )
    snapshot = await create_variant_version(
        session,
        variant.id,
        project_id,
        AssetVariantVersionCreate(
            display_name=version.display_name,
            description=version.description,
            attributes=version.attributes,
            attributes_schema_version=version.attributes_schema_version,
            source_asset_version_id=version.source_asset_version_id,
            make_current=True,
            base_revision=variant.revision,
            expected_current_version_id=variant.current_version_id,
        ),
        actor_ref="variant-media-snapshot",
        media=target_media,
    )
    items = await _media_bindings(session, variant_version_id=snapshot.id)
    return next(item for item in items if item.media_id == media.id and item.role == payload.role)


async def remove_variant_media_binding(
    session: AsyncSession,
    version_id: UUID,
    binding_id: UUID,
    project_id: UUID,
) -> None:
    version = await get_asset_variant_version_or_404(session, version_id, project_id)
    variant = await get_asset_variant_or_404(session, version.variant_id, project_id, lock=True)
    if variant.current_version_id != version.id:
        raise ApiError(
            409,
            "ASSET_VERSION_IMMUTABLE",
            "历史 Variant 版本不可修改；请基于当前版本创建新版本",
        )
    source_binding = await session.scalar(
        select(AssetMediaBinding).where(
            AssetMediaBinding.id == binding_id,
            AssetMediaBinding.asset_variant_version_id == version.id,
            AssetMediaBinding.project_id == project_id,
        )
    )
    if source_binding is None:
        raise ApiError(404, "ASSET_MEDIA_BINDING_NOT_FOUND", "Variant 版本媒体关联不存在")
    target_media = [
        item
        for item in await _media_snapshot(session, variant_version_id=version.id)
        if not (
            item.media_id == source_binding.media_id
            and item.role == source_binding.role
            and item.ordinal == source_binding.ordinal
        )
    ]
    await create_variant_version(
        session,
        variant.id,
        project_id,
        AssetVariantVersionCreate(
            display_name=version.display_name,
            description=version.description,
            attributes=version.attributes,
            attributes_schema_version=version.attributes_schema_version,
            source_asset_version_id=version.source_asset_version_id,
            make_current=True,
            base_revision=variant.revision,
            expected_current_version_id=variant.current_version_id,
        ),
        actor_ref="variant-media-snapshot",
        media=target_media,
    )
    await session.flush()


async def variant_version_read(
    session: AsyncSession,
    version: AssetVariantVersion,
) -> AssetVariantVersionRead:
    source = await get_asset_version_or_404(
        session,
        version.source_asset_version_id,
        version.project_id,
    )
    return AssetVariantVersionRead(
        id=version.id,
        project_id=version.project_id,
        asset_id=version.asset_id,
        variant_id=version.variant_id,
        version_no=version.version_no,
        display_name=version.display_name,
        description=version.description,
        attributes=version.attributes,
        attributes_schema_version=version.attributes_schema_version,
        source_asset_version_id=source.id,
        source_asset_version_no=source.version_no,
        source_asset_version_digest=source.content_digest,
        media_bindings=await _media_bindings(session, variant_version_id=version.id),
        content_digest=version.content_digest,
        basis_digest=version.basis_digest,
        created_by=version.created_by,
        created_at=version.created_at,
    )


async def activate_variant_version(
    session: AsyncSession,
    version_id: UUID,
    project_id: UUID,
    payload: VersionActivation,
) -> AssetVariantVersion:
    version = await get_asset_variant_version_or_404(session, version_id, project_id)
    variant = await get_asset_variant_or_404(session, version.variant_id, project_id, lock=True)
    require_current_mutation(
        variant,
        base_revision=payload.base_revision,
        expected_current_version_id=payload.expected_current_version_id,
    )
    await enforce_current_unlocked(
        session, project_id, "ASSET_VARIANT_VERSION", variant.current_version_id
    )
    variant.current_version_id = version.id
    variant.revision += 1
    variant.status = "ACTIVE"
    await propagate_stale(
        session,
        project_id,
        trigger_type="BUSINESS_VERSION",
        source_type="ASSET_VARIANT_VERSION",
        source_id=variant.id,
        source_version_id=version.id,
        actor_ref="variant-activation",
    )
    await session.flush()
    return version


async def create_initial_asset_version(
    session: AsyncSession,
    asset: Asset,
    *,
    detail: dict[str, object],
    reference_media_id: UUID | None,
    actor_ref: str = "development-user",
) -> AssetVersion:
    common = {
        "display_name": asset.name,
        "summary": asset.summary,
        "description": asset.description,
        "alias_summary": asset.aliases,
        "status": asset.status,
    }
    media = (
        [
            await _resolve_media_item(
                session,
                project_id=asset.project_id,
                media_id=reference_media_id,
                role="REFERENCE",
                ordinal=0,
            )
        ]
        if reference_media_id is not None
        else []
    )
    version_id = uuid4()
    version = AssetVersion(
        id=version_id,
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        asset_id=asset.id,
        version_no=1,
        display_name=asset.name,
        summary=asset.summary,
        description=asset.description,
        alias_summary=asset.aliases,
        status=asset.status,
        content_digest=_asset_content_digest(
            common=common,
            asset_type=asset.asset_type,
            detail=detail,
            media=media,
        ),
        basis_digest=digest_payload(
            asset_id=str(asset.id),
            asset_type=asset.asset_type,
            source_version_id=str(asset.id),
        ),
        created_by=actor_ref,
    )
    session.add(version)
    await session.flush()
    await _insert_version_detail(
        session,
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        asset_type=asset.asset_type,
        version_id=version_id,
        detail=detail,
    )
    _insert_media_bindings(
        session,
        organization_id=asset.organization_id,
        project_id=asset.project_id,
        version_id=version_id,
        media=media,
        variant=False,
    )
    asset.current_version_id = version.id
    asset.revision = 1
    await session.flush()
    return version
